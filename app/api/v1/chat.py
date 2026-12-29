"""对话相关接口：流式解题 / 历史消息 / 清空历史消息。

- POST   /api/v1/chat/stream    流式解题（纯文本 chunk 流，text/event-stream）
- GET    /api/v1/chat/messages  获取当前用户在该 thread_id 下的历史消息
- DELETE /api/v1/chat/messages  清空当前用户在该 thread_id 下的历史消息（含 Agent 记忆）

所有接口都必须携带 Authorization: Bearer <token>，数据按 user_id 隔离。
"""

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import StreamingResponse

from app.agents.photo_solver import DEFAULT_IMAGE_PROMPT, clear_thread_memory, stream_chat
from app.api.deps import get_current_user
from app.common.logger import logger
from app.models.schemas import ChatRequest, ClearResponse, ClearResult, MessagesResponse
from app.services import chat_store

router = APIRouter(tags=["对话"])


def _check_thread_access(thread_id: str, user_id: int, create: bool = False) -> None:
    """校验 thread_id 是否属于当前用户；不属于抛 404，避免用户 A 访问用户 B 的会话。"""
    if create:
        ok = chat_store.ensure_thread_owner(thread_id, user_id)
    else:
        owner = chat_store.get_thread_owner(thread_id)
        ok = owner is None or owner == user_id
    if not ok:
        raise HTTPException(status_code=404, detail="会话不存在或无权访问")


@router.post("/chat/stream")
async def chat_endpoint(request: ChatRequest, user: dict = Depends(get_current_user)):
    """流式对话：上传题目图片或输入文字，Agent 识别题干 → 联网搜索 → 结构化解析。"""
    thread_id = (request.thread_id or "").strip()
    if not thread_id:
        raise HTTPException(status_code=400, detail="thread_id 不能为空")

    message = (request.message or "").strip()
    image_url = (request.image_url or "").strip() or None
    if not message and not image_url:
        raise HTTPException(status_code=400, detail="请输入题目文字或上传题目图片")
    if not message:
        message = DEFAULT_IMAGE_PROMPT

    # 校验会话归属（首次使用自动登记到当前用户）
    _check_thread_access(thread_id, user["id"], create=True)

    # 先保存用户消息（含图片地址），保证刷新页面后历史里仍带图片
    chat_store.add_message(thread_id, user["id"], "user", message, image_url)

    # 同步生成器交给 StreamingResponse，在线程池中迭代，逐段 flush 纯文本
    return StreamingResponse(
        stream_chat(message, image_url, thread_id, user),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "X-Accel-Buffering": "no",
            "Connection": "keep-alive",
        },
    )


@router.get("/chat/messages", response_model=MessagesResponse)
async def get_chat_messages(thread_id: str, user: dict = Depends(get_current_user)):
    """获取当前对话的历史消息（按 user_id 隔离）。"""
    thread_id = (thread_id or "").strip()
    if not thread_id:
        raise HTTPException(status_code=400, detail="thread_id 不能为空")

    _check_thread_access(thread_id, user["id"])
    messages = chat_store.get_history(thread_id, user["id"])
    return MessagesResponse(messages=messages)


@router.delete("/chat/messages", response_model=ClearResult)
async def clear_chat_messages(thread_id: str, user: dict = Depends(get_current_user)):
    """清空当前对话的历史消息与 Agent 记忆。"""
    thread_id = (thread_id or "").strip()
    if not thread_id:
        raise HTTPException(status_code=400, detail="thread_id 不能为空")

    _check_thread_access(thread_id, user["id"])
    deleted = chat_store.delete_messages(thread_id, user["id"])
    clear_thread_memory(thread_id)
    logger.info(
        "[chat] 用户 %s 清空历史 thread_id=%s，删除 %d 条消息",
        user["username"],
        thread_id,
        deleted,
    )
    return ClearResult(ok=True, deleted=deleted)
