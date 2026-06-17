"""Unit tests for the API pure helpers + serializers.

These avoid a live Postgres (models are Postgres-typed: JSONB/BigInteger) by
exercising the pure helpers and feeding the serializers lightweight duck-typed
fakes that expose only the attributes the serializers read.
"""

from __future__ import annotations

from datetime import datetime, timezone
from types import SimpleNamespace

from newsagent.api.serializers import (
    serialize_feed_card,
    serialize_post_detail,
    serialize_source,
)
from newsagent.api.utils import domain_from_url, favicon_for


# ---------------------------------------------------------------- domain
def test_domain_from_url_basic():
    assert domain_from_url("https://www.reuters.com/article/x") == "reuters.com"
    assert domain_from_url("http://example.com") == "example.com"
    assert domain_from_url("https://sub.example.co.uk/path?q=1") == "sub.example.co.uk"


def test_domain_from_url_no_scheme_and_port_and_userinfo():
    assert domain_from_url("reuters.com/x") == "reuters.com"
    assert domain_from_url("https://user:pw@host.com:8443/p") == "host.com"


def test_domain_from_url_empty():
    assert domain_from_url(None) is None
    assert domain_from_url("") is None
    assert domain_from_url("   ") is None


# ---------------------------------------------------------------- favicon
def test_favicon_prefers_stored():
    assert favicon_for("https://x/favicon.ico", "reuters.com") == "https://x/favicon.ico"


def test_favicon_derives_from_domain():
    assert (
        favicon_for(None, "reuters.com")
        == "https://www.google.com/s2/favicons?domain=reuters.com&sz=64"
    )


def test_favicon_none_when_no_domain():
    assert favicon_for(None, None) is None


# ---------------------------------------------------------------- fakes
def _fake_doc(id_, url, title, name, favicon=None, author=None):
    return SimpleNamespace(
        id=id_,
        url=url,
        title=title,
        author=author,
        published_at=datetime(2026, 6, 15, 16, 0, tzinfo=timezone.utc),
        content_markdown="body",
        excerpt="ex",
        source=SimpleNamespace(name=name, favicon_url=favicon),
    )


def _fake_story_source(doc, role="supporting"):
    return SimpleNamespace(source_document=doc, role=role)


# ---------------------------------------------------------------- feed card
def test_serialize_feed_card_full():
    docs = [
        _fake_doc(1, "https://www.reuters.com/a", "A", "Reuters"),
        _fake_doc(2, "https://apnews.com/b", "B", "AP"),
        _fake_doc(3, "https://bbc.co.uk/c", "C", "BBC"),
        _fake_doc(4, "https://nyt.com/d", "D", "NYT"),
        _fake_doc(5, "https://wsj.com/e", "E", "WSJ"),
    ]
    story = SimpleNamespace(
        source_count=72,
        sources=[_fake_story_source(d) for d in docs],
    )
    post = SimpleNamespace(
        slug="chinese-ai-stocks-surge",
        title="Chinese AI stocks surge",
        dek="A dek",
        category=SimpleNamespace(value="tech_science"),
        hero_media=SimpleNamespace(stored_url="http://localhost:9000/media/ab12.jpg"),
        story=story,
        published_at=datetime(2026, 6, 15, 19, 0, tzinfo=timezone.utc),
        reading_time=4,
    )

    card = serialize_feed_card(post)
    assert card.slug == "chinese-ai-stocks-surge"
    assert card.category == "tech_science"
    assert card.hero_image == "http://localhost:9000/media/ab12.jpg"
    assert card.source_count == 72
    # preview capped at 4
    assert len(card.sources_preview) == 4
    assert card.sources_preview[0].name == "Reuters"
    assert card.sources_preview[0].domain == "reuters.com"
    assert card.sources_preview[0].favicon.startswith("https://www.google.com/s2/favicons")
    assert card.reading_time == 4


def test_serialize_feed_card_handles_missing_hero_and_sources():
    post = SimpleNamespace(
        slug="s",
        title="T",
        dek=None,
        category="business",
        hero_media=None,
        story=SimpleNamespace(source_count=0, sources=[]),
        published_at=None,
        reading_time=None,
    )
    card = serialize_feed_card(post)
    assert card.hero_image is None
    assert card.sources_preview == []
    assert card.source_count == 0
    assert card.category == "business"


# ---------------------------------------------------------------- post detail
def test_serialize_post_detail():
    doc1 = _fake_doc(12, "https://reuters.com/x", "Reuters story", "Reuters", author="Jane")
    doc2 = _fake_doc(13, "https://apnews.com/y", "AP story", "AP")
    story = SimpleNamespace(
        source_count=2,
        sources=[_fake_story_source(doc1, "primary"), _fake_story_source(doc2, "supporting")],
    )
    citation = SimpleNamespace(
        marker=1,
        supporting_quote="Anthropic confirmed it sent staff",
        source_document=doc1,
    )
    post = SimpleNamespace(
        slug="chinese-ai-stocks-surge",
        title="Title",
        dek="Dek",
        category=SimpleNamespace(value="tech_science"),
        body_markdown="Anthropic sent staff [1].",
        hero_media=SimpleNamespace(
            stored_url="http://localhost:9000/media/ab12.jpg",
            caption="cap",
            attribution="Reuters",
        ),
        reading_time=4,
        published_at=datetime(2026, 6, 15, 19, 0, tzinfo=timezone.utc),
        model_used="gpt-4o-mini",
        story=story,
        citations=[citation],
    )

    detail = serialize_post_detail(post)
    assert detail.body_markdown == "Anthropic sent staff [1]."
    assert detail.hero.url == "http://localhost:9000/media/ab12.jpg"
    assert detail.hero.attribution == "Reuters"
    assert detail.model_used == "gpt-4o-mini"

    assert len(detail.citations) == 1
    c = detail.citations[0]
    assert c.marker == 1
    assert c.supporting_quote == "Anthropic confirmed it sent staff"
    assert c.source.id == 12
    assert c.source.domain == "reuters.com"
    assert c.source.author == "Jane"

    assert len(detail.sources) == 2
    roles = {s.id: s.role for s in detail.sources}
    assert roles[12] == "primary"
    assert roles[13] == "supporting"
    assert detail.sources[0].favicon.startswith("https://www.google.com/s2/favicons")


# ---------------------------------------------------------------- sources
def test_serialize_source():
    src = SimpleNamespace(
        id=1,
        name="Reuters",
        homepage_url="https://www.reuters.com",
        feed_url="https://www.reuters.com/rss",
        favicon_url=None,
    )
    out = serialize_source(src)
    assert out.id == 1
    assert out.name == "Reuters"
    assert out.domain == "reuters.com"
    assert out.homepage_url == "https://www.reuters.com"
    assert out.favicon == "https://www.google.com/s2/favicons?domain=reuters.com&sz=64"
