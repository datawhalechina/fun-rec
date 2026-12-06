# SPDX-License-Identifier: Apache-2.0
# Copyright (C) 2026. UniRank Authors. All rights reserved.
# Modified for FunRec. See LICENSE-UniRank.txt.

"""Tensor operators shared by the six PyTorch ranking models."""

import torch
from torch import nn
from torch.nn import functional as F


def masked_mean(sequence, valid):
    mask = valid.unsqueeze(-1)
    return (sequence * mask).sum(dim=1) / mask.sum(dim=1).clamp_min(1)


def mix_heads(tokens):
    batch, count, width = tokens.shape
    return tokens.reshape(batch, count, count, width // count).transpose(1, 2).reshape_as(tokens)


def split_heads(tokens, count):
    batch, length, width = tokens.shape
    return tokens.reshape(batch, length, count, width // count).transpose(1, 2)


def attend(query, keys, values, valid):
    # True indicates a visible key. Empty rows can appear for new users.
    return F.scaled_dot_product_attention(query, keys, values, attn_mask=valid)


class PerTokenDense(nn.Module):
    def __init__(self, count, width, units):
        super().__init__()
        self.kernel = nn.Parameter(torch.empty(count, width, units))
        self.bias = nn.Parameter(torch.zeros(count, units))
        nn.init.xavier_uniform_(self.kernel)

    def forward(self, tokens):
        return torch.einsum("bti,tio->bto", tokens, self.kernel) + self.bias


class FeedForward(nn.Module):
    def __init__(self, width, expansion=2, *, count=None, gated=False):
        super().__init__()

        def projection(inputs, outputs):
            return nn.Linear(inputs, outputs) if count is None else PerTokenDense(count, inputs, outputs)

        hidden = expansion * width
        self.up = projection(width, hidden)
        self.gate = projection(width, hidden) if gated else None
        self.down = projection(hidden, width)

    def forward(self, tokens):
        hidden = self.up(tokens)
        hidden = F.gelu(hidden) if self.gate is None else hidden * F.silu(self.gate(tokens))
        return self.down(hidden)


class ChunkTokenizer(nn.Module):
    def __init__(self, inputs, count, width):
        super().__init__()
        self.count = count
        self.padding = (-inputs) % count
        self.chunk_width = (inputs + self.padding) // count
        self.project = PerTokenDense(count, self.chunk_width, width)
        self.norm = nn.LayerNorm(width, eps=1e-5)

    def forward(self, features):
        chunks = F.pad(features, (0, self.padding)).reshape(-1, self.count, self.chunk_width)
        return self.norm(F.silu(self.project(chunks)))


class Attention(nn.Module):
    def __init__(self, query_width, context_width, width, heads):
        super().__init__()
        self.heads = heads
        self.width = width
        self.query = nn.Linear(query_width, width)
        self.key = nn.Linear(context_width, width)
        self.value = nn.Linear(context_width, width)
        self.out = nn.Linear(width, width, bias=False)

    def forward(self, query, context, valid):
        q = split_heads(self.query(query), self.heads)
        k = split_heads(self.key(context), self.heads)
        v = split_heads(self.value(context), self.heads)
        result = attend(q, k, v, valid).transpose(1, 2)
        return self.out(result.reshape(query.shape[0], query.shape[1], self.width))
