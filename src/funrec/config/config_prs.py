"""TensorFlow settings for prs and its existing config import."""

from funrec_core.config.config_prs import CONFIG as SHARED_CONFIG

from ._tensorflow import tensorflow_config

CONFIG = tensorflow_config(
    SHARED_CONFIG,
    training={
        "build_function": "funrec.models.prs.build_prs_model",
        "optimizer": "adam",
        "loss": [
            "categorical_crossentropy",
            "categorical_crossentropy",
        ],
        "metrics": [
            "accuracy",
        ],
        "batch_size": 128,
        "validation_split": 0.1,
        "verbose": 0,
    },
)

# 为了向后兼容，也提供原始变量名
PRS_CONFIG = CONFIG


__all__ = ["CONFIG", "PRS_CONFIG"]
