"""TensorFlow settings for sasrec and its existing config import."""

from funrec_core.config.config_sasrec import CONFIG as SHARED_CONFIG

from ._tensorflow import tensorflow_config

CONFIG = tensorflow_config(
    SHARED_CONFIG,
    training={
        "build_function": "funrec.models.sasrec.build_sasrec_model",
        "optimizer": "adam",
        "loss": "sampledsoftmaxloss",
        "batch_size": 128,
        "verbose": 0,
        "sequential_model": True,
    },
    evaluation={
        "model_config": {
            "user_id_col": "seq_ids",
            "item_id_col": "item_id",
            "all_item_pool": True,
        },
    },
)

# 为了向后兼容，也提供原始变量名
SASREC_CONFIG = CONFIG


__all__ = ["CONFIG", "SASREC_CONFIG"]
