"""Shared item2vec experiment settings."""

CONFIG = {
    "data": {
        "dataset_name": "ml_latest_small_youtubednn",
    },
    "features": {
        "dataset_name": "ml_latest_small_youtubednn",
    },
    "training": {
        "model_params": {
            "EmbDim": 32,
            "Window": 5,
            "MinCount": 1,
            "Workers": 4,
        },
        "epochs": 1,
    },
    "evaluation": {
        "k_list": [
            5,
            10,
        ],
    },
}
