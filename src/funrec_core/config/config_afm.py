"""Shared afm experiment settings."""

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
                    "afm",
                    "linear",
                ],
            },
            {
                "name": "video_id",
                "group": [
                    "afm",
                    "linear",
                ],
            },
            {
                "name": "user_active_degree",
                "group": [
                    "afm",
                    "linear",
                ],
            },
            {
                "name": "is_live_streamer",
                "group": [
                    "afm",
                    "linear",
                ],
            },
            {
                "name": "is_video_author",
                "group": [
                    "afm",
                    "linear",
                ],
            },
            {
                "name": "follow_user_num_range",
                "group": [
                    "afm",
                    "linear",
                ],
            },
            {
                "name": "fans_user_num_range",
                "group": [
                    "afm",
                    "linear",
                ],
            },
            {
                "name": "friend_user_num_range",
                "group": [
                    "afm",
                    "linear",
                ],
            },
            {
                "name": "register_days_range",
                "group": [
                    "afm",
                    "linear",
                ],
            },
            {
                "name": "author_id",
                "group": [
                    "afm",
                    "linear",
                ],
            },
            {
                "name": "video_type",
                "group": [
                    "afm",
                    "linear",
                ],
            },
            {
                "name": "upload_type",
                "group": [
                    "afm",
                    "linear",
                ],
            },
            {
                "name": "visible_status",
                "group": [
                    "afm",
                    "linear",
                ],
            },
            {
                "name": "music_id",
                "group": [
                    "afm",
                    "linear",
                ],
            },
            {
                "name": "music_type",
                "group": [
                    "afm",
                    "linear",
                ],
            },
            {
                "name": "tag",
                "group": [
                    "afm",
                    "linear",
                ],
            },
        ],
    },
    "training": {
        "model_params": {
            "attention_factor": 4,
            "dropout_rate": 0.1,
            "l2_reg": 0.0001,
            "linear_logits": True,
        },
        "epochs": 1,
        "subsample_size": 300000,
    },
    "evaluation": {
        "model_type": "ranking",
    },
}
