"""Agent 工具集合。

当前包含：
- web_search：Tavily 联网搜索工具（检索解题方法 / 知识点）

收藏相关工具（add_favorite / list_favorites / delete_favorite / clear_favorites）
在 app/agents/favorite_tools.py 中实现，并在 get_agent_tools() 里统一注册。
"""

from langchain_core.runnables import RunnableConfig
from langchain_core.tools import tool
from tavily import TavilyClient

from app.agents.favorite_tools import (
    add_favorite,
    clear_favorites,
    delete_favorite,
    list_favorites,
)
from app.common.config import TAVILY_API_KEY, WEB_SEARCH_MAX_RESULTS
from app.common.logger import logger

# Tavily 客户端（未配置 API Key 时不实例化，调用工具时给出友好提示）
_tavily_client = TavilyClient(api_key=TAVILY_API_KEY) if TAVILY_API_KEY else None


@tool
def web_search(query: str, config: RunnableConfig) -> str:
    """联网搜索解题方法、相关知识点或同类例题。

    当需要检索某类题目的解题思路、公式定理、题型方法时调用本工具。
    参数 query 应为简洁的搜索关键词或问句，例如「一元二次方程 因式分解 解题方法」。
    """
    if _tavily_client is None:
        logger.warning("[web_search] 未配置 TAVILY_API_KEY，无法联网搜索")
        return "联网搜索服务未配置（缺少 TAVILY_API_KEY），请基于已有知识作答并说明未能联网检索。"

    try:
        response = _tavily_client.search(
            query=query,
            max_results=WEB_SEARCH_MAX_RESULTS,
            search_depth="basic",
        )
    except Exception as exc:  # noqa: BLE001
        logger.exception("[web_search] 搜索失败: %s", exc)
        return f"联网搜索失败：{exc}"

    results = response.get("results", []) if isinstance(response, dict) else []
    logger.info("[web_search] query=%r, hits=%d", query, len(results))
    for index, item in enumerate(results, 1):
        logger.info(
            "[web_search] #%d title=%r url=%r",
            index,
            (item.get("title") or "").strip(),
            item.get("url") or "",
        )

    # 把命中的参考资料记录到本轮上下文，供流式输出结束时在「参考来源」中引用
    turn_state = ((config or {}).get("configurable", {}) or {}).get("turn_state")
    if isinstance(turn_state, dict) and results:
        references = turn_state.setdefault("references", [])
        for item in results:
            url = (item.get("url") or "").strip()
            if not url:
                continue
            if all(ref.get("url") != url for ref in references):
                references.append(
                    {
                        "title": (item.get("title") or url).strip(),
                        "url": url,
                    }
                )

    if not results:
        return f"未搜索到与「{query}」相关的结果。"

    lines: list[str] = []
    for index, item in enumerate(results, 1):
        title = (item.get("title") or "").strip()
        url = item.get("url") or ""
        snippet = " ".join((item.get("content") or "").split())
        if len(snippet) > 500:
            snippet = snippet[:500] + "..."
        lines.append(f"[{index}] {title}\n链接：{url}\n摘要：{snippet}")
    return "\n\n".join(lines)


def get_agent_tools() -> list:
    """返回挂载到 create_agent 的全部工具。"""
    return [web_search, add_favorite, list_favorites, delete_favorite, clear_favorites]
