"""Shared mmoe experiment settings."""

CONFIG = {
    "data": {
        "dataset_name": "kuairand_data",
    },
    "features": {
        "dataset_name": "kuairand_data",
        "emb_dim": 8,
        "task_names": [
            "is_click",
            "long_view",
            "is_like",
        ],
        "features": [
            {
                "name": "user_id",
                "group": [
                    "mmoe",
                    "linear",
                ],
            },
            {
                "name": "video_id",
                "group": [
                    "mmoe",
                    "linear",
                ],
            },
            {
                "name": "user_active_degree",
                "group": [
                    "mmoe",
                    "linear",
                ],
            },
            {
                "name": "is_live_streamer",
                "group": [
                    "mmoe",
                    "linear",
                ],
            },
            {
                "name": "is_video_author",
                "group": [
                    "mmoe",
                    "linear",
                ],
            },
            {
                "name": "follow_user_num_range",
                "group": [
                    "mmoe",
                    "linear",
                ],
            },
            {
                "name": "fans_user_num_range",
                "group": [
                    "mmoe",
                    "linear",
                ],
            },
            {
                "name": "friend_user_num_range",
                "group": [
                    "mmoe",
                    "linear",
                ],
            },
            {
                "name": "register_days_range",
                "group": [
                    "mmoe",
                    "linear",
                ],
            },
            {
                "name": "author_id",
                "group": [
                    "mmoe",
                    "linear",
                ],
            },
            {
                "name": "video_type",
                "group": [
                    "mmoe",
                    "linear",
                ],
            },
            {
                "name": "upload_type",
                "group": [
                    "mmoe",
                    "linear",
                ],
            },
            {
                "name": "visible_status",
                "group": [
                    "mmoe",
                    "linear",
                ],
            },
            {
                "name": "music_id",
                "group": [
                    "mmoe",
                    "linear",
                ],
            },
            {
                "name": "music_type",
                "group": [
                    "mmoe",
                    "linear",
                ],
            },
            {
                "name": "tag",
                "group": [
                    "mmoe",
                    "linear",
                ],
            },
        ],
    },
    "training": {
        "model_params": {
            "task_names": [
                "is_click",
                "long_view",
                "is_like",
            ],
            "expert_nums": 4,
            "expert_dnn_units": [
                128,
                64,
            ],
            "gate_dnn_units": [
                128,
                64,
            ],
            "task_tower_dnn_units": [
                128,
                64,
            ],
            "dropout_rate": 0.1,
        },
        "epochs": 1,
        "subsample_size": 300000,
    },
    "evaluation": {
        "model_type": "ranking",
        "task_names": [
            "is_click",
            # "long_view",
            # "is_like",
        ],
    },
}
