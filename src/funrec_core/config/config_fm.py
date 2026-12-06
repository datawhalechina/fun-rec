"""Shared fm experiment settings."""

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
                    "fm",
                    "linear",
                ],
            },
            {
                "name": "video_id",
                "group": [
                    "fm",
                    "linear",
                ],
            },
            {
                "name": "user_active_degree",
                "group": [
                    "fm",
                    "linear",
                ],
            },
            {
                "name": "is_live_streamer",
                "group": [
                    "fm",
                    "linear",
                ],
            },
            {
                "name": "is_video_author",
                "group": [
                    "fm",
                    "linear",
                ],
            },
            {
                "name": "follow_user_num_range",
                "group": [
                    "fm",
                    "linear",
                ],
            },
            {
                "name": "fans_user_num_range",
                "group": [
                    "fm",
                    "linear",
                ],
            },
            {
                "name": "friend_user_num_range",
                "group": [
                    "fm",
                    "linear",
                ],
            },
            {
                "name": "register_days_range",
                "group": [
                    "fm",
                    "linear",
                ],
            },
            {
                "name": "author_id",
                "group": [
                    "fm",
                    "linear",
                ],
            },
            {
                "name": "video_type",
                "group": [
                    "fm",
                    "linear",
                ],
            },
            {
                "name": "upload_type",
                "group": [
                    "fm",
                    "linear",
                ],
            },
            {
                "name": "visible_status",
                "group": [
                    "fm",
                    "linear",
                ],
            },
            {
                "name": "music_id",
                "group": [
                    "fm",
                    "linear",
                ],
            },
            {
                "name": "music_type",
                "group": [
                    "fm",
                    "linear",
                ],
            },
            {
                "name": "tag",
                "group": [
                    "fm",
                    "linear",
                ],
            },
        ],
    },
    "training": {
        "model_params": {
            "linear_logits": True,
        },
        "epochs": 1,
        "subsample_size": 300000,
    },
    "evaluation": {
        "model_type": "ranking",
    },
}
