"""Ranking metrics shared by the TensorFlow and PyTorch runners."""

from typing import Any, Dict, Tuple, Union

import numpy as np
import pandas as pd
from sklearn.metrics import roc_auc_score


def group_auc(
    test_features: Dict[str, Any],
    test_labels: Union[np.ndarray, Dict[str, np.ndarray]],
    predictions: np.ndarray,
    user_id_key: str = "user_id",
) -> Tuple[float, int]:
    """
    计算group auc。

    Args:
    -----------
    test_features : Dict[str, Any]
        测试特征字典，包含用户ID。
    test_labels : Union[np.ndarray, Dict[str, np.ndarray]]
        测试标签，可以是数组或字典，包含任务名称。
    predictions : np.ndarray
        模型预测结果。
    user_id_key : str, default='user_id'
        测试特征字典中用户ID的键名。

    Returns:
    --------
    Tuple[float, int]:
        - gauc_score: 平均AUC 所有有效用户
        - valid_users: 可计算AUC的用户数量
    """
    # 获取用户ID
    if user_id_key in test_features:
        user_ids = test_features[user_id_key]
    else:
        # 回退: 尝试在特征中找到用户ID列
        user_id_candidates = [k for k in test_features.keys() if "user" in k.lower()]
        if user_id_candidates:
            user_ids = test_features[user_id_candidates[0]]
            print(
                f"Warning: '{user_id_key}' 没有找到，使用 '{user_id_candidates[0]}' 进行gAUC计算"
            )
        else:
            print("Warning: 没有找到用户ID，返回AUC作为gAUC")
            global_auc = roc_auc_score(test_labels, predictions.flatten())
            return global_auc, len(test_labels)

    # 处理不同的标签格式
    if isinstance(test_labels, dict):
        task_name = list(test_labels.keys())[0]
        labels_array = test_labels[task_name]
    else:
        labels_array = test_labels

    # 按用户分组并计算每个用户的AUC
    user_aucs = []
    valid_users = 0

    # 转换为DataFrame进行更容易的分组
    df = pd.DataFrame(
        {
            "user_id": user_ids,
            "label": labels_array,
            "prediction": predictions.flatten(),
        }
    )

    for user_id, group in df.groupby("user_id"):
        # 跳过只有一种标签的用户（无法计算AUC）
        if len(group["label"].unique()) < 2:
            continue

        try:
            user_auc = roc_auc_score(group["label"], group["prediction"])
            user_aucs.append(user_auc)
            valid_users += 1
        except ValueError:
            # 跳过无法计算AUC的用户
            continue

    if len(user_aucs) == 0:
        print("Warning: 没有可计算AUC的用户")
        return 0.0, 0

    gauc_score = np.mean(user_aucs)
    return gauc_score, valid_users
