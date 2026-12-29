"""认证接口：注册 / 登录 / 获取当前用户信息。

- POST /api/v1/auth/register  注册（201）
- POST /api/v1/auth/login     登录，返回 JWT（200）
- GET  /api/v1/auth/me        获取当前登录用户（需要 Bearer Token）
"""

import sqlite3

from fastapi import APIRouter, Depends, HTTPException

from app.api.deps import get_current_user
from app.common.security import create_access_token, hash_password, verify_password
from app.db.database import db_session, utc_now_iso
from app.models.schemas import (
    LoginRequest,
    LoginResponse,
    RegisterRequest,
    UserInfo,
    UserOut,
)

router = APIRouter(prefix="/auth", tags=["认证"])


@router.post("/register", response_model=UserOut, status_code=201)
def register(payload: RegisterRequest):
    """用户注册：用户名 3~20 位，密码 6~32 位，密码只存哈希。"""
    username = (payload.username or "").strip()
    password = payload.password or ""

    if not (3 <= len(username) <= 20):
        raise HTTPException(status_code=400, detail="用户名长度需在 3 到 20 位之间")
    if any(ch.isspace() for ch in username):
        raise HTTPException(status_code=400, detail="用户名不能包含空白字符")
    if not (6 <= len(password) <= 32):
        raise HTTPException(status_code=400, detail="密码长度需在 6 到 32 位之间")

    created_at = utc_now_iso()
    with db_session() as conn:
        exists = conn.execute(
            "SELECT 1 FROM users WHERE username = ?", (username,)
        ).fetchone()
        if exists:
            raise HTTPException(status_code=409, detail="用户名已存在")
        try:
            cursor = conn.execute(
                "INSERT INTO users (username, password_hash, created_at) VALUES (?, ?, ?)",
                (username, hash_password(password), created_at),
            )
        except sqlite3.IntegrityError:
            raise HTTPException(status_code=409, detail="用户名已存在")
        user_id = cursor.lastrowid

    return UserOut(id=user_id, username=username, created_at=created_at)


@router.post("/login", response_model=LoginResponse)
def login(payload: LoginRequest):
    """用户登录：校验通过后签发 JWT（payload 含 sub / exp）。"""
    username = (payload.username or "").strip()
    password = payload.password or ""

    with db_session() as conn:
        row = conn.execute(
            "SELECT id, username, password_hash FROM users WHERE username = ?",
            (username,),
        ).fetchone()

    if row is None or not verify_password(password, row["password_hash"]):
        raise HTTPException(status_code=401, detail="用户名或密码错误")

    return LoginResponse(
        access_token=create_access_token(row["id"]),
        token_type="bearer",
        user=UserInfo(id=row["id"], username=row["username"]),
    )


@router.get("/me", response_model=UserInfo)
def get_me(user: dict = Depends(get_current_user)):
    """获取当前登录用户信息（前端在顶部展示用户名）。"""
    return UserInfo(id=user["id"], username=user["username"])
