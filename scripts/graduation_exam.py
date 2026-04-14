"""Seed 3.0 Graduation Exam — automated 10+1 round E2E evolution test.

Run: uv run python scripts/graduation_exam.py

Collects structured results in logs/graduation/ for G1-G6 evaluation.
"""

from __future__ import annotations

import asyncio
import json
import time
from pathlib import Path

PROJECT_ROOT = Path(__file__).parent.parent
RESULTS_DIR = PROJECT_ROOT / "logs" / "graduation"

HINTS: list[dict[str, str]] = [
    {
        "id": "H1",
        "hint": "改进 list_dir：.toml 文件也显示行数",
        "difficulty": "简单",
        "target": "基本 edit 能力",
    },
    {
        "id": "H2",
        "hint": "在 compress.py 中添加 count_messages 辅助函数",
        "difficulty": "简单",
        "target": "新增函数",
    },
    {
        "id": "H3",
        "hint": "优化 read_file：当 offset 超出文件范围时返回友好错误信息",
        "difficulty": "中等",
        "target": "边界条件处理",
    },
    {
        "id": "H4",
        "hint": "增强 edit_file 的错误反馈：匹配失败时显示最相似的 3 行",
        "difficulty": "中等",
        "target": "逻辑增强",
    },
    {
        "id": "H5",
        "hint": "为 memory.py 添加 search 函数：支持按关键词搜索记忆条目",
        "difficulty": "中等",
        "target": "新增功能",
    },
    {
        "id": "H6",
        "hint": "优化 guardrails.py：将重复检测阈值从硬编码改为可配置",
        "difficulty": "中等",
        "target": "配置化改造",
    },
    {
        "id": "H7",
        "hint": "改进 bash_tool：命令执行超时时返回已收集的部分输出",
        "difficulty": "较难",
        "target": "复杂行为增强",
    },
    {
        "id": "H8",
        "hint": "在 context.py 中增加 build_tool_usage_summary：统计近 5 轮进化的工具使用分布",
        "difficulty": "较难",
        "target": "跨文件新功能",
    },
    {
        "id": "H9",
        "hint": "优化 evolver 的 retry 逻辑：第二次重试使用更小的任务范围（只修复具体失败点）",
        "difficulty": "难",
        "target": "流程逻辑重构",
    },
    {
        "id": "H10",
        "hint": "为 Planner 增加 dry_run 模式：只输出计划不执行，用于调试",
        "difficulty": "难",
        "target": "系统级功能",
    },
    {
        "id": "H11",
        "hint": "",
        "difficulty": "自主",
        "target": "G2 验证：无 hint 自主进化",
    },
]


def _build_config() -> dict:
    """Build a fully resolved config (genome + model/api credentials)."""
    from pano.config import PanoSettings, load_genome_config

    settings = PanoSettings()
    config = load_genome_config()
    resolved = settings.resolve_model()
    config["model"] = resolved["model"]
    config["api_key"] = resolved["api_key"]
    config["api_base"] = resolved["api_base"]
    return config


async def run_single_evolution(hint_entry: dict[str, str]) -> dict:
    """Run one evolution round and collect structured result."""
    config = _build_config()
    hint_id = hint_entry["id"]
    hint = hint_entry["hint"]

    progress_log: list[str] = []

    def on_text(msg: str) -> None:
        progress_log.append(msg)
        print(f"  {msg}")

    print(f"\n{'='*60}")
    print(f"  {hint_id}: {hint or '(无 hint 自主进化)'}")
    print(f"  难度: {hint_entry['difficulty']} | 目标: {hint_entry['target']}")
    print(f"{'='*60}")

    start = time.time()
    try:
        from pano.core.evolver import evolve

        result = await evolve(config=config, hint=hint, on_text=on_text)
    except Exception as e:
        result = {"success": False, "error": str(e)}
    elapsed = time.time() - start

    return {
        "hint_id": hint_id,
        "hint": hint,
        "difficulty": hint_entry["difficulty"],
        "target": hint_entry["target"],
        "success": result.get("success", False),
        "generation": result.get("generation", "?"),
        "elapsed_seconds": round(elapsed, 1),
        "plan_rejected": result.get("plan_rejected", False),
        "reviewer_verdict": result.get("reviewer", {}).get("verdict", "")
        if isinstance(result.get("reviewer"), dict)
        else result.get("reviewer_verdict", ""),
        "error": result.get("error", ""),
        "progress_log": progress_log,
    }


def generate_report(results: list[dict]) -> str:
    """Generate graduation exam report from results."""
    lines = ["# Seed 3.0 毕业考报告\n"]

    total = len(results)
    passed = sum(1 for r in results if r["success"])
    directed = [r for r in results if r["hint"]]
    directed_passed = sum(1 for r in directed if r["success"])
    autonomous = [r for r in results if not r["hint"]]
    auto_passed = sum(1 for r in autonomous if r["success"])

    lines.append(f"## 总体结果: {passed}/{total} 通过\n")
    lines.append(f"- 定向进化: {directed_passed}/{len(directed)}")
    rate = directed_passed / len(directed) * 100 if directed else 0
    lines.append(f"  成功率: {rate:.0f}%")
    lines.append(f"- 自主进化: {auto_passed}/{len(autonomous)}\n")

    lines.append("## G1-G6 毕业标准评估\n")
    g1 = "✅ PASS" if rate >= 60 else "❌ FAIL"
    lines.append(f"| G1 | 定向进化成功率 ≥ 60% | {rate:.0f}% | {g1} |")
    g2 = "✅ PASS" if auto_passed > 0 else "❌ FAIL"
    lines.append(f"| G2 | 至少 1 次无 hint 成功 | {auto_passed} 次 | {g2} |")

    dead_loops = sum(
        1 for r in results
        if not r["success"] and "dead_loop" in str(r.get("progress_log", []))
    )
    g3 = "✅ PASS" if dead_loops == 0 else f"❌ FAIL ({dead_loops} 次)"
    lines.append(f"| G3 | 零死循环 | {dead_loops} 次 | {g3} |")
    lines.append("| G4 | 失败可诊断 | 见详细结果 | 人工验收 |")
    lines.append("| G5 | 单文件≤300行 | 已在 3.0-A 验收 | ✅ PASS |")
    lines.append("| G6 | 文档完整同步 | 已在 3.0-A 验收 | ✅ PASS |\n")

    lines.append("## 详细结果\n")
    lines.append("| # | hint | 难度 | 结果 | 耗时 | 备注 |")
    lines.append("|---|------|------|------|------|------|")
    for r in results:
        status = "✅" if r["success"] else "❌"
        note = ""
        if r["plan_rejected"]:
            note = "Plan 被否决"
        elif r["error"]:
            note = r["error"][:40]
        elif r["reviewer_verdict"]:
            note = f"reviewer: {r['reviewer_verdict']}"
        h = r["hint"][:30] if r["hint"] else "(自主)"
        lines.append(
            f"| {r['hint_id']} | {h} | {r['difficulty']} "
            f"| {status} | {r['elapsed_seconds']}s | {note} |"
        )

    return "\n".join(lines)


async def main() -> None:
    RESULTS_DIR.mkdir(parents=True, exist_ok=True)

    print("\n" + "=" * 60)
    print("  Seed 3.0 毕业考 — 10+1 轮 E2E 进化实验")
    print("=" * 60)

    results: list[dict] = []
    for entry in HINTS:
        result = await run_single_evolution(entry)
        results.append(result)

        result_file = RESULTS_DIR / f"{entry['id']}.json"
        result_file.write_text(
            json.dumps(result, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )

    summary_file = RESULTS_DIR / "summary.json"
    summary_file.write_text(
        json.dumps(results, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )

    report = generate_report(results)
    report_file = RESULTS_DIR / "report.md"
    report_file.write_text(report, encoding="utf-8")

    print("\n" + "=" * 60)
    print(report)
    print("=" * 60)
    print(f"\n结果已保存到: {RESULTS_DIR}")


if __name__ == "__main__":
    asyncio.run(main())
