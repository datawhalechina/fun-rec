"""Shared xdeepfm experiment settings."""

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
                    "xdeepfm",
                    "linear",
                ],
            },
            {
                "name": "video_id",
                "group": [
                    "xdeepfm",
                    "linear",
                ],
            },
            {
                "name": "user_active_degree",
                "group": [
                    "xdeepfm",
                    "linear",
                ],
            },
            {
                "name": "is_live_streamer",
                "group": [
                    "xdeepfm",
                    "linear",
                ],
            },
            {
                "name": "is_video_author",
                "group": [
                    "xdeepfm",
                    "linear",
                ],
            },
            {
                "name": "follow_user_num_range",
                "group": [
                    "xdeepfm",
                    "linear",
                ],
            },
            {
                "name": "fans_user_num_range",
                "group": [
                    "xdeepfm",
                    "linear",
                ],
            },
            {
                "name": "friend_user_num_range",
                "group": [
                    "xdeepfm",
                    "linear",
                ],
            },
            {
                "name": "register_days_range",
                "group": [
                    "xdeepfm",
                    "linear",
                ],
            },
            {
                "name": "author_id",
                "group": [
                    "xdeepfm",
                    "linear",
                ],
            },
            {
                "name": "video_type",
                "group": [
                    "xdeepfm",
                    "linear",
                ],
            },
            {
                "name": "upload_type",
                "group": [
                    "xdeepfm",
                    "linear",
                ],
            },
            {
                "name": "visible_status",
                "group": [
                    "xdeepfm",
                    "linear",
                ],
            },
            {
                "name": "music_id",
                "group": [
                    "xdeepfm",
                    "linear",
                ],
            },
            {
                "name": "music_type",
                "group": [
                    "xdeepfm",
                    "linear",
                ],
            },
            {
                "name": "tag",
                "group": [
                    "xdeepfm",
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
            "cin_layer_sizes": [
                32,
                16,
            ],
            "l2_reg": 1e-05,
            "linear_logits": True,
        },
        "epochs": 1,
        "subsample_size": 300000,
    },
    "evaluation": {
        "model_type": "ranking",
    },
}
