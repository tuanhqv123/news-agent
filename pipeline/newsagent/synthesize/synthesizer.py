"""Synthesizer: rewrite N source documents into ONE original cited article.

The synthesizer numbers the story's source documents 1..N (primary first, then by
``published_at``) and asks the pipeline LLM for strict JSON containing the article
title, dek, body markdown with inline ``[n]`` citation markers, a category, a hero
source index, and a per-marker citation map. The numbering here is the canonical
``source_index`` used everywhere downstream (evaluator + graph publish step).
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from datetime import datetime
from urllib.parse import urlparse

from langchain_core.messages import HumanMessage, SystemMessage

from newsagent.db.models import Category, SourceRole, Story, StorySource
from newsagent.db.session import session_scope
from newsagent.llm import pipeline_llm
from newsagent.observability.scoring import run_config

# Each source's markdown is truncated to keep the prompt within a sane budget.
# Smaller excerpts keep request latency well under the gateway timeout, which
# matters under concurrent synthesis.
MAX_SOURCE_CHARS = 2500

CATEGORY_VALUES = [c.value for c in Category]


def _bare_domain(url: str | None) -> str:
    """Extract a bare domain (no scheme / www.) for display + attribution."""
    if not url:
        return ""
    netloc = urlparse(url if "//" in url else f"//{url}").netloc or url
    return netloc[4:] if netloc.startswith("www.") else netloc


@dataclass
class SourceRef:
    """A single numbered source presented to the model (source_index = 1..N)."""

    source_index: int
    source_document_id: int
    title: str
    domain: str
    url: str
    published_at: datetime | None
    lead_image_url: str | None
    content_markdown: str
    role: str


@dataclass
class CitationDraft:
    marker: int
    source_index: int
    supporting_quote: str


@dataclass
class SynthesisResult:
    """The synthesized article + its citation map.

    ``source_index`` values in :attr:`hero_source_index` and inside
    :attr:`citations` refer to the 1..N numbering in :attr:`sources` (NOT database
    ids). The graph publish node resolves them to ``source_document_id``.
    """

    story_id: int
    title: str
    dek: str
    body_markdown: str
    category: str
    hero_source_index: int | None
    citations: list[CitationDraft] = field(default_factory=list)
    sources: list[SourceRef] = field(default_factory=list)

    def source_index_to_doc_id(self) -> dict[int, int]:
        return {s.source_index: s.source_document_id for s in self.sources}

    def source_by_index(self, idx: int) -> SourceRef | None:
        for s in self.sources:
            if s.source_index == idx:
                return s
        return None


# --------------------------------------------------------------------------- #
# Source ordering / loading
# --------------------------------------------------------------------------- #
def _order_key(ss: StorySource) -> tuple[int, float]:
    """Primary first, then by published_at ascending (None last)."""
    role_rank = 0 if ss.role == SourceRole.primary else 1
    doc = ss.source_document
    pub = doc.published_at if doc is not None else None
    ts = pub.timestamp() if pub is not None else float("inf")
    return (role_rank, ts)


def _story_category(story_id: int) -> str:
    """The category assigned at clustering time, used to pick the expert."""
    with session_scope() as db:
        story = db.get(Story, story_id)
        if story is None or story.category is None:
            return Category.tech_science.value
        return story.category.value if hasattr(story.category, "value") else str(story.category)


def load_sources(story_id: int) -> list[SourceRef]:
    """Load and number a story's sources in stable canonical order."""
    refs: list[SourceRef] = []
    with session_scope() as db:
        story = db.get(Story, story_id)
        if story is None:
            raise ValueError(f"Story {story_id} not found")
        ordered = sorted(story.sources, key=_order_key)
        for idx, ss in enumerate(ordered, start=1):
            doc = ss.source_document
            if doc is None:
                continue
            homepage = doc.source.homepage_url if doc.source is not None else None
            domain = _bare_domain(homepage) or _bare_domain(doc.url)
            content = doc.content_markdown or doc.excerpt or ""
            refs.append(
                SourceRef(
                    source_index=idx,
                    source_document_id=doc.id,
                    title=doc.title or "(untitled)",
                    domain=domain,
                    url=doc.url,
                    published_at=doc.published_at,
                    lead_image_url=doc.lead_image_url,
                    content_markdown=content,
                    role=ss.role.value if isinstance(ss.role, SourceRole) else str(ss.role),
                )
            )
    return refs


# --------------------------------------------------------------------------- #
# Prompt building
# --------------------------------------------------------------------------- #
_HARD_RULES = (
    "Hard rules (non-negotiable):\n"
    "1. Write ORIGINAL prose. Do NOT copy sentences or long phrases from any "
    "source; paraphrase everything in your own words.\n"
    "2. Attach an inline citation marker like [n] to EVERY factual claim, where n "
    "is the index of the source that supports it. Use multiple markers like "
    "[1][3] when several sources support a claim.\n"
    "3. Only state facts that are supported by the provided sources. Never invent "
    "details, numbers, names, or quotes.\n"
    "4. Pick the source whose lead image best works as the hero image.\n"
    "Respond with STRICT JSON only — no markdown fences, no commentary."
)


def default_system_prompt(category: str | None) -> str:
    """The in-code expert system prompt (canonical FALLBACK for Prompt Mgmt)."""
    from newsagent.synthesize.experts import CRAFT_STANDARD, expert_for

    expert = expert_for(category)
    return (
        f"{expert['persona']}\n"
        "You synthesize several source reports about the SAME real-world event into "
        "ONE original, accurate, well-structured article for your beat.\n\n"
        f"What a strong article in this beat must do:\n{expert['expectations']}\n\n"
        f"{CRAFT_STANDARD}\n\n"
        f"{_HARD_RULES}"
    )


def build_system_prompt(category: str | None) -> str:
    """Per-category expert system prompt — Langfuse-managed (production label),
    falling back to the in-code default. Edit it live at the Langfuse Prompts UI
    under ``synthesis-system-<category>``."""
    from newsagent.db.models import Category
    from newsagent.observability.prompts import get_prompt

    cat = category or Category.tech_science.value
    return get_prompt(f"synthesis-system-{cat}", fallback=default_system_prompt(cat))


def _truncate(text: str, limit: int = MAX_SOURCE_CHARS) -> str:
    text = text or ""
    if len(text) <= limit:
        return text
    return text[:limit].rstrip() + " …[truncated]"


def build_prompt(
    sources: list[SourceRef], category: str | None = None, feedback: str | None = None
) -> str:
    """Render the human prompt listing every numbered source."""
    lines: list[str] = []
    beat = (category or "general news").replace("_", " ")
    lines.append(
        f"Write ONE article for the '{beat}' beat from the following numbered "
        "sources, applying your beat's editorial checklist. Cite by source index "
        "using [n] markers.\n"
    )
    for s in sources:
        pub = s.published_at.isoformat() if s.published_at else "unknown date"
        has_img = "yes" if s.lead_image_url else "no"
        lines.append(f"=== SOURCE [{s.source_index}] ===")
        lines.append(f"title: {s.title}")
        lines.append(f"domain: {s.domain or 'unknown'}")
        lines.append(f"published: {pub}")
        lines.append(f"has_lead_image: {has_img}")
        lines.append("content_markdown:")
        lines.append(_truncate(s.content_markdown))
        lines.append("")

    valid_indices = ", ".join(str(s.source_index) for s in sources) or "1"
    lines.append(f"Valid source indices: {valid_indices}")

    if feedback:
        lines.append(
            "\nREVISION FEEDBACK — the previous draft failed the guardrail gate. "
            "Fix these issues:\n" + feedback
        )

    lines.append(
        "\nReturn STRICT JSON with EXACTLY this shape:\n"
        "{\n"
        '  "title": str,  // a strong, specific, non-clickbait headline\n'
        '  "dek": str,  // one sentence summarizing the story\n'
        '  "body_markdown": str,  // 3-7 substantive paragraphs with [n] markers\n'
        '  "hero_source_index": int,  // index of source with the best hero image\n'
        '  "citations": [\n'
        '    {"source_index": int, "supporting_quote": str}\n'
        "  ]\n"
        "}\n"
        "Every distinct [n] used in body_markdown MUST have a matching citations "
        "entry whose source_index == n, with a supporting_quote copied verbatim "
        "from that source's content_markdown."
    )
    return "\n".join(lines)


# --------------------------------------------------------------------------- #
# Robust JSON parsing
# --------------------------------------------------------------------------- #
_FENCE_RE = re.compile(r"^\s*```(?:json)?\s*|\s*```\s*$", re.IGNORECASE)


def strip_code_fences(text: str) -> str:
    """Remove surrounding ```json ... ``` fences if present."""
    text = text.strip()
    text = _FENCE_RE.sub("", text)
    return text.strip()


def parse_synthesis_json(raw: str) -> dict:
    """Parse model output into a dict, tolerating fences and trailing prose."""
    cleaned = strip_code_fences(raw)
    try:
        return json.loads(cleaned)
    except json.JSONDecodeError:
        pass
    # Fallback: grab the outermost {...} block.
    start = cleaned.find("{")
    end = cleaned.rfind("}")
    if start != -1 and end != -1 and end > start:
        return json.loads(cleaned[start : end + 1])
    raise ValueError("Could not parse synthesis JSON from model output")


def _coerce_category(value: str | None) -> str:
    if value and value in CATEGORY_VALUES:
        return value
    # Try loose matching on label-ish strings.
    if value:
        norm = value.strip().lower().replace(" & ", "_").replace(" ", "_")
        if norm in CATEGORY_VALUES:
            return norm
    return Category.tech_science.value


def _build_result(
    story_id: int, data: dict, sources: list[SourceRef], category: str
) -> SynthesisResult:
    valid_indices = {s.source_index for s in sources}
    citations: list[CitationDraft] = []
    seen_markers: set[int] = set()
    for c in data.get("citations") or []:
        try:
            source_index = int(c.get("source_index"))
        except (TypeError, ValueError):
            continue
        # Canonical rule: the inline [n] marker IS the source index. We ignore any
        # separate "marker" the model emits to prevent silent misattribution where
        # [1] would resolve to a different source. Drop out-of-range / duplicates.
        if source_index not in valid_indices or source_index in seen_markers:
            continue
        seen_markers.add(source_index)
        citations.append(
            CitationDraft(
                marker=source_index,
                source_index=source_index,
                supporting_quote=str(c.get("supporting_quote") or ""),
            )
        )

    hero = data.get("hero_source_index")
    try:
        hero_idx: int | None = int(hero) if hero is not None else None
    except (TypeError, ValueError):
        hero_idx = None

    return SynthesisResult(
        story_id=story_id,
        title=str(data.get("title") or "").strip() or "Untitled",
        dek=str(data.get("dek") or "").strip(),
        body_markdown=str(data.get("body_markdown") or "").strip(),
        # Category is decided at clustering time and drives the expert prompt;
        # the model's own category guess (if any) is only a fallback.
        category=_coerce_category(category or data.get("category")),
        hero_source_index=hero_idx,
        citations=citations,
        sources=sources,
    )


# --------------------------------------------------------------------------- #
# Public entrypoint
# --------------------------------------------------------------------------- #
def synthesize(story_id: int, *, feedback: str | None = None) -> SynthesisResult:
    """Synthesize a cited article for ``story_id``.

    ``feedback`` is optional revision guidance (built from a failed EvalResult by
    the graph) appended to the prompt.
    """
    sources = load_sources(story_id)
    if not sources:
        raise ValueError(f"Story {story_id} has no usable source documents")

    category = _story_category(story_id)
    system_prompt = build_system_prompt(category)
    prompt = build_prompt(sources, category, feedback=feedback)

    config = run_config("synthesis")

    messages = [SystemMessage(content=system_prompt), HumanMessage(content=prompt)]

    # Reasoning routers can return empty content if the token budget is spent on
    # hidden reasoning — retry once with a larger budget before giving up.
    raw = ""
    for max_tokens in (3000, 6000):
        llm = pipeline_llm(max_tokens=max_tokens).client()
        response = llm.invoke(messages, config=config or None)
        raw = response.content if hasattr(response, "content") else str(response)
        if isinstance(raw, list):  # some providers return content parts
            raw = "".join(p if isinstance(p, str) else p.get("text", "") for p in raw)
        if raw and raw.strip():
            break

    from newsagent.llm import strip_reasoning

    raw = strip_reasoning(raw)
    if not raw or not raw.strip():
        raise ValueError(f"Story {story_id}: model returned empty synthesis output")

    data = parse_synthesis_json(raw)
    return _build_result(story_id, data, sources, category)
