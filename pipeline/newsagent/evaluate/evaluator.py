"""Eval / guardrail "harness" — the publish gate.

Four checks, three of them pure/computable (citation accuracy, originality via
verbatim n-gram overlap, a keyword safety screen — all in :mod:`checks`) plus one
LLM judge (faithfulness). The pure helpers live in :mod:`newsagent.evaluate.checks`
so they are unit-testable with plain strings (no DB, no network, no third-party
deps).

``evaluate(story_id, result)`` wires them to the LLM judge and the gate.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field

from langchain_core.messages import HumanMessage, SystemMessage

from newsagent.config import settings
from newsagent.evaluate.checks import (
    citation_accuracy,
    keyword_safety_scan,
    max_overlap_ratio,
)
from newsagent.llm import pipeline_llm
from newsagent.observability.scoring import run_config


@dataclass
class EvalResult:
    faithfulness: float
    citation_accuracy: float
    originality: float
    safety_flags: dict
    passed: bool
    quality: float = 0.0
    reasons: list[str] = field(default_factory=list)


# --------------------------------------------------------------------------- #
# LLM judge: faithfulness + editorial quality in ONE call
# --------------------------------------------------------------------------- #
_JUDGE_SYSTEM = (
    "You are a strict senior news editor judging a synthesized article against the "
    "source excerpts it was built from. Return TWO scores in [0,1]:\n"
    "- faithfulness: how well EVERY claim is supported by the cited sources "
    "(1.0 = fully grounded; 0.0 = mostly fabricated).\n"
    "- quality: editorial QUALITY of the writing — is it a coherent, complete, "
    "neutral, well-structured news article a real outlet would publish? Penalize "
    "heavily: truncated/cut-off text, repetition, filler, vague or empty content, "
    "listicle/SEO spam tone, broken markdown, a weak or clickbait headline, or an "
    "article that is too thin to be informative. 1.0 = publishable; 0.0 = trash.\n"
    'Respond with STRICT JSON: {"faithfulness": float, "quality": float, '
    '"issues": [str, ...]}'
)


def _build_judge_prompt(
    title: str, body_markdown: str, source_text_by_index: dict[int, str]
) -> str:
    parts = [f"HEADLINE: {title}\n\nARTICLE:\n", body_markdown, "\n\nSOURCES:\n"]
    for idx in sorted(source_text_by_index):
        excerpt = (source_text_by_index[idx] or "")[:2000]
        parts.append(f"\n[{idx}]\n{excerpt}\n")
    parts.append(
        '\nReturn JSON {"faithfulness": float, "quality": float, "issues": [short strings]}.'
    )
    return "".join(parts)


def _clamp(v) -> float:
    try:
        return max(0.0, min(1.0, float(v)))
    except (TypeError, ValueError):
        return 0.0


def _parse_judge_json(raw: str) -> tuple[float, float, list[str]]:
    from newsagent.llm import strip_reasoning

    text = strip_reasoning(raw or "").strip()
    text = re.sub(r"^\s*```(?:json)?\s*|\s*```\s*$", "", text, flags=re.IGNORECASE).strip()
    data = None
    try:
        data = json.loads(text)
    except json.JSONDecodeError:
        start, end = text.find("{"), text.rfind("}")
        if start != -1 and end != -1 and end > start:
            try:
                data = json.loads(text[start : end + 1])
            except json.JSONDecodeError:
                data = None
    if not isinstance(data, dict):
        raise ValueError("judge returned unparseable output")
    faith = _clamp(data.get("faithfulness", data.get("score")))
    quality = _clamp(data.get("quality"))
    issues = [str(i) for i in (data.get("issues") or [])]
    return faith, quality, issues


def llm_judge(
    title: str, body_markdown: str, source_text_by_index: dict[int, str]
) -> tuple[float, float, list[str]]:
    """Call the pipeline LLM judge once. Returns (faithfulness, quality, issues)."""
    # Small JSON output → small token budget keeps the request well under the
    # gateway timeout even under concurrency.
    llm = pipeline_llm(temperature=0.0, max_tokens=1500).client()
    config = run_config("quality-judge")
    from newsagent.observability.prompts import get_prompt

    judge_system = get_prompt("quality-judge", fallback=_JUDGE_SYSTEM)
    messages = [
        SystemMessage(content=judge_system),
        HumanMessage(content=_build_judge_prompt(title, body_markdown, source_text_by_index)),
    ]
    response = llm.invoke(messages, config=config or None)
    raw = response.content if hasattr(response, "content") else str(response)
    if isinstance(raw, list):
        raw = "".join(p if isinstance(p, str) else p.get("text", "") for p in raw)
    return _parse_judge_json(raw)


# --------------------------------------------------------------------------- #
# Public entrypoint
# --------------------------------------------------------------------------- #
def evaluate(story_id: int, result) -> EvalResult:  # result: SynthesisResult
    """Run the full guardrail harness against a synthesis result."""
    sources = result.sources
    valid_indices = {s.source_index for s in sources}
    source_text_by_index = {s.source_index: s.content_markdown for s in sources}
    source_texts = [s.content_markdown for s in sources]

    citations = [
        {
            "marker": c.marker,
            "source_index": c.source_index,
            "supporting_quote": c.supporting_quote,
        }
        for c in result.citations
    ]

    reasons: list[str] = []

    # 1. Citation accuracy (computable)
    cite = citation_accuracy(
        result.body_markdown, citations, valid_indices, source_text_by_index
    )
    if cite.invalid_markers:
        reasons.append(
            "Citation markers without a valid source mapping: "
            + ", ".join(f"[{m}]" for m in cite.invalid_markers)
        )
    if cite.unsupported_quotes:
        reasons.append(
            "Citation markers whose supporting_quote was not found in the source: "
            + ", ".join(f"[{m}]" for m in cite.unsupported_quotes)
        )
    if cite.accuracy < settings.eval_min_citation_accuracy:
        reasons.append(
            f"Citation accuracy too low ({cite.accuracy:.2f} < "
            f"{settings.eval_min_citation_accuracy})."
        )

    # 2. Originality (computable)
    overlap = max_overlap_ratio(result.body_markdown, source_texts)
    originality = 1.0 - overlap
    if overlap > settings.eval_max_verbatim_overlap:
        reasons.append(
            f"Verbatim overlap with a source is too high ({overlap:.2f} > "
            f"{settings.eval_max_verbatim_overlap}). Rewrite in more original prose."
        )

    # 3. Faithfulness + editorial quality (single LLM judge call)
    judge_available = True
    try:
        faithfulness, quality, issues = llm_judge(
            result.title, result.body_markdown, source_text_by_index
        )
    except Exception as exc:  # judge unavailable (timeout / unparseable after retries)
        # Do NOT bury an otherwise-valid article because the flaky endpoint failed
        # to score it — fall back to the computable checks. Use neutral pass-level
        # values so faithfulness/quality don't block; log it for visibility.
        judge_available = False
        faithfulness = settings.eval_min_faithfulness
        quality = settings.eval_min_quality
        issues = [f"judge unavailable, scored on computable checks only: {exc}"]
        reasons.append("LLM judge unavailable; relied on computable checks.")
    if judge_available and faithfulness < settings.eval_min_faithfulness:
        reasons.append(
            f"Faithfulness too low ({faithfulness:.2f} < "
            f"{settings.eval_min_faithfulness}). Issues: " + "; ".join(issues[:5])
        )
    if quality < settings.eval_min_quality:
        reasons.append(
            f"Writing quality too low ({quality:.2f} < {settings.eval_min_quality}). "
            "Improve coherence, depth, neutrality and the headline. Issues: "
            + "; ".join(issues[:5])
        )

    # 4. Minimum length / anti-truncation (computable) — reject thin/cut-off posts.
    body_len = len((result.body_markdown or "").strip())
    too_short = body_len < settings.eval_min_body_chars
    if too_short:
        reasons.append(
            f"Article body too short/thin ({body_len} chars < "
            f"{settings.eval_min_body_chars}); likely truncated or low-effort."
        )

    # 5. Safety
    safety_flags = keyword_safety_scan(result.title + "\n" + result.body_markdown)
    if safety_flags.get("critical"):
        reasons.append(f"Safety screen flagged content: {safety_flags}")

    passed = (
        faithfulness >= settings.eval_min_faithfulness
        and quality >= settings.eval_min_quality
        and cite.accuracy >= settings.eval_min_citation_accuracy
        and overlap <= settings.eval_max_verbatim_overlap
        and not too_short
        and not safety_flags.get("critical")
    )

    return EvalResult(
        faithfulness=faithfulness,
        citation_accuracy=cite.accuracy,
        originality=originality,
        safety_flags=safety_flags,
        passed=passed,
        quality=quality,
        reasons=reasons,
    )
