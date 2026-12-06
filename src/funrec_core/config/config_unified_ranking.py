"""Shared MovieLens settings for the six unified rankers."""

from ..unified_ranking import (
    CONTEXT_FIELDS,
    DATASET_NAME,
    EMBEDDING_DIM,
    HISTORY_LENGTH,
    UNIFIED_RANKING_MODELS,
)


def _model_config(architecture):
    return {
        "data": {"dataset_name": DATASET_NAME},
        "features": {
            "dataset_name": DATASET_NAME,
            "emb_dim": EMBEDDING_DIM,
            "task_names": ["label"],
            "features": [
                *({"name": name} for name in CONTEXT_FIELDS),
                {
                    "name": "history_items",
                    "type": "varlen_sparse",
                    "emb_name": "item_id",
                    "max_len": HISTORY_LENGTH,
                    "combiner": None,
                },
                {
                    "name": "history_actions",
                    "type": "varlen_sparse",
                    "max_len": HISTORY_LENGTH,
                    "combiner": None,
                },
            ],
        },
        "training": {"model_params": {"architecture": architecture}, "epochs": 1},
        "evaluation": {"model_type": "ranking", "group_user_id": "eval_user_id"},
    }


UNIFIED_RANKING_CONFIGS = {name: _model_config(name) for name in UNIFIED_RANKING_MODELS}
