"""Web search tool — DuckDuckGo with graceful fallbacks and structured errors.

Strategy:
1. Unified _search API that tests can mock
2. Internal selection between ddgs library and direct HTTP fallback
3. Robust error handling with clear user-facing messages
"""

from __future__ import annotations

import re
import warnings

import httpx

from pano.genome.tool_impl.base import ToolResult


# Global httpx client for reuse
_http_client: httpx.AsyncClient | None = None


async def _get_http_client() -> httpx.AsyncClient:
    """Get or create a shared httpx.AsyncClient with timeout."""
    global _http_client
    if _http_client is None:
        _http_client = httpx.AsyncClient(timeout=httpx.Timeout(10.0))
    return _http_client


async def _search_ddgs_internal(query: str, max_results: int) -> list[dict] | None:
    """Internal implementation using ddgs library (preferred method)."""
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            from ddgs import DDGS

        ddgs = DDGS()
        raw_results = ddgs.text(query, max_results=max_results)
        # Normalize to test-compatible format
        return [{"title": r["title"], "body": r["body"], "href": r["href"]} for r in raw_results]
    except ImportError as e:
        raise ImportError("ddgs 库未安装") from e
    except Exception as e:
        raise RuntimeError(f"ddgs 搜索失败：{e}") from e


async def _search_duckduckgo_direct(query: str, max_results: int) -> list[dict]:
    """Direct DuckDuckGo search via httpx HTML parsing as fallback."""
    client = await _get_http_client()
    
    # DuckDuckGo search URL with safe query encoding
    encoded_query = re.sub(r"\s+", "+", query.strip())
    url = f"https://html.duckduckgo.com/html/?q={encoded_query}&df={max_results * 2}"
    
    try:
        response = await client.get(url)
        response.raise_for_status()
        html = response.text
        
        # Parse result links from DuckDuckGo HTML structure
        results: list[dict] = []
        pattern = re.compile(r'<a class="result__a" href="(.*?)"[^>]*>(.*?)</a>', re.DOTALL)
        snippet_pattern = re.compile(r'<a class="result__snippet"[^>]*>(.*?)</a>', re.DOTALL)
        
        for match in pattern.finditer(html):
            href = match.group(1)
            title_text = match.group(2).strip()
            
            # Get snippet for this result
            snippet_match = snippet_pattern.search(html[match.start():match.end()])
            snippet = snippet_match.group(1).strip() if snippet_match else ""
            
            # Clean up title/text
            title_clean = re.sub(r"<.*?>", "", title_text).strip()
            
            if title_clean and href:
                results.append({
                    "title": title_clean[:200],
                    "body": snippet[:300].replace("<br>", "\n").strip(),
                    "href": href.split("&")[0],  # Remove tracking params
                })
                
                if len(results) >= max_results:
                    break
                    
    except Exception as e:
        raise RuntimeError(f"DuckDuckGo 直接搜索失败：{e}") from e
    
    return results


async def _search(query: str, max_results: int) -> list[dict]:
    """Unified search API that tests can mock.
    
    Attempts ddgs library first, falls back to direct HTTP if unavailable.
    Raises ImportError if ddgs not installed, RuntimeError if both fail.
    
    Args:
        query: Search query string
        max_results: Maximum number of results to return
    
    Returns:
        List of search results in format {"title", "body", "href"}
    
    Raises:
        ImportError: When ddgs is not available
        RuntimeError: When all search methods fail
    """
    try:
        return await _search_ddgs_internal(query, max_results)
    except ImportError:
        # Fall back to direct HTTP
        return await _search_duckduckgo_direct(query, max_results)
    except RuntimeError:
        # Both methods failed
        raise RuntimeError("所有搜索方法均失败")


async def web_search_tool(
    query: str,
    *,
    max_results: int = 5,
) -> ToolResult:
    """Search the internet via DuckDuckGo with robust fallback strategy.
    
    Priority order:
    1. ddgs library (if installed)
    2. Direct HTTP request to DuckDuckGo HTML endpoint
    3. Graceful error response
    
    Args:
        query: Search query string
        max_results: Maximum number of results to return (default: 5)
    
    Returns:
        ToolResult with formatted search output or error message
    """
    if not query or not query.strip():
        return ToolResult(success=False, error="搜索查询不能为空")

    try:
        results = await _search(query, max_results)
    except ImportError as e:
        return ToolResult(success=False, error=f"搜索引擎未安装：{e}")
    except RuntimeError as e:
        return ToolResult(success=False, error=f"搜索失败：{e}")

    if not results:
        return ToolResult(
            success=True,
            output="未找到相关搜索结果。请尝试更换关键词或检查网络连接。"
        )

    # Format results nicely
    lines: list[str] = []
    for i, r in enumerate(results, 1):
        title = r.get("title", "无标题")
        href = r.get("href", "")
        body = r.get("body", "")
        
        lines.append(f"{i}. **{title}**")
        lines.append(f"   🔗 {href}")
        if body:
            lines.append(f"   {body}")
        lines.append("")

    return ToolResult(
        success=True,
        output="\n".join(lines).rstrip(),
        metadata={"result_count": len(results)},
    )
