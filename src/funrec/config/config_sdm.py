"""TensorFlow settings for sdm and its existing config import."""

from funrec_core.config.config_sdm import CONFIG as SHARED_CONFIG

from ._tensorflow import tensorflow_config

CONFIG = tensorflow_config(
    SHARED_CONFIG,
    training={
        "build_function": "funrec.models.sdm.build_sdm_model",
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
SDM_CONFIG = CONFIG


__all__ = ["CONFIG", "SDM_CONFIG"]
