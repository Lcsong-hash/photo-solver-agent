"""收藏管理 REST 接口（后端扩展能力，便于验收「收藏列表、删除、清空后同步更新」）。

- GET    /api/v1/favorites          查看当前用户的收藏列表
- DELETE /api/v1/favorites/{id}     删除当前用户的一条收藏
- DELETE /api/v1/favorites          清空当前用户的全部收藏

所有接口都需要 JWT，收藏按 user_id 隔离（越权访问返回 404）。
"""

from fastapi import APIRouter, Depends, HTTPException

from app.api.deps import get_current_user
from app.common.logger import logger
from app.models.schemas import (
    FavoriteDeleteResult,
    FavoriteListResponse,
    FavoriteOut,
)
from app.services import favorite_store

router = APIRouter(tags=["收藏"])


@router.get("/favorites", response_model=FavoriteListResponse)
def get_favorites(user: dict = Depends(get_current_user)):
    """查看当前登录用户的收藏列表。"""
    rows = favorite_store.list_favorites(user["id"])
    return FavoriteListResponse(favorites=rows, total=len(rows))


@router.delete("/favorites/{favorite_id}", response_model=FavoriteDeleteResult)
def delete_favorite(favorite_id: int, user: dict = Depends(get_current_user)):
    """删除当前用户的一条收藏（不存在或不属于当前用户返回 404）。"""
    deleted = favorite_store.delete_favorite(user["id"], favorite_id)
    if deleted is None:
        raise HTTPException(status_code=404, detail="收藏不存在或无权访问")
    logger.info(
        "[favorites] 用户 %s 删除收藏 id=%s", user["username"], favorite_id
    )
    return FavoriteDeleteResult(ok=True, deleted=favorite_id)


@router.delete("/favorites", response_model=FavoriteDeleteResult)
def clear_favorites(user: dict = Depends(get_current_user)):
    """清空当前用户的全部收藏，返回删除条数。"""
    count = favorite_store.clear_favorites(user["id"])
    logger.info(
        "[favorites] 用户 %s 清空收藏，共删除 %d 条", user["username"], count
    )
    return FavoriteDeleteResult(ok=True, deleted=count)
