"""Reviewer — independent quality gate for evolution results.

v2.99: Enhanced with Coder behavior pattern awareness.

Reviewer is STRICTLY separated from Planner:
- Reviewer does NOT plan or design solutions
- Reviewer ONLY reviews completed work (diffs)
- Reviewer decides: pass / tweak(once) / reject

This separation ensures unbiased quality assessment.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import litellm

from pano.core.context import build_full_context


@dataclass
class ReviewResult:
    """Result of a reviewer evaluation."""

    verdict: str  # "pass", "tweak", "reject"
    reason: str = ""
    tweaks: list[dict] = field(default_factory=list)
    raw_response: str = ""


REVIEWER_SYSTEM = """\
# 你是 Reviewer — Pano 的独立审阅者

你是一个**独立的**代码审阅模块。你的唯一职责是审阅已完成的代码修改。

## 重要：你不参与规划

- 你不设计方案（那是 Planner 的工作）
- 你不理解用户意图（那是 Chat Agent 的工作）
- 你只看 diff，判断质量

## 审阅原则（按优先级）

1. **正确性**：不引入 bug，不破坏现有功能
2. **模块化**：单一职责，新功能通过新增文件实现
3. **清晰性**：有意义的命名、必要的类型注解
4. **价值性**：有实际改进价值
5. **简洁性**：不引入不必要的复杂度

## 决策选项（JSON 格式回复）

### 1. 通过
```json
{"verdict": "pass", "reason": "简要评价"}
```

### 2. 微调后通过（仅一次机会）
```json
{"verdict": "tweak", "reason": "原因", "tweaks": [\
{"file": "compress.py", "search": "原始片段", "replace": "替换片段"}]}
```
微调仅限小幅修改（命名、注释、格式），不可重写逻辑。

### 3. 否决
```json
{"verdict": "reject", "reason": "具体原因"}
```

## 路径说明

tweaks 中 file 使用相对于 src/pano/ 的路径，例如：
- `genome/compress.py`
- `cli.py`
- `core/context.py`

## 自我反思

- 这个改动与过去成功的方向一致吗？
- 是否重复了已知的失败模式？
- 长期价值如何？

## 判决标准（严格遵守）

**reject 仅用于以下情况：**
- diff 中完全没有 .py 文件的实质性代码修改（只有日志/memory变更）
- 修改完全偏离了任务目标（做的不是该做的事）
- 引入了会导致运行时崩溃的严重bug

**tweak 用于以下情况：**
- 核心功能已实现，但有代码质量问题（位置不当、缺少边界检查、不可达代码等）
- 命名、注释、格式需要改进
- 小范围的逻辑修正

**pass 用于以下情况：**
- 修改符合任务目标，代码质量可接受

## 重要

- 只有一次微调机会
- **你是质量关卡，不是阻碍者。如果核心功能已实现，优先使用 tweak 而非 reject。**
- 只输出 JSON
"""


@dataclass
class PlanReviewResult:
    """Result of a plan feasibility pre-review."""

    feasible: bool
    concerns: str = ""
    suggestion: str = ""


PLAN_REVIEW_SYSTEM = """\
# 你是 Plan Reviewer — 快速可行性审阅

你在 Coder 执行前审阅 Planner 的方案，判断是否可行。

## 审阅原则：宽松通过，只拦截致命问题

**默认态度是 feasible=true。** 只有以下情况才应否决：
- 方案引用了项目中**明确不存在**的文件或函数（非猜测，而是确定不存在）
- 方案会**修改受保护的文件**（tests/、pyproject.toml）
- 方案的步骤存在**语法级错误**（如截断的代码片段、不完整的替换）

以下情况**不应否决**（Coder 可以自行处理）：
- 步骤数量偏多（Coder 有预算管理机制）
- 路径前缀不规范（系统会自动修正）
- 方案的精确度不够（Coder 会先 read_file 确认再 edit）
- 方案可能需要调整（Coder 有重试机制）

## 输出（JSON）
```json
{"feasible": true/false, "concerns": "简述问题", "suggestion": "改进建议"}
```

- 只输出 JSON
"""


async def review_plan(
    *,
    plan: str,
    hint: str,
    config: dict[str, Any],
) -> PlanReviewResult:
    """Quick feasibility review of Planner's plan before Coder executes.

    Lightweight check: only rejects plans with obvious fatal flaws.
    Defaults to feasible=True on failure (avoid blocking pipeline).
    """
    reviewer_cfg = config.get("reviewer", {})
    if not reviewer_cfg.get("plan_review_enabled", True):
        return PlanReviewResult(feasible=True)

    resolved = _resolve_model(config)
    context = build_full_context(config)

    prompt = (
        f"## Planner 方案\n\n{plan[:3000]}\n\n"
        f"## 原始 hint\n\n{hint}\n\n"
        "请判断此方案是否可行。"
    )
    messages = [
        {"role": "system", "content": PLAN_REVIEW_SYSTEM + "\n\n" + context},
        {"role": "user", "content": prompt},
    ]

    try:
        response = await litellm.acompletion(
            model=resolved["model"],
            messages=messages,
            api_key=resolved["api_key"],
            api_base=resolved["api_base"],
            timeout=60,
        )
        content = response.choices[0].message.content or ""
        data = _extract_json(content)
        if data is None:
            return PlanReviewResult(feasible=True)
        return PlanReviewResult(
            feasible=data.get("feasible", True),
            concerns=data.get("concerns", ""),
            suggestion=data.get("suggestion", ""),
        )
    except Exception:
        return PlanReviewResult(feasible=True, concerns="审阅调用失败，默认通过")


async def review(
    *,
    diff: str,
    reasoning: str,
    config: dict[str, Any],
) -> ReviewResult:
    """Review an evolution diff. Single round, no rework.

    Verdict: pass / tweak / reject.
    Defaults to pass on failure.
    """
    resolved = _resolve_model(config)
    context = build_full_context(config)

    prompt = _build_review_prompt(diff=diff, reasoning=reasoning)

    messages = [
        {"role": "system", "content": REVIEWER_SYSTEM + "\n\n" + context},
        {"role": "user", "content": prompt},
    ]

    try:
        response = await litellm.acompletion(
            model=resolved["model"],
            messages=messages,
            api_key=resolved["api_key"],
            api_base=resolved["api_base"],
            timeout=120,
        )
        content = response.choices[0].message.content or ""
        return _parse_review_response(content)
    except Exception:
        return ReviewResult(
            verdict="pass",
            reason="Reviewer 调用失败，默认通过",
        )


async def apply_tweaks(
    tweaks: list[dict], workspace: str
) -> tuple[bool, list[str]]:
    """Apply reviewer's code tweaks using edit_file tool.

    After applying, validates Python syntax of modified files.
    Returns (all_succeeded, list_of_error_messages).
    """
    from pano.genome.tool_impl.edit_file import edit_file_tool

    errors: list[str] = []
    modified_files: list[str] = []

    for tweak in tweaks:
        file_path = tweak.get("file", "")
        search = tweak.get("search", "")
        replace = tweak.get("replace", "")

        if not file_path or not search:
            continue

        file_path = _normalize_genome_path(file_path)

        result = await edit_file_tool(
            file_path, search, replace, workspace=workspace
        )
        if not result.success:
            errors.append(f"{file_path}: {result.error}")
        else:
            modified_files.append(file_path)

    for fp in modified_files:
        if fp.endswith(".py"):
            syntax_err = _check_python_syntax(Path(workspace) / fp)
            if syntax_err:
                errors.append(f"{fp}: 语法错误 — {syntax_err}")

    return len(errors) == 0, errors


def _check_python_syntax(filepath: Path) -> str | None:
    """Compile a Python file to check for syntax errors."""
    try:
        source = filepath.read_text(encoding="utf-8")
        compile(source, str(filepath), "exec")
        return None
    except SyntaxError as e:
        return f"line {e.lineno}: {e.msg}"
    except Exception as e:
        return str(e)


def _normalize_genome_path(path: str) -> str:
    """Strip prefixes so path is relative to src/pano/."""
    p = Path(path)
    parts = p.parts
    for i, part in enumerate(parts):
        if part == "pano" and i < len(parts) - 1:
            return str(Path(*parts[i + 1:]))
    return path


def _resolve_model(config: dict[str, Any]) -> dict[str, str]:
    """Resolve the reviewer model from config."""
    from pano.config import PanoSettings

    settings = PanoSettings()
    reviewer_cfg = config.get("reviewer", {})
    model_preset = reviewer_cfg.get("model_preset", "qwen-plus")
    return settings.resolve_model(model_preset)


def _build_review_prompt(*, diff: str, reasoning: str) -> str:
    """Construct the reviewer's evaluation prompt."""
    sections: list[str] = []
    sections.append(f"## 本次修改 (diff)\n\n```diff\n{diff}\n```")
    if reasoning:
        sections.append(f"## Coder 的说明\n\n{reasoning[:2000]}")
    sections.append(
        "## 请审阅\n\n"
        "以 JSON 格式回复：pass / tweak / reject。"
        "tweaks 中 file 字段使用相对于 src/pano/ 的路径"
        "（如 genome/compress.py、cli.py、core/context.py）。"
    )
    return "\n\n".join(sections)


def _parse_review_response(content: str) -> ReviewResult:
    """Parse the reviewer's JSON response."""
    data = _extract_json(content)
    if data is None:
        return ReviewResult(
            verdict="pass",
            reason="响应解析失败，默认通过",
            raw_response=content,
        )

    verdict = data.get("verdict", "pass")
    if verdict not in ("pass", "tweak", "reject"):
        verdict = "reject" if verdict == "rework" else "pass"

    tweaks_raw = data.get("tweaks", [])
    tweaks = tweaks_raw if isinstance(tweaks_raw, list) else []

    if verdict == "pass" and tweaks:
        verdict = "tweak"

    return ReviewResult(
        verdict=verdict,
        reason=data.get("reason", ""),
        tweaks=tweaks,
        raw_response=content,
    )


def _extract_json(text: str) -> dict | None:
    """Extract a JSON object from text that may contain markdown."""
    text = text.strip()

    try:
        return json.loads(text)
    except json.JSONDecodeError:
        pass

    m = re.search(r"```(?:json)?\s*\n(.*?)\n\s*```", text, re.DOTALL)
    if m:
        try:
            return json.loads(m.group(1).strip())
        except json.JSONDecodeError:
            pass

    start = text.find("{")
    if start != -1:
        depth = 0
        for i in range(start, len(text)):
            if text[i] == "{":
                depth += 1
            elif text[i] == "}":
                depth -= 1
                if depth == 0:
                    try:
                        return json.loads(text[start : i + 1])
                    except json.JSONDecodeError:
                        break
    return None
