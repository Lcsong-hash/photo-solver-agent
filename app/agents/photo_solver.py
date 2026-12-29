"""拍照识题核心 Agent（参照课堂「AI 私厨」案例的 create_agent 写法）。

职责：
1. 组装 Agent：多模态模型（DashScope Qwen）+ 工具（联网搜索 / 收藏管理）+ SqliteSaver 持久化记忆 + 系统提示词
2. 对外提供业务方法：
   - stream_chat：多模态流式解题（同步生成器，逐个 yield 文本片段）
   - clear_thread_memory：清空某个 thread_id 的 checkpointer 记忆

登录用户信息通过 config["configurable"] 注入（user_id / username / thread_id），
收藏工具在函数内部用 RunnableConfig 读取，不依赖前端传参或全局变量。
"""

import sqlite3
import threading
import uuid
from typing import Any, Iterator

from langchain.agents import create_agent
from langchain.chat_models import init_chat_model
from langchain_core.messages import AIMessageChunk, HumanMessage
from langgraph.checkpoint.sqlite import SqliteSaver

from app.agents.prompts import SYSTEM_PROMPT
from app.agents.tools import get_agent_tools
from app.common.config import (
    DASHSCOPE_API_KEY,
    DASHSCOPE_BASE_URL,
    DATABASE_PATH,
    MODEL_NAME,
)
from app.common.logger import logger
from app.services import chat_store

DEFAULT_IMAGE_PROMPT = "请识别图片中的题目并给出详细解析"

# ---------------------------------------------------------------------------
# 1. 多模态模型（通过 OpenAI 兼容协议接入阿里百炼 DashScope）
# ---------------------------------------------------------------------------
model = init_chat_model(
    model=MODEL_NAME,
    model_provider="openai",
    base_url=DASHSCOPE_BASE_URL,
    api_key=DASHSCOPE_API_KEY,
    # 较低温度：数学推导更稳定，避免长步骤中陷入重复循环，也能更稳定地触发工具调用
    temperature=0.2,
)

# ---------------------------------------------------------------------------
# 2. checkpointer：SqliteSaver 把对话记忆持久化到 SQLite（重启不丢）
# ---------------------------------------------------------------------------
_checkpoint_lock = threading.RLock()
_checkpoint_conn = sqlite3.connect(
    str(DATABASE_PATH), timeout=30, check_same_thread=False
)
checkpointer = SqliteSaver(_checkpoint_conn)
checkpointer.setup()  # 自动创建 checkpoints / writes / blobs 表

# ---------------------------------------------------------------------------
# 3. 创建 Agent
# ---------------------------------------------------------------------------
agent = create_agent(
    model=model,
    tools=get_agent_tools(),
    checkpointer=checkpointer,
    system_prompt=SYSTEM_PROMPT,
)


# ---------------------------------------------------------------------------
# 内部工具函数
# ---------------------------------------------------------------------------
def _chunk_text(chunk: Any) -> str:
    """从 AIMessageChunk 中取出纯文本（兼容 content 为 str 或 content blocks 列表）。"""
    content = getattr(chunk, "content", "")
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        parts: list[str] = []
        for block in content:
            if isinstance(block, str):
                parts.append(block)
            elif isinstance(block, dict):
                if block.get("type") in ("text", "text_delta") and block.get("text"):
                    parts.append(str(block["text"]))
        return "".join(parts)
    return ""


def _build_reference_suffix(answer_text: str, references: list[dict[str, str]]) -> str:
    """根据 web_search 命中的结果生成 Markdown 参考来源列表。"""
    lines: list[str] = []
    if "参考来源" in answer_text:
        lines.append("\n\n**本次联网检索到的参考资料：**\n\n")
    else:
        lines.append("\n\n## 参考来源\n\n")
    for index, ref in enumerate(references[:5], 1):
        title = (ref.get("title") or ref.get("url") or "").replace("[", "(").replace("]", ")")
        url = ref.get("url") or ""
        if url:
            lines.append(f"{index}. [{title}]({url})\n")
    return "".join(lines)


def _build_user_message(message: str, image_url: str | None) -> HumanMessage:
    """构造多模态用户消息：有图片时同时携带图片与文字。"""
    if image_url:
        return HumanMessage(
            content=[
                {"type": "image_url", "image_url": {"url": image_url}},
                {"type": "text", "text": message},
            ]
        )
    return HumanMessage(content=message)


# ---------------------------------------------------------------------------
# 对外业务方法
# ---------------------------------------------------------------------------
def stream_chat(
    message: str,
    image_url: str | None,
    thread_id: str,
    user: dict,
) -> Iterator[str]:
    """调用 Agent 流式解题，逐段 yield 纯文本（AI 私厨风格）。

    - user 来自 JWT 解析结果；其 id / username 写入 config["configurable"]，
      供工具函数通过 RunnableConfig 读取，实现「登录信息作为会话上下文」；
    - 生成结束后（含客户端中断）在 finally 中保存已生成的助手回复，保证历史可恢复。
    """
    message = (message or "").strip()
    image_url = (image_url or "").strip() or None
    if not message and not image_url:
        yield "请先输入题目文字，或者上传一张题目图片～"
        return
    if image_url and not message:
        message = DEFAULT_IMAGE_PROMPT

    logger.info(
        "[chat] user=%s(id=%s) thread_id=%s image=%s message=%s",
        user.get("username"),
        user.get("id"),
        thread_id,
        image_url or "无",
        message[:80],
    )

    # 本轮生成状态：流式过程中实时更新，收藏工具在同一轮内也能拿到当前解析；
    # references 由 web_search 工具写入，用于在回答末尾补全「参考来源」链接
    turn_state: dict[str, Any] = {"answer": "", "references": []}

    # ★ 登录用户信息注入 Agent 运行上下文（工具通过 config["configurable"] 读取）
    agent_config = {
        "configurable": {
            "thread_id": thread_id,
            "user_id": user["id"],
            "username": user["username"],
            "turn_state": turn_state,
        }
    }

    answer_parts: list[str] = []
    try:
        for chunk, _metadata in agent.stream(
            {"messages": [_build_user_message(message, image_url)]},
            config=agent_config,
            stream_mode="messages",
        ):
            if isinstance(chunk, AIMessageChunk):
                text = _chunk_text(chunk)
                if text:
                    answer_parts.append(text)
                    turn_state["answer"] = "".join(answer_parts)
                    yield text

        # 若模型没有把 web_search 命中的链接写进正文，由后端在结尾补全「参考来源」
        references = turn_state.get("references") or []
        answer_text = "".join(answer_parts)
        if references and not any(ref["url"] in answer_text for ref in references):
            suffix = _build_reference_suffix(answer_text, references)
            if suffix:
                answer_parts.append(suffix)
                turn_state["answer"] = "".join(answer_parts)
                yield suffix
    except GeneratorExit:
        # 用户点击「停止生成」：保存已生成的部分后原样抛出
        logger.info("[chat] 客户端中断生成 thread_id=%s", thread_id)
        raise
    except Exception as exc:  # noqa: BLE001
        logger.exception("[chat] 调用 Agent 失败: %s", exc)
        fallback = "解题服务暂时不可用，请稍后重试，或者换一种方式手动输入题目内容。"
        answer_parts.append(fallback)
        turn_state["answer"] = "".join(answer_parts)
        yield fallback
    finally:
        answer = "".join(answer_parts).strip()
        if answer:
            try:
                chat_store.add_message(thread_id, user["id"], "assistant", answer)
            except Exception as exc:  # noqa: BLE001
                logger.exception("[chat] 保存助手回复失败: %s", exc)


def clear_thread_memory(thread_id: str) -> None:
    """清空某个 thread_id 在 checkpointer 中的对话记忆。"""
    with _checkpoint_lock:
        try:
            if hasattr(checkpointer, "delete_thread"):
                checkpointer.delete_thread(thread_id)
                logger.info("[chat] 已清理 checkpointer 记忆 thread_id=%s", thread_id)
                return
        except Exception as exc:  # noqa: BLE001
            logger.warning("[chat] delete_thread 失败，改用 SQL 清理: %s", exc)

        # 兼容旧版本：直接清理 checkpointer 内部表
        with _checkpoint_conn:
            for table in ("checkpoints", "writes", "blobs"):
                try:
                    _checkpoint_conn.execute(
                        f"DELETE FROM {table} WHERE thread_id = ?", (thread_id,)
                    )
                except sqlite3.Error as exc:
                    logger.warning("[chat] 清理 %s 表失败: %s", table, exc)


def new_thread_id() -> str:
    """生成一个新的 thread_id（备用）。"""
    return str(uuid.uuid4())
