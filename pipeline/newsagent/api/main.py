"""FastAPI application for the AI news engine.

Serves the Perplexity-Discover-style feed, post detail, sources, interests and
a Server-Sent-Events chat endpoint that does RAG over a post's source documents.

DB access goes through the ``get_db`` dependency. Read endpoints are sync ``def``
(FastAPI runs them in a threadpool); only the SSE chat endpoint is ``async``.
"""

from __future__ import annotations

import json
import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI, HTTPException, Query, Response
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload
from sse_starlette.sse import EventSourceResponse

from newsagent.api.schemas import (
    CategoryOut,
    ChatRequest,
    FeedResponse,
    InterestsRequest,
    OkResponse,
    PostDetail,
    SourceOut,
)
from newsagent.api.serializers import (
    serialize_feed_card,
    serialize_post_detail,
    serialize_source,
)
from newsagent.api.utils import domain_from_url
from newsagent.db.models import (
    Category,
    Post,
    Source,
    SourceDocument,
    Story,
    StorySource,
    StoryStatus,
)
from newsagent.db.session import get_db, init_db

logger = logging.getLogger("newsagent.api")

# Fixed category metadata (CONTRACTS.md "Categories" table).
CATEGORIES: list[CategoryOut] = [
    CategoryOut(key="tech_science", label="Tech & Science", icon="cpu"),
    CategoryOut(key="business", label="Business", icon="circle-dollar-sign"),
    CategoryOut(key="arts_culture", label="Arts & Culture", icon="palette"),
    CategoryOut(key="sports", label="Sports", icon="trophy"),
    CategoryOut(key="entertainment", label="Entertainment", icon="tv"),
]

# How many source documents (and how much of each) to feed the chat model.
CHAT_MAX_SOURCES = 8
CHAT_PER_SOURCE_CHARS = 4000

@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    try:
        init_db()
    except Exception:  # pragma: no cover - depends on a live DB
        logger.exception("init_db() failed during startup")
    yield


app = FastAPI(title="AI News Engine API", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:3000"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# ---------------------------------------------------------------- categories
@app.get("/categories", response_model=list[CategoryOut])
def get_categories() -> list[CategoryOut]:
    return CATEGORIES


# ---------------------------------------------------------------- feed
def _post_with_relations_query():
    """Eager-load story + sources + hero so serialization avoids N+1 queries."""
    return select(Post).options(
        joinedload(Post.hero_media),
        joinedload(Post.story)
        .joinedload(Story.sources)
        .joinedload(StorySource.source_document)
        .joinedload(SourceDocument.source),
    )


@app.get("/feed", response_model=FeedResponse)
def get_feed(
    category: str = Query("all"),
    tab: str = Query("for_you"),
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    db: Session = Depends(get_db),
) -> FeedResponse:
    stmt = _post_with_relations_query().join(Post.story).where(
        Post.published_at.is_not(None),
        Story.status == StoryStatus.published,
    )

    if category and category != "all":
        try:
            cat_enum = Category(category)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail="unknown category") from exc
        stmt = stmt.where(Post.category == cat_enum)

    if tab == "top":
        stmt = stmt.order_by(Story.source_count.desc(), Post.published_at.desc())
    else:  # for_you (default)
        stmt = stmt.order_by(Post.published_at.desc())

    # Fetch one extra row to determine has_more.
    offset = (page - 1) * page_size
    stmt = stmt.offset(offset).limit(page_size + 1)

    posts = db.execute(stmt).unique().scalars().all()
    has_more = len(posts) > page_size
    posts = posts[:page_size]

    items = [serialize_feed_card(p) for p in posts]
    return FeedResponse(items=items, page=page, page_size=page_size, has_more=has_more)


# ---------------------------------------------------------------- post detail
def _load_published_post(db: Session, slug: str) -> Post:
    stmt = (
        _post_with_relations_query()
        .options(
            joinedload(Post.citations),
        )
        .where(Post.slug == slug, Post.published_at.is_not(None))
    )
    post = db.execute(stmt).unique().scalar_one_or_none()
    if post is None:
        raise HTTPException(status_code=404, detail="post not found")
    return post


@app.get("/posts/{slug}", response_model=PostDetail)
def get_post(slug: str, db: Session = Depends(get_db)) -> PostDetail:
    post = _load_published_post(db, slug)
    return serialize_post_detail(post)


# ---------------------------------------------------------------- image proxy
_IMG_MAX_BYTES = 15 * 1024 * 1024
_IMG_UA = "Mozilla/5.0 (compatible; newsagent-img/1.0)"


@app.get("/img")
def img_proxy(url: str = Query(...)) -> Response:
    """Fetch + stream a remote image through our domain (free, no third party).

    Sends a browser-like User-Agent and a same-origin Referer to get past common
    hotlink protection. Returns 404 on non-image / failure.
    """
    import httpx
    from urllib.parse import urlparse

    if not url.lower().startswith(("http://", "https://")):
        raise HTTPException(status_code=400, detail="bad url")
    parsed = urlparse(url)
    referer = f"{parsed.scheme}://{parsed.netloc}/"
    try:
        r = httpx.get(
            url,
            follow_redirects=True,
            timeout=15.0,
            headers={"User-Agent": _IMG_UA, "Referer": referer, "Accept": "image/*,*/*"},
        )
        ct = (r.headers.get("content-type") or "").split(";")[0].strip().lower()
        if r.status_code >= 400 or not ct.startswith("image/") or len(r.content) > _IMG_MAX_BYTES:
            raise HTTPException(status_code=404, detail="image unavailable")
        return Response(
            content=r.content,
            media_type=ct,
            headers={"Cache-Control": "public, max-age=86400, immutable"},
        )
    except HTTPException:
        raise
    except Exception as exc:  # noqa: BLE001
        logger.info("img proxy failed for %s: %s", url, exc)
        raise HTTPException(status_code=404, detail="image fetch failed") from exc


# ---------------------------------------------------------------- sources
@app.get("/sources", response_model=list[SourceOut])
def get_sources(db: Session = Depends(get_db)) -> list[SourceOut]:
    sources = db.execute(select(Source).order_by(Source.name)).scalars().all()
    return [serialize_source(s) for s in sources]


# ---------------------------------------------------------------- chat (SSE)
def _build_rag_context(post: Post) -> tuple[str, list[dict]]:
    """Construct the grounded system prompt + the citation map for a post.

    Returns (system_prompt, citations) where citations is a list of
    ``{"marker", "url", "domain"}`` dicts in source order.
    """
    story = post.story
    docs = []
    if story is not None:
        for story_source in story.sources or []:
            doc = story_source.source_document
            if doc is not None:
                docs.append(doc)
    docs = docs[:CHAT_MAX_SOURCES]

    citations: list[dict] = []
    blocks: list[str] = []
    for i, doc in enumerate(docs, start=1):
        url = doc.url
        domain = domain_from_url(url)
        citations.append({"marker": i, "url": url, "domain": domain})
        content = (doc.content_markdown or doc.excerpt or "").strip()
        if len(content) > CHAT_PER_SOURCE_CHARS:
            content = content[:CHAT_PER_SOURCE_CHARS] + " …"
        title = doc.title or url or f"Source {i}"
        blocks.append(f"[{i}] {title} ({domain or 'unknown'})\nURL: {url}\n{content}")

    sources_text = "\n\n".join(blocks) if blocks else "(no sources available)"
    system_prompt = (
        "You are a helpful assistant answering questions about a single news "
        f"article titled: {post.title!r}.\n"
        "You must answer ONLY using the numbered SOURCES below. If the answer is "
        "not contained in the sources, say you don't have that information. "
        "Cite every claim with bracketed markers like [1] or [2] that refer to "
        "the source numbers. Do not invent sources or facts.\n\n"
        "SOURCES:\n"
        f"{sources_text}"
    )
    return system_prompt, citations


@app.post("/chat/{slug}")
async def chat_post(slug: str, body: ChatRequest, db: Session = Depends(get_db)):
    from langchain_core.messages import AIMessage, HumanMessage, SystemMessage

    from newsagent.db.models import ChatMessage, ChatSession
    from newsagent.db.session import session_scope
    from newsagent.llm import chat_llm
    from newsagent.observability.scoring import run_config

    post = _load_published_post(db, slug)
    system_prompt, citations = _build_rag_context(post)
    post_id = post.id

    # Resolve LLM (per-request override or server defaults).
    llm_kwargs = body.llm.model_dump(exclude_none=True) if body.llm else {}
    spec = chat_llm(**llm_kwargs)
    client = spec.client(streaming=True)

    # Trace the chat call in Langfuse too (every AI call is observed).
    _astream_cfg = run_config("chat")

    # Build the message list: grounded system + prior turns + new message.
    messages = [SystemMessage(content=system_prompt)]
    for turn in body.history:
        if turn.role == "assistant":
            messages.append(AIMessage(content=turn.content))
        else:
            messages.append(HumanMessage(content=turn.content))
    messages.append(HumanMessage(content=body.message))

    # Persist the chat session + user message best-effort (never block the stream).
    session_id: int | None = None
    try:
        with session_scope() as s:
            chat_session = ChatSession(post_id=post_id, llm_config=llm_kwargs or None)
            s.add(chat_session)
            s.flush()
            session_id = chat_session.id
            s.add(ChatMessage(session_id=session_id, role="user", content=body.message))
    except Exception:
        logger.exception("failed to persist chat session/user message")

    async def event_generator():
        collected: list[str] = []
        try:
            async for chunk in client.astream(messages, config=_astream_cfg):
                # chunk.content can be a str or a list of content blocks.
                content = chunk.content
                if isinstance(content, list):
                    text = "".join(
                        part.get("text", "") if isinstance(part, dict) else str(part)
                        for part in content
                    )
                else:
                    text = content or ""
                if text:
                    collected.append(text)
                    yield {"data": json.dumps({"delta": text})}
        except Exception:
            logger.exception("chat stream failed")
            yield {"data": json.dumps({"error": "stream_failed"})}
        finally:
            yield {"data": json.dumps({"done": True, "citations": citations})}
            # Persist the assistant answer best-effort.
            if session_id is not None and collected:
                try:
                    with session_scope() as s:
                        s.add(
                            ChatMessage(
                                session_id=session_id,
                                role="assistant",
                                content="".join(collected),
                                citations=citations or None,
                            )
                        )
                except Exception:
                    logger.exception("failed to persist assistant message")

    return EventSourceResponse(event_generator())


# ---------------------------------------------------------------- interests
@app.post("/interests", response_model=OkResponse)
def set_interests(body: InterestsRequest, response: Response) -> OkResponse:
    valid = {c.value for c in Category}
    selected = [c for c in body.categories if c in valid]
    response.set_cookie(
        key="interests",
        value=json.dumps(selected),
        httponly=True,
        samesite="lax",
        max_age=60 * 60 * 24 * 365,
    )
    return OkResponse(ok=True)
