"""TensorFlow settings for eges and its existing config import."""

from funrec_core.config.config_eges import CONFIG as SHARED_CONFIG

from ._tensorflow import tensorflow_config

CONFIG = tensorflow_config(
    SHARED_CONFIG,
    training={
        "build_function": "funrec.models.eges.build_eges_model",
        "optimizer": "adam",
        "loss": [
            "binary_crossentropy",
        ],
        "metrics": [
            "binary_accuracy",
        ],
        "batch_size": 1024,
        "validation_split": 0.0,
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
EGES_CONFIG = CONFIG


__all__ = ["CONFIG", "EGES_CONFIG"]
