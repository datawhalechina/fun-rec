"""数据集设定

数据目录里可以放一个 dataset.json，写明代码无法从数据本身推出的几项设定；
没有这个文件时按 MovieLens 处理。换数据集只需换数据目录。
"""

import copy
import json
import os
from functools import lru_cache
from pathlib import Path
from typing import Any, Dict, Optional

from app.config import settings

# MovieLens 的缺省设定
DEFAULT_PROFILE: Dict[str, Any] = {
    "name": "movielens-1m",
    # 类型表（MovieLens-1M 的 18 个类型）：冷启动的降级列表、添加电影的类型勾选
    "genres": [
        "Action", "Adventure", "Animation", "Children's", "Comedy",
        "Crime", "Documentary", "Drama", "Fantasy", "Film-Noir",
        "Horror", "Musical", "Mystery", "Romance", "Sci-Fi",
        "Thriller", "War", "Western",
    ],
    # 首页按类型展示的各行
    "home_rows": [
        {"genre": "Action", "title": "动作片"},
        {"genre": "Comedy", "title": "喜剧片"},
        {"genre": "Drama", "title": "剧情片"},
        {"genre": "Sci-Fi", "title": "科幻片"},
    ],
    # 测试用户的偏好类型（冷启动演示）与职业
    "test_user": {"preferred_genres": ["Sci-Fi"], "occupation": "Engineer"},
    # 是否有 IMDb 编号与评分：决定外链显示和热门排序依据
    "imdb": True,
    # 搜索分词：standard 或 cjk（中文片名用 cjk）
    "search_analyzer": "standard",
}

PROFILE_FILE = "dataset.json"


def load_profile(data_dir: Optional[str] = None) -> Dict[str, Any]:
    """读取数据目录下的 dataset.json，缺的键用缺省值补齐

    未指定数据目录时，先找 settings.data_dir（容器里挂载的 /data），
    再找环境变量 FUNREC_RAW_DATA_PATH（在宿主机上运行脚本时）。
    """
    candidates = [data_dir] if data_dir else [settings.data_dir, os.getenv("FUNREC_RAW_DATA_PATH")]
    profile = copy.deepcopy(DEFAULT_PROFILE)
    for d in filter(None, candidates):
        path = Path(d) / PROFILE_FILE
        if path.exists():
            with path.open(encoding="utf-8") as f:
                for key, value in json.load(f).items():
                    if isinstance(profile.get(key), dict) and isinstance(value, dict):
                        profile[key] = {**profile[key], **value}
                    else:
                        profile[key] = value
            break
    if profile["search_analyzer"] not in ("standard", "cjk"):
        raise ValueError(f"dataset.json 的 search_analyzer 只能是 standard 或 cjk，现为 {profile['search_analyzer']!r}")
    return profile


@lru_cache(maxsize=1)
def get_profile() -> Dict[str, Any]:
    """服务运行时使用的设定（读取一次）"""
    return load_profile()
