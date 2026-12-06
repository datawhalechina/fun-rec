# SPDX-License-Identifier: Apache-2.0
# Copyright (C) 2026. UniRank Authors. All rights reserved.
# Modified for FunRec. See LICENSE-UniRank.txt.

"""Feature crossing blocks adapted to the FunRec ranking task."""

import torch
from torch import nn

from .layers import Attention, ChunkTokenizer, FeedForward, mix_heads


class RankMixerBlock(nn.Module):
    def __init__(self, width, count, *, gated=False):
        super().__init__()
        self.mix_norm = nn.LayerNorm(width, eps=1e-5)
        self.ffn_norm = nn.LayerNorm(width, eps=1e-5)
        self.ffn = FeedForward(width, count=count, gated=gated)

    def forward(self, tokens):
        tokens = tokens + mix_heads(self.mix_norm(tokens))
        return tokens + self.ffn(self.ffn_norm(tokens))


class TokenMixerBlock(nn.Module):
    def __init__(self, width, count):
        super().__init__()
        self.mix_norm = nn.RMSNorm(width, eps=1e-6)
        self.ffn_norm = nn.RMSNorm(width, eps=1e-6)
        self.mixed_ffn = FeedForward(width, count=count, gated=True)
        self.restored_ffn = FeedForward(width, count=count, gated=True)

    def forward(self, tokens):
        base = self.mix_norm(tokens)
        mixed = self.mixed_ffn(mix_heads(base))
        restored = self.ffn_norm(base + mix_heads(mixed))
        return restored + self.restored_ffn(restored)


class FeatureMixer(nn.Module):
    def __init__(self, input_width, embedding_dim, width, count, depth, heads, *, token_mixer):
        super().__init__()
        self.history_attention = Attention(embedding_dim, width, width, heads)
        self.tokenize = ChunkTokenizer(input_width + width, count - int(token_mixer), width)
        self.global_token = ChunkTokenizer(input_width + width, 1, width) if token_mixer else None
        block = TokenMixerBlock if token_mixer else RankMixerBlock
        self.blocks = nn.Sequential(*(block(width, count) for _ in range(depth)))

    def forward(self, fields, candidate, history, valid):
        pooled = self.history_attention(candidate[:, None, :], history, valid[:, None, None, :])
        features = torch.cat([fields.flatten(1), pooled[:, 0]], dim=-1)
        tokens = self.tokenize(features)
        if self.global_token is not None:
            tokens = torch.cat([self.global_token(features), tokens], dim=1)
        return self.blocks(tokens).mean(dim=1)


class UniMixingLite(nn.Module):
    def __init__(self, width, count, basis_count=4, global_rank=4, steps=5, temperature=1.0):
        super().__init__()
        self.global_rank, self.steps, self.temperature = global_rank, steps, temperature
        self.bases = nn.Parameter(torch.empty(basis_count, width, width))
        self.coefficients = nn.Parameter(torch.empty(count, basis_count))
        self.left = nn.Parameter(torch.empty(count, global_rank))
        self.right = nn.Parameter(torch.empty(global_rank, count))
        for weights in (self.bases, self.coefficients, self.left, self.right):
            nn.init.xavier_uniform_(weights)

    def _sinkhorn(self, logits, dtype):
        logits = logits.float() / self.temperature
        logits = (logits + logits.transpose(-2, -1)) * 0.5
        matrix = (logits - logits.amax(dim=(-2, -1), keepdim=True)).exp()
        for _ in range(self.steps):
            matrix = matrix / (matrix.sum(dim=-1, keepdim=True) + 1e-6)
            matrix = matrix / (matrix.sum(dim=-2, keepdim=True) + 1e-6)
        return matrix.to(dtype)

    def forward(self, inputs):
        local = self._sinkhorn(torch.einsum("tr,rij->tij", self.coefficients, self.bases),
                               inputs.dtype)
        across = self._sinkhorn((self.left @ self.right) * self.global_rank ** -0.5, inputs.dtype)
        mixed = torch.einsum("bti,tij->btj", inputs, local)
        return torch.einsum("st,btj->bsj", across, mixed)


class SiameseResidual(nn.Module):
    def __init__(self, width, transform):
        super().__init__()
        self.transform = transform
        self.norm_x = nn.LayerNorm(width, eps=1e-5)
        self.norm_y = nn.LayerNorm(width, eps=1e-5)

    def forward(self, stream_x, stream_y):
        update = self.transform(stream_x + self.norm_y(stream_y))
        return self.norm_x(stream_x + update), stream_y + update


class UniMixer(nn.Module):
    def __init__(self, input_width, history_length, width, count, depth):
        super().__init__()
        self.tokenize = ChunkTokenizer(input_width + history_length * width, count, width)
        self.mixing = nn.ModuleList(SiameseResidual(width, UniMixingLite(width, count))
                                    for _ in range(depth))
        self.ffns = nn.ModuleList(
            SiameseResidual(width, FeedForward(width, count=count, gated=True))
            for _ in range(depth)
        )
        self.norm = nn.LayerNorm(width, eps=1e-5)

    def forward(self, fields, candidate, history, valid):
        x = self.tokenize(torch.cat([fields.flatten(1), history.flatten(1)], dim=-1))
        y = x
        for mix, ffn in zip(self.mixing, self.ffns):
            x, y = mix(x, y)
            x, y = ffn(x, y)
        return (x + self.norm(y)).flatten(1)
