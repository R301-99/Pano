"""Pano CLI — Typer application with work/evolve/chat/log/status subcommands."""

from __future__ import annotations

import asyncio
import sys
from typing import Annotated, Any

try:
    import truststore
    truststore.inject_into_ssl()
except ImportError:
    pass

try:
    import readline  # noqa: F401 — enables arrow-key editing in input()
except ImportError:
    pass

if sys.platform == "win32":
    try:
        sys.stdout.reconfigure(encoding="utf-8")
        sys.stderr.reconfigure(encoding="utf-8")
    except Exception:
        pass

import threading

import typer
from rich.console import Console
from rich.panel import Panel


class StreamingRenderer:
    """Thread-local streaming renderer for CLI.
    Supports overprint, backspace, ANSI control sequences, and rich-compatible output.
    """

    _local = threading.local()

    def __init__(self, console: Console):
        self.console = console
        self._buffer = ""
        self._last_line_len = 0

    @property
    def buffer(self) -> str:
        if not hasattr(self._local, "buffer"):
            self._local.buffer = ""
        return self._local.buffer

    @buffer.setter
    def buffer(self, value: str):
        self._local.buffer = value

    def write(self, text: str) -> None:
        # Handle \r: clear current line & overwrite
        if "\r" in text:
            parts = text.split("\r")
            for i, part in enumerate(parts):
                if i == 0:
                    self._write_chunk(part)
                else:
                    # Clear line before writing new content
                    self.console.print(f"\x1b[2K\r{part}", end="", soft_wrap=False)
                    self._last_line_len = len(part)
        else:
            self._write_chunk(text)

    def _write_chunk(self, text: str) -> None:
        # Strip trailing newlines — we manage line breaks explicitly
        text = text.rstrip("\n\r")
        if not text:
            return
        # Rich console handles ANSI natively; just print
        self.console.print(text, end="", soft_wrap=False)
        self._last_line_len = len(text)

    def flush(self) -> None:
        self.console.print("")  # newline at end


# Global renderer instance (created per thread on first use)
def stream_output(text: str | None) -> None:
    """Unified streaming callback for all agents."""
    if text is None:
        return
    if not hasattr(StreamingRenderer._local, "renderer"):
        # Reuse the global console instance instead of creating a new one
        from rich.console import Console
        console = Console(file=sys.stdout)
        StreamingRenderer._local.renderer = StreamingRenderer(console)
    StreamingRenderer._local.renderer.write(text)


from pano import __version__

app = typer.Typer(
    name="pano",
    help="Pano — A self-evolving coding agent system.",
    no_args_is_help=True,
)
console = Console()


def _version_callback(value: bool) -> None:
    if value:
        console.print(f"pano {__version__}")
        raise typer.Exit()


@app.callback()
def main(
    version: Annotated[
        bool | None,
        typer.Option(
            "--version",
            "-V",
            callback=_version_callback,
            is_eager=True,
        ),
    ] = None,
) -> None:
    """Pano — A self-evolving coding agent system."""


def _build_config(model_preset: str = "") -> dict:
    """Load settings + genome config, resolve model preset."""
    from pano.config import PanoSettings, load_genome_config

    settings = PanoSettings()
    genome_config = load_genome_config()
    config = dict(genome_config)

    resolved = settings.resolve_model(model_preset)
    config["model"] = resolved["model"]
    config["api_key"] = resolved["api_key"]
    config["api_base"] = resolved["api_base"]

    return config


# ---- work ----


@app.command()
def work(
    task: Annotated[str, typer.Argument(help="Task description")] = "",
    file: Annotated[
        str | None,
        typer.Option("--file", "-f", help="Read task from file"),
    ] = None,
    workspace: Annotated[
        str,
        typer.Option("--workspace", "-w", help="Working directory"),
    ] = "workspace",
    model: Annotated[
        str,
        typer.Option(
            "--model",
            "-m",
            help="Model preset: qwen-flash, qwen-plus, deepseek, kimi",
        ),
    ] = "",
    no_stream: Annotated[bool, typer.Option("--no-stream", help="Disable streaming output")] = False,
) -> None:
    """Execute a coding task."""
    if not task and not file:
        console.print("[red]Error:[/red] Provide a task or use --file.")
        raise typer.Exit(1)
    if file:
        from pathlib import Path

        task = Path(file).read_text().strip()

    console.print(Panel(
        f"[bold]Task:[/bold] {task}",
        border_style="blue",
        subtitle=f"workspace={workspace}",
    ))

    tool_calls: list[str] = []

    def on_text(text: str) -> None:
        tool_calls.append(text)
        console.print(f"  [dim]{text[:120]}[/dim]")

    from pano.core.runner import run_agent

    console.print()
    with console.status("[dim]Coder 执行中...[/dim]", spinner="dots"):
        result = asyncio.run(
            run_agent(
                task, workspace=workspace,
                on_text=None if no_stream else stream_output,
                model_preset=model
            )
        )

    console.print()
    console.print(
        f"[dim]Turns: {result['turns']}  "
        f"Tokens: {result['input_tokens']}+{result['output_tokens']}  "
        f"Log: {result.get('log_path', 'n/a')}[/dim]"
    )

    if result.get("abandoned"):
        if result.get("error"):
            console.print(f"[red]Error: {result['error']}[/red]")
        console.print("[yellow]Task was abandoned or hit max turns.[/yellow]")
        raise typer.Exit(1)
    else:
        console.print("[green]Task 完成。[/green]")


# ---- chat ----


@app.command()
def chat(
    workspace: Annotated[
        str,
        typer.Option("--workspace", "-w", help="Working directory"),
    ] = "workspace",
    model: Annotated[
        str,
        typer.Option(
            "--model",
            "-m",
            help="Model preset: qwen-flash, qwen-plus, deepseek, kimi",
        ),
    ] = "",
) -> None:
    """Start interactive dialogue via Chat Agent (unified entry)."""
    config = _build_config(model)
    tool_budget = config.get("agent", {}).get("tool_budget", 40)

    console.print(Panel(
        f"[bold]Pano Chat[/bold] v{__version__}\n"
        "[dim]Chat Agent → Planner → Coder → Reviewer[/dim]\n"
        f"[dim]工具预算 {tool_budget} 次 | 认知护栏已启用[/dim]\n"
        "[dim]输入 quit 或 退出 结束对话[/dim]",
        border_style="cyan",
    ))

    def on_tool(text: str) -> None:
        import re
        ansi_escape = re.compile(r"\x1b\[[0-9;]*m")
        stripped = ansi_escape.sub("", text)
        clean = "".join(
            c for c in stripped if c.isprintable() or c in "\n\r\t"
        )
        if not clean.strip():
            return
        if clean.strip().startswith("[") and "]" in clean:
            console.print(f"[dim]{clean}[/dim]")
        elif clean.strip().startswith("→"):
            console.print(f"[dim]{clean}[/dim]")
        else:
            console.print(f"[dim]{clean[:200]}[/dim]")

    _quit_words = {"quit", "exit", "bye", "退出", "再见", "q"}

    def _cli_confirm(prompt: str) -> bool:
        """Synchronous human-in-the-loop confirmation via CLI.

        Returns the raw answer string so confirm_with_count can parse
        numeric input while confirm() still treats it as bool-like.
        """
        try:
            answer = console.input(
                f"\n[bold yellow]⚠ {prompt}[/bold yellow] "
                "[dim](y/N/数字)[/dim] "
            ).strip()
            return answer
        except (EOFError, KeyboardInterrupt):
            return ""

    async def _run() -> None:
        import sys

        from pano.core.chat_agent import chat_agent_decide

        chat_history: list[dict] = []

        while True:
            try:
                console.print()
                user_msg = console.input("[bold green]你 > [/bold green]").strip()
            except (EOFError, KeyboardInterrupt):
                break

            if not user_msg or user_msg.lower() in _quit_words:
                break

            streamed_pieces: list[str] = []
            is_json = False
            header_done = False

            def _on_stream(piece: str) -> None:
                nonlocal is_json, header_done
                streamed_pieces.append(piece)
                if not header_done:
                    so_far = "".join(streamed_pieces).lstrip()
                    if len(so_far) < 3:
                        return
                    if so_far.startswith(("{", "```")):
                        is_json = True
                        return
                    console.print("\n[bold cyan]Sage:[/bold cyan] ", end="")
                    sys.stdout.write(so_far)
                    sys.stdout.flush()
                    header_done = True
                    return
                if not is_json:
                    sys.stdout.write(piece)
                    sys.stdout.flush()

            status = console.status("[dim]思考中...[/dim]", spinner="dots")
            status.start()

            def _stream_cb(piece: str) -> None:
                status.stop()
                _on_stream(piece)

            decision = await chat_agent_decide(
                user_msg, config=config, chat_history=chat_history,
                on_stream=_stream_cb,
            )

            status.stop()

            action = decision.get("action", "respond")

            if action == "respond":
                msg = decision.get("message", "")
                if header_done:
                    sys.stdout.write("\n")
                    sys.stdout.flush()
                else:
                    console.print(f"\n[bold cyan]Sage:[/bold cyan] {msg}")
                chat_history.append({"role": "user", "content": user_msg})
                chat_history.append({"role": "assistant", "content": msg})

            elif action == "delegate_planner":
                task_desc = decision.get("task", user_msg)
                ctx = decision.get("context", "")
                console.print(
                    f"\n[dim]Chat Agent → Planner: {task_desc[:80]}[/dim]"
                )
                output = await _run_planner_coder(
                    task=task_desc,
                    task_context=ctx,
                    workspace=workspace,
                    model=model,
                    config=config,
                    on_text=on_tool,
                    confirm_callback=_cli_confirm,
                )
                console.print(
                    f"\n[bold green]Coder 完成:[/bold green] {output}"
                )
                chat_history.append({"role": "user", "content": user_msg})
                chat_history.append({
                    "role": "assistant",
                    "content": f"[Coder 完成] {output[:200]}",
                })

            elif action == "delegate_evolve":
                hint = decision.get("hint", "")
                if len(hint) > 80:
                    hint = hint[:80]
                console.print(
                    f"\n[yellow]触发进化: {hint or '自主'}[/yellow]\n"
                )
                await _run_evolve(
                    hint=hint, config=config, on_text=on_tool,
                    confirm_callback=_cli_confirm,
                )
                chat_history.append({"role": "user", "content": user_msg})
                chat_history.append({
                    "role": "assistant",
                    "content": f"[进化触发] hint={hint}",
                })

        _save_chat_memory(chat_history)

    try:
        asyncio.run(_run())
    except KeyboardInterrupt:
        pass
    except Exception as e:
        console.print(f"\n[red]异常退出: {e}[/red]")

    console.print("\n[dim]对话结束。[/dim]")


async def _run_planner_coder(
    *,
    task: str,
    task_context: str,
    workspace: str,
    model: str,
    config: dict,
    on_text: Any = None,
    confirm_callback: Any = None,
) -> str:
    """Planner designs plan, then invokes Coder. Returns Coder output."""
    from pano import PROJECT_ROOT
    from pano.core.planner import invoke_coder, plan_task

    console.print("[dim] [planner] 设计方案中...[/dim]")
    plan = await plan_task(
        task=task, task_context=task_context, config=config,
        is_evolution=True,
    )
    if plan and plan != task:
        preview = plan[:100].replace("\n", " ")
        console.print(f"[dim] [planner] {preview}...[/dim]")

    console.print("[dim] [coder] 执行中...[/dim]")

    coder_lines: list[str] = []

    def on_coder(text: str) -> None:
        coder_lines.append(text)
        if text.startswith("  →"):
            console.print(f"[dim]{text}[/dim]")

    coder_workspace = str(PROJECT_ROOT / "src" / "pano")

    result = await invoke_coder(
        plan=plan,
        config=config,
        workspace=coder_workspace,
        on_text=stream_output,
        confirm_callback=confirm_callback,
    )

    output = result.get("output", "")
    console.print(
        f"[dim]Turns: {result.get('turns', 0)} | "
        f"Tokens: {result.get('input_tokens', 0)}+"
        f"{result.get('output_tokens', 0)}[/dim]"
    )
    return output


async def _run_evolve(
    *,
    hint: str,
    config: dict,
    on_text: Any = None,
    confirm_callback: Any = None,
) -> None:
    """Trigger evolution pipeline."""
    from pano.core.evolver import evolve as do_evolve

    result = await do_evolve(
        config=config, hint=hint, on_text=stream_output,
        confirm_callback=confirm_callback,
    )
    gen = result.get("generation", "?")
    if result.get("success"):
        rv = result.get("reviewer", {})
        rv_info = f" | reviewer: {rv.get('verdict', '?')}" if rv else ""
        console.print(f"[green]Gen{gen} 进化成功{rv_info}[/green]")
        console.print("[dim]建议重启 chat 以加载新代码。[/dim]\n")
    else:
        reason = result.get("reviewer_reason", "")
        extra = f" — {reason[:60]}" if reason else ""
        console.print(f"[red]Gen{gen} 进化失败并已回滚{extra}[/red]")

        diag = result.get("coder_diagnostics", {})
        if diag:
            dist = diag.get("tool_distribution", {})
            has_edit = diag.get("has_edit", False)
            fr = diag.get("failure_reason", "")
            if dist:
                dist_str = ", ".join(
                    f"{k}={v}" for k, v in sorted(
                        dist.items(), key=lambda x: -x[1]
                    )
                )
                console.print(f"[dim]  工具分布: {dist_str}[/dim]")
            if not has_edit:
                console.print(
                    "[red]  诊断: Coder 未执行任何 edit_file[/red]"
                )
            if fr:
                console.print(f"[dim]  失败原因: {fr}[/dim]")
        console.print()

    if result.get("dry_run"):
        console.print("[yellow]Dry-run 模式：仅生成计划，未执行[/yellow]")
        plan = result.get("plan", "")
        if plan:
            console.print(f"\n[dim]{plan[:500]}[/dim]\n")


def _save_chat_memory(chat_history: list[dict]) -> None:
    """Save chat summary to cross-dialogue memory on exit."""
    try:
        from pano.genome.memory import save

        if chat_history:
            user_msgs = [
                m["content"][:60]
                for m in chat_history
                if m.get("role") == "user"
            ][-3:]
            assistant_msgs = [
                m["content"][:60]
                for m in chat_history
                if m.get("role") == "assistant"
            ][-2:]
            summary = f"用户: {'; '.join(user_msgs)}"
            if assistant_msgs:
                summary += f" | 回复: {'; '.join(assistant_msgs)}"
            save("chat", summary)
    except Exception:
        pass


# ---- evolve ----


@app.command()
def evolve(
    hint: Annotated[
        str,
        typer.Option("--hint", help="Evolution hint for the agent"),
    ] = "",
    model: Annotated[
        str,
        typer.Option(
            "--model",
            "-m",
            help="Model preset: qwen-flash, qwen-plus, deepseek, kimi",
        ),
    ] = "",
    dry_run: Annotated[
        bool,
        typer.Option(
            "--dry-run",
            help="Only run Planner, skip Coder execution",
        ),
    ] = False,
) -> None:
    """Trigger one round of self-evolution."""
    import subprocess

    from pano import PROJECT_ROOT

    r = subprocess.run(
        ["git", "rev-parse", "--git-dir"],
        capture_output=True, text=True, timeout=5, cwd=PROJECT_ROOT,
    )
    if r.returncode != 0:
        console.print(
            "[red]Error:[/red] 项目目录未初始化 Git 仓库。\n"
            "[dim]进化机制依赖 Git 进行快照和回滚，请先运行 git init。[/dim]"
        )
        raise typer.Exit(1)

    mode = "Dry-run" if dry_run else "Planner → Coder → Reviewer"
    console.print(f"[bold]Pano Evolution[/bold] ({mode})")
    if hint:
        console.print(f"[bold]Hint:[/bold] {hint}")
    console.print()

    def on_text(text: str) -> None:
        console.print(text)

    config = _build_config(model)

    from pano.core.evolver import evolve as do_evolve

    def _evolve_confirm(prompt: str) -> bool:
        try:
            answer = console.input(
                f"\n[bold yellow]⚠ {prompt}[/bold yellow] [dim](y/N)[/dim] "
            ).strip().lower()
            return answer in ("y", "yes", "是")
        except (EOFError, KeyboardInterrupt):
            return False

    result = asyncio.run(
        do_evolve(
            config=config, hint=hint, on_text=stream_output, dry_run=dry_run,
            confirm_callback=_evolve_confirm,
        )
    )

    if dry_run:
        plan = result.get("plan", "")
        if plan:
            console.print(f"\n[dim]{plan[:800]}[/dim]")
        console.print("\n[yellow]Dry-run 完成，未执行 Coder。[/yellow]")
        return

    console.print()
    gen = result.get("generation", "?")
    if result.get("success"):
        console.print(f"[green]Gen{gen} 进化成功[/green]")

        diff = result.get("diff_summary", "")
        if diff:
            console.print(f"[dim]{diff}[/dim]")
        console.print(
            f"[dim]Commit: {result.get('git_commit', 'n/a')}[/dim]"
        )

        reviewer = result.get("reviewer")
        if reviewer:
            rv = reviewer.get("verdict", "n/a")
            rr = reviewer.get("reason", "")[:80]
            console.print(f"[dim]Reviewer: {rv} — {rr}[/dim]")
    else:
        all_violations = result.get("all_violations", [])
        attempts = result.get("attempts", 1)
        console.print(
            f"[red]Gen{gen} 进化失败（{attempts}次尝试后回滚）[/red]"
        )
        if result.get("reviewer_verdict"):
            rv = result["reviewer_verdict"]
            rr = result.get("reviewer_reason", "")[:80]
            console.print(f"  [red]Reviewer: {rv} — {rr}[/red]")
        if all_violations:
            last = all_violations[-1]
            for v in last[:3]:
                console.print(f"  [red]{v}[/red]")

        diag = result.get("coder_diagnostics", {})
        if diag:
            dist = diag.get("tool_distribution", {})
            if dist:
                dist_str = ", ".join(
                    f"{k}={v}" for k, v in sorted(
                        dist.items(), key=lambda x: -x[1]
                    )
                )
                console.print(f"  [dim]工具分布: {dist_str}[/dim]")
            if not diag.get("has_edit"):
                console.print(
                    "  [red]诊断: Coder 未执行任何 edit_file[/red]"
                )
            fr = diag.get("failure_reason", "")
            if fr:
                console.print(f"  [dim]失败原因: {fr}[/dim]")

        raise typer.Exit(1)


# ---- log ----


@app.command()
def log(
    last: Annotated[
        int,
        typer.Option("--last", "-n", help="Show last N entries"),
    ] = 10,
) -> None:
    """Show evolution log."""
    import json

    from rich.table import Table

    from pano import PROJECT_ROOT

    log_path = PROJECT_ROOT / "logs" / "evolution.jsonl"
    if not log_path.exists():
        console.print("[dim]暂无进化日志。[/dim]")
        return

    lines = log_path.read_text().strip().splitlines()
    entries = lines[-last:]

    table = Table(
        title="Evolution Log", show_lines=False,
        pad_edge=False, box=None, expand=False,
    )
    table.add_column("Gen", style="bold", width=4, justify="right")
    table.add_column("Time", style="dim", width=16)
    table.add_column("St.", width=4, justify="center")
    table.add_column("Rev", width=6, justify="center")
    table.add_column("Hint", no_wrap=False, max_width=50)

    for line in entries:
        try:
            entry = json.loads(line)
        except json.JSONDecodeError:
            continue
        gen = str(entry.get("generation", "?"))
        ts = entry.get("timestamp", "?")[5:16].replace("T", " ")
        reverted = entry.get("reverted", False)
        plan_rejected = entry.get("plan_rejected", False)

        if plan_rejected:
            status = "[yellow]SKIP[/yellow]"
        elif reverted:
            status = "[red]FAIL[/red]"
        else:
            status = "[green]OK[/green]"

        reviewer = entry.get("reviewer")
        rev_info = reviewer.get("verdict", "-") if reviewer else "-"

        hint_raw = entry.get("hint", "") or ""
        hint_display = (hint_raw[:47] + "...") if len(hint_raw) > 50 else hint_raw

        table.add_row(gen, ts, status, rev_info, hint_display)

    console.print(table)


# ---- ui ----


@app.command()
def ui(
    port: Annotated[
        int,
        typer.Option("--port", "-p", help="HTTP port"),
    ] = 8420,
    ws_port: Annotated[
        int,
        typer.Option("--ws-port", help="WebSocket port"),
    ] = 8421,
) -> None:
    """Launch the web dashboard for logs and observability."""
    from pano.ui.server import main as ui_main

    ui_main(http_port=port, ws_port=ws_port)


# ---- status ----


@app.command()
def status() -> None:
    """Show system overview: version, evolution stats, memory, git."""
    import json
    import subprocess

    from pano import PROJECT_ROOT

    console.print(Panel("[bold]Pano System Status[/bold]", border_style="cyan"))

    console.print(f"  [bold]Version:[/bold]  v{__version__}")

    evo_log = PROJECT_ROOT / "logs" / "evolution.jsonl"
    if evo_log.exists():
        lines = evo_log.read_text().strip().splitlines()
        total = len(lines)
        ok_count = 0
        fail_count = 0
        skip_count = 0
        last_gen = "?"
        last_ts = "?"
        for line in lines:
            try:
                entry = json.loads(line)
                if entry.get("plan_rejected"):
                    skip_count += 1
                elif entry.get("reverted"):
                    fail_count += 1
                else:
                    ok_count += 1
                last_gen = str(entry.get("generation", "?"))
                last_ts = entry.get("timestamp", "?")[:19]
            except json.JSONDecodeError:
                continue
        console.print(
            f"  [bold]Evolution:[/bold] Gen{last_gen} "
            f"({total} total: [green]{ok_count} OK[/green] / "
            f"[red]{fail_count} FAIL[/red] / "
            f"[yellow]{skip_count} SKIP[/yellow])"
        )
        console.print(f"  [bold]Last Run:[/bold]  {last_ts}")
    else:
        console.print("  [bold]Evolution:[/bold] [dim]暂无记录[/dim]")

    mem_log = PROJECT_ROOT / "logs" / "memory.jsonl"
    if mem_log.exists():
        mem_lines = mem_log.read_text().strip().splitlines()
        console.print(f"  [bold]Memory:[/bold]   {len(mem_lines)} entries")
    else:
        console.print("  [bold]Memory:[/bold]   [dim]空[/dim]")

    traces_dir = PROJECT_ROOT / "logs" / "traces"
    if traces_dir.exists():
        trace_count = len(list(traces_dir.glob("gen*.json")))
        console.print(f"  [bold]Traces:[/bold]   {trace_count} archived")

    try:
        r = subprocess.run(
            ["git", "log", "--oneline", "-1"],
            capture_output=True, text=True, timeout=5,
            cwd=PROJECT_ROOT,
        )
        if r.returncode == 0 and r.stdout.strip():
            console.print(
                f"  [bold]Git HEAD:[/bold] {r.stdout.strip()[:60]}"
            )
        else:
            console.print("  [bold]Git:[/bold]     [yellow]未初始化[/yellow]")
    except Exception:
        console.print("  [bold]Git:[/bold]     [dim]不可用[/dim]")

    console.print()
