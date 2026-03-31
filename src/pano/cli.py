"""Pano CLI — Typer application with work/evolve/chat/log subcommands."""

from __future__ import annotations

import asyncio
from typing import Annotated

import typer
from rich.console import Console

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
    """Start interactive multi-turn dialogue."""
    console.print("[bold]Pano 对话模式[/bold]")
    console.print(
        "[dim]输入 quit 退出 | 输入 evolve 触发进化[/dim]\n"
    )

    config = _build_config(model)

    def on_text(text: str) -> None:
        console.print(text)

    async def _run() -> None:
        async def on_evolve() -> None:
            console.print("\n[yellow]触发进化...[/yellow]\n")
            from pano.core.evolver import evolve as do_evolve

            result = await do_evolve(config=config, on_text=on_text)
            gen = result.get("generation", "?")
            if result.get("success"):
                console.print(
                    f"[green]Gen{gen} 进化成功！"
                    f"建议重启以加载新代码。[/green]\n"
                )
            else:
                console.print(
                    f"[red]Gen{gen} 进化失败并已回滚。[/red]\n"
                )

        from pano.core.runner import chat_agent

        await chat_agent(
            workspace=workspace,
            on_text=on_text,
            on_evolve=on_evolve,
            model_preset=model,
        )

    asyncio.run(_run())
    console.print("\n[dim]对话结束。[/dim]")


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

    result = asyncio.run(do_evolve(config=config, hint=hint, on_text=on_text))

    console.print()
    gen = result.get("generation", "?")
    if result.get("success"):
        attempt = result.get("attempt", 1)
        diff = result.get("diff_summary", "")
        msg = f"[green]Gen{gen} 进化成功"
        if attempt and attempt > 1:
            msg += f"（第{attempt}次尝试）"
        msg += "[/green]"
        console.print(msg)
        if diff:
            console.print(f"[dim]{diff}[/dim]")
        console.print(
            f"[dim]Commit: {result.get('git_commit', 'n/a')}[/dim]"
        )

        reviewer = result.get("reviewer")
        if reviewer:
            rv = reviewer.get("verdict", "n/a")
            rr = reviewer.get("reason", "")[:80]
            rn = reviewer.get("rounds", 0)
            console.print(
                f"[dim]Reviewer: {rv} ({rn} rounds) — {rr}[/dim]"
            )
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
            for v in last:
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
        passed = "✓" if entry.get("test_passed") else "✗"
        attempt = entry.get("attempt", entry.get("attempts", ""))
        hint_short = (entry.get("hint", "") or "")[:40]
        extra = f"  [{hint_short}]" if hint_short else ""
        attempt_info = f"  attempt={attempt}" if attempt else ""

        reviewer = entry.get("reviewer")
        rev_info = ""
        if reviewer:
            rev_info = f"  rev={reviewer.get('verdict', '?')}"

        console.print(
            f"  gen{gen}  {ts}  {passed}"
            f"{attempt_info}{rev_info}{extra}"
        )
