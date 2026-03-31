"""Pano CLI — Typer application with work/evolve subcommands."""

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
        typer.Option("--version", "-V", callback=_version_callback, is_eager=True),
    ] = None,
) -> None:
    """Pano — A self-evolving coding agent system."""


@app.command()
def work(
    task: Annotated[str, typer.Argument(help="Task description")] = "",
    file: Annotated[
        str | None,
        typer.Option("--file", "-f", help="Read task from file"),
    ] = None,
    workspace: Annotated[
        str,
        typer.Option("--workspace", "-w", help="Working directory for the agent"),
    ] = "workspace",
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

    result = asyncio.run(run_agent(task, workspace=workspace, on_text=on_text))

    console.print()
    console.print(f"[dim]Turns: {result['turns']}  "
                  f"Tokens: {result['input_tokens']}+{result['output_tokens']}  "
                  f"Log: {result.get('log_path', 'n/a')}[/dim]")

    if result.get("abandoned"):
        if result.get("error"):
            console.print(f"[red]Error: {result['error']}[/red]")
        console.print("[yellow]Task was abandoned or hit max turns.[/yellow]")
        raise typer.Exit(1)


@app.command()
def evolve(
    hint: Annotated[
        str,
        typer.Option("--hint", "-h", help="Evolution hint for the agent"),
    ] = "",
) -> None:
    """Trigger one round of self-evolution."""
    console.print("[bold]Pano Evolution[/bold]")
    if hint:
        console.print(f"[bold]Hint:[/bold] {hint}")
    console.print()

    def on_text(text: str) -> None:
        console.print(text)

    from pano.config import PanoSettings, load_genome_config
    from pano.core.evolver import evolve as do_evolve

    settings = PanoSettings()
    genome_config = load_genome_config()
    config = dict(genome_config)
    config["model"] = settings.model
    config["api_key"] = settings.api_key
    config["api_base"] = settings.api_base

    result = asyncio.run(do_evolve(config=config, hint=hint, on_text=on_text))

    console.print()
    gen = result.get("generation", "?")
    if result.get("success"):
        diff = result.get("diff_summary", "")
        console.print(f"[green]✓ Gen{gen} 进化成功[/green]")
        if diff:
            console.print(f"[dim]{diff}[/dim]")
        console.print(f"[dim]Commit: {result.get('git_commit', 'n/a')}[/dim]")
    else:
        violations = result.get("violations", [])
        console.print(f"[red]✗ Gen{gen} 进化失败，已回滚[/red]")
        for v in violations:
            console.print(f"  [red]{v}[/red]")
        raise typer.Exit(1)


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
        ts = entry.get("timestamp", "?")
        passed = "✓" if entry.get("test_passed") else "✗"
        console.print(f"  gen{gen}  {ts}  {passed}")
