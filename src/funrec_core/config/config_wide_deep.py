"""Shared wide_deep experiment settings."""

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
                    "wide_deep",
                    "linear",
                ],
            },
            {
                "name": "video_id",
                "group": [
                    "wide_deep",
                    "linear",
                ],
            },
            {
                "name": "user_active_degree",
                "group": [
                    "wide_deep",
                    "linear",
                ],
            },
            {
                "name": "is_live_streamer",
                "group": [
                    "wide_deep",
                    "linear",
                ],
            },
            {
                "name": "is_video_author",
                "group": [
                    "wide_deep",
                    "linear",
                ],
            },
            {
                "name": "follow_user_num_range",
                "group": [
                    "wide_deep",
                    "linear",
                ],
            },
            {
                "name": "fans_user_num_range",
                "group": [
                    "wide_deep",
                    "linear",
                ],
            },
            {
                "name": "friend_user_num_range",
                "group": [
                    "wide_deep",
                    "linear",
                ],
            },
            {
                "name": "register_days_range",
                "group": [
                    "wide_deep",
                    "linear",
                ],
            },
            {
                "name": "author_id",
                "group": [
                    "wide_deep",
                    "linear",
                ],
            },
            {
                "name": "video_type",
                "group": [
                    "wide_deep",
                    "linear",
                ],
            },
            {
                "name": "upload_type",
                "group": [
                    "wide_deep",
                    "linear",
                ],
            },
            {
                "name": "visible_status",
                "group": [
                    "wide_deep",
                    "linear",
                ],
            },
            {
                "name": "music_id",
                "group": [
                    "wide_deep",
                    "linear",
                ],
            },
            {
                "name": "music_type",
                "group": [
                    "wide_deep",
                    "linear",
                ],
            },
            {
                "name": "tag",
                "group": [
                    "wide_deep",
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
            "dnn_dropout_rate": 0.1,
        },
        "epochs": 1,
        "subsample_size": 300000,
    },
    "evaluation": {
        "model_type": "ranking",
    },
}
