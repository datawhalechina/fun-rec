# SPDX-License-Identifier: Apache-2.0
# Copyright (C) 2026. UniRank Authors. All rights reserved.
# Modified for TensorFlow and FunRec. See LICENSE-UniRank.txt.

"""OneTrans, MixFormer and HyFormer with explicit padding masks."""

import tensorflow as tf
from tensorflow.keras import layers

from .layers import (
    Attention, ChunkTokenizer, FeedForward, PerTokenDense, RMSNorm, attend,
    masked_mean, split_heads,
)
from .mixers import RankMixerBlock


class OneTransBlock(layers.Layer):
    def __init__(self, width, heads, reduction, *, keep_history, **kwargs):
        super().__init__(**kwargs)
        self.width = width
        self.heads = heads
        self.reduction = reduction
        self.keep_history = keep_history
        self.norm = RMSNorm()
        self.sequence_query = layers.Dense(width) if keep_history else None
        self.sequence_kv = [layers.Dense(width) for _ in range(2)]
        self.static_qkv = [PerTokenDense(width) for _ in range(3)]
        self.out = layers.Dense(width, use_bias=False)
        self.ffn_norm = RMSNorm()
        self.sequence_ffn = FeedForward(width, gated=True) if keep_history else None
        self.static_ffn = FeedForward(width, per_token=True, gated=True)

    def call(self, history, tokens, valid):
        # Only queries are truncated here. Keys and values retain the full
        # input of this layer and become shorter at the next layer.
        length = history.shape[1]
        start = int(length * self.reduction) if self.keep_history else length
        tail = history[:, start:, :]
        history_norm, token_norm = self.norm(history), self.norm(tokens)
        query = self.static_qkv[0](token_norm)
        if self.keep_history:
            query = tf.concat([self.sequence_query(history_norm[:, start:, :]), query], axis=1)
        key, value = [
            tf.concat([project_history(history_norm), project_tokens(token_norm)], axis=1)
            for project_history, project_tokens in zip(self.sequence_kv,
                                                       self.static_qkv[1:])
        ]

        key_valid = tf.concat([valid, tf.ones(tf.shape(tokens)[:2], tf.bool)], axis=1)
        key_positions = tf.range(length + tokens.shape[1])
        causal = key_positions[None, :] <= key_positions[start:, None]
        mask = key_valid[:, None, None, :] & causal[None, None, :, :]
        update = attend(split_heads(query, self.heads), split_heads(key, self.heads),
                        split_heads(value, self.heads), mask)
        update = self.out(tf.reshape(tf.transpose(update, [0, 2, 1, 3]),
                                     [-1, query.shape[1], self.width]))
        tail = tail + update[:, :length - start, :]
        tokens = tokens + update[:, length - start:, :]
        valid = valid[:, start:]
        if self.keep_history:
            tail = tail + self.sequence_ffn(self.ffn_norm(tail))
        tokens = tokens + self.static_ffn(self.ffn_norm(tokens))
        return tf.where(valid[..., None], tail, 0.0), tokens, valid


class OneTrans(layers.Layer):
    def __init__(self, width, count, depth, heads, reduction, **kwargs):
        super().__init__(**kwargs)
        self.tokenize = ChunkTokenizer(count, width)
        self.flatten = layers.Flatten()
        self.blocks = [
            OneTransBlock(width, heads, reduction, keep_history=index < depth - 1)
            for index in range(depth)
        ]

    def call(self, inputs):
        fields, _, history, valid = inputs
        tokens = self.tokenize(self.flatten(fields))
        for block in self.blocks:
            history, tokens, valid = block(history, tokens, valid)
        return self.flatten(tokens)


class MixFormerBlock(layers.Layer):
    def __init__(self, width, count, **kwargs):
        super().__init__(**kwargs)
        self.count = count
        self.query_mixer = RankMixerBlock(width, gated=True)
        self.history_norm = layers.LayerNormalization(epsilon=1e-5)
        self.history_ffn = FeedForward(width, gated=True)
        self.keys = layers.Dense(count * width)
        self.values = layers.Dense(count * width)
        self.output_norm = layers.LayerNormalization(epsilon=1e-5)
        self.fusion = FeedForward(width, per_token=True, gated=True)

    def call(self, history, tokens, valid):
        tokens = self.query_mixer(tokens)
        history = history + self.history_ffn(self.history_norm(history))
        history = tf.where(valid[..., None], history, 0.0)
        keys = split_heads(self.keys(history), self.count)
        values = split_heads(self.values(history), self.count)
        retrieved = attend(tokens[:, :, None, :], keys, values, valid[:, None, None, :])
        tokens = tokens + retrieved[:, :, 0, :]
        tokens = tokens + self.fusion(self.output_norm(tokens))
        return history, tokens


class MixFormer(layers.Layer):
    def __init__(self, width, count, depth, **kwargs):
        super().__init__(**kwargs)
        self.flatten = layers.Flatten()
        self.tokenize = ChunkTokenizer(count, width)
        self.blocks = [MixFormerBlock(width, count) for _ in range(depth)]

    def call(self, inputs):
        fields, _, history, valid = inputs
        tokens = self.tokenize(self.flatten(fields))
        for block in self.blocks:
            history, tokens = block(history, tokens, valid)
        return tf.reduce_mean(tokens, axis=1)


class HyFormerBlock(layers.Layer):
    def __init__(self, width, heads, query_count, **kwargs):
        super().__init__(**kwargs)
        self.query_count = query_count
        self.history_norm = layers.LayerNormalization(epsilon=1e-5)
        self.ffn_norm = layers.LayerNormalization(epsilon=1e-5)
        self.decode_norm = layers.LayerNormalization(epsilon=1e-5)
        self.encode = Attention(width, heads)
        self.decode = Attention(width, heads)
        self.ffn = FeedForward(width)
        self.boost = RankMixerBlock(width)

    def call(self, history, queries, tokens, valid):
        keys_valid = valid[:, None, None, :]
        normalized = self.history_norm(history)
        history = history + self.encode(normalized, normalized, keys_valid)
        history = history + self.ffn(self.ffn_norm(history))
        history = tf.where(valid[..., None], history, 0.0)
        queries = queries + self.decode(self.decode_norm(queries),
                                        self.decode_norm(history), keys_valid)
        boosted = self.boost(tf.concat([queries, tokens], axis=1))
        return history, boosted[:, :self.query_count], boosted[:, self.query_count:]


class HyFormer(layers.Layer):
    def __init__(self, width, count, depth, heads, query_count, **kwargs):
        super().__init__(**kwargs)
        self.flatten = layers.Flatten()
        self.tokenize = ChunkTokenizer(count, width)
        self.generate_queries = layers.Dense(query_count * width)
        self.reshape_queries = layers.Reshape((query_count, width))
        self.blocks = [HyFormerBlock(width, heads, query_count) for _ in range(depth)]

    def call(self, inputs):
        fields, _, history, valid = inputs
        features = self.flatten(fields)
        tokens = self.tokenize(features)
        query_input = tf.concat([features, masked_mean(history, valid)], axis=-1)
        queries = self.reshape_queries(self.generate_queries(query_input))
        for block in self.blocks:
            history, queries, tokens = block(history, queries, tokens, valid)
        return tf.reduce_mean(queries, axis=1)
