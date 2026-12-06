"""TensorFlow settings for m2m and its existing config import."""

from funrec_core.config.config_m2m import CONFIG as SHARED_CONFIG

from ._tensorflow import tensorflow_config

CONFIG = tensorflow_config(
    SHARED_CONFIG,
    training={
        "build_function": "funrec.models.m2m.build_m2m_model",
        "optimizer": "adam",
        "loss": [
            "binary_crossentropy",
            "binary_crossentropy",
            "binary_crossentropy",
        ],
        "metrics": [
            "binary_accuracy",
        ],
        "batch_size": 1024,
        "validation_split": 0.2,
        "verbose": 0,
    },
)

# 为了向后兼容，也提供原始变量名
M2M_CONFIG = CONFIG


__all__ = ["CONFIG", "M2M_CONFIG"]
