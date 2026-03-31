"""Evolver — the evolution loop engine (v2 with reviewer integration).

Flow:
1. Read context (genome source + evo log + work log + memory)
2. Git snapshot
3. Evolution agent modifies code (max N pytest fix attempts)
4. pytest passes -> Reviewer (up to 2 rounds)
   a. rework -> agent redoes -> pytest -> Reviewer Round 2
   b. pass (+ tweaks) -> apply tweaks -> pytest -> self-check -> commit
   c. reject -> revert
5. Agent self-check (iron law 3)
6. Commit + log + save memory
"""

from __future__ import annotations

import datetime
import json
from pathlib import Path
from typing import Any

from pano.core.constitution import check_quick, check_self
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
WORK_LOGS_DIR = PROJECT_ROOT / "logs" / "runs"


async def evolve(
    *,
    config: dict[str, Any],
    hint: str = "",
    on_text: Any = None,
) -> dict[str, Any]:
    """Execute one round of evolution with reviewer integration."""
    generation = _next_generation()
    max_fix_attempts = config.get("evolution", {}).get("max_attempts", 3)

    genome_source = _read_genome_source()
    recent_evo_log = _read_recent_evolution_log(config)
    recent_work_log = _read_recent_work_log(config)

    snapshot_ref = snapshot(f"pre-evolve-gen{generation}")

    system_prompt, task = _build_evolution_messages(
        genome_source=genome_source,
        recent_evo_log=recent_evo_log,
        recent_work_log=recent_work_log,
        hint=hint,
    )

    from pano.genome.agent import run

    evo_config = dict(config)
    evo_config["agent"] = dict(config.get("agent", {}))

    # --- Phase 1: agent modifies code + pytest fix loop ---
    agent_reasoning = ""
    all_violations: list[list[str]] = []
    pytest_passed = False

    for fix_attempt in range(1, max_fix_attempts + 1):
        if fix_attempt > 1:
            repair_task = _build_repair_prompt(
                all_violations[-1], fix_attempt
            )
            if on_text:
                on_text(
                    f"\n[fix {fix_attempt}/{max_fix_attempts}] 修复中..."
                )
            result = await run(
                repair_task,
                config=evo_config,
                workspace=str(GENOME_DIR),
                on_text=on_text,
                system_prompt=system_prompt,
            )
        else:
            result = await run(
                task,
                config=evo_config,
                workspace=str(GENOME_DIR),
                on_text=on_text,
                system_prompt=system_prompt,
            )

        agent_reasoning = result.get("output", "")

        passed, violations = check_quick(snapshot_ref)
        if passed:
            pytest_passed = True
            break
        all_violations.append(violations)
        if on_text:
            for v in violations:
                on_text(f"  [!] {v}")

    if not pytest_passed:
        revert(snapshot_ref)
        record = _make_fail_record(
            generation, max_fix_attempts, all_violations, hint
        )
        _append_log(record)
        _save_memory_on_evolve(generation, success=False)
        return {"success": False, "generation": generation, **record}

    # --- Phase 2: Reviewer ---
    reviewer_cfg = config.get("reviewer", {})
    review_info: dict[str, Any] = {}

    if reviewer_cfg.get("enabled", True):
        review_info = await _run_reviewer_loop(
            snapshot_ref=snapshot_ref,
            agent_reasoning=agent_reasoning,
            config=config,
            evo_config=evo_config,
            system_prompt=system_prompt,
            on_text=on_text,
        )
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
            }
            _append_log(record)
            _save_memory_on_evolve(generation, success=False)
            return {"success": False, "generation": generation, **record}

    # --- Phase 3: Self-check ---
    self_ok = await check_self(config)
    if not self_ok:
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
        _save_memory_on_evolve(generation, success=False)
        return {"success": False, "generation": generation, **record}

    # --- Phase 4: Commit ---
    diff = diff_summary()
    commit_hash = commit(f"evolve: gen{generation}")
    files = changed_files_from(snapshot_ref)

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
            "rounds": review_info.get("rounds_used", 0),
        }
        if review_info
        else None,
    }
    _append_log(record)
    _save_memory_on_evolve(generation, success=True, diff=diff)
    return {"success": True, "generation": generation, **record}


# ---- Reviewer integration ----


async def _run_reviewer_loop(
    *,
    snapshot_ref: str,
    agent_reasoning: str,
    config: dict[str, Any],
    evo_config: dict[str, Any],
    system_prompt: str,
    on_text: Any = None,
) -> dict[str, Any]:
    """Run the reviewer loop (up to max_rounds)."""
    from pano.core.reviewer import apply_tweaks, review

    reviewer_cfg = config.get("reviewer", {})
    max_rounds = reviewer_cfg.get("max_rounds", 2)

    diff_text = diff_from(snapshot_ref)
    genome_summary = _read_genome_source()
    evo_history = _read_recent_evolution_log(config)

    for round_num in range(1, max_rounds + 1):
        if on_text:
            on_text(f"\n[reviewer round {round_num}] 审阅中...")

        review_result = await review(
            diff=diff_text,
            reasoning=agent_reasoning,
            config=config,
            genome_summary=genome_summary,
            evolution_history=evo_history,
            round_num=round_num,
        )

        if on_text:
            verdict_str = review_result.verdict
            reason_str = review_result.reason[:80]
            on_text(f"  Reviewer: {verdict_str} — {reason_str}")

        if review_result.verdict == "pass":
            if review_result.tweaks:
                if on_text:
                    on_text("  Reviewer 微调中...")
                _, errors = await apply_tweaks(
                    review_result.tweaks, str(GENOME_DIR)
                )
                if errors and on_text:
                    for e in errors:
                        on_text(f"  [tweak error] {e}")

                passed, violations = check_quick(snapshot_ref)
                if not passed:
                    if on_text:
                        for v in violations:
                            on_text(f"  [!] {v}")
                    return {
                        "accepted": False,
                        "verdict": "reject",
                        "reason": "Reviewer 微调后 pytest 失败",
                        "rounds_used": round_num,
                    }

            return {
                "accepted": True,
                "verdict": "pass",
                "reason": review_result.reason,
                "rounds_used": round_num,
            }

        if review_result.verdict == "reject":
            return {
                "accepted": False,
                "verdict": "reject",
                "reason": review_result.reason,
                "rounds_used": round_num,
            }

        # verdict == "rework"
        if round_num >= max_rounds:
            return {
                "accepted": False,
                "verdict": "reject",
                "reason": (
                    f"Reviewer 打回但已达最大轮次: "
                    f"{review_result.reason}"
                ),
                "rounds_used": round_num,
            }

        rework_prompt = _build_rework_prompt(review_result.guidance)
        if on_text:
            on_text("  Agent 按 reviewer 指导重做...")

        from pano.genome.agent import run

        rework_result = await run(
            rework_prompt,
            config=evo_config,
            workspace=str(GENOME_DIR),
            on_text=on_text,
            system_prompt=system_prompt,
        )
        agent_reasoning = rework_result.get("output", "")

        passed, violations = check_quick(snapshot_ref)
        if not passed:
            if on_text:
                for v in violations:
                    on_text(f"  [!] {v}")
            return {
                "accepted": False,
                "verdict": "reject",
                "reason": "Rework 后 pytest 失败",
                "rounds_used": round_num,
            }

        diff_text = diff_from(snapshot_ref)

    return {
        "accepted": True,
        "verdict": "pass",
        "reason": "默认通过",
        "rounds_used": max_rounds,
    }


# ---- Prompt builders ----


def _build_evolution_messages(
    *,
    genome_source: str,
    recent_evo_log: str,
    recent_work_log: str,
    hint: str,
) -> tuple[str, str]:
    """Build (system_prompt, user_task) for evolution.

    Separates system prompt from context so run() can set them properly.
    """
    system = load_evolution_prompt()

    sections: list[str] = []
    sections.append("## 当前 genome/ 源代码\n\n" + genome_source)
    sections.append("## 近期进化日志\n\n" + recent_evo_log)
    sections.append("## 近期工作日志\n\n" + recent_work_log)

    if hint:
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
    lines = [f"你的第 {attempt - 1} 次修改未通过验证。以下是失败原因：\n"]
    for v in violations:
        lines.append(f"- {v}")
    lines.append(
        "\n请阅读当前代码状态（你之前的修改仍在），分析错误原因，修复它。"
        "注意：不要重新开始，基于当前状态继续修复。"
    )
    return "\n".join(lines)


def _build_rework_prompt(guidance: str) -> str:
    """Build a prompt for the agent to rework based on reviewer guidance."""
    return (
        f"Reviewer 要求你重做修改。以下是审阅意见：\n\n{guidance}\n\n"
        "请基于当前代码状态，按照审阅意见重新修改。"
    )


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
    """Read all Python source files in genome/ into a single string."""
    parts: list[str] = []
    for path in sorted(GENOME_DIR.rglob("*.py")):
        rel = path.relative_to(GENOME_DIR)
        content = path.read_text(encoding="utf-8")
        parts.append(f"### {rel}\n```python\n{content}```")

    toml_path = GENOME_DIR / "config.toml"
    if toml_path.exists():
        content = toml_path.read_text(encoding="utf-8")
        parts.append(f"### config.toml\n```toml\n{content}```")

    return "\n\n".join(parts)


def _read_recent_evolution_log(config: dict) -> str:
    """Read the last N entries from evolution.jsonl."""
    n = config.get("evolution", {}).get("recent_log_count", 5)
    if not EVOLUTION_LOG.exists():
        return "（尚无进化历史）"
    lines = EVOLUTION_LOG.read_text().strip().splitlines()
    recent = lines[-n:]
    if not recent:
        return "（尚无进化历史）"
    return "\n".join(recent)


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
) -> dict:
    return {
        "timestamp": _now_iso(),
        "generation": generation,
        "attempts": attempts,
        "all_violations": all_violations,
        "test_passed": False,
        "reverted": True,
        "hint": hint,
    }


def _save_memory_on_evolve(
    generation: int, *, success: bool, diff: str = ""
) -> None:
    """Save evolution result to cross-dialogue memory."""
    try:
        from pano.genome.memory import save

        if success:
            save("evolve", f"Gen{generation} 进化成功: {diff[:200]}")
        else:
            save("evolve", f"Gen{generation} 进化失败并回滚")
    except Exception:
        pass
