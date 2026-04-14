# Pano

A self-evolving coding agent system.

**Status**: Seed 2.99 — preparing for Seed 3.0 (final experiment phase)

## Quick Start

```bash
uv sync

./pano --version          # Version check
./pano chat               # Interactive conversation with Pano
./pano work "your task"   # Execute a coding task
./pano evolve --hint "…"  # Trigger directed self-evolution
./pano evolve             # Trigger autonomous self-evolution
./pano log                # View evolution history

uv run pytest             # 162 tests
uv run ruff check         # Lint
```

## Architecture (v2.99)

```
Four-Role Layered Agent System
══════════════════════════════════════
 HIGH-LEVEL (read-only):
   Chat Agent  → intent understanding, dispatch
   Planner     → technical design, invokes Coder
   Reviewer    → independent quality gate

 MID-LEVEL (executor):
   Coder       → minimal context, tool-budget-constrained
══════════════════════════════════════

Evolution Pipeline:
  Planner → Coder → pytest → Reviewer → commit/revert
```

## Project Structure

```
src/pano/           4,699 lines
├── cli.py          CLI entry (chat/work/evolve/log)
├── config.py       pydantic-settings configuration
├── core/           High-level agents + infrastructure
│   ├── chat_agent  Unified entry point
│   ├── planner     Technical design
│   ├── reviewer    Quality gate
│   ├── evolver     Evolution pipeline
│   ├── context     Shared read-only context
│   ├── constitution Iron laws
│   └── git_ops     Git operations
└── genome/         Core capabilities (evolution target)
    ├── agent       Agent loop + cognitive guardrails
    ├── tools       Tool schemas + dispatch
    ├── prompts     System prompts
    ├── compress    Context compression
    ├── memory      Cross-dialogue persistence
    └── tool_impl/  Tool implementations
```

## Documentation

- `docs/pano.md` — Project knowledge hub
- `docs/progress.md` — Progress tracking (source of truth)
- `docs/seed-design.md` — Original Seed technical design
- `docs/ideas.md` — Discussion notes and ideas
- `docs/backlog.md` — Tech debt and open issues
