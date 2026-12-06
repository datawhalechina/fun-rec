# SPDX-License-Identifier: Apache-2.0
# Copyright (C) 2026. UniRank Authors. All rights reserved.
# Modified for TensorFlow and FunRec. See LICENSE-UniRank.txt.

"""Shared TensorFlow layers for the unified ranking examples."""

import tensorflow as tf
from tensorflow.keras import layers


def masked_softmax(scores, valid):
    """A fully masked row has zero weights, including in mixed precision."""
    scores32 = tf.cast(scores, tf.float32)
    weights = tf.nn.softmax(tf.where(valid, scores32, -1e9), axis=-1)
    weights = tf.where(valid, weights, 0.0)
    weights = tf.math.divide_no_nan(weights, tf.reduce_sum(weights, axis=-1, keepdims=True))
    return tf.cast(weights, scores.dtype)


def masked_mean(sequence, valid):
    mask = tf.cast(valid[..., None], sequence.dtype)
    return tf.math.divide_no_nan(tf.reduce_sum(sequence * mask, axis=1),
                                 tf.reduce_sum(mask, axis=1))


def mix_heads(tokens):
    """Exchange token and head axes. Applying twice restores the token layout."""
    count, width = tokens.shape[1:]
    heads = tf.reshape(tokens, [-1, count, count, width // count])
    return tf.reshape(tf.transpose(heads, [0, 2, 1, 3]), [-1, count, width])


class PerTokenDense(layers.Layer):
    """Apply an independent affine map at each non-sequential token position."""

    def __init__(self, units, **kwargs):
        super().__init__(**kwargs)
        self.units = units

    def build(self, input_shape):
        count, width = input_shape[1:]
        self.kernel = self.add_weight("kernel", (count, width, self.units),
                                      initializer="glorot_uniform")
        self.bias = self.add_weight("bias", (count, self.units), initializer="zeros")

    def call(self, tokens):
        return tf.einsum("bti,tio->bto", tokens, self.kernel) + self.bias


class FeedForward(layers.Layer):
    def __init__(self, width, expansion=2, *, per_token=False, gated=False, **kwargs):
        super().__init__(**kwargs)
        projection = PerTokenDense if per_token else layers.Dense
        self.up = projection(expansion * width)
        self.gate = projection(expansion * width) if gated else None
        self.down = projection(width)

    def call(self, tokens):
        hidden = self.up(tokens)
        if self.gate is None:
            hidden = tf.nn.gelu(hidden)
        else:
            hidden *= tf.nn.silu(self.gate(tokens))
        return self.down(hidden)


class ChunkTokenizer(layers.Layer):
    """Split flat feature embeddings into groups and project each independently."""

    def __init__(self, count, width, **kwargs):
        super().__init__(**kwargs)
        self.count = count
        self.project = PerTokenDense(width)
        self.norm = layers.LayerNormalization(epsilon=1e-5)

    def call(self, features):
        width = features.shape[-1]
        padding = (-width) % self.count
        features = tf.pad(features, [[0, 0], [0, padding]])
        chunks = tf.reshape(features, [-1, self.count, (width + padding) // self.count])
        return self.norm(tf.nn.silu(self.project(chunks)))


class RMSNorm(layers.Layer):
    def build(self, input_shape):
        self.scale = self.add_weight("scale", (input_shape[-1],), initializer="ones")

    def call(self, inputs):
        values = tf.cast(inputs, tf.float32)
        variance = tf.reduce_mean(tf.square(values), axis=-1, keepdims=True)
        normalized = values * tf.math.rsqrt(variance + 1e-6)
        return tf.cast(normalized, inputs.dtype) * self.scale


def split_heads(tokens, count):
    """Convert [B, L, D] to [B, H, L, D/H]."""
    return tf.transpose(
        tf.reshape(tokens, [tf.shape(tokens)[0], tf.shape(tokens)[1], count,
                            tokens.shape[-1] // count]),
        [0, 2, 1, 3],
    )


def attend(query, keys, values, valid):
    scale = tf.cast(query.shape[-1] ** -0.5, query.dtype)
    scores = tf.matmul(query, keys, transpose_b=True) * scale
    return tf.matmul(masked_softmax(scores, valid), values)


class Attention(layers.Layer):
    """Projected multi-head attention with explicit key and optional causal masks."""

    def __init__(self, width, heads, **kwargs):
        super().__init__(**kwargs)
        self.width = width
        self.heads = heads
        self.query, self.key, self.value = (layers.Dense(width) for _ in range(3))
        self.out = layers.Dense(width, use_bias=False)

    def call(self, query, context, valid):
        q = split_heads(self.query(query), self.heads)
        k = split_heads(self.key(context), self.heads)
        v = split_heads(self.value(context), self.heads)
        result = tf.transpose(attend(q, k, v, valid), [0, 2, 1, 3])
        return self.out(tf.reshape(result, [tf.shape(query)[0], tf.shape(query)[1], self.width]))
