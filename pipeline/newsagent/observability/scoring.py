"""Langfuse observability conventions: clean run/span names + NUMERIC eval scores.

Two responsibilities:

1. :func:`run_config` builds a LangChain ``config`` dict that labels the root run
   (and therefore the Langfuse trace) with a clear ``run_name`` + ``tags`` and
   wires in the cached Langfuse callback handler. Pass it straight to
   ``.invoke`` / ``.astream`` as ``config=run_config("synthesis")``.

2. :func:`push_scores` attaches NUMERIC scores to a trace (the one just produced
   by a handler-traced run, or an explicit ``trace_id``) using the Langfuse v2
   client ``.score`` API.

Everything here is best-effort: observability must never break the pipeline.
"""

from __future__ import annotations

import logging

from newsagent.config import settings
from newsagent.llm import langfuse_handler

logger = logging.getLogger(__name__)

# Cached Langfuse v2 client (for .score). Lazily created in _client().
_CLIENT = None


def run_config(name: str, *, tags: list[str] | None = None) -> dict:
    """Return a LangChain ``config`` dict that labels the run + attaches Langfuse.

    Always safe to pass as ``config=`` to ``.invoke`` / ``.astream``: when
    Langfuse is disabled it simply carries ``run_name`` + ``tags`` and no
    callbacks key.
    """
    config: dict = {"run_name": name, "tags": tags or [name]}
    handler = langfuse_handler()
    if handler is not None:
        config["callbacks"] = [handler]
    return config


def current_trace_id() -> str | None:
    """Best-effort id of the trace from the most recent handler-traced run."""
    handler = langfuse_handler()
    if handler is None:
        return None
    try:
        tid = getattr(handler, "last_trace_id", None)
        if tid:
            return tid
        getter = getattr(handler, "get_trace_id", None)
        if callable(getter):
            return getter()
    except Exception as exc:  # noqa: BLE001
        logger.warning("could not resolve current langfuse trace id: %s", exc)
    return None


def _client():
    """Cached Langfuse v2 client used for scoring; None if unavailable."""
    global _CLIENT
    if _CLIENT is not None:
        return _CLIENT
    try:
        from langfuse import Langfuse

        _CLIENT = Langfuse(
            public_key=settings.langfuse_public_key,
            secret_key=settings.langfuse_secret_key,
            host=settings.langfuse_host or None,
        )
    except Exception as exc:  # noqa: BLE001
        logger.warning("Langfuse client unavailable: %s", exc)
        _CLIENT = None
    return _CLIENT


def push_scores(
    scores: dict[str, float],
    *,
    trace_id: str | None = None,
    comment: str | None = None,
) -> None:
    """Attach NUMERIC ``scores`` to a Langfuse trace. No-op if disabled.

    ``trace_id`` defaults to :func:`current_trace_id`. Each ``name -> value`` is
    pushed as a separate NUMERIC score; ``None`` values are skipped. Wrapped in
    try/except so it can never break the pipeline.
    """
    if not settings.langfuse_enabled:
        return
    try:
        tid = trace_id or current_trace_id()
        if not tid:
            return
        client = _client()
        if client is None:
            return
        for name, value in scores.items():
            if value is None:
                continue
            client.score(
                trace_id=tid,
                name=name,
                value=float(value),
                data_type="NUMERIC",
                comment=comment,
            )
    except Exception as exc:  # noqa: BLE001
        logger.warning("could not push langfuse scores: %s", exc)
