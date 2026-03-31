"""bash 工具 — 在 subprocess 中执行 shell 命令。"""

from __future__ import annotations

import asyncio
import shlex

from macs_sdk.tools.base import ToolResult


async def bash_tool(
    command: str,
    *,
    allowed_commands: list[str],
    workspace: str,
    timeout: int = 30,
) -> ToolResult:
    """执行 shell 命令。

    安全机制：
    - 命令白名单校验（解析第一个 token）
    - 超时强杀
    - 工作目录限制
    """
    first_token = shlex.split(command)[0] if command.strip() else ""
    if first_token not in allowed_commands:
        return ToolResult(
            success=False,
            output="",
            error=f"命令 '{first_token}' 不在白名单中。允许的命令：{', '.join(allowed_commands)}",
        )

    try:
        proc = await asyncio.create_subprocess_shell(
            command,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
            cwd=workspace,
        )
        stdout, stderr = await asyncio.wait_for(proc.communicate(), timeout=timeout)
    except TimeoutError:
        proc.kill()
        await proc.communicate()
        return ToolResult(
            success=False,
            output="",
            error=f"命令超时（{timeout}s）已强杀：{command}",
        )
    except Exception as e:
        return ToolResult(success=False, output="", error=str(e))

    stdout_str = stdout.decode(errors="replace")
    stderr_str = stderr.decode(errors="replace")
    combined = stdout_str
    if stderr_str:
        combined += f"\n[stderr]\n{stderr_str}" if stdout_str else stderr_str

    return ToolResult(
        success=proc.returncode == 0,
        output=combined.strip(),
        error=stderr_str.strip() if proc.returncode != 0 else None,
        metadata={"return_code": proc.returncode},
    )
