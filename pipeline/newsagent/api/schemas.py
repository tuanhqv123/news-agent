"""Pydantic response/request models matching CONTRACTS.md exactly."""

from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel


# ---------------------------------------------------------------- categories
class CategoryOut(BaseModel):
    key: str
    label: str
    icon: str


# ---------------------------------------------------------------- feed
class SourcePreview(BaseModel):
    name: str | None = None
    domain: str | None = None
    favicon: str | None = None


class FeedCard(BaseModel):
    slug: str
    title: str
    dek: str | None = None
    category: str
    hero_image: str | None = None
    source_count: int
    sources_preview: list[SourcePreview]
    published_at: datetime | None = None
    reading_time: int | None = None


class FeedResponse(BaseModel):
    items: list[FeedCard]
    page: int
    page_size: int
    has_more: bool


# ---------------------------------------------------------------- post detail
class Hero(BaseModel):
    url: str | None = None
    caption: str | None = None
    attribution: str | None = None


class SourceRef(BaseModel):
    id: int
    title: str | None = None
    url: str | None = None
    domain: str | None = None
    favicon: str | None = None
    author: str | None = None
    published_at: datetime | None = None


class CitationOut(BaseModel):
    marker: int
    supporting_quote: str | None = None
    source: SourceRef | None = None


class SourceListItem(SourceRef):
    role: str


class PostDetail(BaseModel):
    slug: str
    title: str
    dek: str | None = None
    category: str
    body_markdown: str
    hero: Hero | None = None
    reading_time: int | None = None
    published_at: datetime | None = None
    model_used: str | None = None
    citations: list[CitationOut]
    sources: list[SourceListItem]


# ---------------------------------------------------------------- sources
class SourceOut(BaseModel):
    id: int
    name: str
    domain: str | None = None
    favicon: str | None = None
    homepage_url: str | None = None


# ---------------------------------------------------------------- chat
class LLMConfigIn(BaseModel):
    base_url: str | None = None
    api_key: str | None = None
    model: str | None = None


class ChatHistoryMessage(BaseModel):
    role: str
    content: str


class ChatRequest(BaseModel):
    message: str
    history: list[ChatHistoryMessage] = []
    llm: LLMConfigIn | None = None


# ---------------------------------------------------------------- interests
class InterestsRequest(BaseModel):
    categories: list[str] = []


class OkResponse(BaseModel):
    ok: bool
