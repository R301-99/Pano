"""Tests for web search tool (ddgs backend)."""

from __future__ import annotations

from unittest.mock import patch

import pytest

from pano.genome.tool_impl.web_search import web_search_tool


@pytest.mark.asyncio
async def test_web_search_success():
    mock_results = [
        {"title": "Example", "body": "A test result", "href": "https://example.com"},
        {"title": "Another", "body": "Second result", "href": "https://another.com"},
    ]
    with patch(
        "pano.genome.tool_impl.web_search._search",
        return_value=mock_results,
    ):
        result = await web_search_tool("test query")
    assert result.success
    assert "Example" in result.output
    assert "https://example.com" in result.output
    assert "Another" in result.output


@pytest.mark.asyncio
async def test_web_search_no_results():
    with patch(
        "pano.genome.tool_impl.web_search._search",
        return_value=[],
    ):
        result = await web_search_tool("test query")
    assert result.success
    assert "未找到" in result.output


@pytest.mark.asyncio
async def test_web_search_import_error():
    with patch(
        "pano.genome.tool_impl.web_search._search",
        side_effect=ImportError("no module"),
    ):
        result = await web_search_tool("test query")
    assert not result.success
    assert "未安装" in result.error


@pytest.mark.asyncio
async def test_web_search_network_error():
    with patch(
        "pano.genome.tool_impl.web_search._search",
        side_effect=RuntimeError("network down"),
    ):
        result = await web_search_tool("test query")
    assert not result.success
    assert "搜索失败" in result.error


@pytest.mark.asyncio
async def test_web_search_max_results():
    mock_results = [
        {"title": f"R{i}", "body": f"body{i}", "href": f"http://r{i}.com"}
        for i in range(3)
    ]
    with patch(
        "pano.genome.tool_impl.web_search._search",
        return_value=mock_results,
    ) as mock_search:
        result = await web_search_tool("q", max_results=3)
    mock_search.assert_called_once_with("q", 3)
    assert result.success
