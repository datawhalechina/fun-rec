"""Feature embeddings and tensor helpers for the original FunRec models."""

import torch
from torch import nn
from torch.nn import functional as F


class BatchNorm1d(nn.BatchNorm1d):
    def forward(self, inputs):
        if self.training and len(inputs) == 1:
            return F.batch_norm(
                inputs, self.running_mean, self.running_var, self.weight, self.bias
            )
        return super().forward(inputs)


def mlp(inputs, units, output=None, dropout=0.0, activation=nn.ReLU, batch_norm=False):
    layers = []
    for width in units:
        layers.append(nn.Linear(inputs, width))
        if batch_norm:
            layers.append(BatchNorm1d(width))
        layers.append(activation())
        if dropout:
            layers.append(nn.Dropout(dropout))
        inputs = width
    if output is not None:
        layers.append(nn.Linear(inputs, output))
    return nn.Sequential(*layers)


def ids(x, name):
    return x[name].reshape(-1).long()


def masked_softmax(scores, mask, dim=-1):
    weights = scores.masked_fill(~mask, torch.finfo(scores.dtype).min).softmax(dim)
    return weights.masked_fill(~mask, 0.0)


def masked_mean(x, mask, dim=1):
    mask = mask.unsqueeze(-1)
    return (x * mask).sum(dim) / mask.sum(dim).clamp_min(1)


class Embeddings(nn.Module):
    def __init__(self, columns, width=None, linear=False):
        super().__init__()
        self.width = width or columns[0].emb_dim
        self.columns = {c.name: c for c in columns}
        self.tables = nn.ModuleDict()
        self.linear = nn.ModuleDict()
        self.keys = {}
        for c in columns:
            names = c.emb_name
            if c.type == "dense" or not names or c.name == "timestamps":
                continue
            for name in [names] if isinstance(names, str) else names:
                if name not in self.keys:
                    key = f"field_{len(self.keys)}"
                    self.keys[name] = key
                    self.tables[key] = nn.Embedding(c.vocab_size, self.width)
                    nn.init.normal_(self.tables[key].weight, std=0.05)
            if linear and "linear" in c.group:
                self.linear[c.name] = nn.Embedding(c.vocab_size, 1)
                nn.init.zeros_(self.linear[c.name].weight)

    def group(self, name, dense=False):
        return [
            c.name
            for c in self.columns.values()
            if name in c.group and (dense or c.type != "dense")
        ]

    def embed(self, x, name, group=None):
        bank = self.columns[name].emb_name
        if isinstance(bank, list):
            bank = f"{group}/{name}" if f"{group}/{name}" in bank else bank[0]
        return self.tables[self.keys[bank]](x[name].long())

    def fields(self, x, names, group=None):
        output = []
        for name in names:
            value = self.embed(x, name, group)
            if self.columns[name].type == "varlen_sparse":
                value = masked_mean(value, x[name].ne(0))
            output.append(value.reshape(value.shape[0], self.width))
        return torch.stack(output, 1)

    def flat(self, x, names, group=None):
        return self.fields(x, names, group).flatten(1)

    def wide(self, x):
        values = []
        for key, table in self.linear.items():
            if self.columns[key].type == "varlen_sparse":
                z = masked_mean(table(x[key].long()), x[key].ne(0))
            else:
                z = table(ids(x, key))
            values.append(z)
        return sum(values).squeeze(-1) if values else 0.0


class TargetAttention(nn.Module):
    def __init__(self, width):
        super().__init__()
        self.score = mlp(4 * width, (64, 32), 1, activation=nn.Sigmoid)

    def logits(self, target, history):
        target = target[:, None].expand_as(history)
        return self.score(
            torch.cat((target, history, target - history, target * history), -1)
        ).squeeze(-1)

    def forward(self, target, history, valid, normalize=True):
        score = self.logits(target, history)
        weights = (
            masked_softmax(score, valid)
            if normalize
            else score.masked_fill(~valid, 0.0)
        )
        return (history * weights[..., None]).sum(1)
