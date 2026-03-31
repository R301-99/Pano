"""Tool schemas (OpenAI format) and dispatch router."""

from __future__ import annotations

from pano.genome.tool_impl.bash import bash_tool
from pano.genome.tool_impl.edit_file import edit_file_tool
from pano.genome.tool_impl.list_dir import list_dir_tool
from pano.genome.tool_impl.read_file import read_file_tool
from pano.genome.tool_impl.web_search import web_search_tool
from pano.genome.tool_impl.write_file import write_file_tool

TOOL_SCHEMAS: list[dict] = [
    {
        "type": "function",
        "function": {
            "name": "bash",
            "description": (
                "执行 shell 命令。命令首个 token 必须在白名单内。"
                "测试用 python -m pytest。"
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "command": {
                        "type": "string",
                        "description": "要执行的 shell 命令",
                    },
                },
                "required": ["command"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "read_file",
            "description": "读取文件内容（带行号）。大文件用 offset/limit 分段读取。",
            "parameters": {
                "type": "object",
                "properties": {
                    "path": {
                        "type": "string",
                        "description": "文件路径（相对于 workspace）",
                    },
                    "offset": {
                        "type": "integer",
                        "description": "起始行号（从 1 开始）",
                        "default": 1,
                    },
                    "limit": {
                        "type": "integer",
                        "description": "读取行数上限",
                    },
                },
                "required": ["path"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "write_file",
            "description": "创建新文件或全文重写已有文件。已有文件会自动备份。",
            "parameters": {
                "type": "object",
                "properties": {
                    "path": {
                        "type": "string",
                        "description": "文件路径（相对于 workspace）",
                    },
                    "content": {
                        "type": "string",
                        "description": "要写入的完整内容",
                    },
                },
                "required": ["path", "content"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "edit_file",
            "description": (
                "SEARCH/REPLACE 精准编辑。search 必须与文件内容完全匹配（含缩进）。"
                "search 为空则在文件末尾追加。多处匹配会拒绝，需提供更多上下文。"
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "path": {
                        "type": "string",
                        "description": "文件路径（相对于 workspace）",
                    },
                    "search": {
                        "type": "string",
                        "description": "要查找的内容（精确匹配）",
                    },
                    "replace": {
                        "type": "string",
                        "description": "替换为的新内容",
                    },
                },
                "required": ["path", "search", "replace"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "list_dir",
            "description": "列出目录内容（文件名、类型、大小）。隐藏文件不显示。",
            "parameters": {
                "type": "object",
                "properties": {
                    "path": {
                        "type": "string",
                        "description": "目录路径（相对于 workspace）",
                        "default": ".",
                    },
                },
                "required": [],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "web_search",
            "description": (
                "搜索互联网。返回标题+摘要+URL列表。"
                "用于查阅最佳实践、开源实现、API 文档等。"
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "query": {
                        "type": "string",
                        "description": "搜索关键词",
                    },
                    "max_results": {
                        "type": "integer",
                        "description": "最大结果数（默认 5）",
                        "default": 5,
                    },
                },
                "required": ["query"],
            },
        },
    },
]


async def dispatch_tool(
    name: str,
    args: dict,
    *,
    workspace: str,
    allowed_commands: list[str],
    command_timeout: int = 30,
) -> str:
    """Route a tool call to its implementation. Returns output string."""
    if name == "bash":
        result = await bash_tool(
            args.get("command", ""),
            allowed_commands=allowed_commands,
            workspace=workspace,
            timeout=command_timeout,
        )
    elif name == "read_file":
        result = await read_file_tool(
            args.get("path", ""),
            workspace=workspace,
            offset=args.get("offset", 1),
            limit=args.get("limit"),
        )
    elif name == "write_file":
        result = await write_file_tool(
            args.get("path", ""),
            args.get("content", ""),
            workspace=workspace,
        )
    elif name == "edit_file":
        result = await edit_file_tool(
            args.get("path", ""),
            args.get("search", ""),
            args.get("replace", ""),
            workspace=workspace,
        )
    elif name == "list_dir":
        result = await list_dir_tool(
            args.get("path", "."),
            workspace=workspace,
        )
    elif name == "web_search":
        result = await web_search_tool(
            args.get("query", ""),
            max_results=args.get("max_results", 5),
        )
    else:
        return f"未知工具: {name}"

    if result.success:
        return result.output
    return f"ERROR: {result.error}"
