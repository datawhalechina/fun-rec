"""Shared eges experiment settings."""

CONFIG = {
    "data": {
        "dataset_name": "ml-1m_recall_data",
    },
    "features": {
        "dataset_name": "ml-1m_recall_data",
    },
    "training": {
        "model_params": {
            "dataset_name": "ml-1m_recall_data",
            "item_feature_list": [
                "movie_id",
                "genre_id",
            ],
            "emb_dim": 16,
            "l2_reg": "1e-5",
            "use_attention": True,
        },
        "epochs": 1,
        "data_preprocessing": [
            {
                "type": "eges_generate_walk_pairs",
                "num_walks": 10,
                "walk_length": 10,
                "window_size": 5,
                "neg_samples": 2,
            },
        ],
    },
    "evaluation": {
        "model_type": "eges",
        "k_list": [
            5,
            10,
        ],
    },
}
