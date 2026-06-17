"""Crawler: fetch active sources (RSS / sitemap), extract + store new docs.

For each source we discover candidate article URLs (newest first, capped),
skip any already stored, call the Defuddle extractor, and persist a
``SourceDocument`` plus re-hosted media. Conditional GET (ETag/Last-Modified)
avoids re-fetching unchanged feeds. Per-source errors are caught so one bad
source cannot abort the whole run.
"""

from __future__ import annotations

import hashlib
import logging
import time
from datetime import datetime, timezone
from xml.etree import ElementTree

import feedparser
import httpx
from sqlalchemy import select

from newsagent.cluster.simhash import compute_simhash
from newsagent.db.models import Source, SourceDocument, SourceType
from newsagent.db.session import session_scope
from newsagent.extract.client import extract
from newsagent.storage import rehost_image

logger = logging.getLogger(__name__)

# expose for callers that import it from the crawler module
__all__ = ["crawl_all", "compute_simhash"]

from newsagent.config import settings

PER_SOURCE_CAP = settings.crawl_per_source_cap
REQUEST_DELAY_SECONDS = 0.5
_FEED_TIMEOUT = httpx.Timeout(20.0, connect=10.0)
_USER_AGENT = "newsagent-crawler/1.0 (+https://localhost)"


def _content_hash(text: str) -> str:
    return hashlib.sha256((text or "").encode("utf-8")).hexdigest()


def _parse_datetime(value: str | None) -> datetime | None:
    """Parse an ISO-8601-ish timestamp into an aware UTC datetime."""
    if not value:
        return None
    raw = value.strip()
    try:
        # Handle trailing Z.
        cleaned = raw.replace("Z", "+00:00") if raw.endswith("Z") else raw
        dt = datetime.fromisoformat(cleaned)
    except ValueError:
        # Try RFC822 / email format (the dominant RSS date format).
        try:
            from email.utils import parsedate_to_datetime

            dt = parsedate_to_datetime(raw)
        except (TypeError, ValueError):
            return None
        if dt is None:
            return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def _conditional_headers(source: Source) -> dict:
    headers = {"User-Agent": _USER_AGENT}
    if source.etag:
        headers["If-None-Match"] = source.etag
    if source.last_modified:
        headers["If-Modified-Since"] = source.last_modified
    return headers


def _fetch(url: str, headers: dict) -> httpx.Response | None:
    try:
        resp = httpx.get(
            url, headers=headers, timeout=_FEED_TIMEOUT, follow_redirects=True
        )
        return resp
    except Exception as exc:  # noqa: BLE001
        logger.warning("fetch failed for %s: %s", url, exc)
        return None


def _rss_urls(resp: httpx.Response) -> list[str]:
    parsed = feedparser.parse(resp.content)
    urls: list[str] = []
    for entry in parsed.entries[:PER_SOURCE_CAP]:
        link = entry.get("link")
        if link:
            urls.append(link)
    return urls


def _sitemap_urls(resp: httpx.Response) -> list[str]:
    """Parse <loc> entries from a sitemap (namespace-agnostic)."""
    urls: list[str] = []
    try:
        root = ElementTree.fromstring(resp.content)
    except ElementTree.ParseError as exc:
        logger.warning("sitemap parse error: %s", exc)
        return urls
    for elem in root.iter():
        tag = elem.tag.rsplit("}", 1)[-1]  # strip namespace
        if tag == "loc" and elem.text:
            urls.append(elem.text.strip())
    # Newest-first is unknown for plain sitemaps; take the first N as-is.
    return urls[:PER_SOURCE_CAP]


def _existing_urls(db) -> set[str]:
    return set(db.scalars(select(SourceDocument.url)).all())


def _store_document(db, source: Source, url: str):
    """Extract ``url`` and persist a SourceDocument.

    Returns ``(doc_id, result)`` so the caller can re-host media AFTER the
    document transaction commits, or ``(None, None)`` if nothing was stored.
    Media is intentionally NOT re-hosted here: ``rehost_image`` opens its own
    session and would hit a foreign-key violation against this still-open
    transaction's uncommitted row.
    """
    result = extract(url)
    if result is None or not result.content:
        return None, None

    content_hash = _content_hash(result.content)
    # Dedup by content_hash too (same article republished at a new URL).
    existing = db.scalar(
        select(SourceDocument.id).where(SourceDocument.content_hash == content_hash)
    )
    if existing is not None:
        return None, None

    lead = result.description or (result.content[:400] if result.content else "")
    simhash = compute_simhash(f"{result.title or ''} {lead}")

    doc = SourceDocument(
        source_id=source.id,
        url=result.url or url,
        title=result.title,
        author=result.author,
        published_at=_parse_datetime(result.published),
        lead_image_url=result.image,
        content_markdown=result.content,
        excerpt=result.description,
        lang=result.lang,
        word_count=result.word_count,
        schema_org=result.schema_org,
        simhash=simhash,
        content_hash=content_hash,
    )
    db.add(doc)
    try:
        db.flush()  # assign doc.id, surface unique-violation on url
    except Exception as exc:  # noqa: BLE001
        db.rollback()
        logger.warning("could not persist %s: %s", url, exc)
        return None, None

    return doc.id, result


def _rehost_doc_media(doc_id: int, result) -> None:
    """Re-host the lead image + in-content media for an already-committed doc."""
    if result.image:
        rehost_image(result.image, source_document_id=doc_id, attribution=result.site)
    for item in result.media:
        m_url = item.get("url")
        if not m_url or item.get("kind") not in (None, "image"):
            continue
        if m_url == result.image:
            continue
        rehost_image(
            m_url,
            source_document_id=doc_id,
            caption=item.get("caption"),
            attribution=result.site,
        )


def _crawl_source(source: Source, seen_urls: set[str]) -> list[int]:
    """Crawl a single source. Returns ids of newly-created docs."""
    new_ids: list[int] = []
    resp = _fetch(source.feed_url, _conditional_headers(source))
    if resp is None:
        return new_ids
    if resp.status_code == 304:
        logger.info("source %s unchanged (304)", source.name)
        return new_ids
    if resp.status_code >= 400:
        logger.warning("source %s returned %s", source.name, resp.status_code)
        return new_ids

    if source.type == SourceType.sitemap:
        candidate_urls = _sitemap_urls(resp)
    else:
        candidate_urls = _rss_urls(resp)

    fresh = [u for u in candidate_urls if u and u not in seen_urls]

    for url in fresh:
        with session_scope() as db:
            src = db.get(Source, source.id)
            doc_id, result = _store_document(db, src, url)
        # Document is committed now; safe to re-host its media in fresh sessions.
        if doc_id is not None:
            _rehost_doc_media(doc_id, result)
            new_ids.append(doc_id)
            seen_urls.add(url)
        time.sleep(REQUEST_DELAY_SECONDS)  # be polite

    # Update conditional-GET caches for the feed.
    etag = resp.headers.get("ETag")
    last_modified = resp.headers.get("Last-Modified")
    if etag or last_modified:
        with session_scope() as db:
            src = db.get(Source, source.id)
            if src is not None:
                if etag:
                    src.etag = etag
                if last_modified:
                    src.last_modified = last_modified

    return new_ids


def crawl_all() -> list[int]:
    """Fetch all active sources, extract + store new source_documents.

    Returns the list of newly-created SourceDocument ids.
    """
    with session_scope() as db:
        sources = db.scalars(select(Source).where(Source.active.is_(True))).all()
        # Detach the data we need so we can use short per-article transactions.
        source_ids = [s.id for s in sources]
        seen_urls = _existing_urls(db)

    all_new_ids: list[int] = []
    for sid in source_ids:
        with session_scope() as db:
            source = db.get(Source, sid)
        if source is None:
            continue
        try:
            new_ids = _crawl_source(source, seen_urls)
            all_new_ids.extend(new_ids)
            logger.info("source %s -> %d new docs", source.name, len(new_ids))
        except Exception as exc:  # noqa: BLE001 - isolate per-source failures
            logger.warning("source %s crawl failed: %s", source.name, exc)

    return all_new_ids
