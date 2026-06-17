"""LangGraph state machine: synthesize -> evaluate -> revise? -> publish | hold.

Flow:

    START -> synthesize -> evaluate -> (conditional)
        passed                       -> publish -> END
        failed & revisions < max     -> synthesize (with feedback) ...
        failed & revisions exhausted -> hold -> END

``publish`` persists a published Post + Citations + EvalRun and flips the Story
to published. ``hold`` persists the same artifacts but leaves everything in draft
so the article is inspectable. Both return a Post id; ``run_story`` returns it.
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Optional, TypedDict

from langgraph.graph import END, START, StateGraph
from slugify import slugify
from sqlalchemy import select

from newsagent.config import settings
from newsagent.db.models import (
    Category,
    Citation,
    EvalRun,
    MediaAsset,
    MediaKind,
    Post,
    Story,
    StorySource,
    StoryStatus,
)
from newsagent.db.session import session_scope
from newsagent.evaluate.evaluator import EvalResult, evaluate
from newsagent.llm import langfuse_handler
from newsagent.observability.scoring import current_trace_id, push_scores, run_config
from newsagent.synthesize.synthesizer import SynthesisResult, synthesize


# --------------------------------------------------------------------------- #
# Graph state
# --------------------------------------------------------------------------- #
class GraphState(TypedDict, total=False):
    story_id: int
    result: Optional[SynthesisResult]
    eval: Optional[EvalResult]
    revisions: int
    feedback: Optional[str]
    post_id: Optional[int]


# --------------------------------------------------------------------------- #
# Helpers
# --------------------------------------------------------------------------- #
def _now() -> datetime:
    return datetime.now(timezone.utc)


def _reading_time(body_markdown: str) -> int:
    words = len((body_markdown or "").split())
    return max(1, round(words / 200))


def unique_slug(db, title: str) -> str:
    """Slugify ``title`` and dedupe against existing post slugs with -2, -3, ..."""
    base = slugify(title) or "post"
    base = base[:280]
    candidate = base
    n = 2
    while db.scalar(select(Post.id).where(Post.slug == candidate)) is not None:
        candidate = f"{base}-{n}"
        n += 1
    return candidate


def _feedback_from_eval(ev: EvalResult) -> str:
    return "\n".join(f"- {r}" for r in ev.reasons) or "- Improve grounding and originality."


def _resolve_hero_media(db, story_id: int, result: SynthesisResult) -> int | None:
    """Re-host the chosen hero source's lead image (or reuse existing asset)."""
    ref = None
    if result.hero_source_index is not None:
        ref = result.source_by_index(result.hero_source_index)
    if ref is None:
        # Fall back to the first source that has a lead image.
        for s in result.sources:
            if s.lead_image_url:
                ref = s
                break
    if ref is None or not ref.lead_image_url:
        return None

    # Reuse an already re-hosted asset for this original image if present.
    existing = db.scalar(
        select(MediaAsset).where(MediaAsset.original_url == ref.lead_image_url)
    )
    if existing is not None and existing.stored_url:
        if existing.story_id is None:
            existing.story_id = story_id
        return existing.id

    attribution = ref.domain or ref.title
    stored_url: str | None = None
    try:
        from newsagent import storage  # lazy import: avoid import-order coupling

        stored_url = storage.rehost_image(
            ref.lead_image_url,
            source_document_id=ref.source_document_id,
            story_id=story_id,
            caption=ref.title,
            attribution=attribution,
        )
    except Exception:
        stored_url = None

    # storage.rehost_image may itself create the MediaAsset; check again.
    asset = db.scalar(
        select(MediaAsset).where(MediaAsset.original_url == ref.lead_image_url)
    )
    if asset is not None:
        if asset.story_id is None:
            asset.story_id = story_id
        if stored_url and not asset.stored_url:
            asset.stored_url = stored_url
        db.flush()
        return asset.id

    asset = MediaAsset(
        source_document_id=ref.source_document_id,
        story_id=story_id,
        original_url=ref.lead_image_url,
        stored_url=stored_url,
        kind=MediaKind.image,
        caption=ref.title,
        attribution=attribution,
    )
    db.add(asset)
    db.flush()
    return asset.id


def _persist(state: GraphState, *, publish: bool) -> int | None:
    """Create Post + Citations + EvalRun. Publish flips Story/Post to published."""
    result: SynthesisResult = state["result"]  # type: ignore[assignment]
    ev: EvalResult = state["eval"]  # type: ignore[assignment]
    story_id = state["story_id"]

    trace_id = None
    handler = langfuse_handler()
    if handler is not None:
        trace_id = getattr(handler, "trace_id", None) or getattr(handler, "last_trace_id", None)

    with session_scope() as db:
        story = db.get(Story, story_id)
        if story is None:
            return None

        # source_index -> source_document_id, via the canonical StorySource set.
        idx_to_doc = result.source_index_to_doc_id()
        valid_doc_ids = {
            row.source_document_id
            for row in db.scalars(
                select(StorySource).where(StorySource.story_id == story_id)
            )
        }

        category = Category(result.category) if result.category in Category._value2member_map_ else Category.tech_science

        # A story has at most one post (posts.story_id is unique): reuse if present.
        post = db.scalar(select(Post).where(Post.story_id == story_id))
        if post is None:
            post = Post(story_id=story_id, slug=unique_slug(db, result.title))
            db.add(post)
        post.title = result.title
        post.dek = result.dek
        post.body_markdown = result.body_markdown
        post.category = category
        post.reading_time = _reading_time(result.body_markdown)
        post.model_used = settings.pipeline_llm_model
        post.hero_media_id = _resolve_hero_media(db, story_id, result)
        db.flush()

        # Rebuild citations (idempotent across revisions).
        for old in db.scalars(select(Citation).where(Citation.post_id == post.id)):
            db.delete(old)
        db.flush()

        seen_markers: set[int] = set()
        for c in result.citations:
            if c.marker in seen_markers:
                continue
            doc_id = idx_to_doc.get(c.source_index)
            if doc_id is None or doc_id not in valid_doc_ids:
                continue
            seen_markers.add(c.marker)
            db.add(
                Citation(
                    post_id=post.id,
                    marker=c.marker,
                    source_document_id=doc_id,
                    supporting_quote=c.supporting_quote or None,
                )
            )

        db.add(
            EvalRun(
                post_id=post.id,
                faithfulness=ev.faithfulness,
                citation_accuracy=ev.citation_accuracy,
                originality=ev.originality,
                safety_flags=ev.safety_flags,
                passed=ev.passed,
                langfuse_trace_id=trace_id,
            )
        )

        if publish:
            now = _now()
            post.published_at = now
            story.status = StoryStatus.published
            story.published_at = now
            story.category = category
        else:
            story.status = StoryStatus.draft

        db.flush()
        return post.id


# --------------------------------------------------------------------------- #
# Nodes
# --------------------------------------------------------------------------- #
def synthesize_node(state: GraphState) -> dict:
    result = synthesize(state["story_id"], feedback=state.get("feedback"))
    return {"result": result}


def evaluate_node(state: GraphState) -> dict:
    ev = evaluate(state["story_id"], state["result"])
    return {"eval": ev}


def publish_node(state: GraphState) -> dict:
    return {"post_id": _persist(state, publish=True)}


def hold_node(state: GraphState) -> dict:
    return {"post_id": _persist(state, publish=False)}


def route_after_eval(state: GraphState) -> str:
    ev: EvalResult = state["eval"]  # type: ignore[assignment]
    if ev.passed:
        return "publish"
    if state.get("revisions", 0) < settings.synthesis_max_revisions:
        return "revise"
    return "hold"


def revise_node(state: GraphState) -> dict:
    """Bump revision counter and build feedback before looping to synthesize."""
    ev: EvalResult = state["eval"]  # type: ignore[assignment]
    return {
        "revisions": state.get("revisions", 0) + 1,
        "feedback": _feedback_from_eval(ev),
    }


# --------------------------------------------------------------------------- #
# Graph assembly
# --------------------------------------------------------------------------- #
def build_graph():
    g = StateGraph(GraphState)
    g.add_node("synthesize", synthesize_node)
    g.add_node("evaluate", evaluate_node)
    g.add_node("revise", revise_node)
    g.add_node("publish", publish_node)
    g.add_node("hold", hold_node)

    g.add_edge(START, "synthesize")
    g.add_edge("synthesize", "evaluate")
    g.add_conditional_edges(
        "evaluate",
        route_after_eval,
        {"publish": "publish", "revise": "revise", "hold": "hold"},
    )
    g.add_edge("revise", "synthesize")  # loop back with feedback
    g.add_edge("publish", END)
    g.add_edge("hold", END)
    return g.compile()


_COMPILED = None


def _graph():
    global _COMPILED
    if _COMPILED is None:
        _COMPILED = build_graph()
    return _COMPILED


def run_story(story_id: int) -> int | None:
    """Synthesize a cited Post for ``story_id``, gate it, publish if it passes.

    Returns the Post id (published or held-as-draft) or ``None`` on hard failure.
    """
    config = run_config("story-pipeline")
    config["recursion_limit"] = 50

    initial: GraphState = {
        "story_id": story_id,
        "result": None,
        "eval": None,
        "revisions": 0,
        "feedback": None,
        "post_id": None,
    }
    try:
        final = _graph().invoke(initial, config=config)
    except Exception:
        return None

    # Attach the EvalResult to the story trace as NUMERIC Langfuse scores. The
    # graph just ran with the handler, so current_trace_id() resolves it.
    ev_for_scores = final.get("eval")
    if ev_for_scores is not None:
        push_scores(
            {
                "faithfulness": ev_for_scores.faithfulness,
                "writing_quality": ev_for_scores.quality,
                "citation_accuracy": ev_for_scores.citation_accuracy,
                "originality": ev_for_scores.originality,
            },
            trace_id=current_trace_id(),
            comment="published" if getattr(ev_for_scores, "passed", False) else "held",
        )

    # Return the post id only when it was actually PUBLISHED (passed the gate);
    # held drafts return None so callers report/retry them correctly.
    ev = final.get("eval")
    post_id = final.get("post_id")
    if post_id is not None and ev is not None and getattr(ev, "passed", False):
        return post_id
    return None
