"""FastAPI 依赖：从 Authorization: Bearer <token> 中解析当前登录用户。

解析失败（缺失 / 格式错误 / 签名不对 / 已过期 / 用户不存在）统一抛 401，
响应体为 {"detail": "未登录或登录已过期"}，与前端接口约定一致。
"""

from fastapi import Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from app.common.security import decode_access_token
from app.db.database import db_session

# auto_error=False：自己控制 401 文案（默认 HTTPBearer 缺 Token 时返回 403）
bearer_scheme = HTTPBearer(auto_error=False)

UNAUTHORIZED_DETAIL = "未登录或登录已过期"


def _unauthorized() -> HTTPException:
    return HTTPException(
        status_code=401,
        detail=UNAUTHORIZED_DETAIL,
        headers={"WWW-Authenticate": "Bearer"},
    )


def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
) -> dict:
    """校验 JWT 并返回当前用户 {"id", "username", "created_at"}。"""
    if (
        credentials is None
        or (credentials.scheme or "").lower() != "bearer"
        or not credentials.credentials
    ):
        raise _unauthorized()

    try:
        payload = decode_access_token(credentials.credentials)
        user_id = int(payload.get("sub"))
    except Exception:  # noqa: BLE001 - 任何解析失败都按未登录处理
        raise _unauthorized()

    with db_session() as conn:
        row = conn.execute(
            "SELECT id, username, created_at FROM users WHERE id = ?",
            (user_id,),
        ).fetchone()
    if row is None:
        raise _unauthorized()
    return dict(row)
