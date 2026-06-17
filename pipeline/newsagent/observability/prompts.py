"""Langfuse Prompt Management — manage/version the pipeline's prompts on the UI.

The actual prompt text lives in code as the canonical FALLBACK. On startup we
``seed_prompts()`` them into Langfuse (create-if-absent) so they appear in the
Langfuse UI, where they can be edited/versioned without a redeploy. At runtime,
``get_prompt(name, fallback=...)`` fetches the Langfuse ``production`` version
(cached) and falls back to the code default if Langfuse is unavailable.

Wired prompts (no template variables → safe to edit freely on the UI):
- ``synthesis-system-<category>`` (×5) — the per-category expert system prompt
- ``quality-judge`` — the eval/guardrail judge system prompt
"""

from __future__ import annotations

import logging
from functools import lru_cache

from newsagent.config import settings

logger = logging.getLogger(__name__)


@lru_cache(maxsize=1)
def _client():
    """Cached Langfuse v2 client (or None if not configured)."""
    if not settings.langfuse_enabled:
        return None
    try:
        from langfuse import Langfuse

        return Langfuse(
            public_key=settings.langfuse_public_key,
            secret_key=settings.langfuse_secret_key,
            host=settings.langfuse_host or None,
        )
    except Exception as exc:  # noqa: BLE001
        logger.warning("Langfuse client unavailable for prompts: %s", exc)
        return None


def _code_defaults() -> dict[str, str]:
    """The canonical in-code prompt text, keyed by Langfuse prompt name."""
    # Imported lazily to avoid import cycles (synthesizer imports get_prompt).
    from newsagent.db.models import Category
    from newsagent.evaluate.evaluator import _JUDGE_SYSTEM
    from newsagent.synthesize.synthesizer import default_system_prompt

    reg: dict[str, str] = {
        f"synthesis-system-{c.value}": default_system_prompt(c.value) for c in Category
    }
    reg["quality-judge"] = _JUDGE_SYSTEM
    return reg


def get_prompt(name: str, *, fallback: str) -> str:
    """Return the Langfuse production prompt text for ``name``, else ``fallback``."""
    client = _client()
    if client is None:
        return fallback
    try:
        p = client.get_prompt(name, fallback=fallback, label="production", cache_ttl_seconds=60)
        # TextPromptClient: .prompt is the raw text; .compile() with no vars is also fine.
        text = getattr(p, "prompt", None)
        return text if isinstance(text, str) and text.strip() else fallback
    except Exception as exc:  # noqa: BLE001
        logger.debug("get_prompt(%s) fell back: %s", name, exc)
        return fallback


def seed_prompts() -> int:
    """Create each code-default prompt in Langfuse if it doesn't exist yet.

    Idempotent: existing prompts (any version) are left untouched so UI edits are
    preserved. Returns the number of prompts created.
    """
    client = _client()
    if client is None:
        logger.info("Langfuse disabled; skipping prompt seeding")
        return 0

    created = 0
    for name, text in _code_defaults().items():
        try:
            existing = None
            try:
                existing = client.get_prompt(name, cache_ttl_seconds=0)
            except Exception:  # noqa: BLE001 - not found → create
                existing = None
            if existing is not None:
                continue
            client.create_prompt(
                name=name,
                prompt=text,
                type="text",
                labels=["production"],
                config={"source": "news-agent code default"},
            )
            created += 1
            logger.info("seeded Langfuse prompt: %s", name)
        except Exception as exc:  # noqa: BLE001
            logger.warning("failed seeding prompt %s: %s", name, exc)

    logger.info("prompt seeding complete (%d created)", created)
    return created
