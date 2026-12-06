"""TensorFlow settings for pepnet and its existing config import."""

from funrec_core.config.config_pepnet import CONFIG as SHARED_CONFIG

from ._tensorflow import tensorflow_config

CONFIG = tensorflow_config(
    SHARED_CONFIG,
    training={
        "build_function": "funrec.models.pepnet.build_pepnet_model",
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
PEPNET_CONFIG = CONFIG


__all__ = ["CONFIG", "PEPNET_CONFIG"]
