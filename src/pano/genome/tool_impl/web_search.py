"""Web search tool — uses DuckDuckGo for zero-config internet search."""

from __future__ import annotations

import warnings

from pano.genome.tool_impl.base import ToolResult


def _search(query: str, max_results: int) -> list[dict]:
    """Run DuckDuckGo text search. Separated for testability."""
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        from duckduckgo_search import DDGS

        return DDGS().text(query, max_results=max_results)


async def web_search_tool(
    query: str,
    *,
    max_results: int = 5,
) -> ToolResult:
    """Search the internet via DuckDuckGo. Returns titles + snippets + URLs."""
    try:
        results = _search(query, max_results)
    except ImportError:
        return ToolResult(
            success=False, output="", error="duckduckgo-search 未安装"
        )
    except Exception as e:
        return ToolResult(
            success=False, output="", error=f"搜索失败: {e}"
        )

    if not results:
        return ToolResult(success=True, output="未找到相关结果。")

    lines: list[str] = []
    for i, r in enumerate(results, 1):
        title = r.get("title", "")
        body = r.get("body", "")
        href = r.get("href", "")
        lines.append(f"{i}. {title}\n   {body}\n   {href}")

    return ToolResult(success=True, output="\n\n".join(lines))
