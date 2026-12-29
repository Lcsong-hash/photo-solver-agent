"""SQLite 数据库访问层：连接管理 + 建表。

四张业务表：
- users     用户表（密码只存哈希）
- threads   会话归属表（thread_id -> user_id，用于按用户隔离历史消息）
- messages  历史消息表（user / assistant，记录 image_url 与时间）
- favorites 收藏表（加入收藏 / 查看 / 删除 / 清空）

对话记忆另由 LangChain 的 SqliteSaver checkpointer 持久化在同一 SQLite 文件中。
"""

import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone

from app.common.config import DATABASE_PATH

# ---------- 建表 SQL ----------
SCHEMA = """
CREATE TABLE IF NOT EXISTS users (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    username      TEXT UNIQUE NOT NULL,
    password_hash TEXT NOT NULL,
    created_at    TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS threads (
    thread_id  TEXT PRIMARY KEY,
    user_id    INTEGER NOT NULL,
    created_at TEXT NOT NULL,
    FOREIGN KEY (user_id) REFERENCES users (id)
);

CREATE TABLE IF NOT EXISTS messages (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    thread_id  TEXT NOT NULL,
    user_id    INTEGER NOT NULL,
    role       TEXT NOT NULL CHECK (role IN ('user', 'assistant')),
    content    TEXT NOT NULL,
    image_url  TEXT,
    created_at TEXT NOT NULL,
    FOREIGN KEY (user_id) REFERENCES users (id)
);

CREATE INDEX IF NOT EXISTS idx_messages_thread_user
    ON messages (thread_id, user_id, id);

CREATE TABLE IF NOT EXISTS favorites (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id    INTEGER NOT NULL,
    question   TEXT NOT NULL,
    answer     TEXT NOT NULL,
    image_url  TEXT,
    thread_id  TEXT,
    created_at TEXT NOT NULL,
    FOREIGN KEY (user_id) REFERENCES users (id)
);

CREATE INDEX IF NOT EXISTS idx_favorites_user
    ON favorites (user_id, id);
"""


def utc_now_iso() -> str:
    """当前 UTC 时间，ISO 8601 字符串（如 2026-12-29T06:30:00Z）。"""
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def get_connection() -> sqlite3.Connection:
    """创建一个新的 SQLite 连接（每次操作独立连接，避免跨线程复用问题）。"""
    DATABASE_PATH.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(DATABASE_PATH), timeout=30, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


@contextmanager
def db_session():
    """数据库会话上下文：正常结束自动 commit，异常自动 rollback，最后关闭连接。"""
    conn = get_connection()
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def init_db() -> None:
    """初始化数据库：开启 WAL 模式并创建所有表（幂等，可重复调用）。"""
    DATABASE_PATH.parent.mkdir(parents=True, exist_ok=True)
    conn = get_connection()
    try:
        conn.execute("PRAGMA journal_mode = WAL")
        conn.executescript(SCHEMA)
        conn.commit()
    finally:
        conn.close()


def check_db_connection() -> bool:
    """健康检查：能执行 SELECT 1 即认为数据库可用。"""
    try:
        with get_connection() as conn:
            conn.execute("SELECT 1").fetchone()
        return True
    except sqlite3.Error:
        return False
