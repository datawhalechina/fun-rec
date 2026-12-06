# SPDX-License-Identifier: Apache-2.0
# Copyright (C) 2026. UniRank Authors. All rights reserved.
# Modified for TensorFlow and FunRec. See LICENSE-UniRank.txt.

"""Keras adapters for the architecture examples inspired by UniRank.

Based on UniRank commit 90bb99a60724e975ec565836266fd86dcad0039d.
These are dense teaching variants; see README.md and LICENSE-UniRank.txt.
"""

import tensorflow as tf
from tensorflow.keras import layers as keras_layers

from ..utils import build_input_layer
from .mixers import FeatureMixer, UniMixer
from .sequence import HyFormer, MixFormer, OneTrans


@tf.keras.utils.register_keras_serializable(package="funrec")
class UnifiedInputEncoder(keras_layers.Layer):
    """Encode the candidate and history with a shared item embedding."""

    def __init__(self, fields, vocabulary, embedding_dim, **kwargs):
        super().__init__(**kwargs)
        self.fields = tuple(fields)
        self.vocabulary = dict(vocabulary)
        self.embedding_dim = embedding_dim
        self.embeddings = {
            key: keras_layers.Embedding(size, embedding_dim, name=f"unified_{key}")
            for key, size in self.vocabulary.items()
        }

    def call(self, inputs):
        fields = [self.embeddings[name](inputs[name]) for name in self.fields]
        items = self.embeddings["item_id"]
        history_items = inputs["history_items"]
        history = items(history_items) + self.embeddings["history_actions"](
            inputs["history_actions"]
        )
        return (tf.concat(fields, axis=1), tf.squeeze(items(inputs["item_id"]), axis=1),
                history, history_items != 0)

    def get_config(self):
        return {**super().get_config(), "fields": self.fields, "vocabulary": self.vocabulary,
                "embedding_dim": self.embedding_dim}


@tf.keras.utils.register_keras_serializable(package="funrec")
class UnifiedBackbone(keras_layers.Layer):
    def __init__(self, architecture, width=24, token_count=4, depth=2,
                 heads=4, query_count=2, reduction=0.5, **kwargs):
        super().__init__(**kwargs)
        self.settings = dict(architecture=architecture, width=width,
                             token_count=token_count, depth=depth, heads=heads,
                             query_count=query_count, reduction=reduction)
        if min(width, token_count, depth, heads, query_count) < 1:
            raise ValueError("Width, counts, depth and heads must be positive")
        if architecture in {"rankmixer", "tokenmixer_large", "mixformer"} and width % token_count:
            raise ValueError("Token width must be divisible by the token count")
        if architecture in {"onetrans", "hyformer"} and width % heads:
            raise ValueError("Token width must be divisible by the head count")
        if architecture == "hyformer" and width % (token_count + query_count):
            raise ValueError("HyFormer width must be divisible by the combined token count")
        if architecture == "tokenmixer_large" and token_count < 2:
            raise ValueError("TokenMixer-Large requires a global token and at least one group token")
        if architecture == "rankmixer" or architecture == "tokenmixer_large":
            if width % heads:
                raise ValueError("Token width must be divisible by the head count")
            self.interaction = FeatureMixer(width, token_count, depth, heads=heads,
                                            token_mixer=architecture == "tokenmixer_large")
        elif architecture == "unimixer":
            self.interaction = UniMixer(width, token_count, depth)
        elif architecture == "onetrans":
            if not 0 <= reduction < 1:
                raise ValueError("OneTrans reduction must be in [0, 1)")
            self.interaction = OneTrans(width, token_count, depth, heads, reduction)
        elif architecture == "mixformer":
            self.interaction = MixFormer(width, token_count, depth)
        elif architecture == "hyformer":
            self.interaction = HyFormer(width, token_count, depth, heads, query_count)
        else:
            raise ValueError(f"Unknown unified architecture: {architecture}")

        self.project_history = keras_layers.Dense(width)
        self.use_positions = architecture in {"onetrans", "hyformer"}

    def build(self, input_shape):
        history_length = input_shape[2][1]
        if self.use_positions:
            self.positions = self.add_weight("positions", (history_length, self.settings["width"]),
                                             initializer="glorot_uniform")
        super().build(input_shape)

    def call(self, inputs):
        fields, candidate, history, valid = inputs
        history = self.project_history(history)
        if self.use_positions:
            history = history + self.positions
        history = tf.where(valid[..., None], history, 0.0)
        return self.interaction([fields, candidate, history, valid])

    def get_config(self):
        return {**super().get_config(), **self.settings}


def build_unified_model(feature_columns, model_config):
    """Build a binary ranker with shared candidate/history item embeddings."""
    inputs = build_input_layer(feature_columns)
    fields = [column for column in feature_columns if column.type == "sparse"]
    vocabulary = {column.emb_name: column.vocab_size for column in feature_columns}
    features = UnifiedInputEncoder([column.name for column in fields], vocabulary,
                                   fields[0].emb_dim)(inputs)
    params = dict(model_config)
    hidden_units = params.pop("hidden_units", 32)
    encoded = UnifiedBackbone(**params)(features)
    hidden = keras_layers.Dense(hidden_units, activation="relu", name="hidden")(encoded)
    output = keras_layers.Flatten()(keras_layers.Dense(1, activation="sigmoid", name="score")(hidden))
    return tf.keras.Model(inputs=inputs, outputs=output, name=params["architecture"]), None, None
