"""Prepare shared features through the existing FunRec API."""

from funrec_core.features.processors import (
    apply_feature_transformations,
    apply_training_preprocessing,
    prepare_features as prepare_shared_features,
)

from ..config.data_config import DATASET_CONFIG
from .feature_column import FeatureColumn

__all__ = [
    "FeatureColumn",
    "apply_feature_transformations",
    "apply_training_preprocessing",
    "prepare_features",
]


def prepare_features(features_config, train_data, test_data, dataset_config=None, verbose=True):
    """Use FunRec's dataset registry unless the caller supplies a dataset entry."""
    if not dataset_config:
        dataset_name = (features_config or {}).get("dataset_name")
        dataset_config = DATASET_CONFIG.get(dataset_name)
    return prepare_shared_features(
        features_config, train_data, test_data, dataset_config, verbose=verbose
    )
