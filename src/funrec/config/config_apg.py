"""TensorFlow settings for apg and its existing config import."""

from funrec_core.config.config_apg import CONFIG as SHARED_CONFIG

from ._tensorflow import tensorflow_config

CONFIG = tensorflow_config(
    SHARED_CONFIG,
    training={
        "build_function": "funrec.models.apg.build_apg_model",
        "optimizer": "adam",
        "loss": [
            "binary_crossentropy",
        ],
        "metrics": [
            "binary_accuracy",
        ],
        "batch_size": 2048,
        "validation_split": 0.2,
        "verbose": 0,
    },
)

# 为了向后兼容，也提供原始变量名
APG_CONFIG = CONFIG


__all__ = ["CONFIG", "APG_CONFIG"]
