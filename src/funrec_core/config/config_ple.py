"""Shared ple experiment settings."""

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
                    "ple",
                    "linear",
                ],
            },
            {
                "name": "video_id",
                "group": [
                    "ple",
                    "linear",
                ],
            },
            {
                "name": "user_active_degree",
                "group": [
                    "ple",
                    "linear",
                ],
            },
            {
                "name": "is_live_streamer",
                "group": [
                    "ple",
                    "linear",
                ],
            },
            {
                "name": "is_video_author",
                "group": [
                    "ple",
                    "linear",
                ],
            },
            {
                "name": "follow_user_num_range",
                "group": [
                    "ple",
                    "linear",
                ],
            },
            {
                "name": "fans_user_num_range",
                "group": [
                    "ple",
                    "linear",
                ],
            },
            {
                "name": "friend_user_num_range",
                "group": [
                    "ple",
                    "linear",
                ],
            },
            {
                "name": "register_days_range",
                "group": [
                    "ple",
                    "linear",
                ],
            },
            {
                "name": "author_id",
                "group": [
                    "ple",
                    "linear",
                ],
            },
            {
                "name": "video_type",
                "group": [
                    "ple",
                    "linear",
                ],
            },
            {
                "name": "upload_type",
                "group": [
                    "ple",
                    "linear",
                ],
            },
            {
                "name": "visible_status",
                "group": [
                    "ple",
                    "linear",
                ],
            },
            {
                "name": "music_id",
                "group": [
                    "ple",
                    "linear",
                ],
            },
            {
                "name": "music_type",
                "group": [
                    "ple",
                    "linear",
                ],
            },
            {
                "name": "tag",
                "group": [
                    "ple",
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
            "ple_level_nums": 1,
            "task_expert_num": 4,
            "shared_expert_num": 2,
            "task_expert_dnn_units": [
                128,
                64,
            ],
            "shared_expert_dnn_units": [
                128,
                64,
            ],
            "task_gate_dnn_units": [
                128,
                64,
            ],
            "shared_gate_dnn_units": [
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
