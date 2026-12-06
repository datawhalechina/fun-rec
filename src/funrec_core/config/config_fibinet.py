"""Shared fibinet experiment settings."""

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
                    "fibinet",
                    "linear",
                ],
            },
            {
                "name": "video_id",
                "group": [
                    "fibinet",
                    "linear",
                ],
            },
            {
                "name": "user_active_degree",
                "group": [
                    "fibinet",
                    "linear",
                ],
            },
            {
                "name": "is_live_streamer",
                "group": [
                    "fibinet",
                    "linear",
                ],
            },
            {
                "name": "is_video_author",
                "group": [
                    "fibinet",
                    "linear",
                ],
            },
            {
                "name": "follow_user_num_range",
                "group": [
                    "fibinet",
                    "linear",
                ],
            },
            {
                "name": "fans_user_num_range",
                "group": [
                    "fibinet",
                    "linear",
                ],
            },
            {
                "name": "friend_user_num_range",
                "group": [
                    "fibinet",
                    "linear",
                ],
            },
            {
                "name": "register_days_range",
                "group": [
                    "fibinet",
                    "linear",
                ],
            },
            {
                "name": "author_id",
                "group": [
                    "fibinet",
                    "linear",
                ],
            },
            {
                "name": "video_type",
                "group": [
                    "fibinet",
                    "linear",
                ],
            },
            {
                "name": "upload_type",
                "group": [
                    "fibinet",
                    "linear",
                ],
            },
            {
                "name": "visible_status",
                "group": [
                    "fibinet",
                    "linear",
                ],
            },
            {
                "name": "music_id",
                "group": [
                    "fibinet",
                    "linear",
                ],
            },
            {
                "name": "music_type",
                "group": [
                    "fibinet",
                    "linear",
                ],
            },
            {
                "name": "tag",
                "group": [
                    "fibinet",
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
            "senet_reduction_ratio": 3,
            "bilinear_type": "interaction",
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
