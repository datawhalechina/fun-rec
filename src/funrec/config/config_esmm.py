"""TensorFlow settings for esmm and its existing config import."""

from funrec_core.config.config_esmm import CONFIG as SHARED_CONFIG

from ._tensorflow import tensorflow_config

CONFIG = tensorflow_config(
    SHARED_CONFIG,
    training={
        "build_function": "funrec.models.esmm.build_esmm_model",
        "optimizer": "adam",
        "loss": [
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
    evaluation={
        "model_config": {
            "user_id_col": "user_id",
            "item_id_col": "video_id",
        },
    },
)

# 为了向后兼容，也提供原始变量名
ESMM_CONFIG = CONFIG


__all__ = ["CONFIG", "ESMM_CONFIG"]
