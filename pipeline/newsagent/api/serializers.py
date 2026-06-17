"""ORM -> response-schema serialization helpers.

These intentionally use plain attribute access (``getattr``) so they can be
exercised in tests with lightweight duck-typed fakes instead of a live
Postgres-backed session.
"""

from __future__ import annotations

from typing import Any

from newsagent.api.schemas import (
    CitationOut,
    FeedCard,
    Hero,
    PostDetail,
    SourceListItem,
    SourceOut,
    SourcePreview,
    SourceRef,
)
from newsagent.api.utils import domain_from_url, favicon_for


def _category_value(category: Any) -> str:
    """Return the string key for a Category enum (or pass through a str)."""
    return getattr(category, "value", category)


def _source_doc_ref(doc: Any) -> SourceRef:
    """Build a SourceRef from a SourceDocument-like object."""
    url = getattr(doc, "url", None)
    domain = domain_from_url(url)
    src = getattr(doc, "source", None)
    favicon_url = getattr(src, "favicon_url", None) if src is not None else None
    return SourceRef(
        id=getattr(doc, "id"),
        title=getattr(doc, "title", None),
        url=url,
        domain=domain,
        favicon=favicon_for(favicon_url, domain),
        author=getattr(doc, "author", None),
        published_at=getattr(doc, "published_at", None),
    )


def serialize_source_preview(source_document: Any) -> SourcePreview:
    """A compact preview chip for a feed card, from a SourceDocument-like obj."""
    url = getattr(source_document, "url", None)
    domain = domain_from_url(url)
    src = getattr(source_document, "source", None)
    name = getattr(src, "name", None) if src is not None else None
    favicon_url = getattr(src, "favicon_url", None) if src is not None else None
    return SourcePreview(
        name=name or domain,
        domain=domain,
        favicon=favicon_for(favicon_url, domain),
    )


def serialize_feed_card(post: Any, *, preview_limit: int = 4) -> FeedCard:
    """Build a FeedCard from a Post-like object (with .story + .hero_media)."""
    story = getattr(post, "story", None)
    source_count = getattr(story, "source_count", 0) if story is not None else 0

    hero_media = getattr(post, "hero_media", None)
    hero_image = getattr(hero_media, "stored_url", None) if hero_media is not None else None

    previews: list[SourcePreview] = []
    if story is not None:
        for story_source in getattr(story, "sources", []) or []:
            doc = getattr(story_source, "source_document", None)
            if doc is None:
                continue
            previews.append(serialize_source_preview(doc))
            if len(previews) >= preview_limit:
                break

    return FeedCard(
        slug=getattr(post, "slug"),
        title=getattr(post, "title"),
        dek=getattr(post, "dek", None),
        category=_category_value(getattr(post, "category", None)),
        hero_image=hero_image,
        source_count=source_count or 0,
        sources_preview=previews,
        published_at=getattr(post, "published_at", None),
        reading_time=getattr(post, "reading_time", None),
    )


def serialize_post_detail(post: Any) -> PostDetail:
    """Build a full PostDetail from a Post-like object."""
    story = getattr(post, "story", None)

    # Hero
    hero_media = getattr(post, "hero_media", None)
    hero = None
    if hero_media is not None:
        hero = Hero(
            url=getattr(hero_media, "stored_url", None),
            caption=getattr(hero_media, "caption", None),
            attribution=getattr(hero_media, "attribution", None),
        )

    # Citations (sorted by marker)
    citations: list[CitationOut] = []
    for c in sorted(getattr(post, "citations", []) or [], key=lambda x: getattr(x, "marker", 0)):
        doc = getattr(c, "source_document", None)
        citations.append(
            CitationOut(
                marker=getattr(c, "marker"),
                supporting_quote=getattr(c, "supporting_quote", None),
                source=_source_doc_ref(doc) if doc is not None else None,
            )
        )

    # Sources list (from the story's story_sources)
    sources: list[SourceListItem] = []
    if story is not None:
        for story_source in getattr(story, "sources", []) or []:
            doc = getattr(story_source, "source_document", None)
            if doc is None:
                continue
            ref = _source_doc_ref(doc)
            role = getattr(story_source, "role", None)
            sources.append(
                SourceListItem(
                    **ref.model_dump(),
                    role=getattr(role, "value", role) or "supporting",
                )
            )

    return PostDetail(
        slug=getattr(post, "slug"),
        title=getattr(post, "title"),
        dek=getattr(post, "dek", None),
        category=_category_value(getattr(post, "category", None)),
        body_markdown=getattr(post, "body_markdown", "") or "",
        hero=hero,
        reading_time=getattr(post, "reading_time", None),
        published_at=getattr(post, "published_at", None),
        model_used=getattr(post, "model_used", None),
        citations=citations,
        sources=sources,
    )


def serialize_source(source: Any) -> SourceOut:
    """Build a SourceOut from a Source-like object."""
    homepage = getattr(source, "homepage_url", None)
    domain = domain_from_url(homepage) or domain_from_url(getattr(source, "feed_url", None))
    return SourceOut(
        id=getattr(source, "id"),
        name=getattr(source, "name", None) or (domain or ""),
        domain=domain,
        favicon=favicon_for(getattr(source, "favicon_url", None), domain),
        homepage_url=homepage,
    )
