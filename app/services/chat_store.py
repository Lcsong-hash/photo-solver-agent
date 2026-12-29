"""对话存储服务：thread 归属 + 历史消息的读写与清空。

- threads 表记录 thread_id 属于哪个用户，用于按 user_id 隔离；
- messages 表保存前端需要展示的对话历史（含 image_url / created_at）；
- 清空历史时同时清理 LangChain checkpointer 的记忆（见 photo_solver.clear_thread_memory）。
"""

from typing import Any

from app.db.database import db_session, utc_now_iso


def get_thread_owner(thread_id: str) -> int | None:
    """查询 thread_id 的所属用户 id；不存在返回 None。"""
    with db_session() as conn:
        row = conn.execute(
            "SELECT user_id FROM threads WHERE thread_id = ?", (thread_id,)
        ).fetchone()
    return int(row["user_id"]) if row else None


def ensure_thread_owner(thread_id: str, user_id: int) -> bool:
    """确保 thread_id 属于 user_id。

    - 不存在则登记归属并返回 True；
    - 已存在且属于当前用户返回 True；
    - 已存在但属于其他用户返回 False（调用方返回 404，防止越权）。
    """
    with db_session() as conn:
        row = conn.execute(
            "SELECT user_id FROM threads WHERE thread_id = ?", (thread_id,)
        ).fetchone()
        if row is None:
            conn.execute(
                "INSERT OR IGNORE INTO threads (thread_id, user_id, created_at) VALUES (?, ?, ?)",
                (thread_id, user_id, utc_now_iso()),
            )
            row = conn.execute(
                "SELECT user_id FROM threads WHERE thread_id = ?", (thread_id,)
            ).fetchone()
    return row is not None and int(row["user_id"]) == int(user_id)


def add_message(
    thread_id: str,
    user_id: int,
    role: str,
    content: str,
    image_url: str | None = None,
) -> int:
    """写入一条历史消息，返回自增 id。"""
    created_at = utc_now_iso()
    with db_session() as conn:
        cursor = conn.execute(
            """INSERT INTO messages (thread_id, user_id, role, content, image_url, created_at)
               VALUES (?, ?, ?, ?, ?, ?)""",
            (thread_id, user_id, role, content, image_url or None, created_at),
        )
        return int(cursor.lastrowid)


def get_history(thread_id: str, user_id: int) -> list[dict[str, Any]]:
    """按时间顺序返回某个 thread 属于当前用户的全部消息。"""
    with db_session() as conn:
        rows = conn.execute(
            """SELECT id, role, content, image_url, created_at
               FROM messages
               WHERE thread_id = ? AND user_id = ?
               ORDER BY id ASC""",
            (thread_id, user_id),
        ).fetchall()
    return [
        {
            "id": row["id"],
            "role": row["role"],
            "content": row["content"],
            "image_url": row["image_url"],
            "created_at": row["created_at"],
        }
        for row in rows
    ]


def delete_messages(thread_id: str, user_id: int) -> int:
    """删除某个 thread 属于当前用户的全部消息，返回删除条数。"""
    with db_session() as conn:
        cursor = conn.execute(
            "DELETE FROM messages WHERE thread_id = ? AND user_id = ?",
            (thread_id, user_id),
        )
        return int(cursor.rowcount or 0)


def get_latest_answer(thread_id: str, user_id: int) -> dict[str, Any] | None:
    """取该会话最近一条「题目解析」回复（收藏工具用它作为题目解析）。

    优先认结构化解题回复（包含「题目识别」标题），避免把「已加入收藏」「收藏列表为空」
    这类管理类短回复误当成题目解析；确实没有结构化回复时再退回最近一条非空 assistant 消息。
    """
    with db_session() as conn:
        row = conn.execute(
            """SELECT id, content, created_at
               FROM messages
               WHERE thread_id = ? AND user_id = ? AND role = 'assistant'
                 AND TRIM(content) != '' AND content LIKE '%题目识别%'
               ORDER BY id DESC LIMIT 1""",
            (thread_id, user_id),
        ).fetchone()
        if row is None:
            row = conn.execute(
                """SELECT id, content, created_at
                   FROM messages
                   WHERE thread_id = ? AND user_id = ? AND role = 'assistant'
                     AND TRIM(content) != ''
                   ORDER BY id DESC LIMIT 1""",
                (thread_id, user_id),
            ).fetchone()
    return dict(row) if row else None


def get_user_question_before(
    thread_id: str, user_id: int, message_id: int
) -> dict[str, Any] | None:
    """取指定消息之前最近的一条 user 提问（收藏工具用它作为题干与图片地址）。"""
    with db_session() as conn:
        row = conn.execute(
            """SELECT id, content, image_url, created_at
               FROM messages
               WHERE thread_id = ? AND user_id = ? AND role = 'user' AND id < ?
               ORDER BY id DESC LIMIT 1""",
            (thread_id, user_id, message_id),
        ).fetchone()
    return dict(row) if row else None


def get_latest_user_message(thread_id: str, user_id: int) -> dict[str, Any] | None:
    """取该会话最近一条 user 消息（没有任何解析记录时的兜底题干）。"""
    with db_session() as conn:
        row = conn.execute(
            """SELECT id, content, image_url, created_at
               FROM messages
               WHERE thread_id = ? AND user_id = ? AND role = 'user'
               ORDER BY id DESC LIMIT 1""",
            (thread_id, user_id),
        ).fetchone()
    return dict(row) if row else None
