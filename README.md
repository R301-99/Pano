# Pano

A self-evolving coding agent system.

## Quick Start

```bash
# Install
uv sync

# Run (use ./pano from project root, or uv run pano from anywhere)
./pano --version
./pano work "your task here"
./pano evolve
./pano log

# Test
uv run pytest
```

## Project Structure

```
src/pano/
├── core/           ← Protected scaffolding (runner, evolver, constitution, git_ops)
└── genome/         ← Evolvable agent code (agent loop, tools, prompts, compression)
    └── tool_impl/  ← Tool implementations (ported from MACS)
```

See `docs/seed-design.md` for the full technical design.
