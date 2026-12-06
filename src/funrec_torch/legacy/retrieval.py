"""Two-tower retrieval, matrix factorization and sequential recommenders."""

import torch
from torch import nn
from torch.nn import functional as F

from .common import Embeddings, TargetAttention, ids, masked_mean, masked_softmax, mlp


def negative_ids(positives, count, vocabulary):
    if vocabulary < 3:
        raise ValueError("Retrieval needs at least two non-padding item IDs")
    others = torch.randint(
        1, vocabulary - 1, (*positives.shape, count), device=positives.device
    )
    return others + (others >= positives.unsqueeze(-1)).long()


class FactorModel(nn.Module):
    def __init__(self, kind, columns, cfg):
        super().__init__()
        vocab = {c.name: c.vocab_size for c in columns}
        width = cfg.get("embedding_dim", 8)
        self.users = nn.Embedding(vocab["user_id"], width)
        self.items = nn.Embedding(vocab["movie_id"], width)
        nn.init.normal_(self.users.weight, std=0.05)
        nn.init.normal_(self.items.weight, std=0.05)
        self.item_count = self.items.num_embeddings
        self.bias = kind == "biassvd"
        if self.bias:
            self.user_bias = nn.Embedding(vocab["user_id"], 1)
            self.item_bias = nn.Embedding(vocab["movie_id"], 1)
            nn.init.zeros_(self.user_bias.weight)
            nn.init.zeros_(self.item_bias.weight)
        self.intercept = nn.Parameter(torch.zeros(()))

    def forward(self, x):
        user, item = ids(x, "user_id"), ids(x, "movie_id")
        score = (self.users(user) * self.items(item)).sum(-1) + self.intercept
        if self.bias:
            score = (
                score
                + self.user_bias(user).squeeze(-1)
                + self.item_bias(item).squeeze(-1)
            )
        return score

    def catalog_scores(self, x, _catalog):
        score = self.users(ids(x, "user_id")) @ self.items.weight.T
        return score + self.item_bias.weight.flatten() if self.bias else score


class PointwiseTower(nn.Module):
    def __init__(self, kind, columns, cfg):
        super().__init__()
        self.kind = kind
        self.bank = Embeddings(columns)
        self.user_fields = self.bank.group("user")
        self.item_fields = self.bank.group("item")
        width = self.bank.width
        self.item_count = self.bank.columns["movie_id"].vocab_size
        if kind == "dssm":
            dims = cfg.get("dnn_units", [128, 64, 32])
            self.user = mlp(
                width * len(self.user_fields),
                dims,
                dropout=cfg.get("dropout_rate", 0.2),
            )
            self.item = mlp(
                width * len(self.item_fields),
                dims,
                dropout=cfg.get("dropout_rate", 0.2),
            )
            self.scale = nn.Parameter(torch.tensor(1.0))
        else:
            self.user_linear = nn.Linear(width * len(self.user_fields), 1)
            self.item_linear = nn.Linear(width * len(self.item_fields), 1)
        self.bias = nn.Parameter(torch.zeros(()))

    @staticmethod
    def _fm(x):
        return 0.5 * (x.sum(1).square() - x.square().sum(1)).sum(-1, keepdim=True)

    def user_repr(self, x):
        fields = self.bank.fields(x, self.user_fields, "user")
        if self.kind == "dssm":
            return F.normalize(self.user(fields.flatten(1)), dim=-1)
        linear = self.user_linear(fields.flatten(1))
        return torch.cat(
            (fields.sum(1), linear + self._fm(fields), torch.ones_like(linear)), -1
        )

    def item_repr(self, x):
        fields = self.bank.fields(x, self.item_fields, "item")
        if self.kind == "dssm":
            return F.normalize(self.item(fields.flatten(1)), dim=-1)
        linear = self.item_linear(fields.flatten(1))
        return torch.cat(
            (fields.sum(1), torch.ones_like(linear), linear + self._fm(fields)), -1
        )

    def forward(self, x):
        dot = (self.user_repr(x) * self.item_repr(x)).sum(-1)
        return (
            dot * self.scale.exp() + self.bias
            if self.kind == "dssm"
            else dot + self.bias
        )

    def catalog_scores(self, x, catalog):
        return self.user_repr(x) @ self.item_repr(catalog).T


class CapsuleRouting(nn.Module):
    def __init__(self, inputs, width, interests, iterations):
        super().__init__()
        self.interests, self.iterations = interests, iterations
        self.transform = nn.Linear(inputs, width, bias=False)
        self.priors = nn.Parameter(torch.empty(interests, width))
        nn.init.xavier_uniform_(self.priors)

    def forward(self, history, valid):
        vectors = self.transform(history)
        logits = torch.einsum("bld,kd->bkl", vectors, self.priors)
        for step in range(self.iterations):
            weights = masked_softmax(logits, valid[:, None], dim=1)
            total = torch.einsum("bkl,bld->bkd", weights, vectors)
            norm2 = total.square().sum(-1, keepdim=True)
            capsules = total * norm2 / ((1 + norm2) * (norm2 + 1e-8).sqrt())
            if step + 1 < self.iterations:
                logits = logits + torch.einsum(
                    "bkd,bld->bkl", capsules.detach(), vectors
                )
        return capsules


class HistoryTower(nn.Module):
    def __init__(self, kind, columns, cfg):
        super().__init__()
        self.kind = kind
        self.bank = Embeddings(columns)
        width = self.bank.width
        self.user_fields = self.bank.group("user" if kind == "sdm" else "user_dnn")
        self.item_fields = self.bank.group("target_item")
        self.history_fields = self.bank.group("raw_hist_seq")
        history_dim = len(self.history_fields) * width
        dim = len(self.user_fields) * width
        self.item_count = self.bank.columns["movie_id"].vocab_size
        self.neg_count = cfg.get(
            "num_sampled", cfg.get("neg_sample", cfg.get("neg_samples", 20))
        )
        if kind == "mind":
            self.interest_count = cfg.get("max_capsulen_nums", 4)
            self.routing = CapsuleRouting(
                history_dim, width, self.interest_count, cfg.get("iteration", 3)
            )
            self.head = mlp(width + dim, cfg.get("user_dnn_units", [128, 64]), width)
            self.label_power = cfg.get("p", 1.0)
        elif kind == "sdm":
            self.short_projection = nn.Linear(history_dim, width)
            self.recurrent = nn.LSTM(width, width, batch_first=True)
            self.attention = nn.MultiheadAttention(
                width, cfg.get("num_heads", 2), batch_first=True
            )
            self.profile = nn.Linear(dim, width)
            self.short = TargetAttention(width)
            self.long_fields = self.bank.group("raw_hist_seq_long")
            self.long = nn.ModuleList(TargetAttention(width) for _ in self.long_fields)
            self.long_projection = nn.Linear(len(self.long_fields) * width, width)
            self.gate = nn.Linear(3 * width, width)
        else:
            self.head = mlp(dim + history_dim, cfg.get("dnn_units", [64, 32]), width)

    def history(self, x, suffix=""):
        names = (
            self.bank.group("raw_hist_seq_long")
            if suffix == "_long"
            else self.history_fields
        )
        return torch.cat([self.bank.embed(x, name) for name in names], -1), x[
            "hist_movie_id" + suffix
        ].ne(0)

    def item_repr(self, x):
        return self.bank.embed(x, "movie_id", "target_item").reshape(
            -1, self.bank.width
        )

    def _active_interests(self, x):
        length = x["hist_movie_id"].ne(0).sum(-1)
        count = torch.log2(length.float() + 1).long().clamp(1, self.interest_count)
        return (
            torch.arange(self.interest_count, device=length.device)[None]
            < count[:, None]
        )

    def user_repr(self, x):
        profile = self.bank.flat(x, self.user_fields)
        history, valid = self.history(x, "_short" if self.kind == "sdm" else "")
        if self.kind == "mind":
            capsules = self.routing(history, valid)
            repeated = profile[:, None].expand(-1, capsules.shape[1], -1)
            return self.head(torch.cat((capsules, repeated), -1))
        if self.kind == "sdm":
            profile = self.profile(profile)
            history = (
                self.short_projection(history)
                .tanh()
                .masked_fill(~valid[..., None], 0.0)
            )
            hidden = self.recurrent(history)[0]
            safe = valid.clone()
            safe[:, 0] |= ~valid.any(1)
            hidden = (
                self.attention(
                    hidden, hidden, hidden, key_padding_mask=~safe, need_weights=False
                )[0]
                + hidden
            )
            short = self.short(profile, hidden, valid)
            long_views = [
                attention(profile, self.bank.embed(x, name), x[name].ne(0))
                for attention, name in zip(self.long, self.long_fields)
            ]
            long = self.long_projection(torch.cat(long_views, -1)).tanh()
            weight = self.gate(torch.cat((profile, short, long), -1)).sigmoid()
            return weight * short + (1 - weight) * long
        return F.normalize(
            self.head(torch.cat((profile, masked_mean(history, valid)), -1)), dim=-1
        )

    def loss(self, x, catalog):
        positive = ids(x, "movie_id")
        negative = negative_ids(positive, self.neg_count, self.item_count)
        negative_features = {
            name: values[negative.flatten()] for name, values in catalog.items()
        }
        positive_vectors = self.item_repr(x)
        negative_vectors = self.item_repr(negative_features).reshape(
            len(positive), self.neg_count, -1
        )
        user = self.user_repr(x)
        if self.kind == "mind":
            target = self.bank.fields(x, self.item_fields, "target_item").mean(1)
            similarity = (user * target[:, None]).sum(-1)
            similarity = similarity.sign() * similarity.abs().pow(self.label_power)
            weights = masked_softmax(similarity, self._active_interests(x))
            user = F.normalize((user * weights[..., None]).sum(1), dim=-1)
        logits = torch.cat(
            (
                (user * positive_vectors).sum(-1, keepdim=True),
                torch.einsum("bd,bnd->bn", user, negative_vectors),
            ),
            1,
        )
        return F.cross_entropy(logits, torch.zeros_like(positive))

    def catalog_scores(self, x, catalog):
        aliases = self.item_repr(catalog)
        if self.kind == "youtubednn":
            aliases = F.normalize(aliases, dim=-1)
        score = self.user_repr(x) @ aliases.T
        if self.kind == "mind":
            score = score.masked_fill(
                ~self._active_interests(x)[..., None], -torch.inf
            ).amax(1)
        return score


class CausalBlock(nn.Module):
    def __init__(self, kind, width, heads, length, dropout, cfg):
        super().__init__()
        self.kind, self.heads = kind, heads
        self.norm = nn.LayerNorm(width)
        self.ffn_norm = nn.LayerNorm(width)
        self.ffn = mlp(width, (width,), width, dropout)
        self.dropout = nn.Dropout(dropout)
        self.project = nn.Linear(width, width * (4 if kind == "hstu" else 3))
        self.output = nn.Linear(width, width)
        if kind == "hstu":
            self.attention_type = cfg.get("attention_type", "dot_product")
            self.position = (
                nn.Embedding(2 * length - 1, heads)
                if "relative_position_bias" in self.attention_type
                else None
            )
            self.time = (
                nn.Embedding(
                    cfg.get("time_interval_attention_max_interval", 1024) + 1, heads
                )
                if "time_interval_bias" in self.attention_type
                else None
            )
            self.dot_position = cfg.get(
                "relative_position_bias_add_item_interaction", False
            )
            self.dot_time = cfg.get("time_interval_bias_add_item_interaction", False)
            self.softmax = cfg.get("attention_normalization") == "softmax" or (
                cfg.get("attention_activation") == "softmax"
            )
            self.mix_norm = nn.LayerNorm(width)
            self.scale = (
                (width // heads) ** -0.5 if cfg.get("scale_attention", True) else 1.0
            )
        else:
            self.scale = (width // heads) ** -0.5

    def forward(self, x, valid, timestamp=None):
        b, length, width = x.shape
        z = self.project(self.norm(x))
        if self.kind == "hstu":
            q, k, v, gate = F.silu(z).chunk(4, -1)
        else:
            q, k, v = z.chunk(3, -1)
        q, k, v = [
            a.reshape(b, length, self.heads, width // self.heads).transpose(1, 2)
            for a in (q, k, v)
        ]
        dot_score = (q @ k.transpose(-1, -2)) * self.scale
        positions = torch.arange(length, device=x.device)
        difference = positions[:, None] - positions[None, :]
        if self.kind == "hstu":
            scores = [dot_score] if "dot_product" in self.attention_type else []
            if self.position is not None:
                bias = self.position(
                    difference + self.position.num_embeddings // 2
                ).permute(2, 0, 1)
                scores.append(bias + dot_score if self.dot_position else bias)
            if self.time is not None and timestamp is not None:
                bucket = (timestamp[:, :, None] - timestamp[:, None, :]).abs()
                bias = self.time(
                    bucket.clamp_max(self.time.num_embeddings - 1)
                ).permute(0, 3, 1, 2)
                scores.append(bias + dot_score if self.dot_time else bias)
            if not scores:
                raise ValueError(
                    "HSTU requires an attention branch with available inputs"
                )
        else:
            scores = [dot_score]
        permitted = (difference >= 0)[None, None] & valid[:, None, None]
        if self.kind == "hstu" and not self.softmax:
            weights = sum(
                F.silu(score).masked_fill(~permitted, 0.0) / length for score in scores
            )
        else:
            weights = sum(masked_softmax(score, permitted) for score in scores)
        mixed = (self.dropout(weights) @ v).transpose(1, 2).reshape(b, length, width)
        if self.kind == "hstu":
            mixed = self.mix_norm(mixed) * gate
        z = x + self.dropout(self.output(mixed))
        return (z + self.dropout(self.ffn(self.ffn_norm(z)))).masked_fill(
            ~valid[..., None], 0.0
        )


class SequentialRanker(nn.Module):
    def __init__(self, kind, columns, cfg):
        super().__init__()
        column = next(c for c in columns if c.name == "seq_ids")
        width, length = column.emb_dim, column.max_len
        self.item_count = column.vocab_size
        dropout = cfg.get("dropout", 0.2)
        self.item = nn.Embedding(column.vocab_size, width, padding_idx=0)
        self.pos = nn.Embedding(length, width)
        self.pos.weight.requires_grad_(cfg.get("pos_emb_trainable", True))
        self.blocks = nn.ModuleList(
            CausalBlock(kind, width, cfg.get("nums_heads", 1), length, dropout, cfg)
            for _ in range(cfg.get("mha_num", 2))
        )
        self.norm = nn.LayerNorm(width)

    def forward(self, x):
        ids_in = x["seq_ids"]
        valid = ids_in.ne(0)
        pos = torch.arange(ids_in.shape[1], device=ids_in.device)
        z = (self.item(ids_in) + self.pos(pos)).masked_fill(~valid[..., None], 0.0)
        for block in self.blocks:
            z = block(z, valid, x.get("timestamps"))
        return self.norm(z).masked_fill(~valid[..., None], 0.0)

    def loss(self, x, _catalog):
        z = self(x)
        positive = x["pos_ids"]
        valid = positive.ne(0) & x["seq_ids"].ne(0)
        targets, anchor = positive[valid], z[valid]
        if not targets.numel():
            return z.sum() * 0.0
        # One different negative ID per supervised event, as in the original
        # positive/negative binary objective.
        negative = negative_ids(targets, 1, self.item_count).squeeze(-1)
        return (
            F.softplus(-(anchor * self.item(targets)).sum(-1))
            + F.softplus((anchor * self.item(negative)).sum(-1))
        ).mean()

    def catalog_scores(self, x, _catalog):
        return self(x)[:, -1] @ self.item.weight.T
