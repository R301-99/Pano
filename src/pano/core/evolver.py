"""Evolver — the evolution pipeline engine.

Pipeline: Planner → Coder → pytest → Reviewer → commit/revert

v2.99: Enhanced diagnostics —
  - Structured failure_reason in results (dead_loop/no_edit/test_fail/etc.)
  - Coder behavior analysis (tool_distribution, has_edit)
  - Failure diagnosis for Chat Agent post-mortem
"""

from __future__ import annotations

import datetime
import json
from pathlib import Path
from typing import Any

from pano.core.constitution import check_quick, check_self
from pano.core.context import build_evolution_history
from pano.core.git_ops import (
    changed_files_from,
    commit,
    diff_from,
    diff_summary,
    revert,
    snapshot,
)
from pano.genome.prompts import load_evolution_prompt

PROJECT_ROOT = Path(__file__).parent.parent.parent.parent
EVOLUTION_LOG = PROJECT_ROOT / "logs" / "evolution.jsonl"
GENOME_DIR = PROJECT_ROOT / "src" / "pano" / "genome"
SRC_DIR = PROJECT_ROOT / "src" / "pano"
WORK_LOGS_DIR = PROJECT_ROOT / "logs" / "runs"


def _emit(on_text: Any, phase: str, detail: str) -> None:
    """Structured progress callback: [phase] detail."""
    if on_text:
        on_text(f"  [{phase}] {detail}")


async def evolve(
    *,
    config: dict[str, Any],
    hint: str = "",
    on_text: Any = None,
    dry_run: bool = False,
) -> dict[str, Any]:
    """Execute one evolution cycle: Planner → Coder → Reviewer → commit.

    dry_run=True stops after Planner phase (no Coder execution).
    """
    generation = _next_generation()
    max_fix_attempts = config.get("evolution", {}).get("max_attempts", 3)

    if not dry_run:
        snapshot_ref = snapshot(f"pre-evolve-gen{generation}")
    else:
        snapshot_ref = ""

    # --- Phase 0: Planner designs task plan ---
    task_plan = ""
    reviewer_cfg = config.get("reviewer", {})

    if reviewer_cfg.get("enabled", True) and hint:
        _emit(on_text, "planner", "规划中...")

        from pano.core.planner import plan_task

        task_plan = await plan_task(
            task=hint, config=config, is_evolution=True,
        )
        if task_plan:
            preview = task_plan[:120].replace("\n", " ")
            _emit(on_text, "planner", preview + "...")

        if task_plan and task_plan != hint:
            _save_planner_memory(generation, task_plan)

    if dry_run:
        return {
            "success": True,
            "generation": generation,
            "dry_run": True,
            "plan": task_plan,
        }

    # --- Phase 1: Coder executes plan ---
    _emit(on_text, "coder", "准备执行...")
    genome_source = _read_genome_source()
    recent_evo_log = build_evolution_history()
    recent_work_log = _read_recent_work_log(config)

    system_prompt, task = _build_evolution_messages(
        genome_source=genome_source,
        recent_evo_log=recent_evo_log,
        recent_work_log=recent_work_log,
        hint=hint,
        task_plan=task_plan,
    )

    from pano.core.planner import invoke_coder

    evo_config = dict(config)
    evo_config["agent"] = dict(config.get("agent", {}))

    agent_reasoning = ""
    all_violations: list[list[str]] = []
    pytest_passed = False

    for fix_attempt in range(1, max_fix_attempts + 1):
        if fix_attempt > 1:
            repair_task = _build_repair_prompt(
                all_violations[-1], fix_attempt
            )
            _emit(
                on_text, "fix",
                f"{fix_attempt}/{max_fix_attempts} 修复中...",
            )
            result = await invoke_coder(
                plan=repair_task,
                config=evo_config,
                workspace=str(SRC_DIR),
                on_text=on_text,
                system_prompt=system_prompt,
                evolution_mode=True,
            )
        else:
            result = await invoke_coder(
                plan=task,
                config=evo_config,
                workspace=str(SRC_DIR),
                on_text=on_text,
                system_prompt=system_prompt,
                evolution_mode=True,
            )

        agent_reasoning = result.get("output", "")
        coder_stats = (
            f"tools={result.get('tool_calls_count', '?')}"
            f" errors={result.get('errors_count', '?')}"
            f" time={result.get('elapsed_seconds', '?')}s"
            f" edits={'✓' if result.get('has_edit') else '✗'}"
        )
        _emit(on_text, "coder", f"完成 ({coder_stats})")

        coder_failure = result.get("failure_reason", "")
        if coder_failure:
            _emit(on_text, "coder", f"异常: {coder_failure}")

        if not result.get("has_edit") and fix_attempt == 1:
            _emit(
                on_text, "coder",
                "警告: Coder 未执行任何 edit_file，可能陷入读取循环",
            )
            _emit(on_text, "coder", "跳过重试，直接标记失败")
            revert(snapshot_ref)
            record = _make_fail_record(
                generation, 1, [["Coder 未执行 edit_file"]], hint,
                coder_result=result,
            )
            _append_log(record)
            _save_memory_on_evolve(
                generation, success=False, hint=hint,
                coder_diagnostics=result,
            )
            return {"success": False, "generation": generation, **record}

        _emit(on_text, "pytest", "验证中...")
        passed, violations = check_quick(snapshot_ref)
        if passed:
            _emit(on_text, "pytest", "通过 ✓")
            pytest_passed = True
            break
        all_violations.append(violations)
        for v in violations:
            _emit(on_text, "pytest", f"✗ {v}")

    if not pytest_passed:
        revert(snapshot_ref)
        record = _make_fail_record(
            generation, max_fix_attempts, all_violations, hint,
            coder_result=result,
        )
        _append_log(record)
        _save_memory_on_evolve(generation, success=False, hint=hint)
        return {"success": False, "generation": generation, **record}

    # --- Phase 2: Reviewer independently reviews ---
    review_info: dict[str, Any] = {}

    if reviewer_cfg.get("enabled", True):
        _emit(on_text, "reviewer", "独立审阅中...")
        review_info = await _run_reviewer(
            snapshot_ref=snapshot_ref,
            agent_reasoning=agent_reasoning,
            config=config,
            on_text=on_text,
        )
        verdict = review_info.get("verdict", "?")
        _emit(on_text, "reviewer", f"结论: {verdict}")

        if not review_info.get("accepted", False):
            revert(snapshot_ref)
            record = {
                "timestamp": _now_iso(),
                "generation": generation,
                "reviewer_verdict": review_info.get("verdict", "reject"),
                "reviewer_reason": review_info.get("reason", ""),
                "test_passed": True,
                "reverted": True,
                "hint": hint,
                "coder_diagnostics": {
                    "tool_distribution": result.get(
                        "tool_distribution", {}
                    ),
                    "has_edit": result.get("has_edit", False),
                    "failure_reason": review_info.get("reason", ""),
                },
            }
            _append_log(record)
            _save_memory_on_evolve(generation, success=False, hint=hint)
            return {"success": False, "generation": generation, **record}

    # --- Phase 3: Self-check ---
    _emit(on_text, "selfcheck", "自检中...")
    self_ok = await check_self(config)
    if not self_ok:
        _emit(on_text, "selfcheck", "自检失败 ✗")
        revert(snapshot_ref)
        record = {
            "timestamp": _now_iso(),
            "generation": generation,
            "self_check_failed": True,
            "test_passed": True,
            "reverted": True,
            "hint": hint,
        }
        _append_log(record)
        _save_memory_on_evolve(generation, success=False, hint=hint)
        return {"success": False, "generation": generation, **record}
    _emit(on_text, "selfcheck", "通过 ✓")

    # --- Phase 4: Commit ---
    diff = diff_summary()
    commit_hash = commit(f"evolve: gen{generation}")
    files = changed_files_from(snapshot_ref)
    _emit(on_text, "commit", f"{commit_hash[:8]} ({len(files)} files)")

    record = {
        "timestamp": _now_iso(),
        "generation": generation,
        "diff_summary": diff,
        "files_changed": files,
        "test_passed": True,
        "human_verdict": None,
        "git_commit": commit_hash,
        "hint": hint,
        "reviewer": {
            "verdict": review_info.get("verdict", "n/a"),
            "reason": review_info.get("reason", ""),
        }
        if review_info
        else None,
    }
    _append_log(record)
    _save_memory_on_evolve(
        generation, success=True, diff=diff, hint=hint,
        reviewer_reason=review_info.get("reason", ""),
    )
    return {"success": True, "generation": generation, **record}


# ---- Reviewer integration (independent, single round) ----


async def _run_reviewer(
    *,
    snapshot_ref: str,
    agent_reasoning: str,
    config: dict[str, Any],
    on_text: Any = None,
) -> dict[str, Any]:
    """Run Reviewer: one review, optional one tweak. No rework."""
    from pano.core.reviewer import apply_tweaks, review

    diff_text = diff_from(snapshot_ref)

    code_exts = (".py", ".toml", ".json", ".yaml", ".yml", ".cfg")
    log_only_patterns = ("logs/", "memory.jsonl")
    all_changed = changed_files_from(snapshot_ref)
    substantive = [
        f for f in all_changed
        if any(f.endswith(ext) for ext in code_exts)
        and not any(p in f for p in log_only_patterns)
    ]
    if not substantive:
        _emit(on_text, "reviewer", "无实质性代码修改，自动 reject")
        reason = "Coder 未产生任何实质性文件修改"
        if agent_reasoning:
            fr = ""
            if "budget_exhausted" in agent_reasoning:
                fr = "（预算耗尽，可能陷入读取循环）"
            elif "no_edit" in str(agent_reasoning):
                fr = "（未执行 edit_file）"
            reason += fr
        return {
            "accepted": False,
            "verdict": "reject",
            "reason": reason,
        }

    review_result = await review(
        diff=diff_text,
        reasoning=agent_reasoning,
        config=config,
    )

    verdict = review_result.verdict
    reason_short = review_result.reason[:100]
    _emit(on_text, "reviewer", f"{verdict} — {reason_short}")

    if verdict == "pass":
        return {
            "accepted": True,
            "verdict": "pass",
            "reason": review_result.reason,
        }

    if verdict == "reject":
        return {
            "accepted": False,
            "verdict": "reject",
            "reason": review_result.reason,
        }

    _emit(on_text, "reviewer", "微调中...")
    ok, errors = await apply_tweaks(
        review_result.tweaks, str(SRC_DIR)
    )
    for e in errors:
        _emit(on_text, "tweak", e)

    passed, violations = check_quick(snapshot_ref)
    if not passed:
        for v in violations:
            _emit(on_text, "pytest", f"微调后 ✗ {v}")
        return {
            "accepted": False,
            "verdict": "reject",
            "reason": "微调后 pytest 失败，弃用此次进化",
        }

    return {
        "accepted": True,
        "verdict": "tweak+pass",
        "reason": review_result.reason,
    }


# ---- Prompt builders ----


def _build_evolution_messages(
    *,
    genome_source: str,
    recent_evo_log: str,
    recent_work_log: str,
    hint: str,
    task_plan: str = "",
) -> tuple[str, str]:
    """Build (system_prompt, user_task) for Coder in evolution mode."""
    system = load_evolution_prompt()

    sections: list[str] = []
    sections.append(genome_source)
    sections.append("## 近期进化日志\n\n" + recent_evo_log)
    sections.append("## 近期工作日志\n\n" + recent_work_log)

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


def _build_repair_prompt(violations: list[str], attempt: int) -> str:
    """Build a repair prompt from previous violations."""
    lines = [f"你的第 {attempt - 1} 次修改未通过验证。失败原因：\n"]
    for v in violations:
        lines.append(f"- {v}")
    lines.append(
        "\n请阅读当前代码状态（你之前的修改仍在），分析错误原因，修复它。"
        "注意：不要重新开始，基于当前状态继续修复。"
    )
    return "\n".join(lines)


# ---- Context readers ----


def _next_generation() -> int:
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


def _read_genome_source() -> str:
    """Build a concise project map with function signatures for each file.

    v2.99: Added function/class signature index per file so Planner and Coder
    can locate targets precisely without reading entire files.
    """
    parts: list[str] = []
    parts.append("## 项目目录 (src/pano/)\n")

    for path in sorted(SRC_DIR.rglob("*.py")):
        if "__pycache__" in str(path):
            continue
        rel = path.relative_to(SRC_DIR)
        content = path.read_text(encoding="utf-8")
        lines = content.splitlines()
        first_doc = ""
        for line in lines:
            stripped = line.strip().strip('"').strip("'")
            if stripped and not stripped.startswith(
                ("#", "from", "import", "__")
            ):
                first_doc = stripped[:60]
                break

        sigs: list[str] = []
        for i, line in enumerate(lines, 1):
            s = line.lstrip()
            if s.startswith(("def ", "async def ", "class ")):
                indent = len(line) - len(s)
                prefix = "  " * (indent // 4)
                sig = s.split(":", 1)[0].rstrip()
                sigs.append(f"    L{i} {prefix}{sig}")

        sig_str = "\n".join(sigs[:15]) if sigs else "    (无定义)"
        parts.append(
            f"- `{rel}` ({len(lines)} lines) — {first_doc}\n{sig_str}"
        )

    toml_path = GENOME_DIR / "config.toml"
    if toml_path.exists():
        content = toml_path.read_text(encoding="utf-8")
        parts.append(f"\n## genome/config.toml\n```toml\n{content}```")

    return "\n".join(parts)


def _read_recent_work_log(config: dict) -> str:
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


# ---- Logging helpers ----


def _append_log(record: dict) -> None:
    """Append a record to evolution.jsonl."""
    EVOLUTION_LOG.parent.mkdir(parents=True, exist_ok=True)
    with open(EVOLUTION_LOG, "a", encoding="utf-8") as f:
        f.write(json.dumps(record, ensure_ascii=False) + "\n")


def _now_iso() -> str:
    return datetime.datetime.now(datetime.UTC).isoformat()


def _make_fail_record(
    generation: int,
    attempts: int,
    all_violations: list[list[str]],
    hint: str,
    *,
    coder_result: dict | None = None,
) -> dict:
    record: dict = {
        "timestamp": _now_iso(),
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


def _save_planner_memory(generation: int, plan: str) -> None:
    """Save Planner's reflection to cross-dialogue memory.

    Tagged as [planner-plan] to distinguish from actual results.
    """
    try:
        from pano.genome.memory import save

        reflection = plan[:200].replace("\n", " ")
        save("planner-plan", f"Gen{generation} 规划(待执行): {reflection}")
    except Exception:
        pass


def _save_memory_on_evolve(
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
