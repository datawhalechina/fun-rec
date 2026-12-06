"""数据集设定"""

from fastapi import APIRouter

from app.dataset import get_profile

router = APIRouter()


@router.get("/dataset", tags=["dataset"])
async def get_dataset_profile():
    """获取当前数据集的设定 - 前端据此决定首页各行、类型表和 IMDb 相关显示"""
    return get_profile()
