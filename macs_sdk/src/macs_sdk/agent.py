"""Agent Loop 编排器 — 工具注册 + 执行循环 + 结构化日志。

核心职责：
1. 构建 PydanticAI Agent 并注册工具
2. 执行任务，通过 UsageLimits 控制最大轮次
3. 从 run result 中提取工具调用 Trace
4. 记录每次 LLM 调用的成本日志
"""

from __future__ import annotations

import asyncio
import logging
import time
from collections.abc import Callable
from pathlib import Path

from pydantic import BaseModel
from pydantic_ai import Agent, RunContext, capture_run_messages
from pydantic_ai.messages import (
    ModelResponse,
    ToolCallPart,
    ToolReturnPart,
)
from pydantic_ai.usage import RunUsage, UsageLimits

from macs_sdk.compaction import CompactionConfig, CompactionProcessor, extract_scratchpad
from macs_sdk.config import MacsConfig
from macs_sdk.cost import LLMCallLog, SessionCostTracker, estimate_cost
from macs_sdk.llm import create_model
from macs_sdk.prompts import CODING_AGENT_SYSTEM_PROMPT, COMPACTION_PROMPT
from macs_sdk.tools.bash import bash_tool
from macs_sdk.tools.code_intel import (
    CodeIndex,
    find_references_tool,
    format_symbols,
    get_dependencies_tool,
)
from macs_sdk.tools.edit_file import edit_file_tool
from macs_sdk.tools.list_dir import list_dir_tool
from macs_sdk.tools.read_file import read_file_tool
from macs_sdk.tools.write_file import write_file_tool

ToolCallCallback = Callable[[str, dict, bool], None]

logger = logging.getLogger(__name__)


class AgentDeps(BaseModel):
    """Agent 依赖注入（Pydantic Model，可序列化）。"""

    workspace: str
    allowed_commands: list[str]
    max_command_timeout: int = 30


class ToolCallRecord(BaseModel):
    """单次工具调用记录。"""

    tool_name: str
    args: dict = {}
    result_preview: str = ""
    success: bool = True


class CompactionSummary(BaseModel):
    """压缩事件汇总。"""

    total_prunes: int = 0
    total_compacts: int = 0
    total_truncates: int = 0
    events_count: int = 0


class GateEvent(BaseModel):
    """门控事件记录。"""

    gate_name: str
    triggered: bool
    blocked: bool
    message: str = ""


class AgentRunResult(BaseModel):
    """Agent 运行结果（Pydantic Model，可序列化）。"""

    output: str
    total_requests: int = 0
    input_tokens: int = 0
    output_tokens: int = 0
    estimated_cost_usd: float = 0.0
    elapsed_ms: int = 0
    tool_calls: list[ToolCallRecord] = []
    abandoned: bool = False
    skipped_tests_count: int = 0
    compaction: CompactionSummary = CompactionSummary()
    gate_events: list[GateEvent] = []
    code_intel_calls: int = 0


def _extract_tool_trace(messages: list) -> tuple[list[ToolCallRecord], int]:
    """从消息历史中提取工具调用 Trace 和跳过测试次数。"""
    records: list[ToolCallRecord] = []
    pending_tool_calls: dict[str, ToolCallRecord] = {}
    skipped = 0
    last_was_write = False

    for msg in messages:
        if isinstance(msg, ModelResponse):
            for part in msg.parts:
                if isinstance(part, ToolCallPart):
                    raw_args = part.args
                    if isinstance(raw_args, str):
                        import json

                        try:
                            raw_args = json.loads(raw_args)
                        except (json.JSONDecodeError, TypeError):
                            raw_args = {"raw": raw_args}
                    elif not isinstance(raw_args, dict):
                        raw_args = {}
                    record = ToolCallRecord(
                        tool_name=part.tool_name,
                        args=raw_args,
                    )
                    if part.tool_call_id:
                        pending_tool_calls[part.tool_call_id] = record
                    records.append(record)

                    if part.tool_name == "write_file":
                        if last_was_write:
                            skipped += 1
                        last_was_write = True
                    elif part.tool_name == "bash":
                        args = part.args if isinstance(part.args, dict) else {}
                        cmd = args.get("command", "")
                        if "pytest" in cmd or "python -m pytest" in cmd:
                            last_was_write = False

        for part in getattr(msg, "parts", []):
            if isinstance(part, ToolReturnPart):
                if part.tool_call_id and part.tool_call_id in pending_tool_calls:
                    rec = pending_tool_calls[part.tool_call_id]
                    content = str(part.content)
                    rec.result_preview = content[:200]
                    rec.success = not content.startswith("GATE_BLOCKED:")

    return records, skipped


def _sum_usage_from_messages(messages: list) -> RunUsage:
    """从 captured messages 中累加 usage（用于异常恢复）。"""
    total = RunUsage()
    for msg in messages:
        if isinstance(msg, ModelResponse):
            total.requests += 1
            u = getattr(msg, "usage", None)
            if u:
                total.incr(u)
    return total


class AgentRunner:
    """Agent Loop 编排器。

    核心 API：
        runner = AgentRunner(config, tracker)
        result = await runner.run("修复 app.py 中的 bug")
    """

    def __init__(
        self,
        config: MacsConfig,
        tracker: SessionCostTracker,
        *,
        on_tool_call: ToolCallCallback | None = None,
    ) -> None:
        self.config = config
        self.tracker = tracker
        self._on_tool_call = on_tool_call
        self.model = create_model(config)
        self._summarize_agent = Agent(
            self.model,
            instructions=COMPACTION_PROMPT,
        )
        self.compaction = CompactionProcessor(
            CompactionConfig(
                context_window=config.context_window,
                threshold_prune=config.compaction_threshold,
            ),
            summarize_agent=self._summarize_agent,
        )
        self._code_index: CodeIndex | None = None
        self._read_files: set[str] = set()
        self._gate_events: list[GateEvent] = []
        self._code_intel_calls: int = 0
        self._accumulated_cost: float = 0.0
        self._last_messages: list = []
        self.agent = self._build_agent()

    def _build_agent(self) -> Agent:
        agent: Agent[AgentDeps, str] = Agent(
            self.model,
            instructions=CODING_AGENT_SYSTEM_PROMPT,
            deps_type=AgentDeps,
            history_processors=[self.compaction],
        )
        self._register_macs_md(agent)
        self._register_project_skeleton(agent)
        self._register_tools(agent)
        return agent

    def _register_project_skeleton(self, agent: Agent) -> None:
        """启动时扫描 workspace，生成项目骨架并注入系统提示词。"""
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

        max_chars = 1500
        text = skeleton.skeleton_text
        if len(text) > max_chars:
            text = text[:max_chars] + "\n...(骨架已截断)"

        @agent.system_prompt
        async def inject_skeleton(ctx: RunContext[AgentDeps]) -> str:
            return (
                "\n\n## 项目结构概览\n\n"
                f"{text}\n\n"
                "提示：使用 get_symbols / find_references / get_dependencies "
                "工具可按需深入了解任何文件的细节。"
            )

    def _register_macs_md(self, agent: Agent) -> None:
        """动态注入工作目录下的 MACS.md 到系统提示词。"""
        macs_md_path = Path(self.config.workspace).resolve() / "MACS.md"
        if not macs_md_path.exists():
            return

        try:
            content = macs_md_path.read_text(encoding="utf-8").strip()
        except Exception:
            return

        if not content:
            return

        max_chars = 3000
        if len(content) > max_chars:
            content = content[:max_chars] + "\n\n...(MACS.md 内容已截断)"

        @agent.system_prompt
        async def inject_macs_md(ctx: RunContext[AgentDeps]) -> str:
            return (
                "\n\n## 项目规范（来自 MACS.md）\n\n"
                "以下是项目维护者定义的规范，请严格遵循：\n\n"
                f"{content}"
            )

    _DANGEROUS_PATTERNS = [
        "rm -rf /", "rm -rf ~", "rm -rf $HOME",
        "mkfs", "dd if=", ":(){", "chmod -R 777 /",
        "curl|sh", "wget|sh", "curl|bash", "wget|bash",
    ]

    def _check_dangerous_command(self, command: str) -> str | None:
        cmd_lower = command.lower().strip()
        for pat in self._DANGEROUS_PATTERNS:
            if pat.lower() in cmd_lower:
                return f"危险命令被拦截: 匹配模式 '{pat}'"
        return None

    def _register_tools(self, agent: Agent) -> None:
        @agent.tool
        async def bash(ctx: RunContext[AgentDeps], command: str) -> str:
            """执行 shell 命令。命令必须在白名单内。"""
            danger = self._check_dangerous_command(command)
            if danger:
                self._gate_events.append(GateEvent(
                    gate_name="dangerous_command_check",
                    triggered=True, blocked=True, message=danger,
                ))
                self._notify_tool("bash", {"command": command}, False)
                return f"GATE_BLOCKED: {danger}"

            result = await bash_tool(
                command,
                allowed_commands=ctx.deps.allowed_commands,
                workspace=ctx.deps.workspace,
                timeout=ctx.deps.max_command_timeout,
            )
            self._notify_tool("bash", {"command": command}, result.success)
            if result.success:
                return result.output or "(无输出)"
            output_parts = []
            if result.output:
                output_parts.append(result.output)
            if result.error and result.error != result.output:
                output_parts.append(f"[stderr] {result.error}")
            rc = result.metadata.get("return_code", 1) if result.metadata else 1
            output_parts.append(f"(exit code: {rc})")
            return "\n".join(output_parts)

        @agent.tool
        async def read_file(
            ctx: RunContext[AgentDeps],
            path: str,
            offset: int = 1,
            limit: int = 500,
        ) -> str:
            """读取文件内容。返回带行号的文本（默认最多 500 行）。"""
            result = await read_file_tool(
                path, workspace=ctx.deps.workspace, offset=offset, limit=limit,
            )
            self._notify_tool("read_file", {"path": path}, result.success)
            if result.success:
                resolved = str((Path(ctx.deps.workspace) / path).resolve())
                self._read_files.add(resolved)
                return result.output
            return f"ERROR: {result.error}"

        @agent.tool
        async def write_file(
            ctx: RunContext[AgentDeps], path: str, content: str,
        ) -> str:
            """写入文件内容（全文重写）。写入前自动备份原文件。"""
            result = await write_file_tool(
                path, content, workspace=ctx.deps.workspace,
            )
            self._notify_tool(
                "write_file",
                {"path": path, **result.metadata},
                result.success,
            )
            if result.success:
                resolved = str((Path(ctx.deps.workspace) / path).resolve())
                self._read_files.add(resolved)
            output = result.output if result.success else f"ERROR: {result.error}"

            if result.success and getattr(self.config, "post_edit_lint_check", True):
                lint_msg = await self._lint_check(path, ctx.deps.workspace)
                if lint_msg:
                    self._gate_events.append(GateEvent(
                        gate_name="post_edit_lint_check",
                        triggered=True, blocked=False, message=lint_msg,
                    ))
                    output += lint_msg

            return output

        @agent.tool
        async def edit_file(
            ctx: RunContext[AgentDeps], path: str, search: str, replace: str,
        ) -> str:
            """精准编辑文件：用 replace 替换 search 匹配的内容。"""
            if getattr(self.config, "pre_edit_read_check", True):
                resolved = str((Path(ctx.deps.workspace) / path).resolve())
                if resolved not in self._read_files:
                    self._gate_events.append(GateEvent(
                        gate_name="pre_edit_read_check",
                        triggered=True, blocked=True,
                        message=f"文件 {path} 未被读取",
                    ))
                    self._notify_tool("edit_file", {"path": path}, False)
                    return (
                        "GATE_BLOCKED: 请先用 read_file 或 get_symbols "
                        "读取此文件再进行编辑。"
                    )

            result = await edit_file_tool(
                path, search, replace, workspace=ctx.deps.workspace,
            )
            self._notify_tool(
                "edit_file",
                {"path": path, **result.metadata},
                result.success,
            )
            output = result.output if result.success else f"ERROR: {result.error}"

            if result.success and getattr(self.config, "post_edit_lint_check", True):
                lint_msg = await self._lint_check(path, ctx.deps.workspace)
                if lint_msg:
                    self._gate_events.append(GateEvent(
                        gate_name="post_edit_lint_check",
                        triggered=True, blocked=False, message=lint_msg,
                    ))
                    output += lint_msg

            return output

        @agent.tool
        async def list_dir(ctx: RunContext[AgentDeps], path: str = ".") -> str:
            """列出目录内容。"""
            result = await list_dir_tool(path, workspace=ctx.deps.workspace)
            self._notify_tool("list_dir", {"path": path}, result.success)
            if result.success:
                return result.output
            return f"ERROR: {result.error}"

        @agent.tool
        async def get_symbols(ctx: RunContext[AgentDeps], path: str) -> str:
            """查看文件的函数、类、方法签名和行号。"""
            self._code_intel_calls += 1
            idx = self._ensure_code_index(ctx.deps.workspace)
            file_symbols = idx.get_file_symbols(path)
            self._notify_tool("get_symbols", {"path": path}, file_symbols.error is None)
            if file_symbols.error is None:
                resolved = str((Path(ctx.deps.workspace) / path).resolve())
                self._read_files.add(resolved)
            return format_symbols(file_symbols)

        @agent.tool
        async def find_references(ctx: RunContext[AgentDeps], symbol: str) -> str:
            """搜索符号在项目中的定义和引用位置。"""
            self._code_intel_calls += 1
            idx = self._ensure_code_index(ctx.deps.workspace)
            output = await find_references_tool(symbol, ctx.deps.workspace, index=idx)
            self._notify_tool("find_references", {"symbol": symbol}, True)
            return output

        @agent.tool
        async def get_dependencies(ctx: RunContext[AgentDeps], path: str) -> str:
            """查看文件的 import 依赖关系。"""
            self._code_intel_calls += 1
            idx = self._ensure_code_index(ctx.deps.workspace)
            output = await get_dependencies_tool(path, ctx.deps.workspace, index=idx)
            self._notify_tool("get_dependencies", {"path": path}, True)
            return output

    def _check_budget(self) -> bool:
        budget = self.config.cost_budget_usd
        if budget <= 0:
            return False
        return self._accumulated_cost > budget

    def _ensure_code_index(self, workspace: str) -> CodeIndex:
        ws = str(Path(workspace).resolve())
        if self._code_index is None or ws != str(self._code_index.workspace):
            self._code_index = CodeIndex(workspace)
        return self._code_index

    async def _lint_check(self, path: str, workspace: str) -> str:
        """运行 ruff check 对修改的文件进行静态分析。"""
        filepath = Path(workspace) / path
        if not filepath.suffix == ".py":
            return ""
        try:
            proc = await asyncio.create_subprocess_exec(
                "ruff", "check", "--select=E,F", str(filepath),
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
                cwd=workspace,
            )
            stdout, stderr = await asyncio.wait_for(proc.communicate(), timeout=10.0)
        except (FileNotFoundError, TimeoutError):
            return ""

        output = stdout.decode("utf-8", errors="replace").strip()
        if proc.returncode != 0 and output:
            lines = output.splitlines()
            lint_text = "\n".join(lines[:10])
            if len(lines) > 10:
                lint_text += f"\n...还有 {len(lines) - 10} 个 lint 错误"
            return f"\n\nLINT 警告：\n{lint_text}"
        return ""

    def _notify_tool(self, name: str, args: dict, success: bool) -> None:
        """通知外部调用方工具调用事件（可选回调）。"""
        if self._on_tool_call:
            self._on_tool_call(name, args, success)
        logger.debug("tool %s %s %s", name, args.get("path", args.get("command", "")), success)

    def _make_deps(self) -> AgentDeps:
        return AgentDeps(
            workspace=str(Path(self.config.workspace).resolve()),
            allowed_commands=self.config.allowed_commands.split(","),
        )

    async def _post_run_verify(self, deps: AgentDeps) -> tuple[bool, str]:
        """确定性 Middleware：后置测试验证。

        Agent 声称完成后，系统自动检测 workspace 是否有测试文件。
        如果有，自动运行 pytest。测试不过 → 返回失败信息。
        """
        ws = Path(deps.workspace)
        test_files = list(ws.rglob("test_*.py")) + list(ws.rglob("*_test.py"))
        if not test_files:
            return True, ""

        logger.info("post_run_verify: running pytest")
        result = await bash_tool(
            "pytest -x -q 2>&1 | tail -20",
            allowed_commands=self.config.allowed_commands.split(","),
            workspace=deps.workspace,
            timeout=60,
        )

        if result.success and result.output and "failed" not in result.output.lower():
            return True, result.output or ""

        return False, result.output or result.error or "测试执行失败"

    async def run(
        self,
        task: str,
        *,
        message_history: list | None = None,
        post_verify: bool = True,
    ) -> AgentRunResult:
        """执行编程任务（自动循环直到完成或达到轮次上限）。

        Args:
            task: 任务描述（自然语言）。
            message_history: 续跑时传入之前的消息历史。
            post_verify: 完成后是否运行 pytest 后置验证。

        Returns:
            AgentRunResult: 结构化的运行结果。
        """
        deps = self._make_deps()
        if message_history is None:
            self._read_files.clear()
            self._gate_events.clear()
            self._code_intel_calls = 0
            self._accumulated_cost = 0.0

        t0 = time.monotonic()
        abandoned = False
        budget_exceeded = False
        middleware_retries = 0
        max_middleware_retries = 2

        with capture_run_messages() as captured:
            try:
                run_kwargs: dict = {
                    "deps": deps,
                    "usage_limits": UsageLimits(
                        request_limit=self.config.max_turns,
                    ),
                }
                if message_history is not None:
                    run_kwargs["message_history"] = message_history
                result = await self.agent.run(task, **run_kwargs)
                output = str(result.output)
                usage = result.usage()
                self._accumulated_cost = estimate_cost(
                    self.config.llm_model,
                    usage.input_tokens or 0,
                    usage.output_tokens or 0,
                )

                if self._check_budget():
                    budget_exceeded = True
                elif not abandoned and post_verify:
                    passed, test_output = await self._post_run_verify(deps)
                    while not passed and middleware_retries < max_middleware_retries:
                        if self._check_budget():
                            budget_exceeded = True
                            break
                        middleware_retries += 1
                        retry_prompt = (
                            f"测试未通过，请修复。以下是测试输出：\n\n{test_output}"
                        )
                        result = await self.agent.run(
                            retry_prompt,
                            deps=deps,
                            message_history=result.all_messages(),
                            usage_limits=UsageLimits(request_limit=10),
                        )
                        output = str(result.output)
                        u = result.usage()
                        if u:
                            usage.incr(u)
                            self._accumulated_cost += estimate_cost(
                                self.config.llm_model,
                                u.input_tokens or 0,
                                u.output_tokens or 0,
                            )
                        passed, test_output = await self._post_run_verify(deps)

            except Exception as e:
                from pydantic_ai.exceptions import UsageLimitExceeded

                if isinstance(e, UsageLimitExceeded):
                    abandoned = True
                    output = f"任务放弃：达到最大轮次 {self.config.max_turns}"
                    usage = _sum_usage_from_messages(captured)
                else:
                    raise

        if budget_exceeded:
            abandoned = True
            self._gate_events.append(GateEvent(
                gate_name="cost_budget",
                triggered=True, blocked=True,
                message=f"${self._accumulated_cost:.4f} > ${self.config.cost_budget_usd:.2f}",
            ))
            cost_s = f"${self._accumulated_cost:.4f}"
            budget_s = f"${self.config.cost_budget_usd:.2f}"
            output = f"任务终止：成本超出预算 ({cost_s} > {budget_s})"

        messages = list(captured)
        self._last_messages = list(message_history or []) + messages

        elapsed_ms = int((time.monotonic() - t0) * 1000)
        input_tokens = usage.input_tokens or 0 if usage else 0
        output_tokens = usage.output_tokens or 0 if usage else 0
        requests = usage.requests or 0 if usage else 0

        tool_calls, skipped_tests = _extract_tool_trace(messages)

        cost = estimate_cost(self.config.llm_model, input_tokens, output_tokens)
        log = LLMCallLog(
            role="agent",
            action="agent_run",
            model=self.config.llm_model,
            elapsed_ms=elapsed_ms,
            input_tokens=input_tokens,
            output_tokens=output_tokens,
            estimated_cost_usd=cost,
            error="abandoned" if abandoned else None,
        )
        self.tracker.record(log)

        cs = self.compaction.state
        compaction_summary = CompactionSummary(
            total_prunes=cs.total_prunes,
            total_compacts=cs.total_compacts,
            total_truncates=cs.total_truncates,
            events_count=len(cs.events),
        )

        return AgentRunResult(
            output=output,
            total_requests=requests,
            input_tokens=input_tokens,
            output_tokens=output_tokens,
            estimated_cost_usd=cost,
            elapsed_ms=elapsed_ms,
            tool_calls=tool_calls,
            abandoned=abandoned,
            skipped_tests_count=skipped_tests,
            compaction=compaction_summary,
            gate_events=list(self._gate_events),
            code_intel_calls=self._code_intel_calls,
        )

    def get_message_history(self) -> list:
        """获取最近一次 run() 的完整消息历史。"""
        return list(self._last_messages)

    def get_scratchpad(self, messages: list) -> str:
        """从消息历史中提取最新的 Scratchpad 内容。"""
        return extract_scratchpad(messages)

    async def chat_turn(
        self, prompt: str, message_history: list,
    ) -> tuple[str, list, RunUsage]:
        """执行一轮对话（带工具），返回 (输出文本, 全部消息历史, usage)。"""
        deps = self._make_deps()

        result = await self.agent.run(
            prompt,
            deps=deps,
            message_history=message_history,
        )
        output = str(result.output)
        usage = result.usage()
        all_messages = result.all_messages()

        cost = estimate_cost(
            self.config.llm_model,
            usage.input_tokens or 0,
            usage.output_tokens or 0,
        )
        log = LLMCallLog(
            role="agent",
            action="chat_turn",
            model=self.config.llm_model,
            elapsed_ms=0,
            input_tokens=usage.input_tokens or 0,
            output_tokens=usage.output_tokens or 0,
            estimated_cost_usd=cost,
        )
        self.tracker.record(log)

        return output, all_messages, usage
