"""收藏数据访问层：所有操作都带 user_id 条件，严格按用户隔离。

表结构见 app/db/database.py 的 favorites：
id / user_id / question / answer / image_url / thread_id / created_at
"""

from typing import Any

from app.db.database import db_session, utc_now_iso


def add_favorite(
    user_id: int,
    question: str,
    answer: str,
    image_url: str | None = None,
    thread_id: str | None = None,
) -> dict[str, Any]:
    """新增一条收藏，返回完整记录。"""
    created_at = utc_now_iso()
    with db_session() as conn:
        cursor = conn.execute(
            """INSERT INTO favorites (user_id, question, answer, image_url, thread_id, created_at)
               VALUES (?, ?, ?, ?, ?, ?)""",
            (user_id, question, answer, image_url or None, thread_id or None, created_at),
        )
        favorite_id = int(cursor.lastrowid)
    return {
        "id": favorite_id,
        "user_id": user_id,
        "question": question,
        "answer": answer,
        "image_url": image_url or None,
        "thread_id": thread_id or None,
        "created_at": created_at,
    }


def list_favorites(user_id: int) -> list[dict[str, Any]]:
    """查看当前用户的收藏列表（最新的排在最前面）。"""
    with db_session() as conn:
        rows = conn.execute(
            """SELECT id, user_id, question, answer, image_url, thread_id, created_at
               FROM favorites
               WHERE user_id = ?
               ORDER BY id DESC""",
            (user_id,),
        ).fetchall()
    return [dict(row) for row in rows]


def get_favorite(user_id: int, favorite_id: int) -> dict[str, Any] | None:
    """按 id 查询当前用户的某条收藏。"""
    with db_session() as conn:
        row = conn.execute(
            "SELECT * FROM favorites WHERE id = ? AND user_id = ?",
            (favorite_id, user_id),
        ).fetchone()
    return dict(row) if row else None


def delete_favorite(user_id: int, favorite_id: int) -> dict[str, Any] | None:
    """删除当前用户的指定收藏；不存在或不属于该用户返回 None。"""
    with db_session() as conn:
        row = conn.execute(
            "SELECT * FROM favorites WHERE id = ? AND user_id = ?",
            (favorite_id, user_id),
        ).fetchone()
        if row is None:
            return None
        conn.execute(
            "DELETE FROM favorites WHERE id = ? AND user_id = ?",
            (favorite_id, user_id),
        )
    return dict(row)


def delete_favorites_by_keyword(user_id: int, keyword: str) -> list[dict[str, Any]]:
    """按题干/解析关键词删除当前用户匹配的收藏，返回被删除的记录列表。"""
    pattern = f"%{keyword}%"
    with db_session() as conn:
        rows = conn.execute(
            """SELECT * FROM favorites
               WHERE user_id = ? AND (question LIKE ? OR answer LIKE ?)
               ORDER BY id DESC""",
            (user_id, pattern, pattern),
        ).fetchall()
        if not rows:
            return []
        ids = [row["id"] for row in rows]
        placeholders = ",".join("?" for _ in ids)
        conn.execute(
            f"DELETE FROM favorites WHERE user_id = ? AND id IN ({placeholders})",
            [user_id, *ids],
        )
    return [dict(row) for row in rows]


def delete_latest_favorite(user_id: int) -> dict[str, Any] | None:
    """删除当前用户最近添加的一条收藏。"""
    with db_session() as conn:
        row = conn.execute(
            "SELECT * FROM favorites WHERE user_id = ? ORDER BY id DESC LIMIT 1",
            (user_id,),
        ).fetchone()
        if row is None:
            return None
        conn.execute(
            "DELETE FROM favorites WHERE id = ? AND user_id = ?",
            (row["id"], user_id),
        )
    return dict(row)


def clear_favorites(user_id: int) -> int:
    """清空当前用户的全部收藏，返回删除条数。"""
    with db_session() as conn:
        cursor = conn.execute(
            "DELETE FROM favorites WHERE user_id = ?", (user_id,)
        )
        return int(cursor.rowcount or 0)
