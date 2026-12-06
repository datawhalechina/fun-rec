"""TensorFlow-independent implementations of the feature-crossing rankers."""

import torch
from torch import nn

from .common import Embeddings, mlp


class FMInteraction(nn.Module):
    def forward(self, fields):
        return 0.5 * (fields.sum(1).square() - fields.square().sum(1))


class PairInteraction(nn.Module):
    def __init__(self, count):
        super().__init__()
        self.register_buffer(
            "pairs", torch.triu_indices(count, count, 1), persistent=False
        )

    def pair(self, x):
        return x[:, self.pairs[0]], x[:, self.pairs[1]]


class AFM(PairInteraction):
    def __init__(self, count, width, cfg):
        super().__init__(count)
        self.attention = mlp(width, (cfg.get("attention_factor", 4),), 1)
        self.drop = nn.Dropout(cfg.get("dropout_rate", 0.1))
        self.out = nn.Linear(width, 1)

    def forward(self, x):
        left, right = self.pair(x)
        products = left * right
        weights = self.attention(products).softmax(1)
        return self.out(self.drop((weights * products).sum(1)))


class PNN(PairInteraction):
    def __init__(self, count, width, cfg):
        super().__init__(count)
        units = cfg.get("product_layer_units", 8)
        self.inner = (
            nn.Linear(self.pairs.shape[1], units)
            if cfg.get("use_inner", True)
            else None
        )
        self.outer = (
            nn.Linear(width * width, units) if cfg.get("use_outer", True) else None
        )
        self.head = mlp(
            count * width
            + units * (int(self.inner is not None) + int(self.outer is not None)),
            cfg.get("dnn_units", [64, 32]),
            1,
            cfg.get("dropout_rate", 0.0),
        )

    def forward(self, x):
        fields = [x.flatten(1)]
        if self.inner is not None:
            left, right = self.pair(x)
            fields.append(self.inner((left * right).sum(-1)))
        if self.outer is not None:
            pooled = x.sum(1)
            fields.append(
                self.outer((pooled[:, :, None] * pooled[:, None, :]).flatten(1))
            )
        return self.head(torch.cat(fields, -1))


class Bilinear(PairInteraction):
    def __init__(self, count, width, kind):
        super().__init__(count)
        self.kind = kind
        kernels = {"all": 1, "each": count, "interaction": self.pairs.shape[1]}[kind]
        self.kernel = nn.Parameter(torch.empty(kernels, width, width))
        nn.init.xavier_uniform_(self.kernel)

    def forward(self, x):
        left, right = self.pair(x)
        kernel = self.kernel
        if self.kind == "each":
            kernel = kernel[self.pairs[0]]
        return torch.einsum("bpi,pij->bpj", left, kernel) * right


class FiBiNET(nn.Module):
    def __init__(self, count, width, cfg):
        super().__init__()
        reduced = max(1, count // cfg.get("senet_reduction_ratio", 3))
        self.senet = mlp(count, (reduced, count))
        kind = cfg.get("bilinear_type", "interaction")
        self.raw, self.enhanced = (
            Bilinear(count, width, kind),
            Bilinear(count, width, kind),
        )
        self.head = mlp(
            count * (count - 1) * width,
            cfg.get("dnn_units", [64, 32]),
            1,
            cfg.get("dropout_rate", 0.0),
        )

    def forward(self, x):
        enhanced = x * self.senet(x.mean(-1)).unsqueeze(-1)
        return self.head(
            torch.cat((self.raw(x).flatten(1), self.enhanced(enhanced).flatten(1)), -1)
        )


class CrossNetwork(nn.Module):
    def __init__(self, dimension, depth):
        super().__init__()
        self.weights = nn.ModuleList(
            nn.Linear(dimension, 1, bias=False) for _ in range(depth)
        )
        self.bias = nn.Parameter(torch.zeros(depth, dimension))

    def forward(self, x):
        result = x
        for layer, bias in zip(self.weights, self.bias):
            result = result + x * layer(result) + bias
        return result


class CIN(nn.Module):
    def __init__(self, count, sizes):
        super().__init__()
        self.layers = nn.ModuleList(
            nn.Linear(count * previous, size)
            for previous, size in zip([count, *sizes], sizes)
        )

    def forward(self, fields):
        current = fields
        result = []
        for layer in self.layers:
            cross = torch.einsum("bid,bjd->bdij", fields, current).flatten(2)
            current = layer(cross).relu().transpose(1, 2)
            result.append(current.sum(-1))
        return torch.cat(result, -1)


class AutoInt(nn.Module):
    def __init__(self, count, width, cfg):
        super().__init__()
        heads = cfg.get("num_heads", 2)
        embed_dim = cfg.get("attention_factor", 8) * heads
        self.project = nn.Linear(width, embed_dim)
        self.layers = nn.ModuleList(
            nn.MultiheadAttention(embed_dim, heads, batch_first=True)
            for _ in range(cfg.get("num_interaction_layers", 2))
        )
        self.residual = cfg.get("use_residual", True)
        self.out = nn.Linear(count * embed_dim, 1)

    def forward(self, x):
        x = self.project(x)
        for layer in self.layers:
            update = layer(x, x, x, need_weights=False)[0]
            x = (update + x if self.residual else update).relu()
        return self.out(x.flatten(1))


class CrossingRanker(nn.Module):
    def __init__(self, kind, columns, cfg):
        super().__init__()
        self.kind = kind
        self.bank = Embeddings(columns, linear=cfg.get("linear_logits", True))
        self.groups = {
            g: self.bank.group(g)
            for g in dict.fromkeys(g for c in columns for g in c.group)
            if g != "linear" and not g.startswith("cross") and self.bank.group(g)
        }
        width = self.bank.width
        hidden = cfg.get("dnn_units", [64, 32])
        dropout = cfg.get("dnn_dropout_rate", cfg.get("dropout_rate", 0.1))
        modules = {}
        for group, names in self.groups.items():
            count = len(names)
            if kind == "afm":
                modules[group] = AFM(count, width, cfg)
            elif kind == "pnn":
                modules[group] = PNN(count, width, cfg)
            elif kind == "fibinet":
                modules[group] = FiBiNET(count, width, cfg)
            elif kind == "autoint":
                modules[group] = AutoInt(count, width, cfg)
            elif kind == "fm":
                modules[group] = FMInteraction()
            elif kind == "nfm":
                modules[group] = nn.Sequential(
                    FMInteraction(),
                    mlp(width, hidden, 1, dropout, batch_norm=cfg.get("use_bn", True)),
                )
            elif kind == "dcn" and group == "dcn":
                modules[group] = nn.Sequential(
                    CrossNetwork(count * width, cfg.get("num_cross_layers", 3)),
                    nn.Linear(count * width, 1),
                )
            else:
                modules[group] = mlp(count * width, hidden, 1, dropout)
        self.branches = nn.ModuleDict(modules)
        if kind == "xdeepfm":
            sizes = cfg.get("cin_layer_sizes", [32, 16])
            self.cin = CIN(len(self.groups["xdeepfm"]), sizes)
            self.cin_head = nn.Linear(sum(sizes), 1)
        self.fm = FMInteraction() if kind == "deepfm" else None
        self.intercept = nn.Parameter(torch.zeros(()))
        self.cross_fields = [c.name for c in columns if "cross" in c.group]
        self.cross_table = nn.Embedding(8192, 1) if self.cross_fields else None

    def forward(self, x):
        scores = self.bank.wide(x) + self.intercept
        for group, names in self.groups.items():
            fields = self.bank.fields(x, names, group)
            if self.kind in {"deepfm", "dcn", "xdeepfm", "wide_deep"}:
                branch_score = self.branches[group](fields.flatten(1))
            else:
                branch_score = self.branches[group](fields)
            scores = scores + branch_score.sum(-1)
            if self.fm is not None:
                scores = scores + self.fm(fields).sum(-1)
            if self.kind == "xdeepfm":
                scores = scores + self.cin_head(self.cin(fields)).squeeze(-1)
        if self.cross_table is not None:
            idx = 0
            for name in self.cross_fields:
                idx = (
                    idx * 257 + x[name].reshape(-1)
                ) % self.cross_table.num_embeddings
            scores = scores + self.cross_table(idx).squeeze(-1)
        return scores
