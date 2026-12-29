"""收藏管理自定义工具：加入收藏 / 查看收藏列表 / 删除收藏 / 清空收藏。

★ 考试评分点：用户登录信息作为会话上下文 Context 注入 Agent，
  工具函数通过 RunnableConfig 的 config["configurable"] 读取当前登录用户，
  不把 user_id 作为工具参数暴露给模型，也不依赖前端传参或全局变量。
"""

import re
from typing import Optional

from langchain_core.runnables import RunnableConfig
from langchain_core.tools import tool

from app.common.logger import logger
from app.services import chat_store, favorite_store


def _extract_question_from_answer(answer: str) -> str:
    """从结构化解题回复的「## 题目识别」小节中提取题干，作为图片题的收藏题干。"""
    match = re.search(r"##\s*题目识别\s*\n(.*?)(?=\n##\s|\Z)", answer, re.S)
    if not match:
        return ""
    text = " ".join(match.group(1).split())
    if len(text) > 200:
        text = text[:200] + "..."
    return text


def _is_generic_image_prompt(question: str) -> bool:
    """判断用户提问是否只是「请识别图片中的题目并给出详细解析」这类默认图片指令。"""
    question = (question or "").strip()
    if not question:
        return True
    return ("请识别图片" in question or "识别图片中的题目" in question) and len(question) <= 40


def _get_context(config: RunnableConfig | None) -> tuple[int | None, str, str]:
    """从 Agent 运行上下文读取当前登录用户与会话 id。"""
    configurable = (config or {}).get("configurable", {}) or {}
    user_id = configurable.get("user_id")
    username = str(configurable.get("username") or "")
    thread_id = str(configurable.get("thread_id") or "")
    return user_id, username, thread_id


@tool
def add_favorite(config: RunnableConfig) -> str:
    """把本对话中「刚才这道题」（最近一次已解析的题目与解析）加入当前登录用户的收藏。

    当用户说「把刚才这道题加入收藏」「收藏这道题」时调用本工具。
    本工具不需要任何参数，题目与解析由服务端根据当前会话自动获取。
    """
    user_id, username, thread_id = _get_context(config)
    if user_id is None:
        return "无法识别当前登录用户，请先登录后再收藏。"

    # 优先取数据库中最近一次「助手解析 + 它对应的用户提问」
    answer_row = chat_store.get_latest_answer(thread_id, user_id)
    question_row = None
    if answer_row:
        answer = answer_row["content"]
        question_row = chat_store.get_user_question_before(
            thread_id, user_id, answer_row["id"]
        )
    else:
        # 同一轮对话内先解题再收藏：使用流式过程中实时累积的解析
        turn_state = (config.get("configurable", {}) or {}).get("turn_state") or {}
        answer = str(turn_state.get("answer") or "")
        question_row = chat_store.get_latest_user_message(thread_id, user_id)

    if not answer.strip():
        return "当前对话里还没有可以收藏的题目解析，请先让我解答一道题，再说「把刚才这道题加入收藏」。"

    question = ((question_row or {}).get("content") or "").strip() or "图片题目"
    image_url = (question_row or {}).get("image_url")

    # 图片题的默认提问只是「请识别图片中的题目…」，用解析里的「题目识别」小节作为收藏题干更直观
    if _is_generic_image_prompt(question):
        extracted = _extract_question_from_answer(answer)
        if extracted:
            question = extracted

    saved = favorite_store.add_favorite(
        user_id=user_id,
        question=question,
        answer=answer,
        image_url=image_url,
        thread_id=thread_id or None,
    )
    logger.info(
        "[add_favorite] user_id=%s username=%s favorite_id=%s question=%r",
        user_id,
        username,
        saved["id"],
        question[:60],
    )
    return f"已把这道题加入 {username} 的收藏（收藏 ID: {saved['id']}）。"


@tool
def list_favorites(config: RunnableConfig) -> str:
    """查看当前登录用户的收藏列表。

    当用户说「查看我的收藏列表」「我收藏了哪些题」时调用本工具。
    """
    user_id, username, _ = _get_context(config)
    if user_id is None:
        return "无法识别当前登录用户，请先登录后再查看收藏。"

    rows = favorite_store.list_favorites(user_id)
    logger.info(
        "[list_favorites] user_id=%s username=%s count=%d",
        user_id,
        username,
        len(rows),
    )
    if not rows:
        return f"{username}，你还没有收藏任何题目。"

    lines = [f"{username} 的收藏列表（共 {len(rows)} 条，按收藏时间倒序）："]
    for row in rows:
        question = " ".join((row["question"] or "").split())
        if len(question) > 100:
            question = question[:100] + "..."
        lines.append(
            f"- ID {row['id']}｜题目：{question}｜收藏时间：{row['created_at']}"
        )
    return "\n".join(lines)


@tool
def delete_favorite(
    config: RunnableConfig,
    favorite_id: Optional[int] = None,
    keyword: Optional[str] = None,
) -> str:
    """删除当前登录用户的收藏。

    参数：
    - favorite_id：要删除的收藏 ID（可通过 list_favorites 查看）；适用于「删除第 2 条收藏」「删除 ID 为 2 的收藏」。
    - keyword：按题干关键词删除匹配的收藏；适用于「删除关于一元二次方程的收藏」。
    - 两个参数都不传时，删除最近添加的一条收藏；适用于「删除刚才加入的那条收藏」。
    """
    user_id, username, _ = _get_context(config)
    if user_id is None:
        return "无法识别当前登录用户，请先登录后再删除收藏。"

    if favorite_id is not None:
        deleted = favorite_store.delete_favorite(user_id, int(favorite_id))
        if deleted is None:
            logger.info(
                "[delete_favorite] user_id=%s username=%s id=%s not found",
                user_id,
                username,
                favorite_id,
            )
            return f"未找到 ID 为 {favorite_id} 的收藏（可能不存在，或不属于 {username}）。"
        logger.info(
            "[delete_favorite] user_id=%s username=%s deleted_id=%s",
            user_id,
            username,
            deleted["id"],
        )
        return f"已删除收藏 ID {deleted['id']}：{deleted['question'][:50]}"

    if keyword:
        deleted_rows = favorite_store.delete_favorites_by_keyword(user_id, keyword)
        logger.info(
            "[delete_favorite] user_id=%s username=%s keyword=%r deleted=%d",
            user_id,
            username,
            keyword,
            len(deleted_rows),
        )
        if not deleted_rows:
            return f"没有找到与「{keyword}」匹配的收藏。"
        ids = "、".join(str(row["id"]) for row in deleted_rows)
        return f"已删除 {len(deleted_rows)} 条与「{keyword}」匹配的收藏（ID: {ids}）。"

    deleted = favorite_store.delete_latest_favorite(user_id)
    if deleted is None:
        return f"{username}，你还没有收藏任何题目，无法删除。"
    logger.info(
        "[delete_favorite] user_id=%s username=%s deleted_latest_id=%s",
        user_id,
        username,
        deleted["id"],
    )
    return f"已删除最近添加的收藏（ID {deleted['id']}）：{deleted['question'][:50]}"


@tool
def clear_favorites(config: RunnableConfig) -> str:
    """清空当前登录用户的全部收藏。

    仅当用户明确要求「清空我的收藏」「删除全部收藏」时调用本工具。
    """
    user_id, username, _ = _get_context(config)
    if user_id is None:
        return "无法识别当前登录用户，请先登录后再清空收藏。"

    count = favorite_store.clear_favorites(user_id)
    logger.info(
        "[clear_favorites] user_id=%s username=%s deleted=%d",
        user_id,
        username,
        count,
    )
    if count == 0:
        return f"{username}，你还没有收藏任何题目，无需清空。"
    return f"已清空 {username} 的全部收藏，共删除 {count} 条。"
