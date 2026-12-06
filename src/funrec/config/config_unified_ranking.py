"""Keras training settings for the six unified rankers."""

from funrec_core.config.config_unified_ranking import (
    UNIFIED_RANKING_CONFIGS as SHARED_CONFIGS,
)

from ._tensorflow import tensorflow_config


UNIFIED_RANKING_CONFIGS = {
    name: tensorflow_config(
        shared,
        training={
            "build_function": "funrec.models.unified.build_unified_model",
            "optimizer": "adam",
            "loss": ["binary_crossentropy"],
            "metrics": ["binary_accuracy"],
            "batch_size": 256,
            "validation_split": 0.0,
            "verbose": 0,
        },
    )
    for name, shared in SHARED_CONFIGS.items()
}
