"""bash tool — execute shell commands within allowlist."""

from __future__ import annotations

import asyncio
import shlex

from pano.genome.tool_impl.base import ToolResult


async def bash_tool(
    command: str,
    *,
    allowed_commands: list[str],
    workspace: str,
    timeout: int = 30,
) -> ToolResult:
    """Execute a shell command with allowlist check + timeout."""
    if not command.strip():
        return ToolResult(success=False, error="空命令")

    try:
        first_token = shlex.split(command)[0]
    except ValueError:
        tokens = command.strip().split()
        first_token = tokens[0] if tokens else ""

    if first_token not in allowed_commands:
        return ToolResult(
            success=False,
            error=(
                f"命令 '{first_token}' 不在白名单中。"
                f"允许：{', '.join(sorted(allowed_commands))}"
            ),
        )

    try:
        proc = await asyncio.create_subprocess_shell(
            command,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
            cwd=workspace,
        )
        stdout, stderr = await asyncio.wait_for(
            proc.communicate(), timeout=timeout
        )
    except TimeoutError:
        proc.kill()
        await proc.communicate()
        return ToolResult(
            success=False,
            error=f"命令超时（{timeout}s）已强杀：{command[:80]}",
        )
    except Exception as e:
        return ToolResult(success=False, error=str(e))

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
