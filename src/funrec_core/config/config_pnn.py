"""Shared pnn experiment settings."""

CONFIG = {
    "data": {
        "dataset_name": "kuairand_data",
    },
    "features": {
        "dataset_name": "kuairand_data",
        "emb_dim": 8,
        "task_names": [
            "is_click",
        ],
        "features": [
            {
                "name": "user_id",
                "group": [
                    "pnn",
                    "linear",
                ],
            },
            {
                "name": "video_id",
                "group": [
                    "pnn",
                    "linear",
                ],
            },
            {
                "name": "user_active_degree",
                "group": [
                    "pnn",
                    "linear",
                ],
            },
            {
                "name": "is_live_streamer",
                "group": [
                    "pnn",
                    "linear",
                ],
            },
            {
                "name": "is_video_author",
                "group": [
                    "pnn",
                    "linear",
                ],
            },
            {
                "name": "follow_user_num_range",
                "group": [
                    "pnn",
                    "linear",
                ],
            },
            {
                "name": "fans_user_num_range",
                "group": [
                    "pnn",
                    "linear",
                ],
            },
            {
                "name": "friend_user_num_range",
                "group": [
                    "pnn",
                    "linear",
                ],
            },
            {
                "name": "register_days_range",
                "group": [
                    "pnn",
                    "linear",
                ],
            },
            {
                "name": "author_id",
                "group": [
                    "pnn",
                    "linear",
                ],
            },
            {
                "name": "video_type",
                "group": [
                    "pnn",
                    "linear",
                ],
            },
            {
                "name": "upload_type",
                "group": [
                    "pnn",
                    "linear",
                ],
            },
            {
                "name": "visible_status",
                "group": [
                    "pnn",
                    "linear",
                ],
            },
            {
                "name": "music_id",
                "group": [
                    "pnn",
                    "linear",
                ],
            },
            {
                "name": "music_type",
                "group": [
                    "pnn",
                    "linear",
                ],
            },
            {
                "name": "tag",
                "group": [
                    "pnn",
                    "linear",
                ],
            },
        ],
    },
    "training": {
        "model_params": {
            "dnn_units": [
                64,
                32,
            ],
            "product_layer_units": 8,
            "use_inner": True,
            "use_outer": True,
            "use_bn": False,
            "dropout_rate": 0.0,
            "linear_logits": True,
        },
        "epochs": 1,
        "subsample_size": 300000,
    },
    "evaluation": {
        "model_type": "ranking",
    },
}
