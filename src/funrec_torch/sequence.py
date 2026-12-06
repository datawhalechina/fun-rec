# SPDX-License-Identifier: Apache-2.0
# Copyright (C) 2026. UniRank Authors. All rights reserved.
# Modified for FunRec. See LICENSE-UniRank.txt.

"""Unified behavior and non-sequential modeling blocks."""

import torch
from torch import nn

from .layers import Attention, ChunkTokenizer, FeedForward, PerTokenDense, attend, masked_mean, split_heads
from .mixers import RankMixerBlock


class OneTransBlock(nn.Module):
    def __init__(self, width, count, heads, reduction, *, keep_history):
        super().__init__()
        self.heads = heads
        self.reduction, self.keep_history = reduction, keep_history
        self.norm = nn.RMSNorm(width, eps=1e-6)
        self.sequence_query = nn.Linear(width, width) if keep_history else None
        self.sequence_kv = nn.ModuleList(nn.Linear(width, width) for _ in range(2))
        self.static_qkv = nn.ModuleList(PerTokenDense(count, width, width) for _ in range(3))
        self.out = nn.Linear(width, width, bias=False)
        self.ffn_norm = nn.RMSNorm(width, eps=1e-6)
        self.sequence_ffn = FeedForward(width, gated=True) if keep_history else None
        self.static_ffn = FeedForward(width, count=count, gated=True)

    def forward(self, history, tokens, valid):
        batch, length, width = history.shape
        start = int(length * self.reduction) if self.keep_history else length
        history_norm, token_norm = self.norm(history), self.norm(tokens)
        query = self.static_qkv[0](token_norm)
        if self.keep_history:
            query = torch.cat([self.sequence_query(history_norm[:, start:]), query], dim=1)
        key, value = [
            torch.cat([project_history(history_norm), project_tokens(token_norm)], dim=1)
            for project_history, project_tokens in zip(self.sequence_kv, self.static_qkv[1:])
        ]

        key_valid = torch.cat([valid, torch.ones_like(tokens[:, :, 0], dtype=torch.bool)], dim=1)
        positions = torch.arange(length + tokens.shape[1], device=history.device)
        # Queries are the suffix of the input. Use their original positions in
        # the causal mask, instead of SDPA's upper-left triangular convention.
        causal = positions[None, :] <= positions[start:, None]
        mask = key_valid[:, None, None, :] & causal[None, None, :, :]
        update = attend(split_heads(query, self.heads), split_heads(key, self.heads),
                        split_heads(value, self.heads), mask)
        update = self.out(update.transpose(1, 2).reshape(batch, query.shape[1], width))
        tail = history[:, start:] + update[:, :length - start]
        tokens = tokens + update[:, length - start:]
        if self.keep_history:
            tail = tail + self.sequence_ffn(self.ffn_norm(tail))
        tokens = tokens + self.static_ffn(self.ffn_norm(tokens))
        valid = valid[:, start:]
        return tail.masked_fill(~valid[..., None], 0), tokens, valid


class OneTrans(nn.Module):
    def __init__(self, input_width, width, count, depth, heads, reduction):
        super().__init__()
        self.tokenize = ChunkTokenizer(input_width, count, width)
        self.blocks = nn.ModuleList(
            OneTransBlock(width, count, heads, reduction, keep_history=index < depth - 1)
            for index in range(depth)
        )

    def forward(self, fields, candidate, history, valid):
        tokens = self.tokenize(fields.flatten(1))
        for block in self.blocks:
            history, tokens, valid = block(history, tokens, valid)
        return tokens.flatten(1)


class MixFormerBlock(nn.Module):
    def __init__(self, width, count):
        super().__init__()
        self.count = count
        self.query_mixer = RankMixerBlock(width, count, gated=True)
        self.history_norm = nn.LayerNorm(width, eps=1e-5)
        self.history_ffn = FeedForward(width, gated=True)
        self.keys = nn.Linear(width, count * width)
        self.values = nn.Linear(width, count * width)
        self.output_norm = nn.LayerNorm(width, eps=1e-5)
        self.fusion = FeedForward(width, count=count, gated=True)

    def forward(self, history, tokens, valid):
        tokens = self.query_mixer(tokens)
        history = history + self.history_ffn(self.history_norm(history))
        history = history.masked_fill(~valid[..., None], 0)
        keys = split_heads(self.keys(history), self.count)
        values = split_heads(self.values(history), self.count)
        retrieved = attend(tokens[:, :, None, :], keys, values, valid[:, None, None, :])
        tokens = tokens + retrieved[:, :, 0]
        return history, tokens + self.fusion(self.output_norm(tokens))


class MixFormer(nn.Module):
    def __init__(self, input_width, width, count, depth):
        super().__init__()
        self.tokenize = ChunkTokenizer(input_width, count, width)
        self.blocks = nn.ModuleList(MixFormerBlock(width, count) for _ in range(depth))

    def forward(self, fields, candidate, history, valid):
        tokens = self.tokenize(fields.flatten(1))
        for block in self.blocks:
            history, tokens = block(history, tokens, valid)
        return tokens.mean(dim=1)


class HyFormerBlock(nn.Module):
    def __init__(self, width, count, heads, query_count):
        super().__init__()
        self.query_count = query_count
        self.history_norm = nn.LayerNorm(width, eps=1e-5)
        self.ffn_norm = nn.LayerNorm(width, eps=1e-5)
        self.decode_norm = nn.LayerNorm(width, eps=1e-5)
        self.encode = Attention(width, width, width, heads)
        self.decode = Attention(width, width, width, heads)
        self.ffn = FeedForward(width)
        self.boost = RankMixerBlock(width, count + query_count)

    def forward(self, history, queries, tokens, valid):
        keys_valid = valid[:, None, None, :]
        normalized = self.history_norm(history)
        history = history + self.encode(normalized, normalized, keys_valid)
        history = history + self.ffn(self.ffn_norm(history))
        history = history.masked_fill(~valid[..., None], 0)
        queries = queries + self.decode(self.decode_norm(queries), self.decode_norm(history), keys_valid)
        boosted = self.boost(torch.cat([queries, tokens], dim=1))
        return history, boosted[:, :self.query_count], boosted[:, self.query_count:]


class HyFormer(nn.Module):
    def __init__(self, input_width, width, count, depth, heads, query_count):
        super().__init__()
        self.width = width
        self.query_count = query_count
        self.tokenize = ChunkTokenizer(input_width, count, width)
        self.generate_queries = nn.Linear(input_width + width, query_count * width)
        self.blocks = nn.ModuleList(HyFormerBlock(width, count, heads, query_count)
                                    for _ in range(depth))

    def forward(self, fields, candidate, history, valid):
        features = fields.flatten(1)
        tokens = self.tokenize(features)
        source = torch.cat([features, masked_mean(history, valid)], dim=-1)
        queries = self.generate_queries(source).reshape(-1, self.query_count, self.width)
        for block in self.blocks:
            history, queries, tokens = block(history, queries, tokens, valid)
        return queries.mean(dim=1)
