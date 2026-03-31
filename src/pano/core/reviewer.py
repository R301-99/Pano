"""Reviewer — embedded quality gate for the evolution loop.

The reviewer uses an independent LLM context to evaluate evolution diffs.
It does NOT share the evolution agent's conversation history.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from typing import Any

import litellm


@dataclass
class ReviewResult:
    """Result of a reviewer evaluation."""

    verdict: str  # "pass", "rework", "reject"
    reason: str = ""
    tweaks: list[dict] = field(default_factory=list)
    guidance: str = ""
    round_num: int = 1
    raw_response: str = ""


REVIEWER_SYSTEM_PROMPT = """\
# 你是 Pano 的进化审阅者

你是一个独立的代码审阅模块，嵌入在 Pano 自我进化系统中。\
你的职责是审阅 Pano agent 对自身代码的修改，决定是否允许这次进化。

## 审阅原则（按优先级排序）

1. **正确性**：修改不能引入 bug 或破坏现有功能
2. **模块化**：每个文件单一职责，新功能通过新增文件实现
3. **清晰性**：有意义的命名、必要的类型注解、代码意图可读
4. **价值性**：修改有实际改进价值，不是无意义的重构
5. **简洁性**：不引入不必要的复杂度
6. **一致性**：与项目现有风格和方向一致

## 决策选项

你必须以 JSON 格式回复，选择以下三种之一：

### 1. 打回重做（仅第 1 轮可用）
```json
{"verdict": "rework", "reason": "简要说明问题", "guidance": "具体改进指导"}
```

### 2. 通过（可选微调）
```json
{"verdict": "pass", "reason": "简要评价", "tweaks": []}
```
tweaks 为空数组表示不需要微调。如需微调：
```json
{"verdict": "pass", "reason": "...", "tweaks": [\
{"file": "文件名.py", "search": "原始代码", "replace": "替换代码"}]}
```
微调仅限小幅修改（命名优化、注释补充、格式调整），不可重写大段代码。

### 3. 否决
```json
{"verdict": "reject", "reason": "否决的具体原因"}
```
否决意味着修改将被完全回滚。仅在修改确实有害时使用。

## 重要提醒

- 你是质量关卡，不是阻碍者。对有价值的改进应该放行
- 不要因为风格偏好而否决实质性的功能改进
- 如果修改方向正确但有小瑕疵，用 tweaks 微调，不要打回
- 只输出 JSON，不要输出其他内容
"""


async def review(
    *,
    diff: str,
    reasoning: str,
    config: dict[str, Any],
    genome_summary: str = "",
    evolution_history: str = "",
    round_num: int = 1,
) -> ReviewResult:
    """Evaluate an evolution diff with an independent LLM call.

    On failure (network, parsing), defaults to pass to avoid blocking.
    """
    reviewer_cfg = config.get("reviewer", {})

    from pano.config import PanoSettings

    settings = PanoSettings()
    model_preset = reviewer_cfg.get("model_preset", "qwen-plus")
    resolved = settings.resolve_model(model_preset)

    prompt = _build_reviewer_prompt(
        diff=diff,
        reasoning=reasoning,
        genome_summary=genome_summary,
        evolution_history=evolution_history,
        round_num=round_num,
    )

    messages = [
        {"role": "system", "content": REVIEWER_SYSTEM_PROMPT},
        {"role": "user", "content": prompt},
    ]

    try:
        response = await litellm.acompletion(
            model=resolved["model"],
            messages=messages,
            api_key=resolved["api_key"],
            api_base=resolved["api_base"],
        )
        content = response.choices[0].message.content or ""
        return _parse_review_response(content, round_num)
    except Exception:
        return ReviewResult(
            verdict="pass",
            reason="Reviewer 调用失败，默认通过",
            round_num=round_num,
        )


async def apply_tweaks(
    tweaks: list[dict], workspace: str
) -> tuple[bool, list[str]]:
    """Apply reviewer's code tweaks using edit_file tool.

    Returns (all_succeeded, list_of_error_messages).
    """
    from pano.genome.tool_impl.edit_file import edit_file_tool

    errors: list[str] = []
    for tweak in tweaks:
        file_path = tweak.get("file", "")
        search = tweak.get("search", "")
        replace = tweak.get("replace", "")

        if not file_path or not search:
            continue

        result = await edit_file_tool(
            file_path, search, replace, workspace=workspace
        )
        if not result.success:
            errors.append(f"{file_path}: {result.error}")

    return len(errors) == 0, errors


def _build_reviewer_prompt(
    *,
    diff: str,
    reasoning: str,
    genome_summary: str,
    evolution_history: str,
    round_num: int,
) -> str:
    """Construct the reviewer's evaluation prompt with full context."""
    sections: list[str] = []

    if genome_summary:
        trimmed = genome_summary[:3000]
        sections.append(f"## 代码全景\n\n{trimmed}")

    if evolution_history:
        sections.append(f"## 进化历史\n\n{evolution_history}")

    sections.append(f"## 本次修改 (diff)\n\n```diff\n{diff}\n```")

    if reasoning:
        sections.append(f"## 进化者的说明\n\n{reasoning[:2000]}")

    sections.append(f"## 当前轮次: {round_num}")
    if round_num == 1:
        sections.append("你可以选择: pass / rework / reject")
    else:
        sections.append("第 2 轮审阅，你只能选择: pass / reject")

    return "\n\n".join(sections)


def _parse_review_response(content: str, round_num: int) -> ReviewResult:
    """Parse the reviewer's JSON response into a ReviewResult."""
    data = _extract_json(content)
    if data is None:
        return ReviewResult(
            verdict="pass",
            reason="响应解析失败，默认通过",
            round_num=round_num,
            raw_response=content,
        )

    verdict = data.get("verdict", "pass")
    if verdict not in ("pass", "rework", "reject"):
        verdict = "pass"

    if round_num >= 2 and verdict == "rework":
        verdict = "reject"

    tweaks_raw = data.get("tweaks", [])
    tweaks = tweaks_raw if isinstance(tweaks_raw, list) else []

    return ReviewResult(
        verdict=verdict,
        reason=data.get("reason", ""),
        tweaks=tweaks,
        guidance=data.get("guidance", ""),
        round_num=round_num,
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
