"""结构化日志 + Token 成本追踪。

双轨制：
1. 自建 JSONL — LLM 调用级别，结构化，可分析
2. Python 标准 logging — 捕获 PydanticAI 框架内部日志
"""

from __future__ import annotations

import logging
from datetime import UTC, datetime
from pathlib import Path

from pydantic import BaseModel, Field

PRICING: dict[str, dict[str, float]] = {
    "qwen3-max": {"input": 0.40, "output": 1.20},
    "qwen3.5-flash": {"input": 0.028, "output": 0.28},
    "qwen3.5-plus": {"input": 0.07, "output": 0.28},
    "qwen3-coder-next": {"input": 0.40, "output": 1.20},
    "deepseek-chat": {"input": 0.27, "output": 1.10},
    "claude-sonnet-4": {"input": 3.00, "output": 15.00},
}

DEFAULT_PRICE = {"input": 1.0, "output": 3.0}


def estimate_cost(model: str, input_tokens: int, output_tokens: int) -> float:
    """估算单次调用费用（USD）。"""
    prices = PRICING.get(model, DEFAULT_PRICE)
    return (input_tokens * prices["input"] + output_tokens * prices["output"]) / 1_000_000


class LLMCallLog(BaseModel):
    """单次 LLM 调用日志（Pydantic Model，可序列化）。"""

    timestamp: datetime = Field(default_factory=lambda: datetime.now(UTC))
    role: str
    action: str
    model: str
    elapsed_ms: int
    ttft_ms: int | None = None
    input_tokens: int = 0
    output_tokens: int = 0
    estimated_cost_usd: float = 0.0
    error: str | None = None


class SessionCostTracker:
    """会话级成本追踪器 — JSONL 落盘 + 内存汇总。"""

    def __init__(self, log_dir: Path) -> None:
        self.log_dir = log_dir
        self.log_dir.mkdir(parents=True, exist_ok=True)
        self.calls: list[LLMCallLog] = []

    def record(self, log: LLMCallLog) -> None:
        self.calls.append(log)
        self._append_to_file(log)

    def summary(self) -> dict:
        total_input = sum(c.input_tokens for c in self.calls)
        total_output = sum(c.output_tokens for c in self.calls)
        total_cost = sum(c.estimated_cost_usd for c in self.calls)
        total_elapsed = sum(c.elapsed_ms for c in self.calls)
        return {
            "total_calls": len(self.calls),
            "total_input_tokens": total_input,
            "total_output_tokens": total_output,
            "total_elapsed_ms": total_elapsed,
            "total_estimated_cost_usd": round(total_cost, 6),
        }

    def _append_to_file(self, log: LLMCallLog) -> None:
        log_file = self.log_dir / f"{datetime.now(UTC):%Y-%m-%d}.jsonl"
        with open(log_file, "a") as f:
            f.write(log.model_dump_json() + "\n")


def setup_framework_logging(log_dir: Path) -> None:
    """配置 Python 标准 logging，捕获 PydanticAI 框架日志。"""
    log_dir.mkdir(parents=True, exist_ok=True)
    handler = logging.FileHandler(log_dir / "framework.log")
    handler.setFormatter(logging.Formatter("%(asctime)s %(name)s %(levelname)s %(message)s"))
    root = logging.getLogger()
    root.addHandler(handler)
    root.setLevel(logging.INFO)
