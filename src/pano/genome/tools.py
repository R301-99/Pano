"""Tool schemas (OpenAI format) and dispatch router.

v2.99: Enhanced tool dispatch —
  - Mode-aware tool sets (evolution: file-ops only)
  - Budget hint appended to successful tool outputs
  - Truncation for large outputs
"""

from __future__ import annotations

from pano.genome.tool_impl.bash import bash_tool
from pano.genome.tool_impl.edit_file import edit_file_tool
from pano.genome.tool_impl.list_dir import list_dir_tool
from pano.genome.tool_impl.read_file import read_file_tool
from pano.genome.tool_impl.search_in_file import search_in_file_tool
from pano.genome.tool_impl.web_search import web_search_tool
from pano.genome.tool_impl.write_file import write_file_tool

MAX_TOOL_OUTPUT_CHARS = 12000

_SCHEMA_BASH: dict = {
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
}

_SCHEMA_READ_FILE: dict = {
    "type": "function",
    "function": {
        "name": "read_file",
        "description": (
            "读取文件内容（带行号）。大文件(>300行)自动返回函数索引+前80行。"
            "同一文件最多读5次。优先用 search_in_file 定位后再精确 read。"
        ),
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
}

_SCHEMA_WRITE_FILE: dict = {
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
}

_SCHEMA_EDIT_FILE: dict = {
    "type": "function",
    "function": {
        "name": "edit_file",
        "description": (
            "文件编辑工具，支持两种模式："
            "1) SEARCH/REPLACE: search 精确匹配（含缩进），search 为空则追加到末尾；"
            "2) 行号替换: 设置 lineno_start + lineno_end 直接替换指定行范围"
            "（用 read_file 或 search_in_file 先确认行号）。"
            "search/replace 匹配失败时，推荐切换到行号模式。"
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
                    "description": "要查找的内容（精确匹配，与 lineno 二选一）",
                },
                "replace": {
                    "type": "string",
                    "description": "替换为的新内容",
                },
                "lineno_start": {
                    "type": "integer",
                    "description": "起始行号（1-based，与 lineno_end 配合使用）",
                },
                "lineno_end": {
                    "type": "integer",
                    "description": "结束行号（1-based，含该行，与 lineno_start 配合）",
                },
            },
            "required": ["path", "replace"],
        },
    },
}

_SCHEMA_LIST_DIR: dict = {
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
}

_SCHEMA_WEB_SEARCH: dict = {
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
}

_SCHEMA_SEARCH_IN_FILE: dict = {
    "type": "function",
    "function": {
        "name": "search_in_file",
        "description": (
            "在文件中搜索关键词或正则，返回匹配行的行号和内容。"
            "比反复 read_file 不同 offset 更高效。"
            "用于快速定位代码位置，然后用 read_file(offset=行号) 精读。"
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "path": {
                    "type": "string",
                    "description": "文件路径（相对于 workspace）",
                },
                "pattern": {
                    "type": "string",
                    "description": "搜索关键词或正则表达式",
                },
            },
            "required": ["path", "pattern"],
        },
    },
}

TOOL_SCHEMAS: list[dict] = [
    _SCHEMA_BASH,
    _SCHEMA_READ_FILE,
    _SCHEMA_WRITE_FILE,
    _SCHEMA_EDIT_FILE,
    _SCHEMA_LIST_DIR,
    _SCHEMA_WEB_SEARCH,
    _SCHEMA_SEARCH_IN_FILE,
]

EVOLUTION_TOOL_SCHEMAS: list[dict] = [
    _SCHEMA_READ_FILE,
    _SCHEMA_EDIT_FILE,
    _SCHEMA_WRITE_FILE,
    _SCHEMA_LIST_DIR,
    _SCHEMA_SEARCH_IN_FILE,
]

_EVOLUTION_TOOL_NAMES = frozenset(
    s["function"]["name"] for s in EVOLUTION_TOOL_SCHEMAS
)


def _file_exists_in_workspace(path: str, workspace: str) -> bool:
    """Check if a file already exists in the workspace."""
    from pathlib import Path
    target = (Path(workspace) / path).resolve()
    return target.exists()


def _truncate_output(text: str) -> str:
    """Hard-cap tool output to prevent context explosion."""
    if len(text) <= MAX_TOOL_OUTPUT_CHARS:
        return text
    half = MAX_TOOL_OUTPUT_CHARS // 2 - 50
    return (
        text[:half]
        + f"\n\n... [截断: 原始输出 {len(text)} 字符, "
        f"已保留首尾各 ~{half} 字符] ...\n\n"
        + text[-half:]
    )


async def dispatch_tool(
    name: str,
    args: dict,
    *,
    workspace: str,
    allowed_commands: list[str],
    command_timeout: int = 30,
    evolution_mode: bool = False,
    budget_used: int = 0,
    budget_total: int = 0,
) -> str:
    """Route a tool call to its implementation. Returns output string.

    In evolution_mode, only file-operation tools are allowed.
    Bash and web_search calls are rejected with a clear error.
    budget_used/budget_total: if >0, appends a budget hint to output.
    """
    if evolution_mode and name not in _EVOLUTION_TOOL_NAMES:
        return (
            f"ERROR: 进化模式下不允许使用 {name}。"
            f"可用工具: {', '.join(sorted(_EVOLUTION_TOOL_NAMES))}。"
            "请直接使用 read_file → edit_file 修改代码。"
        )

    if evolution_mode and name == "write_file":
        write_path = args.get("path", "")
        if write_path.endswith(".py") and not _file_exists_in_workspace(
            write_path, workspace
        ):
            return (
                f"ERROR: 进化模式下不允许创建新的 .py 文件 ({write_path})。"
                "请使用 edit_file 修改现有文件。"
            )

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
        lineno_s = args.get("lineno_start")
        lineno_e = args.get("lineno_end")
        if lineno_s is not None:
            lineno_s = int(lineno_s)
        if lineno_e is not None:
            lineno_e = int(lineno_e)
        result = await edit_file_tool(
            args.get("path", ""),
            args.get("search", ""),
            args.get("replace", ""),
            workspace=workspace,
            lineno_start=lineno_s,
            lineno_end=lineno_e,
        )
    elif name == "list_dir":
        result = await list_dir_tool(
            args.get("path", "."),
            workspace=workspace,
        )
    elif name == "search_in_file":
        result = await search_in_file_tool(
            args.get("path", ""),
            args.get("pattern", ""),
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
        output = _truncate_output(result.output)
        if evolution_mode and budget_total > 0:
            remaining = budget_total - budget_used
            output += f"\n[预算: {budget_used}/{budget_total}, 剩余 {remaining}]"
        return output
    return f"ERROR: {result.error}"
