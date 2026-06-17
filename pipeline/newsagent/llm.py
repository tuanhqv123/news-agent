"""Shared OpenAI-compatible LLM access + optional Langfuse tracing.

Every component that needs an LLM (clustering confirmation, synthesis, eval,
chat) must build its client through here so the OpenAI-compatible base_url /
api_key / model are configured consistently.
"""

from __future__ import annotations

from dataclasses import dataclass
from functools import lru_cache

from langchain_openai import ChatOpenAI

from newsagent.config import settings


@dataclass(frozen=True)
class LLMSpec:
    """A resolved OpenAI-compatible endpoint."""

    base_url: str
    api_key: str
    model: str
    temperature: float = 0.2
    max_tokens: int = 6000
    request_timeout: float = 120.0
    max_retries: int = 4

    def client(self, **overrides) -> ChatOpenAI:
        # Generous default token budget: the configured endpoint may be a
        # reasoning router that spends tokens on hidden reasoning before output,
        # so an under-sized budget yields empty/truncated completions.
        # Longer timeout + more retries ride out the gateway's occasional 524s
        # under concurrent load.
        kwargs = dict(
            base_url=self.base_url,
            api_key=self.api_key or "not-needed",
            model=self.model,
            temperature=self.temperature,
            max_tokens=self.max_tokens,
            timeout=self.request_timeout,
            max_retries=self.max_retries,
        )
        # Disable reasoning "thinking" on reasoning models (Qwen3 etc.) so we get
        # clean JSON/prose. vLLM reads this from chat_template_kwargs; harmless to
        # other OpenAI-compatible servers that ignore unknown extra_body keys.
        if settings.llm_disable_thinking:
            kwargs["extra_body"] = {"chat_template_kwargs": {"enable_thinking": False}}
        kwargs.update(overrides)
        return ChatOpenAI(**kwargs)


def strip_reasoning(text: str) -> str:
    """Drop any leading reasoning block (``<think>…</think>``) a model may emit.

    Belt-and-suspenders alongside ``enable_thinking: false`` — if thinking still
    leaks, keep only the content after the final ``</think>``.
    """
    if not text:
        return text
    if "</think>" in text:
        return text.split("</think>")[-1].strip()
    return text


def pipeline_llm(temperature: float = 0.2, max_tokens: int = 6000) -> LLMSpec:
    """Operator-configured endpoint used during crawl-time processing."""
    return LLMSpec(
        base_url=settings.pipeline_llm_base_url,
        api_key=settings.pipeline_llm_api_key,
        model=settings.pipeline_llm_model,
        temperature=temperature,
        max_tokens=max_tokens,
    )


def chat_llm(
    base_url: str | None = None,
    api_key: str | None = None,
    model: str | None = None,
    temperature: float = 0.3,
) -> LLMSpec:
    """End-user chat endpoint; falls back to configured defaults."""
    return LLMSpec(
        base_url=base_url or settings.chat_llm_base_url,
        api_key=api_key or settings.chat_llm_api_key,
        model=model or settings.chat_llm_model,
        temperature=temperature,
    )


@lru_cache(maxsize=1)
def langfuse_handler():
    """Return a cached Langfuse v2 callback handler if configured, else None.

    Pass into LangChain/LangGraph calls via config={"callbacks": [handler]}.
    Uses the v2 SDK API (langfuse.callback.CallbackHandler with public/secret
    key + host); the pinned ``langfuse<3`` matches the self-hosted langfuse:2
    server.
    """
    if not settings.langfuse_enabled:
        return None
    try:
        from langfuse.callback import CallbackHandler

        return CallbackHandler(
            public_key=settings.langfuse_public_key,
            secret_key=settings.langfuse_secret_key,
            host=settings.langfuse_host or None,
        )
    except Exception as exc:  # noqa: BLE001
        import logging

        logging.getLogger(__name__).warning("Langfuse handler unavailable: %s", exc)
        return None
