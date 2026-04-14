"""Evolution utilities — context readers, logging, and prompt builders.

Extracted from evolver.py to keep the pipeline orchestration file focused
on the Planner → Coder → Reviewer → commit/revert flow.
"""

from __future__ import annotations

import datetime
import json
from typing import Any

from pano import PROJECT_ROOT
from pano.core.failure_patterns import build_failure_context
from pano.genome.prompts import load_evolution_prompt

EVOLUTION_LOG = PROJECT_ROOT / "logs" / "evolution.jsonl"
GENOME_DIR = PROJECT_ROOT / "src" / "pano" / "genome"
SRC_DIR = PROJECT_ROOT / "src" / "pano"
WORK_LOGS_DIR = PROJECT_ROOT / "logs" / "runs"
TRACE_DIR = PROJECT_ROOT / "logs" / "traces"


def emit(on_text: Any, phase: str, detail: str) -> None:
    """Structured progress callback: [phase] detail."""
    if on_text:
        on_text(f"  [{phase}] {detail}")


def next_generation() -> int:
    """Determine next generation number from evolution log."""
    if not EVOLUTION_LOG.exists():
        return 1
    lines = EVOLUTION_LOG.read_text().strip().splitlines()
    if not lines:
        return 1
    try:
        last = json.loads(lines[-1])
        return last.get("generation", 0) + 1
    except (json.JSONDecodeError, KeyError):
        return len(lines) + 1


def _extract_focus_files(plan: str) -> set[str]:
    """Extract file paths mentioned in a Planner's plan text."""
    import re
    matches = re.findall(r"`?([a-zA-Z_/]+\.py)`?", plan)
    normalized: set[str] = set()
    for m in matches:
        for prefix in ("src/pano/", "pano/"):
            if m.startswith(prefix):
                m = m[len(prefix):]
        normalized.add(m)
    return normalized


def read_genome_source(focus_files: set[str] | None = None) -> str:
    """Build a project map. Focused files get full source or extended index."""
    INLINE_THRESHOLD = 200

    parts: list[str] = []
    parts.append("## 项目目录 (src/pano/)\n")

    for path in sorted(SRC_DIR.rglob("*.py")):
        if "__pycache__" in str(path):
            continue
        rel = str(path.relative_to(SRC_DIR))
        content = path.read_text(encoding="utf-8")
        lines = content.splitlines()

        is_focus = focus_files and rel in focus_files
        first_doc = ""
        for line in lines:
            stripped = line.strip().strip('"').strip("'")
            if stripped and not stripped.startswith(
                ("#", "from", "import", "__")
            ):
                first_doc = stripped[:60]
                break

        if is_focus and len(lines) <= INLINE_THRESHOLD:
            numbered = "\n".join(
                f"{i + 1:4d}|{ln}" for i, ln in enumerate(lines)
            )
            parts.append(
                f"### `{rel}` ({len(lines)}L) — **目标文件**\n"
                f"```python\n{numbered}\n```"
            )
        else:
            sigs: list[str] = []
            for i, line in enumerate(lines, 1):
                s = line.lstrip()
                if s.startswith(("def ", "async def ", "class ")):
                    indent = len(line) - len(s)
                    prefix = "  " * (indent // 4)
                    sig = s.split(":", 1)[0].rstrip()
                    sigs.append(f"    L{i} {prefix}{sig}")
            sig_str = "\n".join(sigs[:15]) if sigs else "    (无定义)"
            label = " — **目标文件**" if is_focus else ""
            parts.append(
                f"- `{rel}` ({len(lines)}L){label} — {first_doc}\n{sig_str}"
            )

    toml_path = GENOME_DIR / "config.toml"
    if toml_path.exists():
        content = toml_path.read_text(encoding="utf-8")
        parts.append(f"\n## genome/config.toml\n```toml\n{content}```")

    return "\n".join(parts)


def read_recent_work_log(config: dict) -> str:
    """Read the last N work run log files."""
    n = config.get("evolution", {}).get("recent_work_log_count", 3)
    if not WORK_LOGS_DIR.exists():
        return "（尚无工作日志）"
    log_files = sorted(WORK_LOGS_DIR.glob("run_*.jsonl"))
    recent_files = log_files[-n:]
    if not recent_files:
        return "（尚无工作日志）"
    parts = []
    for f in recent_files:
        content = f.read_text().strip()
        parts.append(f"### {f.name}\n{content}")
    return "\n\n".join(parts)


def build_evolution_messages(
    *,
    genome_source: str,
    recent_evo_log: str,
    recent_work_log: str,
    hint: str,
    task_plan: str = "",
    config: dict | None = None,
) -> tuple[str, str]:
    """Build (system_prompt, user_task) for Coder in evolution mode.

    If task_plan mentions specific files, rebuilds genome_source with focus.
    """
    system = load_evolution_prompt(config)

    if task_plan:
        focus = _extract_focus_files(task_plan)
        if focus:
            genome_source = read_genome_source(focus_files=focus)

    sections: list[str] = []
    sections.append(genome_source)
    sections.append("## 近期进化日志\n\n" + recent_evo_log)
    sections.append("## 近期工作日志\n\n" + recent_work_log)

    failure_ctx = build_failure_context()
    if failure_ctx:
        sections.append(failure_ctx)

    if task_plan:
        sections.append(
            f"## Planner 制定的任务计划\n\n{task_plan}\n\n"
            "请严格按照上述计划执行修改。"
        )
    elif hint:
        sections.append(f"## 人类提示\n\n{hint}")
    else:
        sections.append(
            "## 任务\n\n"
            "审阅上方源代码，找到一个可以改进的点，实现修改。"
            "系统会自动验证你的修改。说明你的改进理由。"
        )

    return system, "\n\n---\n\n".join(sections)


def build_repair_prompt(violations: list[str], attempt: int) -> str:
    """Build a repair prompt from previous violations."""
    lines = [f"你的第 {attempt - 1} 次修改未通过验证。失败原因：\n"]
    for v in violations:
        lines.append(f"- {v}")
    lines.append(
        "\n请阅读当前代码状态（你之前的修改仍在），分析错误原因，修复它。"
        "注意：不要重新开始，基于当前状态继续修复。"
    )
    return "\n".join(lines)


def append_log(record: dict) -> None:
    """Append a record to evolution.jsonl."""
    EVOLUTION_LOG.parent.mkdir(parents=True, exist_ok=True)
    with open(EVOLUTION_LOG, "a", encoding="utf-8") as f:
        f.write(json.dumps(record, ensure_ascii=False) + "\n")


def now_iso() -> str:
    return datetime.datetime.now(datetime.UTC).isoformat()


def make_fail_record(
    generation: int,
    attempts: int,
    all_violations: list[list[str]],
    hint: str,
    *,
    coder_result: dict | None = None,
) -> dict:
    record: dict = {
        "timestamp": now_iso(),
        "generation": generation,
        "attempts": attempts,
        "all_violations": all_violations,
        "test_passed": False,
        "reverted": True,
        "hint": hint,
    }
    if coder_result:
        record["coder_diagnostics"] = {
            "tool_distribution": coder_result.get("tool_distribution", {}),
            "has_edit": coder_result.get("has_edit", False),
            "failure_reason": coder_result.get("failure_reason", ""),
            "tool_calls_count": coder_result.get("tool_calls_count", 0),
            "errors_count": coder_result.get("errors_count", 0),
        }
    return record


def load_failure_patterns(n: int = 10) -> list[dict]:
    """Load recent failed evolution records for Planner awareness.

    Extracts structured failure patterns: hint, violation type, coder behavior.
    """
    if not EVOLUTION_LOG.exists():
        return []
    lines = EVOLUTION_LOG.read_text(encoding="utf-8").strip().splitlines()
    failures: list[dict] = []
    for line in reversed(lines):
        if len(failures) >= n:
            break
        try:
            record = json.loads(line)
        except json.JSONDecodeError:
            continue
        if record.get("reverted") or record.get("test_passed") is False:
            pattern: dict[str, Any] = {
                "generation": record.get("generation", "?"),
                "hint": record.get("hint", ""),
            }
            violations = record.get("all_violations", [])
            if violations:
                flat = [v for sublist in violations for v in sublist]
                pattern["violations"] = flat[:3]
            diag = record.get("coder_diagnostics", {})
            if diag:
                pattern["had_edit"] = diag.get("has_edit", False)
                pattern["failure_reason"] = diag.get("failure_reason", "")
            rv = record.get("reviewer_verdict", "")
            if rv:
                pattern["reviewer_verdict"] = rv
                pattern["reviewer_reason"] = record.get(
                    "reviewer_reason", ""
                )[:80]
            failures.append(pattern)
    failures.reverse()
    return failures


def format_failure_patterns(patterns: list[dict]) -> str:
    """Format failure patterns as a human-readable section for Planner."""
    if not patterns:
        return ""
    lines = ["## 历史进化失败模式（Planner 必须规避）\n"]
    for p in patterns[-5:]:
        gen = p.get("generation", "?")
        hint = p.get("hint", "无 hint")[:60]
        reason = p.get("failure_reason", "")
        had_edit = p.get("had_edit", True)
        violations = p.get("violations", [])
        rv = p.get("reviewer_verdict", "")

        parts = [f"- Gen{gen} [{hint}]"]
        if not had_edit:
            parts.append("→ Coder 未执行 edit_file（死循环）")
        elif reason:
            parts.append(f"→ {reason}")
        elif violations:
            parts.append(f"→ {violations[0][:60]}")
        elif rv == "reject":
            rr = p.get("reviewer_reason", "")
            parts.append(f"→ Reviewer 否决: {rr[:60]}")
        lines.append(" ".join(parts))

    lines.append(
        "\n**要求**: 你的计划必须避免上述失败模式。"
        "如果某类修改反复失败，请选择不同的方向。"
    )
    return "\n".join(lines)


def save_planner_memory(generation: int, plan: str) -> None:
    """Save Planner's reflection to cross-dialogue memory."""
    try:
        from pano.genome.memory import save

        reflection = plan[:200].replace("\n", " ")
        save("planner-plan", f"Gen{generation} 规划(待执行): {reflection}")
    except Exception:
        pass


def save_memory_on_evolve(
    generation: int,
    *,
    success: bool,
    diff: str = "",
    hint: str = "",
    reviewer_reason: str = "",
    coder_diagnostics: dict | None = None,
) -> None:
    """Save evolution result to cross-dialogue memory."""
    try:
        from pano.genome.memory import save

        if success:
            parts = [f"Gen{generation} 进化成功"]
            if hint:
                parts.append(f"目标: {hint[:80]}")
            if reviewer_reason:
                parts.append(f"审阅: {reviewer_reason[:80]}")
            if diff:
                parts.append(f"变更: {diff[:100]}")
            save("evolve", " | ".join(parts))
        else:
            parts = [f"Gen{generation} 进化失败并回滚"]
            if hint:
                parts.append(f"目标: {hint[:80]}")
            if coder_diagnostics:
                fr = coder_diagnostics.get("failure_reason", "")
                has_edit = coder_diagnostics.get("has_edit", False)
                if fr:
                    parts.append(f"原因: {fr}")
                if not has_edit:
                    parts.append("Coder未执行edit")
            save("evolve", " | ".join(parts))
    except Exception:
        pass


def save_evolution_trace(
    generation: int,
    *,
    hint: str = "",
    plan: str = "",
    plan_review: dict | None = None,
    coder_result: dict | None = None,
    pytest_passed: bool | None = None,
    violations: list[list[str]] | None = None,
    reviewer_info: dict | None = None,
    final_outcome: str = "",
    commit_hash: str = "",
) -> None:
    """Persist a structured trace of an evolution cycle for post-mortem analysis.

    Saved as individual JSON files under logs/traces/gen{N}.json.
    """
    TRACE_DIR.mkdir(parents=True, exist_ok=True)
    trace: dict[str, Any] = {
        "timestamp": now_iso(),
        "generation": generation,
        "hint": hint,
        "outcome": final_outcome,
    }

    if plan:
        trace["planner"] = {"plan": plan[:2000]}

    if plan_review:
        trace["plan_review"] = plan_review

    if coder_result:
        trace["coder"] = {
            "tool_calls_count": coder_result.get("tool_calls_count", 0),
            "errors_count": coder_result.get("errors_count", 0),
            "has_edit": coder_result.get("has_edit", False),
            "elapsed_seconds": coder_result.get("elapsed_seconds", 0),
            "tool_distribution": coder_result.get("tool_distribution", {}),
            "failure_reason": coder_result.get("failure_reason", ""),
            "output_excerpt": (coder_result.get("output", "") or "")[:500],
        }

    if pytest_passed is not None:
        trace["pytest"] = {
            "passed": pytest_passed,
            "violations": violations or [],
        }

    if reviewer_info:
        trace["reviewer"] = {
            "verdict": reviewer_info.get("verdict", ""),
            "reason": reviewer_info.get("reason", "")[:300],
            "accepted": reviewer_info.get("accepted", False),
        }

    if commit_hash:
        trace["commit"] = commit_hash

    path = TRACE_DIR / f"gen{generation}.json"
    try:
        path.write_text(
            json.dumps(trace, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
    except Exception:
        pass


def load_recent_traces(n: int = 5) -> list[dict]:
    """Load the N most recent evolution traces for analysis."""
    if not TRACE_DIR.exists():
        return []
    files = sorted(TRACE_DIR.glob("gen*.json"))
    traces: list[dict] = []
    for f in files[-n:]:
        try:
            traces.append(json.loads(f.read_text(encoding="utf-8")))
        except (json.JSONDecodeError, OSError):
            continue
    return traces
