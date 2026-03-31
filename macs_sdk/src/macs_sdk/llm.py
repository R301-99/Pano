"""LLM 客户端封装 — 根据配置创建 PydanticAI Model 对象。"""

from __future__ import annotations

from pydantic_ai.models.openai import OpenAIChatModel
from pydantic_ai.providers.openai import OpenAIProvider

from macs_sdk.config import MacsConfig


def create_model(config: MacsConfig) -> OpenAIChatModel:
    """根据配置创建 PydanticAI 兼容的模型对象。

    所有供应商（Qwen/DeepSeek/Claude）均走 OpenAI 兼容接口。
    """
    provider = OpenAIProvider(base_url=config.base_url, api_key=config.api_key)
    return OpenAIChatModel(config.llm_model, provider=provider)
