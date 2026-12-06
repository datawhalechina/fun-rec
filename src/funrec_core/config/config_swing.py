"""Shared swing experiment settings."""

CONFIG = {
    "data": {
        "dataset_name": "ml_latest_small_classical",
        "rating_threshold": 5.0,
        "batch_size": 1000,
    },
    "features": {
        "feature_columns": [
        ],
    },
    "training": {
        "model_params": {
            "alpha": 1.0,
            "k_neighbors": 20,
            "min_similarity": 0.0,
        },
    },
    "evaluation": {
        "k_list": [
            5,
            10,
        ],
    },
}
