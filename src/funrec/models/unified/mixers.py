# SPDX-License-Identifier: Apache-2.0
# Copyright (C) 2026. UniRank Authors. All rights reserved.
# Modified for TensorFlow and FunRec. See LICENSE-UniRank.txt.

"""Dense RankMixer, TokenMixer-Large and UniMixing-Lite teaching models."""

import tensorflow as tf
from tensorflow.keras import layers

from .layers import (
    Attention, ChunkTokenizer, FeedForward, RMSNorm, mix_heads,
)


class RankMixerBlock(layers.Layer):
    def __init__(self, width, *, gated=False, **kwargs):
        super().__init__(**kwargs)
        self.mix_norm = layers.LayerNormalization(epsilon=1e-5)
        self.ffn_norm = layers.LayerNormalization(epsilon=1e-5)
        self.ffn = FeedForward(width, per_token=True, gated=gated)

    def call(self, tokens):
        tokens = tokens + mix_heads(self.mix_norm(tokens))
        return tokens + self.ffn(self.ffn_norm(tokens))


class TokenMixerBlock(layers.Layer):
    def __init__(self, width, **kwargs):
        super().__init__(**kwargs)
        self.mix_norm = RMSNorm()
        self.ffn_norm = RMSNorm()
        self.mixed_ffn = FeedForward(width, per_token=True, gated=True)
        self.restored_ffn = FeedForward(width, per_token=True, gated=True)

    def call(self, tokens):
        base = self.mix_norm(tokens)
        mixed = self.mixed_ffn(mix_heads(base))
        restored = self.ffn_norm(base + mix_heads(mixed))
        return restored + self.restored_ffn(restored)


class FeatureMixer(layers.Layer):
    """Pool candidate-conditioned history before RankMixer or TokenMixer-Large."""

    def __init__(self, width, count, depth, *, heads, token_mixer=False, **kwargs):
        super().__init__(**kwargs)
        self.flatten = layers.Flatten()
        self.history_attention = Attention(width, heads)
        self.tokenize = ChunkTokenizer(count - 1 if token_mixer else count, width)
        self.global_token = ChunkTokenizer(1, width) if token_mixer else None
        block = TokenMixerBlock if token_mixer else RankMixerBlock
        self.blocks = [block(width) for _ in range(depth)]

    def call(self, inputs):
        fields, candidate, history, valid = inputs
        pooled = self.history_attention(candidate[:, None, :], history, valid[:, None, None, :])
        features = tf.concat([self.flatten(fields), pooled[:, 0, :]], axis=-1)
        tokens = self.tokenize(features)
        if self.global_token is not None:
            tokens = tf.concat([self.global_token(features), tokens], axis=1)
        for block in self.blocks:
            tokens = block(tokens)
        return tf.reduce_mean(tokens, axis=1)


class UniMixingLite(layers.Layer):
    """Learn within-token and across-token mixing matrices using Sinkhorn scaling."""

    def __init__(self, basis_count=4, global_rank=4, steps=5, temperature=1.0, **kwargs):
        super().__init__(**kwargs)
        self.basis_count = basis_count
        self.global_rank = global_rank
        self.steps = steps
        self.temperature = temperature

    def build(self, input_shape):
        count, width = input_shape[1:]
        self.bases = self.add_weight("bases", (self.basis_count, width, width),
                                     initializer="glorot_uniform")
        self.coefficients = self.add_weight("coefficients", (count, self.basis_count),
                                            initializer="glorot_uniform")
        self.left = self.add_weight("left", (count, self.global_rank),
                                    initializer="glorot_uniform")
        self.right = self.add_weight("right", (self.global_rank, count),
                                     initializer="glorot_uniform")

    def _sinkhorn(self, logits, dtype):
        logits = tf.cast(logits, tf.float32) / self.temperature
        logits = (logits + tf.linalg.matrix_transpose(logits)) * 0.5
        matrix = tf.exp(logits - tf.reduce_max(logits, axis=(-2, -1), keepdims=True))
        for _ in range(self.steps):
            matrix /= tf.reduce_sum(matrix, axis=-1, keepdims=True) + 1e-6
            matrix /= tf.reduce_sum(matrix, axis=-2, keepdims=True) + 1e-6
        return tf.cast(matrix, dtype)

    def call(self, inputs):
        local = self._sinkhorn(tf.einsum("tr,rij->tij", self.coefficients, self.bases),
                               inputs.dtype)
        across = self._sinkhorn((self.left @ self.right) * self.global_rank ** -0.5,
                                inputs.dtype)
        mixed = tf.einsum("bti,tij->btj", inputs, local)
        return tf.einsum("st,btj->bsj", across, mixed)


class SiameseResidual(layers.Layer):
    def __init__(self, transform, **kwargs):
        super().__init__(**kwargs)
        self.transform = transform
        self.norm_x = layers.LayerNormalization(epsilon=1e-5)
        self.norm_y = layers.LayerNormalization(epsilon=1e-5)

    def call(self, stream_x, stream_y):
        update = self.transform(stream_x + self.norm_y(stream_y))
        return self.norm_x(stream_x + update), stream_y + update


class UniMixer(layers.Layer):
    def __init__(self, width, count, depth, **kwargs):
        super().__init__(**kwargs)
        self.flatten = layers.Flatten()
        self.tokenize = ChunkTokenizer(count, width)
        self.mixing = [SiameseResidual(UniMixingLite()) for _ in range(depth)]
        self.ffns = [SiameseResidual(FeedForward(width, per_token=True, gated=True))
                     for _ in range(depth)]
        self.norm = layers.LayerNormalization(epsilon=1e-5)

    def call(self, inputs):
        fields, _, history, valid = inputs
        history = tf.where(valid[..., None], history, 0.0)
        x = self.tokenize(tf.concat([self.flatten(fields), self.flatten(history)], axis=-1))
        y = x
        for mix, ffn in zip(self.mixing, self.ffns):
            x, y = mix(x, y)
            x, y = ffn(x, y)
        return self.flatten(x + self.norm(y))
