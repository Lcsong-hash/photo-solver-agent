from typing import Any, List, Literal, Optional

from pydantic import BaseModel, Field

# --- 数据模型 ---


class ChatRequest(BaseModel):
    """POST /api/v1/chat/stream 请求体"""

    message: str = Field(default="", description="用户问题或指令")
    image_url: Optional[str] = Field(default=None, description="题目图片地址（OSS 公网地址）")
    thread_id: str = Field(description="当前对话线索 id（前端生成的 UUID）")


# ---------- 认证 ----------


class RegisterRequest(BaseModel):
    username: str = Field(description="用户名，3~20 位")
    password: str = Field(description="密码，6~32 位")


class LoginRequest(BaseModel):
    username: str = Field(description="用户名")
    password: str = Field(description="密码")


class UserInfo(BaseModel):
    id: int
    username: str


class UserOut(UserInfo):
    created_at: str


class LoginResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: UserInfo


# ---------- 对话历史 ----------


class ChatMessage(BaseModel):
    """一条历史消息，role 为 user / assistant"""

    id: int
    role: Literal["user", "assistant"]
    content: Any
    image_url: Optional[str] = None
    created_at: str


class MessagesResponse(BaseModel):
    """GET /api/v1/chat/messages 响应体"""

    messages: List[ChatMessage] = Field(default_factory=list)


class ClearResult(BaseModel):
    """DELETE /api/v1/chat/messages 响应体"""

    ok: bool = True
    deleted: int = 0


# 兼容旧骨架里的命名
ClearResponse = ClearResult


# ---------- 收藏 ----------


class FavoriteOut(BaseModel):
    """一条收藏记录"""

    id: int
    user_id: int
    question: str
    answer: str
    image_url: Optional[str] = None
    thread_id: Optional[str] = None
    created_at: str


class FavoriteListResponse(BaseModel):
    """GET /api/v1/favorites 响应体"""

    favorites: List[FavoriteOut] = Field(default_factory=list)
    total: int = 0


class FavoriteDeleteResult(BaseModel):
    """DELETE /api/v1/favorites[/{id}] 响应体"""

    ok: bool = True
    deleted: int = 0
