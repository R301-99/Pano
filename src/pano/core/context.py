"""Shared read-only context builder for high-level agents.

All three high-level agents (Chat Agent, Planner, Reviewer) share the same
project awareness but have strictly separated roles. This module builds the
shared read-only context they all consume.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

PROJECT_ROOT = Path(__file__).parent.parent.parent.parent
GENOME_DIR = PROJECT_ROOT / "src" / "pano" / "genome"
EVOLUTION_LOG = PROJECT_ROOT / "logs" / "evolution.jsonl"
MEMORY_LOG = PROJECT_ROOT / "logs" / "memory.jsonl"


def build_project_meta() -> str:
    """Build a concise project meta-cognition summary."""
    return (
        "Pano 是一个自进化 coding agent 系统（v2.98）。\n"
        "核心理念：agent 修改自己的代码并通过测试验证。\n"
        "架构：src/pano/ 全部开放修改（仅 tests/ 和 pyproject.toml 保护）\n"
        "  - cli.py（CLI入口）、core/（高级agent）、genome/（核心能力）\n"
        "四角色分层：\n"
        "  高级(只读): Chat Agent(入口调度) → Planner(技术方案) → Reviewer(独立审阅)\n"
        "  中级(执行): Coder(只被Planner调起, workspace=src/pano/)\n"
        "进化流程：Planner 规划 → Coder 编码 → pytest → Reviewer 独立审阅 → commit/revert\n"
        "v2.98 关键特性：\n"
        "  - 进化模式下 Coder 只有 read_file/edit_file/write_file/list_dir（无 bash）\n"
        "  - 工具调用预算（40次）+ 连续错误熔断（5次）\n"
        "  - 自动路径修正（src/pano/ 前缀自动剥离）\n"
        "  - LLM 调用超时保护（120s）\n"
        "宪法铁律：可回滚、测试全绿、能自检"
    )


def build_genome_summary(max_chars: int = 3000) -> str:
    """Build a concise summary of genome/ file structure and key signatures."""
    parts: list[str] = []
    total = 0
    for path in sorted(GENOME_DIR.rglob("*.py")):
        rel = path.relative_to(GENOME_DIR)
        content = path.read_text(encoding="utf-8")
        lines = content.splitlines()
        sigs = [
            ln.strip()
            for ln in lines
            if ln.strip().startswith(("def ", "class ", "async def "))
        ]
        entry = f"- {rel}: {', '.join(sigs[:5])}"
        if total + len(entry) > max_chars:
            break
        parts.append(entry)
        total += len(entry)
    return "\n".join(parts) if parts else "(genome/ 为空)"


def build_evolution_history(n: int = 5) -> str:
    """Read last N evolution log entries as compact text."""
    if not EVOLUTION_LOG.exists():
        return "（尚无进化历史）"
    lines = EVOLUTION_LOG.read_text().strip().splitlines()
    if not lines:
        return "（尚无进化历史）"
    entries: list[str] = []
    for line in lines[-n:]:
        try:
            e = json.loads(line)
            gen = e.get("generation", "?")
            ok = "成功" if not e.get("reverted") else "失败"
            hint = (e.get("hint", "") or "")[:40]
            rv = e.get("reviewer", {})
            rv_str = f" rev={rv.get('verdict', '?')}" if rv else ""
            entries.append(f"Gen{gen} {ok}{rv_str} {hint}")
        except json.JSONDecodeError:
            continue
    return "\n".join(entries) if entries else "（尚无进化历史）"


def build_memory_context(n: int = 10) -> str:
    """Load recent cross-dialogue memory entries."""
    if not MEMORY_LOG.exists():
        return ""
    lines = MEMORY_LOG.read_text(encoding="utf-8").strip().splitlines()
    if not lines:
        return ""
    entries: list[str] = []
    for line in lines[-n:]:
        try:
            m = json.loads(line)
            entries.append(f"[{m.get('source', '?')}] {m.get('content', '')}")
        except json.JSONDecodeError:
            continue
    return "\n".join(entries) if entries else ""


def build_full_context(config: dict[str, Any] | None = None) -> str:
    """Build the complete shared context for senior agents."""
    sections: list[str] = []

    sections.append("## 项目元认知\n" + build_project_meta())
    sections.append("## 代码结构\n" + build_genome_summary())
    sections.append("## 进化历史\n" + build_evolution_history())

    mem = build_memory_context()
    if mem:
        sections.append("## 跨对话记忆\n" + mem)

    return "\n\n".join(sections)
