"""Compatibility imports for shared MovieLens preprocessing."""

from funrec_core.data.preprocess.movielens import (
    movielens_youtubednn_preprocess,
    movielens_sequence_preprocess,
    movielens_dense_preprocess,
    movielens_recall_preprocess,
    movielens_recall_pos_neg_preprocess,
    movielens_classical_preprocess,
)

__all__ = [
    "movielens_youtubednn_preprocess",
    "movielens_sequence_preprocess",
    "movielens_dense_preprocess",
    "movielens_recall_preprocess",
    "movielens_recall_pos_neg_preprocess",
    "movielens_classical_preprocess",
]
