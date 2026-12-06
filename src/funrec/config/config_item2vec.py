"""TensorFlow settings for item2vec and its existing config import."""

from funrec_core.config.config_item2vec import CONFIG as SHARED_CONFIG

from ._tensorflow import tensorflow_config

CONFIG = tensorflow_config(
    SHARED_CONFIG,
    training={
        "build_function": "funrec.models.item2vec.build_item2vec_model",
        "embedding_external": True,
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
        "embedding_external": True,
        "model_config": {
            "user_id_col": "user_id",
            "item_id_col": "movie_id",
        },
    },
)

# 为了向后兼容，也提供原始变量名
ITEM2VEC_CONFIG = CONFIG


__all__ = ["CONFIG", "ITEM2VEC_CONFIG"]
