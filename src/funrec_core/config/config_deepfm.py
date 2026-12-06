"""Shared deepfm experiment settings."""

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
                    "deepfm",
                    "linear",
                ],
            },
            {
                "name": "video_id",
                "group": [
                    "deepfm",
                    "linear",
                ],
            },
            {
                "name": "user_active_degree",
                "group": [
                    "deepfm",
                    "linear",
                ],
            },
            {
                "name": "is_live_streamer",
                "group": [
                    "deepfm",
                    "linear",
                ],
            },
            {
                "name": "is_video_author",
                "group": [
                    "deepfm",
                    "linear",
                ],
            },
            {
                "name": "follow_user_num_range",
                "group": [
                    "deepfm",
                    "linear",
                ],
            },
            {
                "name": "fans_user_num_range",
                "group": [
                    "deepfm",
                    "linear",
                ],
            },
            {
                "name": "friend_user_num_range",
                "group": [
                    "deepfm",
                    "linear",
                ],
            },
            {
                "name": "register_days_range",
                "group": [
                    "deepfm",
                    "linear",
                ],
            },
            {
                "name": "author_id",
                "group": [
                    "deepfm",
                    "linear",
                ],
            },
            {
                "name": "video_type",
                "group": [
                    "deepfm",
                    "linear",
                ],
            },
            {
                "name": "upload_type",
                "group": [
                    "deepfm",
                    "linear",
                ],
            },
            {
                "name": "visible_status",
                "group": [
                    "deepfm",
                    "linear",
                ],
            },
            {
                "name": "music_id",
                "group": [
                    "deepfm",
                    "linear",
                ],
            },
            {
                "name": "music_type",
                "group": [
                    "deepfm",
                    "linear",
                ],
            },
            {
                "name": "tag",
                "group": [
                    "deepfm",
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
            "dropout_rate": 0.1,
            "linear_logits": True,
        },
        "epochs": 1,
        "subsample_size": 300000,
    },
    "evaluation": {
        "model_type": "ranking",
    },
}
