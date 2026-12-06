"""Page-wise PRM and permutation-wise PRS rerankers."""

import torch
from torch import nn
from torch.nn import functional as F

from .common import Embeddings, mlp


class Reranker(nn.Module):
    def __init__(self, kind, columns, cfg):
        super().__init__()
        self.kind = kind
        self.bank = Embeddings(columns)
        self.user_names = self.bank.group("user_part")
        self.item_names = self.bank.group("item_part")
        self.sequence_names = set(self.item_names) | {"item_emb", "pv_emb"}
        self.first_item = self.item_names[0]
        width = self.bank.width
        user_dim = len(self.user_names) * width
        item_dim = (
            len(self.item_names) * width + self.bank.columns["item_emb"].dimension
        )
        pv_dim = self.bank.columns["pv_emb"].dimension
        dropout = cfg.get("dropout_rate", 0.1)
        if kind == "prm":
            heads = cfg.get("nums_head", 1)
            hidden = cfg.get("intermediate_dim", 64)
            width = ((hidden + heads - 1) // heads) * heads
            self.project = nn.Linear(user_dim + item_dim + pv_dim, width)
            self.positions = nn.Embedding(cfg.get("max_seq_len", 30), width)
            self.positions.weight.requires_grad_(cfg.get("pos_emb_trainable", True))
            encoder = nn.TransformerEncoderLayer(
                width, heads, 2 * width, dropout, batch_first=True, norm_first=True
            )
            self.encoder = nn.TransformerEncoder(
                encoder, cfg.get("transformer_blocks", 2), enable_nested_tensor=False
            )
            self.head = mlp(width, (hidden,), 1, activation=nn.Tanh)
        else:
            hidden = cfg.get("hidden_dim", 128)
            self.lstm = nn.LSTM(item_dim, hidden, batch_first=True, bidirectional=True)
            self.ctr_head = mlp(hidden * 2 + user_dim + pv_dim, (256, 128), 1, dropout)
            self.next_head = mlp(hidden * 2 + user_dim + pv_dim, (256, 128), 1, dropout)

    def forward(self, x):
        item = torch.cat(
            [self.bank.embed(x, name) for name in self.item_names] + [x["item_emb"]], -1
        )
        valid = x[self.first_item].ne(0)
        user = self.bank.flat(x, self.user_names, "user_part")[:, None].expand(
            -1, item.size(1), -1
        )
        if self.kind == "prm":
            z = self.project(torch.cat((item, user, x["pv_emb"]), -1))
            z = z + self.positions(torch.arange(z.size(1), device=z.device))
            safe = valid.clone()
            safe[:, 0] |= ~valid.any(1)
            return self.head(self.encoder(z, src_key_padding_mask=~safe)).squeeze(-1)
        seq = self.lstm(item.masked_fill(~valid[..., None], 0.0))[0]
        features = torch.cat((seq, user, x["pv_emb"]), -1)
        return self.ctr_head(features).squeeze(-1), self.next_head(features).squeeze(-1)

    def loss(self, x, labels, next_weight=0.5):
        valid = x[self.first_item].ne(0)
        if self.kind == "prm":
            logit = self(x).masked_fill(~valid, -1e9)
            active = (labels * valid).sum(1) > 0
            losses = -(logit.log_softmax(-1) * labels * valid).sum(-1)
            return (losses * active).sum() / active.sum().clamp_min(1)
        ctr, continuation = self(x)
        # Each observed position before the end has a following exposure.
        next_target = F.pad(valid[:, 1:].float(), (0, 1))
        losses = F.binary_cross_entropy_with_logits(
            ctr, labels, reduction="none"
        ) + next_weight * F.binary_cross_entropy_with_logits(
            continuation, next_target, reduction="none"
        )
        return (losses * valid).sum() / valid.sum().clamp_min(1)

    @staticmethod
    def reward(ctr, continuation, alpha, beta):
        before = torch.cat(
            (torch.ones_like(continuation[..., :1]), continuation[..., :-1]), -1
        )
        return alpha * continuation.prod(-1) + beta * (ctr * before.cumprod(-1)).sum(-1)

    def _permutations(self, ctr, continuation, width, length, alpha, beta):
        # Incrementally extend each beam with an unused position.
        candidates = torch.empty((1, 0), device=ctr.device, dtype=torch.long)
        domain = torch.arange(len(ctr), device=ctr.device)
        for _ in range(length):
            unused = ~domain[None, :, None].eq(candidates[:, None, :]).any(-1)
            parents, item = unused.nonzero(as_tuple=True)
            candidates = torch.cat((candidates[parents], item[:, None]), 1)
            rewards = self.reward(
                ctr[candidates], continuation[candidates], alpha, beta
            )
            candidates = candidates[rewards.topk(min(width, len(rewards))).indices]
        return candidates

    @torch.no_grad()
    def order(self, x, cfg):
        valid = x[self.first_item].ne(0)
        if self.kind == "prm":
            return self(x).masked_fill(~valid, -torch.inf).argsort(descending=True)
        ctr, next_logits = self(x)
        alpha, beta = cfg.get("alpha", 0.5), cfg.get("beta", 0.5)
        output = []
        for row, mask in enumerate(valid):
            positions = mask.nonzero().flatten()
            length = min(cfg.get("max_length", 10), len(positions))
            width = cfg.get("beam_size", 2)
            if not length:
                output.append(torch.arange(len(mask), device=mask.device))
                continue
            short = self._permutations(
                ctr[row, positions].sigmoid(),
                next_logits[row, positions].sigmoid(),
                width,
                length,
                alpha,
                beta,
            )
            orders = []
            for choices in positions[short]:
                others = torch.arange(len(mask), device=mask.device)
                orders.append(
                    torch.cat((choices, others[~torch.isin(others, choices)]))
                )
            orders = torch.stack(orders)
            repacked = {
                name: values[row, orders]
                if name in self.sequence_names
                else values[row].expand(len(orders), *values[row].shape)
                for name, values in x.items()
            }
            p_ctr, p_next = self(repacked)
            score = self.reward(
                p_ctr[:, :length].sigmoid(), p_next[:, :length].sigmoid(), alpha, beta
            )
            output.append(orders[score.argmax()])
        return torch.stack(output)
