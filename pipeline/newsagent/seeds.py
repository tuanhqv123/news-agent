"""Seed the sources table with reputable RSS feeds (idempotent).

Inserts a curated starter set spanning all five categories if the table is
empty. URLs are well-known, long-lived public RSS endpoints.
"""

from __future__ import annotations

import logging

from sqlalchemy import select

from newsagent.db.models import Source, SourceType
from newsagent.db.session import session_scope

logger = logging.getLogger(__name__)

# name, homepage_url, feed_url, trust_weight, favicon_url
# Category coverage is noted in comments; the schema's category lives on Story,
# not Source, so we only set source-level metadata here.
_SEED_SOURCES: list[dict] = [
    # --- Tech & Science ---
    {
        "name": "BBC News - Technology",
        "homepage_url": "https://www.bbc.com/news/technology",
        "feed_url": "https://feeds.bbci.co.uk/news/technology/rss.xml",
        "trust_weight": 1.3,
        "favicon_url": "https://www.bbc.com/favicon.ico",
    },
    {
        "name": "The Verge",
        "homepage_url": "https://www.theverge.com",
        "feed_url": "https://www.theverge.com/rss/index.xml",
        "trust_weight": 1.1,
        "favicon_url": "https://www.theverge.com/favicon.ico",
    },
    {
        "name": "NASA Breaking News",
        "homepage_url": "https://www.nasa.gov",
        "feed_url": "https://www.nasa.gov/feed/",
        "trust_weight": 1.3,
        "favicon_url": "https://www.nasa.gov/favicon.ico",
    },
    # --- Business ---
    {
        "name": "CNBC - Business",
        "homepage_url": "https://www.cnbc.com",
        "feed_url": "https://search.cnbc.com/rs/search/combinedcms/view.xml?partnerId=wrss01&id=10001147",
        "trust_weight": 1.2,
        "favicon_url": "https://www.cnbc.com/favicon.ico",
    },
    {
        "name": "BBC News - Business",
        "homepage_url": "https://www.bbc.com/news/business",
        "feed_url": "https://feeds.bbci.co.uk/news/business/rss.xml",
        "trust_weight": 1.3,
        "favicon_url": "https://www.bbc.com/favicon.ico",
    },
    # --- Arts & Culture ---
    {
        "name": "NPR - Arts & Life",
        "homepage_url": "https://www.npr.org/sections/arts/",
        "feed_url": "https://feeds.npr.org/1008/rss.xml",
        "trust_weight": 1.2,
        "favicon_url": "https://www.npr.org/favicon.ico",
    },
    # --- Sports ---
    {
        "name": "ESPN - Top Headlines",
        "homepage_url": "https://www.espn.com",
        "feed_url": "https://www.espn.com/espn/rss/news",
        "trust_weight": 1.1,
        "favicon_url": "https://www.espn.com/favicon.ico",
    },
    # --- Entertainment ---
    {
        "name": "Variety",
        "homepage_url": "https://variety.com",
        "feed_url": "https://variety.com/feed/",
        "trust_weight": 1.0,
        "favicon_url": "https://variety.com/favicon.ico",
    },
    # --- General world news (overlapping coverage -> multi-source stories) ---
    {
        "name": "BBC News - World",
        "homepage_url": "https://www.bbc.com/news/world",
        "feed_url": "https://feeds.bbci.co.uk/news/world/rss.xml",
        "trust_weight": 1.3,
        "favicon_url": "https://www.bbc.com/favicon.ico",
    },
    {
        "name": "The Guardian - World",
        "homepage_url": "https://www.theguardian.com/world",
        "feed_url": "https://www.theguardian.com/world/rss",
        "trust_weight": 1.2,
        "favicon_url": "https://www.theguardian.com/favicon.ico",
    },
    {
        "name": "NPR - News",
        "homepage_url": "https://www.npr.org",
        "feed_url": "https://feeds.npr.org/1001/rss.xml",
        "trust_weight": 1.2,
        "favicon_url": "https://www.npr.org/favicon.ico",
    },
    {
        "name": "Al Jazeera",
        "homepage_url": "https://www.aljazeera.com",
        "feed_url": "https://www.aljazeera.com/xml/rss/all.xml",
        "trust_weight": 1.1,
        "favicon_url": "https://www.aljazeera.com/favicon.ico",
    },
]


def seed_sources() -> None:
    """Insert the starter source set if the sources table is empty (idempotent)."""
    with session_scope() as db:
        existing = db.scalar(select(Source.id).limit(1))
        if existing is not None:
            logger.info("sources already present; skipping seed")
            return

        for spec in _SEED_SOURCES:
            db.add(
                Source(
                    name=spec["name"],
                    homepage_url=spec["homepage_url"],
                    feed_url=spec["feed_url"],
                    type=SourceType.rss,
                    favicon_url=spec.get("favicon_url"),
                    trust_weight=spec.get("trust_weight", 1.0),
                    active=True,
                )
            )
        logger.info("seeded %d sources", len(_SEED_SOURCES))
