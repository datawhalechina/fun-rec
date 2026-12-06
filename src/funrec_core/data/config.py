"""Construct the dataset registry for a chosen preprocessed data directory."""

from ..unified_ranking import DATASET_NAME as UNIFIED_RANKING_DATASET


def build_dataset_config(processed_data_path):
    cache = str(processed_data_path)
    return {
        UNIFIED_RANKING_DATASET: {
            "dataset_name": UNIFIED_RANKING_DATASET,
            "dict_path": f"{cache}/feature_dict/{UNIFIED_RANKING_DATASET}.pkl",
            "train_eval_sample_final": (
                f"{cache}/train_eval_sample_final/{UNIFIED_RANKING_DATASET}.pkl"
            ),
        },
        "ml_latest_small_youtubednn": {
            "dataset_name": "ml_latest_small",
            "links": cache + "/ml-latest-small/links.csv",
            "movies": cache + "/ml-latest-small/movies.csv",
            "ratings": cache + "/ml-latest-small/ratings.csv",
            "tags": cache + "/ml-latest-small/tags.csv",
            "dict_path": cache + "/feature_dict/ml_latest_small_youtubednn.pkl",
            "raw_log_data": cache + "/feature_dict/ml_latest_small_youtubednn.csv",
            "train_eval_sample_raw": cache + "/train_eval_sample_raw/ml_latest_small_youtubednn_raw.pkl",
            "train_eval_sample_final": cache + "/train_eval_sample_final/ml_latest_small_youtubednn_final.pkl"
        },
        "e_commerce_rerank_data": {
            "dataset_name": "e_commerce_rerank_data",
            "dict_path": cache + "/feature_dict/rerank_feature_dict.pkl",
            "train_eval_sample_final": cache + "/train_eval_sample_final/rerank_data.pkl"
        },
        "kuairand_data": {
            "dataset_name": "kuairand_data",
            "dict_path": cache + "/feature_dict/kuairand_feature_dict.pkl",
            "train_sample_raw": cache + "/train_eval_sample_raw/kuairand_1k_train.csv",
            "test_sample_raw": cache + "/train_eval_sample_raw/kuairand_1k_test.csv",
            "train_eval_sample_final": cache + "/train_eval_sample_final/kuairand_train_eval.pkl"
        },
        "ml-1m_sasrec": {
            "dataset_name": "ml-1m_sasrec",
            "dict_path": cache + "/feature_dict/ml-1m_sequence_feature_dict.pkl",
            "train_eval_sample_final": cache + "/train_eval_sample_final/ml-1m_sequence_data_dict.pkl"
        },
        "ml-1m_recall_data": {
            "dataset_name": "ml-1m_recall_data",
            "dict_path": cache + "/feature_dict/ml-1m_recall_feature_dict.pkl",
            "train_eval_sample_final": cache + "/train_eval_sample_final/ml-1m_recall_train_eval.pkl"
        },
        "ml-1m_recall_pos_neg_data": {
            "dataset_name": "ml-1m_recall_pos_neg_data",
            "dict_path": cache + "/feature_dict/ml-1m_recall_pos_neg_feature_dict.pkl",
            "train_eval_sample_final": cache + "/train_eval_sample_final/ml-1m_recall_pos_neg_train_eval.pkl"
        },
        "ml-1m_tiger": {
            "dataset_name": "ml-1m_tiger",
            "dense_feature_path": cache + "/dense_feature/ml-1m_dense_feature.pkl",
            "dict_path": cache + "/feature_dict/ml-1m_sequence_feature_dict.pkl",
            "train_eval_sample_final": cache + "/train_eval_sample_final/ml-1m_sequence_data_dict.pkl"
        },
        "ml_latest_small_classical": {
            "dataset_name": "ml_latest_small_classical",
            "dict_path": cache + "/feature_dict/ml_latest_small_classical.pkl",
            "train_eval_sample_final": cache + "/train_eval_sample_final/ml_latest_small_classical.pkl"
        }
    }
