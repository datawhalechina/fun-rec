"""Dataset registry for the historical TensorFlow environment API."""

import os

from funrec_core.data.config import build_dataset_config
from funrec_core.data.paths import load_env_with_fallback

load_env_with_fallback()

PROCESSED_DATA_PATH = os.getenv("FUNREC_PROCESSED_DATA_PATH")
if not PROCESSED_DATA_PATH:
    raise ValueError("FUNREC_PROCESSED_DATA_PATH 未设置, 请在环境变量中设置")

DATASET_CONFIG = build_dataset_config(PROCESSED_DATA_PATH)
