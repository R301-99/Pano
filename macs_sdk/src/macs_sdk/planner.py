"""Planner + Coder 双角色编排。

核心架构：
- PlannerRunner: 只读 Agent，分析代码结构，输出结构化 TaskPlan
- AgentRunner (Coder): 复用现有 Agent，接收 step 级任务
- run_planned_task: 编排循环，Planner → step-by-step Coder

设计哲学：
- Isolate: 每个 step 独立上下文，Coder 不看到 Planner 推理过程
- 契约优于散文: Plan 是 Pydantic Model，不是自然语言
"""

from __future__ import annotations

import logging
import time
from collections.abc import Callable
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, Field
from pydantic_ai import Agent, RunContext
from pydantic_ai.usage import UsageLimits

from macs_sdk.agent import AgentDeps, AgentRunner
from macs_sdk.config import MacsConfig
from macs_sdk.cost import LLMCallLog, SessionCostTracker, estimate_cost
from macs_sdk.llm import create_model
from macs_sdk.prompts import PLANNER_SYSTEM_PROMPT
from macs_sdk.tools.code_intel import (
    CodeIndex,
    find_references_tool,
    format_symbols,
    get_dependencies_tool,
)
from macs_sdk.tools.list_dir import list_dir_tool
from macs_sdk.tools.read_file import read_file_tool

logger = logging.getLogger(__name__)


# ── Data Models ──────────────────────────────────────────────


class PlanStep(BaseModel):
    """结构化计划步骤 — Planner 的最小输出单元。"""

    description: str = Field(description="这一步要做什么")
    target_files: list[str] = Field(
        default_factory=list, description="需要创建或修改的文件",
    )
    read_files: list[str] = Field(
        default_factory=list,
        description="Coder 执行前需要预读的文件（编排层自动注入内容）",
    )
    action_type: Literal["create", "modify", "delete", "test"] = Field(
        default="modify",
    )
    verify_command: str | None = Field(
        default=None, description="验证命令（如 python -m pytest test_xxx.py）",
    )
    symbols_to_extract: list[str] = Field(
        default_factory=list,
        description="从源文件中提取到目标文件的具体符号名（类/函数）",
    )
    import_hints: list[str] = Field(
        default_factory=list,
        description="目标文件需要的 import 语句提示",
    )


class TaskPlan(BaseModel):
    """Planner 输出的结构化任务计划。"""

    clarification_needed: list[str] | None = Field(
        default=None,
        description="需要用户澄清的问题（非空时暂停执行，等待用户回答）",
    )
    analysis: str = Field(description="任务整体分析")
    steps: list[PlanStep] = Field(description="执行步骤列表")
    estimated_complexity: Literal["low", "medium", "high"] = Field(
        default="medium",
    )


class StepResult(BaseModel):
    """单步 Coder 执行结果。"""

    step_idx: int
    description: str
    success: bool
    output: str = ""
    turns: int = 0
    input_tokens: int = 0
    output_tokens: int = 0
    cost_usd: float = 0.0


class PlannedRunResult(BaseModel):
    """Planner+Coder 完整运行结果。"""

    plan: TaskPlan
    step_results: list[StepResult] = []
    planner_input_tokens: int = 0
    planner_output_tokens: int = 0
    planner_cost_usd: float = 0.0
    total_input_tokens: int = 0
    total_output_tokens: int = 0
    total_cost_usd: float = 0.0
    total_turns: int = 0
    elapsed_ms: int = 0
    success: bool = False


# ── Planner Runner ───────────────────────────────────────────


class PlannerRunner:
    """只读分析 Agent — 生成结构化 TaskPlan。"""

    def __init__(
        self,
        config: MacsConfig,
        tracker: SessionCostTracker,
    ) -> None:
        self.config = config
        self.tracker = tracker
        self.model = create_model(config)
        self._code_index: CodeIndex | None = None
        self.agent = self._build_agent()

    def _build_agent(self) -> Agent:
        agent: Agent[AgentDeps, TaskPlan] = Agent(
            self.model,
            instructions=PLANNER_SYSTEM_PROMPT,
            deps_type=AgentDeps,
            output_type=TaskPlan,
            model_settings={"extra_body": {"enable_thinking": False}},
        )
        self._register_project_skeleton(agent)
        self._register_tools(agent)
        return agent

    def _register_project_skeleton(self, agent: Agent) -> None:
        ws_path = Path(self.config.workspace).resolve()
        if not ws_path.exists():
            return

        try:
            self._code_index = CodeIndex(str(ws_path))
            if not self._code_index.available:
                return
            skeleton = self._code_index.generate_skeleton()
        except Exception:
            return

        if not skeleton.skeleton_text or skeleton.python_files == 0:
            return

        text = skeleton.skeleton_text[:1500]

        @agent.system_prompt
        async def inject_skeleton(ctx: RunContext[AgentDeps]) -> str:
            return (
                "\n\n## 项目结构概览\n\n"
                f"{text}\n\n"
                "使用 get_symbols / find_references / get_dependencies "
                "深入分析文件结构。"
            )

    def _ensure_code_index(self, workspace: str) -> CodeIndex:
        ws = str(Path(workspace).resolve())
        if self._code_index is None or ws != str(self._code_index.workspace):
            self._code_index = CodeIndex(workspace)
        return self._code_index

    def _register_tools(self, agent: Agent) -> None:
        @agent.tool
        async def list_dir(ctx: RunContext[AgentDeps], path: str = ".") -> str:
            """列出目录结构。"""
            result = await list_dir_tool(path, workspace=ctx.deps.workspace)
            return result.output if result.success else f"ERROR: {result.error}"

        @agent.tool
        async def read_file(
            ctx: RunContext[AgentDeps], path: str,
            offset: int = 1, limit: int = 500,
        ) -> str:
            """读取文件内容（带行号，默认 500 行）。"""
            result = await read_file_tool(
                path, workspace=ctx.deps.workspace, offset=offset, limit=limit,
            )
            return result.output if result.success else f"ERROR: {result.error}"

        @agent.tool
        async def get_symbols(ctx: RunContext[AgentDeps], path: str) -> str:
            """查看文件的函数、类、方法签名和行号。"""
            idx = self._ensure_code_index(ctx.deps.workspace)
            file_symbols = idx.get_file_symbols(path)
            return format_symbols(file_symbols)

        @agent.tool
        async def find_references(ctx: RunContext[AgentDeps], symbol: str) -> str:
            """搜索符号在项目中的定义和引用位置。"""
            idx = self._ensure_code_index(ctx.deps.workspace)
            output = await find_references_tool(
                symbol, ctx.deps.workspace, index=idx,
            )
            return output

        @agent.tool
        async def get_dependencies(ctx: RunContext[AgentDeps], path: str) -> str:
            """查看文件的 import 依赖关系。"""
            idx = self._ensure_code_index(ctx.deps.workspace)
            output = await get_dependencies_tool(
                path, ctx.deps.workspace, index=idx,
            )
            return output

    async def plan(self, task: str) -> tuple[TaskPlan, int, int]:
        """运行 Planner Agent，返回 (TaskPlan, input_tokens, output_tokens)。"""
        deps = AgentDeps(
            workspace=str(Path(self.config.workspace).resolve()),
            allowed_commands=self.config.allowed_commands.split(","),
        )
        t0 = time.monotonic()
        result = await self.agent.run(
            task,
            deps=deps,
            usage_limits=UsageLimits(request_limit=20),
        )
        elapsed = int((time.monotonic() - t0) * 1000)
        usage = result.usage()
        it = usage.input_tokens or 0
        ot = usage.output_tokens or 0
        cost = estimate_cost(self.config.llm_model, it, ot)

        self.tracker.record(LLMCallLog(
            role="planner",
            action="plan",
            model=self.config.llm_model,
            elapsed_ms=elapsed,
            input_tokens=it,
            output_tokens=ot,
            estimated_cost_usd=cost,
        ))

        return result.output, it, ot


# ── Context Compilation ──────────────────────────────────────


def compile_step_context(
    step: PlanStep,
    plan_analysis: str,
    workspace: str,
    step_idx: int,
    total_steps: int,
) -> str:
    """为 Coder 编译 step 级上下文。

    Coder 只看到：步骤描述 + 分析摘要 + 预读文件内容。
    不包含 Planner 的工具调用过程（Isolate）。
    """
    parts = [
        f"你正在执行一个 {total_steps} 步计划的第 {step_idx + 1} 步。\n",
        f"## 任务背景\n{plan_analysis}\n",
        f"## 当前步骤\n{step.description}\n",
    ]

    if step.target_files:
        parts.append(f"目标文件: {', '.join(step.target_files)}\n")

    if step.symbols_to_extract:
        parts.append(
            f"需要提取的符号: {', '.join(step.symbols_to_extract)}\n"
            "请从源文件中精确复制这些符号的完整实现，不要凭记忆重写。\n",
        )

    if step.import_hints:
        parts.append(
            "import 提示:\n" + "\n".join(f"  {h}" for h in step.import_hints) + "\n",
        )

    if step.read_files:
        parts.append("## 相关文件内容\n以下文件内容已为你准备：\n")
        ws = Path(workspace)
        for rf in step.read_files:
            fp = ws / rf
            if fp.exists() and fp.is_file():
                try:
                    content = fp.read_text(encoding="utf-8")
                    if len(content) > 8000:
                        content = content[:8000] + "\n...(文件内容已截断)"
                    parts.append(f"### {rf}\n```\n{content}\n```\n")
                except Exception:
                    parts.append(f"### {rf}\n(读取失败，请手动 read_file)\n")
            else:
                parts.append(f"### {rf}\n(文件不存在，可能需要先创建)\n")

    if step.verify_command:
        parts.append(
            f"## 验证\n完成后请运行: `{step.verify_command}`\n",
        )

    return "\n".join(parts)


# ── Orchestration ────────────────────────────────────────────


async def run_planned_task(
    config: MacsConfig,
    task: str,
    tracker: SessionCostTracker,
    *,
    auto_approve: bool = True,
    on_step_complete: StepCallback | None = None,
) -> PlannedRunResult:
    """编排循环：Planner → Coder step-by-step。

    Args:
        config: MACS 配置。
        task: 任务描述。
        tracker: 成本追踪器。
        auto_approve: 跳过 Plan Preview 确认（SDK 模式默认 True）。
        on_step_complete: 每步完成后的回调。
    """
    t0 = time.monotonic()

    planner = PlannerRunner(config, tracker)
    plan, p_in, p_out = await planner.plan(task)
    p_cost = estimate_cost(config.llm_model, p_in, p_out)

    if plan.clarification_needed:
        elapsed = int((time.monotonic() - t0) * 1000)
        return PlannedRunResult(
            plan=plan, planner_input_tokens=p_in,
            planner_output_tokens=p_out, planner_cost_usd=p_cost,
            total_input_tokens=p_in, total_output_tokens=p_out,
            total_cost_usd=p_cost, elapsed_ms=elapsed,
        )

    ws = str(Path(config.workspace).resolve())
    step_results: list[StepResult] = []
    total_coder_in = 0
    total_coder_out = 0
    total_turns = 0
    all_success = True

    for i, step in enumerate(plan.steps):
        is_last = i == len(plan.steps) - 1

        step_prompt = compile_step_context(
            step, plan.analysis, ws, i, len(plan.steps),
        )

        coder_config = config.model_copy(update={"max_turns": 15})
        coder = AgentRunner(coder_config, tracker)

        for rf in step.read_files:
            resolved = str((Path(ws) / rf).resolve())
            coder._read_files.add(resolved)

        result = await coder.run(step_prompt, post_verify=is_last)

        sr = StepResult(
            step_idx=i,
            description=step.description,
            success=not result.abandoned,
            output=result.output,
            turns=result.total_requests,
            input_tokens=result.input_tokens,
            output_tokens=result.output_tokens,
            cost_usd=result.estimated_cost_usd,
        )
        step_results.append(sr)
        total_coder_in += result.input_tokens
        total_coder_out += result.output_tokens
        total_turns += result.total_requests

        if on_step_complete:
            on_step_complete(sr)

        if not sr.success:
            all_success = False

    elapsed = int((time.monotonic() - t0) * 1000)
    total_in = p_in + total_coder_in
    total_out = p_out + total_coder_out
    total_cost = estimate_cost(config.llm_model, total_in, total_out)

    return PlannedRunResult(
        plan=plan,
        step_results=step_results,
        planner_input_tokens=p_in,
        planner_output_tokens=p_out,
        planner_cost_usd=p_cost,
        total_input_tokens=total_in,
        total_output_tokens=total_out,
        total_cost_usd=total_cost,
        total_turns=total_turns,
        elapsed_ms=elapsed,
        success=all_success,
    )


StepCallback = Callable[[StepResult], None]
