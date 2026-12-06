"""Shared fm_recall experiment settings."""

CONFIG = {
    "data": {
        "dataset_name": "ml-1m_recall_pos_neg_data",
    },
    "features": {
        "dataset_name": "ml-1m_recall_pos_neg_data",
        "emb_dim": 8,
        "task_names": [
            "label",
        ],
        "features": [
            {
                "name": "user_id",
                "group": [
                    "user",
                ],
            },
            {
                "name": "age",
                "group": [
                    "user",
                ],
            },
            {
                "name": "occupation",
                "group": [
                    "user",
                ],
            },
            {
                "name": "zip",
                "group": [
                    "user",
                ],
            },
            {
                "name": "movie_id",
                "group": [
                    "item",
                ],
            },
            {
                "name": "genres",
                "group": [
                    "item",
                ],
            },
        ],
    },
    "training": {
        "model_params": {
            "embedding_dim": 8,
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
