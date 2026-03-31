"""配置管理 — 基于 pydantic-settings，自动读取 .env。"""

from __future__ import annotations

from pydantic import Field
from pydantic_settings import BaseSettings


class MacsConfig(BaseSettings):
    """类型安全的全局配置。

    所有字段通过 MACS_ 前缀的环境变量或 .env 文件加载。
    """

    model_config = {"env_prefix": "MACS_", "env_file": ".env", "populate_by_name": True}

    api_key: str = Field(description="LLM API Key")
    llm_model: str = Field(default="qwen3-max", alias="model")
    base_url: str = Field(
        default="https://dashscope.aliyuncs.com/compatible-mode/v1",
    )
    provider: str = Field(
        default="alibaba",
        description="openai | anthropic | alibaba",
    )
    workspace: str = Field(default="./workspace")
    max_turns: int = Field(default=30, ge=1)
    allowed_commands: str = Field(
        default="python,cat,ls,echo,pip,pytest,git,grep,head,tail,wc,find,sort,diff,rm,mkdir,cp,mv,touch,chmod,sed,awk,tee,xargs",
    )
    context_window: int = Field(default=32000, description="模型上下文窗口大小（tokens）")
    compaction_threshold: float = Field(
        default=0.75, ge=0.0, le=1.0,
        description="触发压缩的上下文占比",
    )
    pre_edit_read_check: bool = Field(
        default=True,
        description="编辑前是否要求先读取文件",
    )
    post_edit_lint_check: bool = Field(
        default=True,
        description="编辑后是否自动运行 lint 检查",
    )
    cost_budget_usd: float = Field(
        default=0.10, ge=0.0,
        description="单次任务成本预算上限（USD）",
    )
