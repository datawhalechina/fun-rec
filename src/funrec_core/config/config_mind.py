"""Shared mind experiment settings."""

CONFIG = {
    "data": {
        "dataset_name": "ml-1m_recall_data",
    },
    "features": {
        "dataset_name": "ml-1m_recall_data",
        "emb_dim": 16,
        "max_seq_len": 50,
        "features": [
            {
                "name": "user_id",
                "group": [
                    "user_dnn",
                ],
            },
            {
                "name": "age",
                "group": [
                    "user_dnn",
                ],
            },
            {
                "name": "occupation",
                "group": [
                    "user_dnn",
                ],
            },
            {
                "name": "zip",
                "group": [
                    "user_dnn",
                ],
            },
            {
                "name": "movie_id",
                "group": [
                    "target_item",
                ],
            },
            {
                "name": "genres",
                "group": [
                    "target_item",
                ],
            },
            {
                "name": "hist_movie_id",
                "emb_name": "movie_id",
                "group": [
                    "raw_hist_seq",
                ],
                "combiner": None,
            },
            {
                "name": "hist_genres",
                "emb_name": "genres",
                "group": [
                    "raw_hist_seq",
                ],
                "combiner": None,
            },
            {
                "name": "hist_len",
            },
        ],
    },
    "training": {
        "model_params": {
            "emb_dims": 16,
            "neg_samples": 50,
            "max_capsulen_nums": 4,
            "max_seq_len": 50,
            "user_dnn_units": [
                128,
                64,
            ],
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
