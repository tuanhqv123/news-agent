"""SQLAlchemy 2.0 models — the canonical schema for the whole system.

This file is the SHARED CONTRACT. Pipeline, clustering, synthesis, eval and the
API all read/write these tables. Do not change column names without updating the
CONTRACTS.md API shapes and the frontend.
"""

from __future__ import annotations

import enum
from datetime import datetime

from sqlalchemy import (
    BigInteger,
    Boolean,
    DateTime,
    Enum,
    Float,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship


class Base(DeclarativeBase):
    pass


# ---------------------------------------------------------------- enums
class SourceType(str, enum.Enum):
    rss = "rss"
    sitemap = "sitemap"


class StoryStatus(str, enum.Enum):
    draft = "draft"
    published = "published"


class MediaKind(str, enum.Enum):
    image = "image"
    video = "video"
    embed = "embed"


class SourceRole(str, enum.Enum):
    primary = "primary"
    supporting = "supporting"


class Category(str, enum.Enum):
    tech_science = "tech_science"
    business = "business"
    arts_culture = "arts_culture"
    sports = "sports"
    entertainment = "entertainment"


class LLMScope(str, enum.Enum):
    pipeline = "pipeline"
    chat = "chat"


def _utcnow_col() -> Mapped[datetime]:
    return mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)


# ---------------------------------------------------------------- tables
class Source(Base):
    __tablename__ = "sources"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(255))
    homepage_url: Mapped[str] = mapped_column(String(1024))
    feed_url: Mapped[str] = mapped_column(String(1024), unique=True)
    type: Mapped[SourceType] = mapped_column(Enum(SourceType), default=SourceType.rss)
    favicon_url: Mapped[str | None] = mapped_column(String(1024), nullable=True)
    trust_weight: Mapped[float] = mapped_column(Float, default=1.0)
    active: Mapped[bool] = mapped_column(Boolean, default=True)
    etag: Mapped[str | None] = mapped_column(String(512), nullable=True)
    last_modified: Mapped[str | None] = mapped_column(String(512), nullable=True)
    created_at: Mapped[datetime] = _utcnow_col()

    documents: Mapped[list[SourceDocument]] = relationship(back_populates="source")


class SourceDocument(Base):
    __tablename__ = "source_documents"

    id: Mapped[int] = mapped_column(primary_key=True)
    source_id: Mapped[int] = mapped_column(ForeignKey("sources.id"))
    url: Mapped[str] = mapped_column(String(2048), unique=True)
    title: Mapped[str | None] = mapped_column(String(1024), nullable=True)
    author: Mapped[str | None] = mapped_column(String(512), nullable=True)
    published_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    lead_image_url: Mapped[str | None] = mapped_column(String(2048), nullable=True)
    content_markdown: Mapped[str | None] = mapped_column(Text, nullable=True)
    excerpt: Mapped[str | None] = mapped_column(Text, nullable=True)
    lang: Mapped[str | None] = mapped_column(String(16), nullable=True)
    word_count: Mapped[int | None] = mapped_column(Integer, nullable=True)
    schema_org: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
    simhash: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    content_hash: Mapped[str | None] = mapped_column(String(64), nullable=True)
    fetched_at: Mapped[datetime] = _utcnow_col()

    source: Mapped[Source] = relationship(back_populates="documents")
    media: Mapped[list[MediaAsset]] = relationship(back_populates="source_document")


class Story(Base):
    __tablename__ = "stories"

    id: Mapped[int] = mapped_column(primary_key=True)
    slug: Mapped[str] = mapped_column(String(300), unique=True)
    category: Mapped[Category] = mapped_column(Enum(Category), default=Category.tech_science)
    status: Mapped[StoryStatus] = mapped_column(Enum(StoryStatus), default=StoryStatus.draft)
    cluster_key: Mapped[str | None] = mapped_column(String(128), nullable=True)
    source_count: Mapped[int] = mapped_column(Integer, default=0)
    created_at: Mapped[datetime] = _utcnow_col()
    published_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    sources: Mapped[list[StorySource]] = relationship(back_populates="story")
    post: Mapped[Post | None] = relationship(back_populates="story", uselist=False)


class StorySource(Base):
    __tablename__ = "story_sources"

    story_id: Mapped[int] = mapped_column(ForeignKey("stories.id"), primary_key=True)
    source_document_id: Mapped[int] = mapped_column(
        ForeignKey("source_documents.id"), primary_key=True
    )
    role: Mapped[SourceRole] = mapped_column(Enum(SourceRole), default=SourceRole.supporting)

    story: Mapped[Story] = relationship(back_populates="sources")
    source_document: Mapped[SourceDocument] = relationship()


class MediaAsset(Base):
    __tablename__ = "media_assets"

    id: Mapped[int] = mapped_column(primary_key=True)
    source_document_id: Mapped[int | None] = mapped_column(
        ForeignKey("source_documents.id"), nullable=True
    )
    story_id: Mapped[int | None] = mapped_column(ForeignKey("stories.id"), nullable=True)
    original_url: Mapped[str] = mapped_column(String(2048))
    stored_url: Mapped[str | None] = mapped_column(String(2048), nullable=True)
    kind: Mapped[MediaKind] = mapped_column(Enum(MediaKind), default=MediaKind.image)
    width: Mapped[int | None] = mapped_column(Integer, nullable=True)
    height: Mapped[int | None] = mapped_column(Integer, nullable=True)
    caption: Mapped[str | None] = mapped_column(Text, nullable=True)
    attribution: Mapped[str | None] = mapped_column(String(512), nullable=True)
    created_at: Mapped[datetime] = _utcnow_col()

    source_document: Mapped[SourceDocument | None] = relationship(back_populates="media")


class Post(Base):
    __tablename__ = "posts"

    id: Mapped[int] = mapped_column(primary_key=True)
    story_id: Mapped[int] = mapped_column(ForeignKey("stories.id"), unique=True)
    slug: Mapped[str] = mapped_column(String(300), unique=True)
    title: Mapped[str] = mapped_column(String(512))
    dek: Mapped[str | None] = mapped_column(Text, nullable=True)
    body_markdown: Mapped[str] = mapped_column(Text)
    hero_media_id: Mapped[int | None] = mapped_column(ForeignKey("media_assets.id"), nullable=True)
    category: Mapped[Category] = mapped_column(Enum(Category), default=Category.tech_science)
    reading_time: Mapped[int | None] = mapped_column(Integer, nullable=True)
    model_used: Mapped[str | None] = mapped_column(String(255), nullable=True)
    created_at: Mapped[datetime] = _utcnow_col()
    published_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    story: Mapped[Story] = relationship(back_populates="post")
    hero_media: Mapped[MediaAsset | None] = relationship(foreign_keys=[hero_media_id])
    citations: Mapped[list[Citation]] = relationship(back_populates="post")
    eval_runs: Mapped[list[EvalRun]] = relationship(back_populates="post")


class Citation(Base):
    __tablename__ = "citations"

    id: Mapped[int] = mapped_column(primary_key=True)
    post_id: Mapped[int] = mapped_column(ForeignKey("posts.id"))
    marker: Mapped[int] = mapped_column(Integer)  # the [n] number shown inline
    source_document_id: Mapped[int] = mapped_column(ForeignKey("source_documents.id"))
    supporting_quote: Mapped[str | None] = mapped_column(Text, nullable=True)
    char_start: Mapped[int | None] = mapped_column(Integer, nullable=True)
    char_end: Mapped[int | None] = mapped_column(Integer, nullable=True)

    post: Mapped[Post] = relationship(back_populates="citations")
    source_document: Mapped[SourceDocument] = relationship()

    __table_args__ = (UniqueConstraint("post_id", "marker", name="uq_citation_post_marker"),)


class EvalRun(Base):
    __tablename__ = "eval_runs"

    id: Mapped[int] = mapped_column(primary_key=True)
    post_id: Mapped[int] = mapped_column(ForeignKey("posts.id"))
    faithfulness: Mapped[float | None] = mapped_column(Float, nullable=True)
    citation_accuracy: Mapped[float | None] = mapped_column(Float, nullable=True)
    originality: Mapped[float | None] = mapped_column(Float, nullable=True)
    safety_flags: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
    passed: Mapped[bool] = mapped_column(Boolean, default=False)
    langfuse_trace_id: Mapped[str | None] = mapped_column(String(128), nullable=True)
    created_at: Mapped[datetime] = _utcnow_col()

    post: Mapped[Post] = relationship(back_populates="eval_runs")


class ChatSession(Base):
    __tablename__ = "chat_sessions"

    id: Mapped[int] = mapped_column(primary_key=True)
    post_id: Mapped[int] = mapped_column(ForeignKey("posts.id"))
    llm_config: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
    created_at: Mapped[datetime] = _utcnow_col()

    messages: Mapped[list[ChatMessage]] = relationship(back_populates="session")


class ChatMessage(Base):
    __tablename__ = "chat_messages"

    id: Mapped[int] = mapped_column(primary_key=True)
    session_id: Mapped[int] = mapped_column(ForeignKey("chat_sessions.id"))
    role: Mapped[str] = mapped_column(String(32))  # user | assistant | system
    content: Mapped[str] = mapped_column(Text)
    citations: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
    created_at: Mapped[datetime] = _utcnow_col()

    session: Mapped[ChatSession] = relationship(back_populates="messages")


class LLMConfig(Base):
    __tablename__ = "llm_configs"

    id: Mapped[int] = mapped_column(primary_key=True)
    scope: Mapped[LLMScope] = mapped_column(Enum(LLMScope))
    base_url: Mapped[str] = mapped_column(String(1024))
    model: Mapped[str] = mapped_column(String(255))
    api_key_ref: Mapped[str | None] = mapped_column(String(255), nullable=True)
    params: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
    label: Mapped[str | None] = mapped_column(String(255), nullable=True)
    created_at: Mapped[datetime] = _utcnow_col()
