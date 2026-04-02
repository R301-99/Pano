"""Pano CLI — Typer application with work/evolve/chat/log subcommands.

v2.99: Cognitive self-awareness, loop-boundary hardening, failure diagnostics.
"""

from __future__ import annotations

import asyncio
import sys
import time
from typing import Annotated, Any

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

import typer
from rich.console import Console
from rich.panel import Panel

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
) -> None:
    """Execute a coding task."""
    if not task and not file:
        console.print("[red]Error:[/red] Provide a task or use --file.")
        raise typer.Exit(1)
    if file:
        from pathlib import Path

        task = Path(file).read_text().strip()

    console.print(f"[bold]Task:[/bold] {task}\n")

    def on_text(text: str) -> None:
        console.print(text)

    from pano.core.runner import run_agent

    result = asyncio.run(
        run_agent(
            task, workspace=workspace, on_text=on_text, model_preset=model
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
    console.print(Panel(
        "[bold]Pano Chat[/bold] v2.99\n"
        "[dim]Chat Agent → Planner → Coder → Reviewer[/dim]\n"
        "[dim]进化模式: bash 已禁用, 工具预算 40 次, "
        "认知护栏已启用[/dim]\n"
        "[dim]quit 退出[/dim]",
        border_style="cyan",
    ))

    config = _build_config(model)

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

    async def _run() -> None:
        from pano.core.chat_agent import chat_agent_decide

        chat_history: list[dict] = []

        while True:
            try:
                user_msg = input("你：").strip()
            except (EOFError, KeyboardInterrupt):
                break

            if not user_msg or user_msg.lower() in ("quit", "exit", "bye"):
                break

            decision = await chat_agent_decide(
                user_msg, config=config, chat_history=chat_history,
            )

            action = decision.get("action", "respond")

            if action == "respond":
                msg = decision.get("message", "")
                # Use rich.console to ensure proper UTF-8 handling and avoid newline issues
                console.print("[bold cyan]Chat:[/bold cyan]", style="dim", end="")
                for char in msg:
                    sys.stdout.write(char)
                    sys.stdout.flush()
                    time.sleep(0.01)
                console.print("")  # Ensure final newline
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
                console.print(
                    f"\n[yellow]触发进化: {hint or '自主'}[/yellow]\n"
                )
                await _run_evolve(
                    hint=hint, config=config, on_text=on_tool,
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
) -> str:
    """Planner designs plan, then invokes Coder. Returns Coder output."""
    from pano.core.planner import invoke_coder, plan_task

    console.print("[dim] [planner] 设计方案中...[/dim]")
    plan = await plan_task(
        task=task, task_context=task_context, config=config,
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

    result = await invoke_coder(
        plan=plan,
        config=config,
        workspace=workspace,
        on_text=on_coder,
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
) -> None:
    """Trigger evolution pipeline."""
    from pano.core.evolver import evolve as do_evolve

    result = await do_evolve(config=config, hint=hint, on_text=on_text)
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
        typer.Option("--hint", "-h", help="Evolution hint for the agent"),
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
    mode = "Dry-run" if dry_run else "Planner → Coder → Reviewer"
    console.print(f"[bold]Pano Evolution[/bold] ({mode})")
    if hint:
        console.print(f"[bold]Hint:[/bold] {hint}")
    console.print()

    def on_text(text: str) -> None:
        console.print(text)

    config = _build_config(model)

    from pano.core.evolver import evolve as do_evolve

    result = asyncio.run(
        do_evolve(config=config, hint=hint, on_text=on_text, dry_run=dry_run)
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
    from pathlib import Path

    log_path = Path("logs/evolution.jsonl")
    if not log_path.exists():
        console.print("[dim]No evolution log yet.[/dim]")
        return

    lines = log_path.read_text().strip().splitlines()
    entries = lines[-last:]
    for line in entries:
        entry = json.loads(line)
        gen = entry.get("generation", "?")
        ts = entry.get("timestamp", "?")[:19]
        ok = (
            "[green]OK[/green]"
            if not entry.get("reverted")
            else "[red]FAIL[/red]"
        )
        hint_short = (entry.get("hint", "") or "")[:40]
        extra = f'  "{hint_short}"' if hint_short else ""

        reviewer = entry.get("reviewer")
        rev_info = ""
        if reviewer:
            rev_info = f"  rev={reviewer.get('verdict', '?')}"

        console.print(
            f"  Gen{gen}  {ts}  {ok}{rev_info}{extra}"
        )
