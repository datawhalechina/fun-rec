"""Load shared datasets through the existing FunRec API."""

import os

from funrec_core.data.loaders import load_data as load_shared_data
from funrec_core.data.paths import load_env_with_fallback

from ..config.data_config import DATASET_CONFIG

load_env_with_fallback()

RAW_DATA_PATH = os.getenv("FUNREC_RAW_DATA_PATH")
if not RAW_DATA_PATH:
    raise ValueError("FUNREC_RAW_DATA_PATH 未设置, 请在环境变量中设置")


def load_data(data_config):
    """Load the training and test sets using FunRec's configured data paths."""
    return load_shared_data(
        data_config, raw_data_path=RAW_DATA_PATH, datasets=DATASET_CONFIG
    )
