"""Shared dien experiment settings."""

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
        "max_seq_len": 20,
        "features": [
            {
                "name": "user_id",
                "group": [
                    "linear",
                    "dnn",
                ],
            },
            {
                "name": "video_id",
                "group": [
                    "linear",
                    "dnn",
                ],
            },
            {
                "name": "author_id",
                "group": [
                    "linear",
                    "dnn",
                ],
            },
            {
                "name": "user_active_degree",
                "group": [
                    "linear",
                    "dnn",
                ],
            },
            {
                "name": "is_live_streamer",
                "group": [
                    "linear",
                    "dnn",
                ],
            },
            {
                "name": "is_video_author",
                "group": [
                    "linear",
                    "dnn",
                ],
            },
            {
                "name": "follow_user_num_range",
                "group": [
                    "linear",
                    "dnn",
                ],
            },
            {
                "name": "fans_user_num_range",
                "group": [
                    "linear",
                    "dnn",
                ],
            },
            {
                "name": "friend_user_num_range",
                "group": [
                    "linear",
                    "dnn",
                ],
            },
            {
                "name": "register_days_range",
                "group": [
                    "linear",
                    "dnn",
                ],
            },
            {
                "name": "video_type",
                "group": [
                    "linear",
                    "dnn",
                ],
            },
            {
                "name": "upload_type",
                "group": [
                    "linear",
                    "dnn",
                ],
            },
            {
                "name": "visible_status",
                "group": [
                    "linear",
                    "dnn",
                ],
            },
            {
                "name": "music_id",
                "group": [
                    "linear",
                    "dnn",
                ],
            },
            {
                "name": "music_type",
                "group": [
                    "linear",
                    "dnn",
                ],
            },
            {
                "name": "tag",
                "group": [
                    "linear",
                    "dnn",
                ],
            },
            {
                "name": "last_k_clicked_items",
                "type": "varlen_sparse",
                "emb_name": "video_id",
                "group": [
                    "dnn",
                ],
                "combiner": "mean,dien",
                "att_key_name": "video_id",
                "max_len": 20,
            },
        ],
    },
    "training": {
        "model_params": {
            "dnn_units": [
                200,
                80,
                1,
            ],
            "interest_hidden_units": 64,
            "evolution_type": "AUGRU",
            "use_auxiliary_loss": True,
            "auxiliary_loss_weight": 0.1,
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
