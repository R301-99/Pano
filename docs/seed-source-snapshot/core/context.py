"""Shared read-only context builder for high-level agents.

All three high-level agents (Chat Agent, Planner, Reviewer) share the same
project awareness but have strictly separated roles. This module builds the
shared read-only context they all consume.
"""

from __future__ import annotations

import json
from typing import Any

from pano import PROJECT_ROOT

GENOME_DIR = PROJECT_ROOT / "src" / "pano" / "genome"
EVOLUTION_LOG = PROJECT_ROOT / "logs" / "evolution.jsonl"
MEMORY_LOG = PROJECT_ROOT / "logs" / "memory.jsonl"


def build_project_meta() -> str:
    """Build a concise project meta-cognition summary."""
    from pano import __version__

    return (
        f"Pano 是一个自进化 coding agent 系统（v{__version__}）。\n"
        "核心理念：agent 修改自己的代码并通过测试验证。\n"
        "架构：src/pano/ 全部开放修改（仅 tests/ 和 pyproject.toml 保护）\n"
        "  - cli.py（CLI入口）、core/（高级agent）、genome/（核心能力）\n"
        "四角色分层：\n"
        "  高级(只读): Chat Agent(入口调度) → Planner(技术方案)"
        " → Reviewer(独立审阅)\n"
        "  中级(执行): Coder(只被Planner调起, workspace=src/pano/)\n"
        "进化流程：Planner 规划 → Coder 编码 → pytest"
        " → Reviewer 独立审阅 → commit/revert\n"
        "核心技术栈：\n"
        "  - LLM调用: litellm.acompletion() (genome/agent.py step()函数)\n"
        "    支持 stream=True 实现逐token流式输出\n"
        "  - 重要: litellm streaming 走 aiohttp，需设 litellm.ssl_verify=False\n"
        "  - CLI: typer + rich (cli.py)，chat命令→chat_agent_decide→路由\n"
        "  - 配置: pydantic-settings (config.py) + toml (genome/config.toml)\n"
        "  - Chat Agent回复: core/chat_agent.py chat_agent_decide()返回\n"
        "    action dict, 当前用litellm.acompletion(非流式)获取\n"
        "v3.0 关键特性：\n"
        "  - Coder 工具: read_file/edit_file/write_file/list_dir/search_in_file\n"
        "  - 认知护栏: 同文件读取≤25次, 连续读取≤15次必须edit\n"
        "  - 工具预算60次(活跃编辑自动扩展到150) + 连续错误熔断8次\n"
        "  - 大文件(>300行)智能摘要: 返回函数索引+前80行\n"
        "  - human-in-loop: 预算/读取限制可由用户输入数字追加\n"
        "宪法铁律：可回滚、测试全绿、能自检"
    )


def _extract_file_deps(lines: list[str]) -> str:
    """Extract imports and key global assignments for dependency awareness."""
    imports: list[str] = []
    globals_: list[str] = []
    for ln in lines:
        stripped = ln.strip()
        if stripped.startswith("from ") and " import " in stripped:
            mod = stripped.split("from ", 1)[1].split(" import")[0].strip()
            if not mod.startswith("pano"):
                imports.append(mod.split(".")[-1])
        elif stripped.startswith("import "):
            mod = stripped.split("import ", 1)[1].split(" as ")[0].split(",")[0].strip()
            if not mod.startswith("pano"):
                imports.append(mod.split(".")[-1])
        elif "=" in stripped and not stripped.startswith(("def ", "class ", "#", "if ", "for ")):
            name = stripped.split("=")[0].strip()
            if name.isidentifier() and name[0].islower() and "(" in stripped:
                rhs = stripped.split("=", 1)[1].strip()
                call = rhs.split("(")[0].strip()
                if call and call[0].isupper():
                    globals_.append(f"{name}={call}()")
    deps = imports[:6]
    if globals_:
        deps.extend(globals_[:3])
    return ", ".join(deps) if deps else ""


def build_genome_summary(max_chars: int = 6000) -> str:
    """Build a concise summary of genome/ and core/ file structure with deps."""
    SRC_DIR = PROJECT_ROOT / "src" / "pano"
    CORE_DIR = SRC_DIR / "core"

    parts: list[str] = []
    total = 0

    scan_targets = [(GENOME_DIR, "genome"), (CORE_DIR, "core")]
    all_files: list[tuple[str, list[str]]] = []

    for scan_dir, _label in scan_targets:
        if not scan_dir.exists():
            continue
        for path in sorted(scan_dir.rglob("*.py")):
            rel = str(path.relative_to(SRC_DIR))
            content = path.read_text(encoding="utf-8")
            all_files.append((rel, content.splitlines()))

    cli_path = SRC_DIR / "cli.py"
    if cli_path.exists():
        content = cli_path.read_text(encoding="utf-8")
        all_files.append(("cli.py", content.splitlines()))

    for rel, lines in all_files:
        sigs = [
            ln.strip()
            for ln in lines
            if ln.strip().startswith(("def ", "class ", "async def "))
        ]
        deps = _extract_file_deps(lines)
        entry = f"- {rel} ({len(lines)}L): {', '.join(sigs[:5])}"
        if deps:
            entry += f"\n  uses: {deps}"
        if total + len(entry) > max_chars:
            break
        parts.append(entry)
        total += len(entry)

    return "\n".join(parts) if parts else "(src/pano/ 为空)"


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


def build_system_health() -> str:
    """Build a system health summary from recent evolution logs."""
    if not EVOLUTION_LOG.exists():
        return "进化系统: 尚无记录"
    lines = EVOLUTION_LOG.read_text().strip().splitlines()
    if not lines:
        return "进化系统: 尚无记录"

    total = len(lines)
    recent_5 = lines[-5:]
    successes = 0
    failures = 0
    common_issues: list[str] = []

    for line in recent_5:
        try:
            e = json.loads(line)
            if e.get("reverted"):
                failures += 1
                diag = e.get("coder_diagnostics", {})
                if diag and not diag.get("has_edit"):
                    common_issues.append("no_edit")
                fr = diag.get("failure_reason", "") if diag else ""
                if fr:
                    common_issues.append(fr)
            else:
                successes += 1
        except json.JSONDecodeError:
            continue

    health = f"总代数 {total} | 最近5代: 成功 {successes} / 失败 {failures}"
    if common_issues:
        from collections import Counter
        top = Counter(common_issues).most_common(2)
        issues_str = ", ".join(f"{k}({v})" for k, v in top)
        health += f" | 常见问题: {issues_str}"
    return health


def build_full_context(config: dict[str, Any] | None = None) -> str:
    """Build the complete shared context for senior agents."""
    sections: list[str] = []

    sections.append("## 项目元认知\n" + build_project_meta())
    sections.append("## 代码结构\n" + build_genome_summary())
    sections.append("## 进化历史\n" + build_evolution_history())
    sections.append("## 系统健康\n" + build_system_health())

    mem = build_memory_context()
    if mem:
        sections.append("## 跨对话记忆\n" + mem)

    return "\n\n".join(sections)
