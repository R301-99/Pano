"""Web search tool — uses ddgs (DuckDuckGo) for zero-config internet search.

Supports intelligent fallback: when initial search returns empty results,
automatically simplifies the query and retries once.
"""

from __future__ import annotations

import re

from pano.genome.tool_impl.base import ToolResult

# English stopwords to remove during query simplification
_STOPWORDS = frozenset([
    "the", "a", "an", "in", "on", "at", "for", "of", "to", "and", "or",
    "but", "is", "are", "was", "were", "be", "been", "being",
    "have", "has", "had", "do", "does", "did", "will", "would",
    "could", "should", "may", "might", "must", "shall", "can",
])


def _search_once(query: str, max_results: int) -> list[dict]:
    """Execute a single DuckDuckGo search attempt."""
    from ddgs import DDGS

    return DDGS().text(query, max_results=max_results)


def _simplify_query(query: str) -> str:
    """Simplify a search query by removing common English stopwords.

    Strategy:
    - Remove English stopwords while preserving CJK characters and numbers
    - Collapse multiple spaces into single spaces
    - Strip leading/trailing whitespace
    """
    tokens = re.findall(r"[A-Za-z]+|[0-9]+|[\u4e00-\u9fff]+|[^ \w]", query)
    filtered = [t for t in tokens if t.lower() not in _STOPWORDS]
    result_parts = [t.strip() for t in filtered if t.strip()]
    simplified = " ".join(result_parts).strip()
    return simplified if simplified else query


def _search(query: str, max_results: int) -> list[dict]:
    """Run DuckDuckGo text search with intelligent fallback on empty results.

    If initial search returns no results and query is sufficiently long,
    automatically simplifies the query by removing stopwords and retries once.
    """
    # Try original query first
    results = _search_once(query, max_results)
    
    # Fallback: simplify and retry only if first attempt returned empty
    if not results and len(query.strip()) > 3:
        simplified = _simplify_query(query)
        if simplified != query:
            results = _search_once(simplified, max_results)

    return results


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
            success=False, output="", 
            error=(
                "ddgs 未安装。请运行 pip install ddgs 安装。\n"
                "或者检查网络环境是否能访问 DuckDuckGo API。"
            )
        )
    except Exception as e:
        return ToolResult(
            success=False, output="", error=f"搜索失败：{e}"
        )

    if not results:
        # Provide actionable guidance for empty results
        suggestions = []
        query_stripped = query.strip()
        if len(query_stripped) > 30:
            suggestions.append('查询较长，尝试简化关键词（如去掉"最新"、"2024"等修饰词）')
        if any(c in query for c in "？?"):
            suggestions.append("避免使用问号等标点符号")
        if len(set(query)) < len(query) * 0.3:
            suggestions.append("输入可能重复过多，请精简内容")
        
        guidance = (
            "\n\n💡 搜索建议：" + 
            ("\n• ".join(suggestions) if suggestions else "尝试更简短或通用的关键词")
        )
        return ToolResult(
            success=True, 
            output=f"未找到相关结果。{guidance}"
        )

    # Deduplicate by (title, url) to avoid duplicates after fallback
    seen = set()
    unique_results: list[dict] = []
    for r in results:
        key = (r.get("title", ""), r.get("href", ""))
        if key not in seen:
            seen.add(key)
            unique_results.append(r)

    lines: list[str] = []
    for i, r in enumerate(unique_results, 1):
        title = r.get("title", "")
        body = r.get("body", "")
        href = r.get("href", "")
        lines.append(f"{i}. {title}\n   {body}\n   {href}")

    return ToolResult(success=True, output="\n\n".join(lines))
