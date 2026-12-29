from typing import Optional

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
