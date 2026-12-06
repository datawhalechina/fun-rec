"""Shared star experiment settings."""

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
        "pre_subsample_size": 300000,
        "features": [
            {
                "name": "tab",
                "group": [
                    "domain",
                ],
            },
            {
                "name": "user_id",
                "group": [
                    "dnn",
                    "linear",
                ],
            },
            {
                "name": "video_id",
                "group": [
                    "dnn",
                    "linear",
                ],
            },
            {
                "name": "author_id",
                "group": [
                    "dnn",
                    "linear",
                ],
            },
            {
                "name": "user_active_degree",
                "group": [
                    "dnn",
                    "linear",
                ],
            },
            {
                "name": "is_live_streamer",
                "group": [
                    "dnn",
                    "linear",
                ],
            },
            {
                "name": "is_video_author",
                "group": [
                    "dnn",
                    "linear",
                ],
            },
            {
                "name": "follow_user_num_range",
                "group": [
                    "dnn",
                    "linear",
                ],
            },
            {
                "name": "fans_user_num_range",
                "group": [
                    "dnn",
                    "linear",
                ],
            },
            {
                "name": "friend_user_num_range",
                "group": [
                    "dnn",
                    "linear",
                ],
            },
            {
                "name": "register_days_range",
                "group": [
                    "dnn",
                    "linear",
                ],
            },
            {
                "name": "video_type",
                "group": [
                    "dnn",
                    "linear",
                ],
            },
            {
                "name": "upload_type",
                "group": [
                    "dnn",
                    "linear",
                ],
            },
            {
                "name": "visible_status",
                "group": [
                    "dnn",
                    "linear",
                ],
            },
            {
                "name": "music_id",
                "group": [
                    "dnn",
                    "linear",
                ],
            },
            {
                "name": "music_type",
                "group": [
                    "dnn",
                    "linear",
                ],
            },
            {
                "name": "tag",
                "group": [
                    "dnn",
                    "linear",
                ],
            },
        ],
    },
    "training": {
        "model_params": {
            "num_domains": 5,
            "domain_feature_name": "tab",
            "star_dnn_units": [
                128,
                64,
            ],
            "aux_dnn_units": [
                128,
                64,
            ],
            "star_fcn_activation": "relu",
            "dropout": 0.2,
            "l2_reg": 1e-05,
            "linear_logits": True,
        },
        "learning_rate": 0.02,
        "epochs": 1,
        "subsample_size": 300000,
    },
    "evaluation": {
        "model_type": "ranking",
    },
}
