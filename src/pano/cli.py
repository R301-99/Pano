"""Pano CLI — Typer application with work/evolve/chat/log subcommands."""

from __future__ import annotations

import asyncio
from typing import Annotated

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
    """Start interactive multi-turn dialogue with Sage + Coder."""
    console.print(Panel(
        "[bold]Pano Chat[/bold]\n"
        "[dim]Sage 负责对话 | Coder 负责编程 | evolve [提示] 触发进化[/dim]\n"
        "[dim]quit 退出[/dim]",
        border_style="cyan",
    ))

    config = _build_config(model)

    def on_tool(text: str) -> None:
        console.print(f"[dim]{text}[/dim]")

    async def _run() -> None:
        from pano.core.sage import sage_respond
        from pano.genome.agent import _parse_evolve_trigger

        sage_history: list[dict] = []

        async def on_evolve(hint: str = "") -> None:
            hint_display = f" ({hint})" if hint else ""
            console.print(
                f"\n[yellow]触发进化{hint_display}...[/yellow]\n"
            )
            from pano.core.evolver import evolve as do_evolve

            result = await do_evolve(
                config=config, hint=hint, on_text=on_tool,
            )
            gen = result.get("generation", "?")
            if result.get("success"):
                rv = result.get("reviewer", {})
                rv_info = f" | reviewer: {rv.get('verdict', '?')}" if rv else ""
                console.print(
                    f"[green]Gen{gen} 进化成功{rv_info}[/green]"
                )
                console.print(
                    "[dim]建议重启 chat 以加载新代码。[/dim]\n"
                )
            else:
                reason = result.get("reviewer_reason", "")
                extra = f" — {reason[:60]}" if reason else ""
                console.print(
                    f"[red]Gen{gen} 进化失败并已回滚{extra}[/red]\n"
                )

        while True:
            try:
                user_msg = input("你：").strip()
            except (EOFError, KeyboardInterrupt):
                break

            if not user_msg or user_msg.lower() in ("quit", "exit", "bye"):
                break

            is_trigger, hint = _parse_evolve_trigger(user_msg)
            if is_trigger:
                try:
                    await on_evolve(hint)
                except Exception as e:
                    console.print(f"[red]进化异常: {e}[/red]")
                continue

            is_coding = _is_coding_request(user_msg)

            if is_coding:
                console.print("[dim]Coder 接手...[/dim]")
                from pano.core.runner import run_agent

                coder_final: list[str] = []

                def on_coder(text: str) -> None:
                    coder_final.clear()
                    coder_final.append(text)
                    if text.startswith("  →"):
                        console.print(f"[dim]{text}[/dim]")

                result = await run_agent(
                    user_msg,
                    workspace=workspace,
                    on_text=on_coder,
                    model_preset=model,
                )
                output = result.get("output", "")
                if output:
                    console.print(f"\n[bold green]Coder:[/bold green] {output}")
                console.print(
                    f"[dim]Turns: {result.get('turns', 0)} | "
                    f"Tokens: {result.get('input_tokens', 0)}+"
                    f"{result.get('output_tokens', 0)}[/dim]"
                )
                sage_history.append({"role": "user", "content": user_msg})
                sage_history.append({
                    "role": "assistant",
                    "content": f"[Coder 完成] {output[:200]}",
                })
            else:
                try:
                    response = await sage_respond(
                        user_msg,
                        config=config,
                        chat_history=sage_history,
                    )
                    console.print(f"\n[bold cyan]Sage:[/bold cyan] {response}")
                    sage_history.append({"role": "user", "content": user_msg})
                    sage_history.append({"role": "assistant", "content": response})
                except Exception as e:
                    console.print(f"[red]Sage 异常: {e}[/red]")

        try:
            from pano.genome.memory import save

            if sage_history:
                user_msgs = [
                    m["content"][:60]
                    for m in sage_history
                    if m.get("role") == "user"
                ][-3:]
                sage_msgs = [
                    m["content"][:60]
                    for m in sage_history
                    if m.get("role") == "assistant"
                ][-2:]
                summary = f"用户: {'; '.join(user_msgs)}"
                if sage_msgs:
                    summary += f" | 回复: {'; '.join(sage_msgs)}"
                save("chat", summary)
        except Exception:
            pass

    try:
        asyncio.run(_run())
    except KeyboardInterrupt:
        pass
    except Exception as e:
        console.print(f"\n[red]异常退出: {e}[/red]")

    console.print("\n[dim]对话结束。[/dim]")


def _is_coding_request(text: str) -> bool:
    """Heuristic: detect if user wants a coding task (→ Coder) vs conversation (→ Sage).

    Uses verb+object patterns rather than single keywords to reduce false positives.
    E.g. "我是测试用户" should NOT trigger, but "帮我写测试" should.
    """
    import re

    action_patterns = (
        r"(写|创建|修改|修复|实现|编写|开发|生成|添加|删除|重构).{0,4}"
        r"(代码|文件|函数|类|模块|脚本|测试|功能|接口|页面)",
        r"帮我.{0,6}(写|改|修|建|做|搞|弄|跑|装|删|搜|查|找)",
        r"(write|create|fix|implement|build|generate|add|remove|refactor)\s",
        r"(运行|执行|跑).{0,4}(命令|脚本|测试|程序)",
        r"(读取?|打开|查看).{0,2}文件",
        r"(搜索?|搜一下|查一下|上网|search).{0,6}(新闻|信息|资料|文档|最新)",
    )
    for pat in action_patterns:
        if re.search(pat, text, re.IGNORECASE):
            return True
    return False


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
) -> None:
    """Trigger one round of self-evolution."""
    console.print("[bold]Pano Evolution[/bold]")
    if hint:
        console.print(f"[bold]Hint:[/bold] {hint}")
    console.print()

    def on_text(text: str) -> None:
        console.print(text)

    config = _build_config(model)

    from pano.core.evolver import evolve as do_evolve

    result = asyncio.run(
        do_evolve(config=config, hint=hint, on_text=on_text)
    )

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
        ok = "[green]OK[/green]" if not entry.get("reverted") else "[red]FAIL[/red]"
        hint_short = (entry.get("hint", "") or "")[:40]
        extra = f'  "{hint_short}"' if hint_short else ""

        reviewer = entry.get("reviewer")
        rev_info = ""
        if reviewer:
            rev_info = f"  rev={reviewer.get('verdict', '?')}"

        console.print(
            f"  Gen{gen}  {ts}  {ok}{rev_info}{extra}"
        )
