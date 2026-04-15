"""Evolver — the evolution pipeline engine.

Pipeline: Planner → Coder → pytest → Reviewer → commit/revert

v3.0: Refactored — utility functions extracted to evo_utils.py,
this file focuses purely on pipeline orchestration.
"""

from __future__ import annotations

from typing import Any

from pano.core.constitution import check_quick, check_self
from pano.core.context import build_evolution_history
from pano.core.events import EventBus, set_bus
from pano.core.evo_utils import (
    SRC_DIR,
    append_log,
    build_evolution_messages,
    build_repair_prompt,
    emit,
    make_fail_record,
    next_generation,
    now_iso,
    read_genome_source,
    read_recent_work_log,
    save_evolution_trace,
    save_memory_on_evolve,
    save_planner_memory,
)
from pano.core.failure_patterns import save_failure_pattern
from pano.core.git_ops import (
    changed_files_from,
    commit,
    diff_from,
    diff_summary,
    revert,
    snapshot,
    stash_save,
)


async def evolve(
    *,
    config: dict[str, Any],
    hint: str = "",
    on_text: Any = None,
    dry_run: bool = False,
    confirm_callback: Any = None,
) -> dict[str, Any]:
    """Execute one evolution cycle: Planner → Coder → Reviewer → commit."""
    generation = next_generation()
    max_fix_attempts = config.get("evolution", {}).get("max_attempts", 3)

    bus = EventBus(generation=generation)
    set_bus(bus)
    bus.emit("evolve_start", {"hint": hint, "generation": generation})

    if not dry_run:
        snapshot_ref = snapshot(f"pre-evolve-gen{generation}")
    else:
        snapshot_ref = ""

    # --- Phase 0: Planner designs task plan ---
    task_plan = ""
    reviewer_cfg = config.get("reviewer", {})

    if reviewer_cfg.get("enabled", True) and hint:
        emit(on_text, "planner", "规划中...")
        bus.emit("phase", {"name": "planner", "status": "start"}, agent="planner")

        from pano.core.planner import plan_task

        task_plan = await plan_task(
            task=hint, config=config, is_evolution=True,
        )
        if task_plan:
            preview = task_plan[:120].replace("\n", " ")
            emit(on_text, "planner", preview + "...")

        if task_plan and task_plan != hint:
            save_planner_memory(generation, task_plan)

    if dry_run:
        return {
            "success": True,
            "generation": generation,
            "dry_run": True,
            "plan": task_plan,
        }

    # --- Phase 0.5: Plan pre-review with 1 retry ---
    plan_review: dict[str, Any] | None = None
    if task_plan and task_plan != hint:
        plan_review = await _pre_review_plan(
            plan=task_plan, hint=hint, config=config, on_text=on_text,
        )
        if plan_review and not plan_review.get("feasible", True):
            concerns = plan_review.get("concerns", "")
            suggestion = plan_review.get("suggestion", "")
            emit(on_text, "plan-review", f"方案需修正: {concerns[:80]}")

            from pano.core.planner import plan_task as replan

            revision_task = (
                f"{hint}\n\n## 上一版方案被审阅否决\n"
                f"问题: {concerns}\n建议: {suggestion}\n"
                "请根据以上反馈重新设计方案。"
            )
            task_plan = await replan(
                task=revision_task, config=config, is_evolution=True,
            )
            if task_plan:
                preview = task_plan[:120].replace("\n", " ")
                emit(on_text, "planner", f"修正方案: {preview}...")

            plan_review = await _pre_review_plan(
                plan=task_plan, hint=hint, config=config, on_text=on_text,
            )
            if plan_review and not plan_review.get("feasible", True):
                emit(on_text, "plan-review", "修正后仍被否决，终止进化")
                revert(snapshot_ref)
                record = {
                    "timestamp": now_iso(),
                    "generation": generation,
                    "plan_rejected": True,
                    "plan_concerns": plan_review.get("concerns", ""),
                    "plan_suggestion": plan_review.get("suggestion", ""),
                    "reverted": True,
                    "hint": hint,
                }
                append_log(record)
                save_memory_on_evolve(generation, success=False, hint=hint)
                save_evolution_trace(
                    generation, hint=hint, plan=task_plan,
                    plan_review=plan_review, final_outcome="plan_rejected",
                )
                bus.emit("evolve_end", {"success": False, "reason": "plan_rejected"})
                set_bus(None)
                return {"success": False, "generation": generation, **record}

    # --- Phase 1: Coder executes plan ---
    emit(on_text, "coder", "准备执行...")
    bus.emit("phase", {"name": "coder", "status": "start"}, agent="coder")
    genome_source = read_genome_source()
    recent_evo_log = build_evolution_history()
    recent_work_log = read_recent_work_log(config)

    system_prompt, task = build_evolution_messages(
        genome_source=genome_source,
        recent_evo_log=recent_evo_log,
        recent_work_log=recent_work_log,
        hint=hint,
        task_plan=task_plan,
        config=config,
    )

    from pano.core.planner import invoke_coder

    evo_config = dict(config)
    evo_config["agent"] = dict(config.get("agent", {}))

    all_violations: list[list[str]] = []
    pytest_passed = False
    result: dict[str, Any] = {}

    for fix_attempt in range(1, max_fix_attempts + 1):
        if fix_attempt > 1:
            repair_task = build_repair_prompt(
                all_violations[-1], fix_attempt
            )
            emit(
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
                confirm_callback=confirm_callback,
            )
        else:
            result = await invoke_coder(
                plan=task,
                config=evo_config,
                workspace=str(SRC_DIR),
                on_text=on_text,
                system_prompt=system_prompt,
                evolution_mode=True,
                confirm_callback=confirm_callback,
            )

        coder_stats = (
            f"tools={result.get('tool_calls_count', '?')}"
            f" errors={result.get('errors_count', '?')}"
            f" time={result.get('elapsed_seconds', '?')}s"
            f" edits={'✓' if result.get('has_edit') else '✗'}"
        )
        emit(on_text, "coder", f"完成 ({coder_stats})")

        coder_failure = result.get("failure_reason", "")
        if coder_failure:
            emit(on_text, "coder", f"异常: {coder_failure}")

        # No-edit early exit on first attempt
        if not result.get("has_edit") and fix_attempt == 1:
            emit(on_text, "coder", "警告: Coder 未执行任何 edit_file")
            emit(on_text, "coder", "跳过重试，直接标记失败")
            save_failure_pattern(
                generation, hint, outcome="no_edit",
                failure_reason=result.get("failure_reason", ""),
                tool_distribution=result.get("tool_distribution"),
                errors_count=result.get("errors_count", 0),
                plan_snippet=task_plan[:200] if task_plan else "",
            )
            revert(snapshot_ref)
            record = make_fail_record(
                generation, 1, [["Coder 未执行 edit_file"]], hint,
                coder_result=result,
            )
            append_log(record)
            save_memory_on_evolve(
                generation, success=False, hint=hint,
                coder_diagnostics=result,
            )
            save_evolution_trace(
                generation, hint=hint, plan=task_plan,
                coder_result=result, final_outcome="no_edit",
            )
            bus.emit("evolve_end", {"success": False, "reason": "no_edit"})
            set_bus(None)
            return {"success": False, "generation": generation, **record}

        emit(on_text, "pytest", "验证中...")
        passed, violations = check_quick(snapshot_ref)
        if passed:
            emit(on_text, "pytest", "通过 ✓")
            pytest_passed = True
            break
        all_violations.append(violations)
        for v in violations:
            emit(on_text, "pytest", f"✗ {v}")

    if not pytest_passed:
        save_failure_pattern(
            generation, hint, outcome="pytest_failed",
            failure_reason="; ".join(all_violations[-1][:3]) if all_violations else "",
            changed_files=changed_files_from(snapshot_ref),
            tool_distribution=result.get("tool_distribution"),
            errors_count=result.get("errors_count", 0),
            plan_snippet=task_plan[:200] if task_plan else "",
        )
        revert(snapshot_ref)
        record = make_fail_record(
            generation, max_fix_attempts, all_violations, hint,
            coder_result=result,
        )
        append_log(record)
        save_memory_on_evolve(generation, success=False, hint=hint)
        save_evolution_trace(
            generation, hint=hint, plan=task_plan,
            coder_result=result, pytest_passed=False,
            violations=all_violations, final_outcome="pytest_failed",
        )
        bus.emit("evolve_end", {"success": False, "reason": "pytest_failed"})
        set_bus(None)
        return {"success": False, "generation": generation, **record}

    # --- Phase 2: Reviewer independently reviews ---
    bus.emit("phase", {"name": "reviewer", "status": "start"}, agent="reviewer")
    review_info = await _run_reviewer(
        snapshot_ref=snapshot_ref,
        agent_reasoning=result.get("output", ""),
        config=config,
        on_text=on_text,
    )

    if not review_info.get("accepted", True):
        if result.get("has_edit"):
            stash_save(f"gen{generation}: {hint[:60]}")
            emit(on_text, "stash", f"部分成果已 stash (gen{generation})")
        save_failure_pattern(
            generation, hint, outcome="reviewer_rejected",
            failure_reason=review_info.get("reason", "")[:200],
            changed_files=changed_files_from(snapshot_ref),
            tool_distribution=result.get("tool_distribution"),
            errors_count=result.get("errors_count", 0),
            plan_snippet=task_plan[:200] if task_plan else "",
        )
        revert(snapshot_ref)
        record = {
            "timestamp": now_iso(),
            "generation": generation,
            "reviewer_verdict": review_info.get("verdict", "reject"),
            "reviewer_reason": review_info.get("reason", ""),
            "test_passed": True,
            "reverted": True,
            "hint": hint,
            "coder_diagnostics": {
                "tool_distribution": result.get("tool_distribution", {}),
                "has_edit": result.get("has_edit", False),
                "failure_reason": review_info.get("reason", ""),
            },
        }
        append_log(record)
        save_memory_on_evolve(generation, success=False, hint=hint)
        save_evolution_trace(
            generation, hint=hint, plan=task_plan,
            coder_result=result, pytest_passed=True,
            reviewer_info=review_info, final_outcome="reviewer_rejected",
        )
        bus.emit("evolve_end", {"success": False, "reason": "reviewer_rejected"})
        set_bus(None)
        return {"success": False, "generation": generation, **record}

    # --- Phase 3: Self-check ---
    emit(on_text, "selfcheck", "自检中...")
    self_ok = await check_self(config)
    if not self_ok:
        emit(on_text, "selfcheck", "自检失败 ✗")
        revert(snapshot_ref)
        record = {
            "timestamp": now_iso(),
            "generation": generation,
            "self_check_failed": True,
            "test_passed": True,
            "reverted": True,
            "hint": hint,
        }
        append_log(record)
        save_memory_on_evolve(generation, success=False, hint=hint)
        save_evolution_trace(
            generation, hint=hint, plan=task_plan,
            coder_result=result, pytest_passed=True,
            reviewer_info=review_info, final_outcome="selfcheck_failed",
        )
        bus.emit("evolve_end", {"success": False, "reason": "selfcheck_failed"})
        set_bus(None)
        return {"success": False, "generation": generation, **record}
    emit(on_text, "selfcheck", "通过 ✓")

    # --- Phase 4: Commit ---
    diff = diff_summary()
    commit_hash = commit(f"evolve: gen{generation}")
    files = changed_files_from(snapshot_ref)
    emit(on_text, "commit", f"{commit_hash[:8]} ({len(files)} files)")

    record = {
        "timestamp": now_iso(),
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
    append_log(record)
    save_memory_on_evolve(
        generation, success=True, diff=diff, hint=hint,
        reviewer_reason=review_info.get("reason", ""),
    )
    save_evolution_trace(
        generation, hint=hint, plan=task_plan,
        coder_result=result, pytest_passed=True,
        reviewer_info=review_info, final_outcome="success",
        commit_hash=commit_hash,
    )
    bus.emit("evolve_end", {"success": True, "generation": generation})
    set_bus(None)
    return {"success": True, "generation": generation, **record}


async def _run_reviewer(
    *,
    snapshot_ref: str,
    agent_reasoning: str,
    config: dict[str, Any],
    on_text: Any = None,
) -> dict[str, Any]:
    """Run Reviewer: one review, optional one tweak. No rework."""
    reviewer_cfg = config.get("reviewer", {})
    if not reviewer_cfg.get("enabled", True):
        return {"accepted": True, "verdict": "skip", "reason": "reviewer disabled"}

    emit(on_text, "reviewer", "独立审阅中...")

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
        emit(on_text, "reviewer", "无实质性代码修改，自动 reject")
        reason = "Coder 未产生任何实质性文件修改"
        if agent_reasoning and "budget_exhausted" in agent_reasoning:
            reason += "（预算耗尽，可能陷入读取循环）"
        return {"accepted": False, "verdict": "reject", "reason": reason}

    review_result = await review(
        diff=diff_text, reasoning=agent_reasoning, config=config,
    )

    verdict = review_result.verdict
    reason_short = review_result.reason[:100]
    emit(on_text, "reviewer", f"{verdict} — {reason_short}")

    if verdict == "pass":
        return {"accepted": True, "verdict": "pass", "reason": review_result.reason}

    if verdict == "reject":
        return {"accepted": False, "verdict": "reject", "reason": review_result.reason}

    # tweak
    emit(on_text, "reviewer", "微调中...")
    ok, errors = await apply_tweaks(review_result.tweaks, str(SRC_DIR))
    for e in errors:
        emit(on_text, "tweak", e)

    passed, violations = check_quick(snapshot_ref)
    if not passed:
        for v in violations:
            emit(on_text, "pytest", f"微调后 ✗ {v}")
        return {
            "accepted": False,
            "verdict": "reject",
            "reason": "微调后 pytest 失败，弃用此次进化",
        }

    return {"accepted": True, "verdict": "tweak+pass", "reason": review_result.reason}


async def _pre_review_plan(
    *,
    plan: str,
    hint: str,
    config: dict[str, Any],
    on_text: Any = None,
) -> dict[str, Any]:
    """Run Reviewer's lightweight plan feasibility check."""
    reviewer_cfg = config.get("reviewer", {})
    if not reviewer_cfg.get("enabled", True):
        return {"feasible": True}

    emit(on_text, "plan-review", "方案可行性审阅中...")

    from pano.core.reviewer import review_plan

    result = await review_plan(plan=plan, hint=hint, config=config)
    if result.concerns:
        emit(on_text, "plan-review", result.concerns[:100])
    if result.feasible:
        emit(on_text, "plan-review", "通过 ✓")
    else:
        emit(on_text, "plan-review", f"否决 ✗ — {result.suggestion[:100]}")
    return {
        "feasible": result.feasible,
        "concerns": result.concerns,
        "suggestion": result.suggestion,
    }
