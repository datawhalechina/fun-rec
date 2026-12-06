"""Resolve data paths for the existing environment-based callers."""

import logging
import os
import warnings
from pathlib import Path

from dotenv import find_dotenv, load_dotenv

logger = logging.getLogger(__name__)


def load_env_with_fallback() -> None:
    """
    自动定位并加载 .env 文件，提供合理的默认路径作为回退。

    查找顺序：
    1. 使用 find_dotenv() 自动查找 .env 文件
    2. 如果未找到，使用合理的默认路径并发出警告

    默认路径：
    - FUNREC_RAW_DATA_PATH: ./data
    - FUNREC_PROCESSED_DATA_PATH: ./tmp
    """
    # 尝试自动查找 .env 文件
    dotenv_path = find_dotenv(usecwd=True)

    if dotenv_path:
        load_dotenv(dotenv_path)
        logger.debug(f"已加载环境变量文件: {dotenv_path}")

    else:
        # 如果没有找到 .env 文件，使用默认值并警告用户
        warnings.warn(
            "未找到 .env 文件。使用默认路径作为回退。"
            "建议创建 .env 文件并设置 FUNREC_RAW_DATA_PATH 和 FUNREC_PROCESSED_DATA_PATH。"
            "或者使用默认路径: data（输入数据）和 tmp（处理后的数据）",
            UserWarning,
        )

        # 设置默认路径（相对于当前工作目录）
        if not os.getenv("FUNREC_RAW_DATA_PATH"):
            default_raw_path = str(Path.cwd() / "data")
            os.environ["FUNREC_RAW_DATA_PATH"] = default_raw_path
            warnings.warn(f"使用默认 RAW_DATA_PATH: {default_raw_path}")

        if not os.getenv("FUNREC_PROCESSED_DATA_PATH"):
            default_processed_path = str(Path.cwd() / "tmp")
            os.environ["FUNREC_PROCESSED_DATA_PATH"] = default_processed_path
            warnings.warn(f"使用默认 PROCESSED_DATA_PATH: {default_processed_path}")
