"""TensorFlow settings for item_cf and its existing config import."""

from funrec_core.config.config_item_cf import CONFIG as SHARED_CONFIG

from ._tensorflow import tensorflow_config

CONFIG = tensorflow_config(
    SHARED_CONFIG,
    training={
        "build_function": "funrec.models.item_cf.build_item_cf_model",
        "classical_model": True,
    },
    evaluation={
        "metrics": [
            "hit_rate@5",
            "hit_rate@10",
            "precision@5",
            "precision@10",
        ],
        "exclude_train": True,
        "classical_model": True,
    },
)

# 为了向后兼容，也提供原始变量名
ITEM_CF_CONFIG = CONFIG


__all__ = ["CONFIG", "ITEM_CF_CONFIG"]
