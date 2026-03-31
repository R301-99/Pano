"""Reviewer — dual-role quality gate for the evolution loop.

Role 1 (pre-evolution): Receive hint → design requirements + task plan → hand off.
Role 2 (post-evolution): Review diff → pass / tweak(once) / reject.

The reviewer uses an independent LLM context; it never shares the coder's history.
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


PLANNER_SYSTEM_PROMPT = """\
# 你是 Pano 的进化规划师

你是 Pano 自进化系统中的高级规划模块。你的职责是：
1. 接收进化需求（人类提示或自主发现的改进方向）
2. 结合项目代码全景和进化历史，设计具体的需求和任务计划
3. 将清晰的任务指令交给 Coder（执行者）

## 规划原则

1. **聚焦单点**：每次进化只解决一个明确的问题，不贪多
2. **可验证性**：计划必须包含可执行的验证标准
3. **路径明确**：告诉 Coder 具体要修改哪些文件、如何修改
4. **风险评估**：识别可能破坏已有功能的改动，提前警告
5. **自我反思**：回顾过去的进化历史，避免重复失败模式

## 自我反思指引

在制定计划前，请先回顾进化历史：
- 过去哪些进化成功了？为什么？
- 过去哪些进化失败了？失败模式是什么？
- 本次改进是否与过去的成功/失败模式相关？
- 如何避免已知的陷阱？

## 输出格式（纯文本，不要 JSON）

### 自我反思
[基于进化历史的简要反思，2-3 句话]

### 改进目标
[一句话描述]

### 修改方案
- 文件：[file.py] — [具体修改内容]

### 验证标准
- [标准 1]

### 注意事项
- [可能的风险或约束]
"""

REVIEWER_SYSTEM_PROMPT = """\
# 你是 Pano 的进化审阅者

你是一个独立的代码审阅模块，嵌入在 Pano 自我进化系统中。\
你的职责是审阅 Coder 对 Pano agent 自身代码的修改，决定是否允许这次进化。

## 审阅原则（按优先级排序）

1. **正确性**：修改不能引入 bug 或破坏现有功能
2. **模块化**：每个文件单一职责，新功能通过新增文件实现
3. **清晰性**：有意义的命名、必要的类型注解、代码意图可读
4. **价值性**：修改有实际改进价值，不是无意义的重构
5. **简洁性**：不引入不必要的复杂度

## 决策选项（JSON 格式回复）

### 1. 通过
```json
{"verdict": "pass", "reason": "简要评价"}
```

### 2. 微调后通过（仅一次机会）
```json
{"verdict": "tweak", "reason": "需要微调的原因", "tweaks": [\
{"file": "compress.py", "search": "原始代码片段", "replace": "替换代码"}]}
```
微调仅限小幅修改（命名优化、注释补充、格式调整），不可重写逻辑。

### 3. 否决
```json
{"verdict": "reject", "reason": "否决的具体原因"}
```

## 路径说明

tweaks 中的 file 字段使用相对于 genome/ 的路径，例如：
- `compress.py`（不是 `src/pano/genome/compress.py`）
- `tool_impl/web_search.py`（不是完整路径）

## 自我反思

审阅时请思考：
- 这个改动是否与过去成功的进化方向一致？
- 是否重复了过去失败的模式？
- 改动的长期价值如何？

## 重要提醒

- 你只有一次微调机会。微调后如果仍不满意，结果将直接弃用
- 你是质量关卡，不是阻碍者。对有价值的改进应该放行
- 只输出 JSON，不要输出其他内容
"""


async def plan(
    *,
    hint: str,
    config: dict[str, Any],
) -> str:
    """Pre-evolution: design a task plan from hint + context.

    Returns a structured task plan string for the coder.
    Falls back to hint on failure.
    """
    if not hint:
        return ""

    resolved = _resolve_reviewer_model(config)
    context = build_full_context(config)

    messages = [
        {"role": "system", "content": PLANNER_SYSTEM_PROMPT + "\n\n" + context},
        {"role": "user", "content": f"进化需求：{hint}"},
    ]

    try:
        response = await litellm.acompletion(
            model=resolved["model"],
            messages=messages,
            api_key=resolved["api_key"],
            api_base=resolved["api_base"],
        )
        content = response.choices[0].message.content or ""
        return content.strip() if content.strip() else hint
    except Exception:
        return hint


async def review(
    *,
    diff: str,
    reasoning: str,
    config: dict[str, Any],
) -> ReviewResult:
    """Post-evolution: evaluate an evolution diff.

    Single round only. Verdict: pass / tweak / reject.
    On failure (network, parsing), defaults to pass.
    """
    resolved = _resolve_reviewer_model(config)
    context = build_full_context(config)

    prompt = _build_review_prompt(
        diff=diff,
        reasoning=reasoning,
    )

    messages = [
        {"role": "system", "content": REVIEWER_SYSTEM_PROMPT + "\n\n" + context},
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

    File paths in tweaks are relative to genome/ (the workspace).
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
    """Compile a Python file to check for syntax errors. Returns error or None."""
    try:
        source = filepath.read_text(encoding="utf-8")
        compile(source, str(filepath), "exec")
        return None
    except SyntaxError as e:
        return f"line {e.lineno}: {e.msg}"
    except Exception as e:
        return str(e)


def _normalize_genome_path(path: str) -> str:
    """Strip absolute or src-relative prefixes so path is relative to genome/.

    "src/pano/genome/compress.py" -> "compress.py"
    "/Users/.../genome/compress.py" -> "compress.py"
    "compress.py" -> "compress.py" (unchanged)
    """
    p = Path(path)
    parts = p.parts
    for i, part in enumerate(parts):
        if part == "genome" and i < len(parts) - 1:
            return str(Path(*parts[i + 1:]))
    return path


def _resolve_reviewer_model(config: dict[str, Any]) -> dict[str, str]:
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
        "tweaks 中 file 字段使用相对于 genome/ 的路径。"
    )
    return "\n\n".join(sections)


def _parse_review_response(content: str) -> ReviewResult:
    """Parse the reviewer's JSON response into a ReviewResult."""
    data = _extract_json(content)
    if data is None:
        return ReviewResult(
            verdict="pass",
            reason="响应解析失败，默认通过",
            raw_response=content,
        )

    verdict = data.get("verdict", "pass")
    if verdict not in ("pass", "tweak", "reject"):
        if verdict == "rework":
            verdict = "reject"
        else:
            verdict = "pass"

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
