"""TensorFlow settings for youtubednn and its existing config import."""

from funrec_core.config.config_youtubednn import CONFIG as SHARED_CONFIG

from ._tensorflow import tensorflow_config

CONFIG = tensorflow_config(
    SHARED_CONFIG,
    training={
        "build_function": "funrec.models.youtubednn.build_youtubednn_model",
        "optimizer": "adam",
        "loss": "sampledsoftmaxloss",
        "batch_size": 128,
        "verbose": 0,
    },
    evaluation={
        "model_config": {
            "user_id_col": "user_id",
            "item_id_col": "movie_id",
        },
    },
)

# 为了向后兼容，也提供原始变量名
YOUTUBEDNN_CONFIG = CONFIG


__all__ = ["CONFIG", "YOUTUBEDNN_CONFIG"]
