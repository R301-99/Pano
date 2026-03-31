"""Web search tool — uses DuckDuckGo for zero-config internet search."""

from __future__ import annotations

import re
from urllib.parse import urlparse

from pano.genome.tool_impl.base import ToolResult


def _search(query: str, max_results: int) -> list[dict]:
    """Run DuckDuckGo text search. Separated for testability."""
    from duckduckgo_search import DDGS

    return DDGS().text(query, max_results=max_results)


def _extract_domain(url: str) -> str:
    """Extract domain name from URL for quick source identification."""
    try:
        parsed = urlparse(url)
        return parsed.netloc or parsed.path.split("/")[0] if parsed.path else "unknown"
    except Exception:
        return "unknown"


def _truncate_snippet(text: str, max_length: int = 200) -> str:
    """Truncate text to max_length, cutting at word boundary."""
    if len(text) <= max_length:
        return text
    # Try to cut at a space after max_length
    cutoff = min(text.rfind(" ", max_length, max_length + 50), max_length + 50)
    if cutoff == -1:
        cutoff = max_length
    return text[:cutoff].rstrip() + "..."


async def web_search_tool(
    query: str,
    *,
    max_results: int = 5,
) -> ToolResult:
    """Search the internet via DuckDuckGo. Returns formatted results with markdown."""
    try:
        results = _search(query, max_results)
    except ImportError:
        return ToolResult(
            success=False, output="", error="duckduckgo-search 未安装"
        )
    except Exception as e:
        return ToolResult(
            success=False, output="", error=f"搜索失败：{e}"
        )

    if not results:
        return ToolResult(success=True, output="未找到相关结果。")

    # Header with search summary
    header = f"## 🔍 搜索结果：'{query}'\n\n"

    lines: list[str] = [header]
    for i, r in enumerate(results, 1):
        title = r.get("title", "").strip()
        body = r.get("body", "").strip()
        href = r.get("href", "").strip()

        # Extract and show domain
        domain = _extract_domain(href)

        # Truncate long snippets for readability
        truncated_body = _truncate_snippet(body)

        # Format with Markdown
        result_block = f"""### {i}. {title}
- 🌐 来源：`{domain}`
- 📝 摘要：{truncated_body}
- 🔗 [访问链接]({href})
"""
        lines.append(result_block)

    # Footer with result count
    footer = f"\n---\n*共找到 {len(results)} 条结果*"
    lines.append(footer)

    output = "\n".join(lines)
    return ToolResult(success=True, output=output)
