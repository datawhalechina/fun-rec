"""Shared nfm experiment settings."""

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
                    "nfm",
                    "linear",
                ],
            },
            {
                "name": "video_id",
                "group": [
                    "nfm",
                    "linear",
                ],
            },
            {
                "name": "user_active_degree",
                "group": [
                    "nfm",
                    "linear",
                ],
            },
            {
                "name": "is_live_streamer",
                "group": [
                    "nfm",
                    "linear",
                ],
            },
            {
                "name": "is_video_author",
                "group": [
                    "nfm",
                    "linear",
                ],
            },
            {
                "name": "follow_user_num_range",
                "group": [
                    "nfm",
                    "linear",
                ],
            },
            {
                "name": "fans_user_num_range",
                "group": [
                    "nfm",
                    "linear",
                ],
            },
            {
                "name": "friend_user_num_range",
                "group": [
                    "nfm",
                    "linear",
                ],
            },
            {
                "name": "register_days_range",
                "group": [
                    "nfm",
                    "linear",
                ],
            },
            {
                "name": "author_id",
                "group": [
                    "nfm",
                    "linear",
                ],
            },
            {
                "name": "video_type",
                "group": [
                    "nfm",
                    "linear",
                ],
            },
            {
                "name": "upload_type",
                "group": [
                    "nfm",
                    "linear",
                ],
            },
            {
                "name": "visible_status",
                "group": [
                    "nfm",
                    "linear",
                ],
            },
            {
                "name": "music_id",
                "group": [
                    "nfm",
                    "linear",
                ],
            },
            {
                "name": "music_type",
                "group": [
                    "nfm",
                    "linear",
                ],
            },
            {
                "name": "tag",
                "group": [
                    "nfm",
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
            "use_bn": True,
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
