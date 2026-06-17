"""Ingest search-origin Candidates into SourceDocuments.

For each selected ``Candidate`` we:
  1. normalize the URL and skip if a SourceDocument with that URL already exists
     (dedup against both prior cycles and within this batch),
  2. extract clean content via the Defuddle sidecar (skip if no content),
  3. get-or-create a Source by domain (auto-created for search-origin docs),
  4. persist a SourceDocument and COMMIT it,
  5. THEN re-host the lead image + in-content media via storage.rehost_image.

The commit-then-rehost ordering mirrors the RSS crawler: ``rehost_image`` opens
its own ``session_scope`` and would otherwise hit a foreign-key violation
against the still-uncommitted document row.

Per-item try/except isolates failures so one bad candidate cannot abort the run.
"""

from __future__ import annotations

import hashlib
import logging

from sqlalchemy import select

from newsagent.cluster.simhash import compute_simhash
from newsagent.db.models import Source, SourceDocument, SourceType
from newsagent.db.session import session_scope
from newsagent.extract.client import extract
from newsagent.storage import rehost_image

from ._dates import parse_datetime
from .searxng import domain_of

logger = logging.getLogger(__name__)

__all__ = ["get_or_create_source", "ingest_candidates", "normalize_url"]


def _content_hash(text: str) -> str:
    return hashlib.sha256((text or "").encode("utf-8")).hexdigest()


def normalize_url(url: str) -> str:
    """Lightweight URL normalization for dedup: trim + strip a trailing slash.

    Intentionally conservative (no query-param stripping) so we don't collapse
    distinct articles. SourceDocument.url has a unique constraint that is the
    real dedup backstop.
    """
    if not url:
        return ""
    u = url.strip()
    if len(u) > 1 and u.endswith("/"):
        u = u.rstrip("/")
    return u


def get_or_create_source(
    domain: str,
    *,
    name: str | None = None,
    homepage_url: str | None = None,
    trust_weight: float = 1.0,
) -> int:
    """Return a Source id for ``domain``, creating it if absent. Idempotent.

    Search-origin sources have no feed; we use the homepage URL (or a
    ``https://{domain}`` marker) as the unique ``feed_url`` so repeated calls for
    the same domain resolve to the same row.
    """
    domain = (domain or "").strip().lower()
    homepage = homepage_url or (f"https://{domain}" if domain else "")
    feed_marker = homepage  # feed_url is unique; reuse homepage as the marker

    with session_scope() as db:
        existing = db.scalar(select(Source.id).where(Source.feed_url == feed_marker))
        if existing is not None:
            return existing
        # Fall back to matching any source already serving this domain's homepage.
        if domain:
            existing = db.scalar(
                select(Source.id).where(Source.homepage_url == homepage)
            )
            if existing is not None:
                return existing

        source = Source(
            name=name or domain or "unknown",
            homepage_url=homepage,
            feed_url=feed_marker,
            type=SourceType.rss,
            trust_weight=trust_weight,
            active=True,
        )
        db.add(source)
        try:
            db.flush()
            return source.id
        except Exception as exc:  # noqa: BLE001 - lost a create race; re-read
            db.rollback()
            logger.info("source create race for %s: %s", domain, exc)
            existing = db.scalar(select(Source.id).where(Source.feed_url == feed_marker))
            if existing is not None:
                return existing
            raise


def _store_candidate(candidate: dict) -> tuple[int | None, object, str | None]:
    """Extract + persist one candidate inside a single transaction.

    Returns ``(doc_id, result, thumbnail)`` where ``thumbnail`` is the candidate
    thumbnail to fall back to when the extractor found no lead image. Returns
    ``(None, None, None)`` when nothing is stored. Re-hosting happens AFTER this
    function's session commits.
    """
    url = normalize_url(candidate.get("url") or "")
    if not url:
        return None, None, None

    with session_scope() as db:
        # Dedup against already-stored docs (prior cycles).
        existing = db.scalar(select(SourceDocument.id).where(SourceDocument.url == url))
        if existing is not None:
            return None, None, None

    result = extract(url)
    if result is None or not result.content:
        return None, None, None

    content_hash = _content_hash(result.content)
    domain = (result.domain or candidate.get("domain") or domain_of(url)).lower()
    thumbnail = candidate.get("thumbnail")

    source_id = get_or_create_source(
        domain,
        name=result.site,
        homepage_url=None,
    )

    lead = result.description or (result.content[:400] if result.content else "")
    simhash = compute_simhash(f"{result.title or ''} {lead}")
    lead_image = result.image or thumbnail

    with session_scope() as db:
        # Re-check dedup (url + content_hash) now that we have content.
        existing = db.scalar(
            select(SourceDocument.id).where(
                (SourceDocument.url == url)
                | (SourceDocument.content_hash == content_hash)
            )
        )
        if existing is not None:
            return None, None, None

        doc = SourceDocument(
            source_id=source_id,
            url=result.url or url,
            title=result.title,
            author=result.author,
            published_at=parse_datetime(result.published)
            or parse_datetime(candidate.get("published")),
            lead_image_url=lead_image,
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
            db.flush()
        except Exception as exc:  # noqa: BLE001 - unique violation on url
            db.rollback()
            logger.info("could not persist %s: %s", url, exc)
            return None, None, None
        doc_id = doc.id

    # Committed now.
    return doc_id, result, thumbnail


def _rehost_doc_media(doc_id: int, result, thumbnail: str | None) -> None:
    """Re-host lead image + in-content media for an already-committed doc."""
    lead_image = result.image or thumbnail
    if lead_image:
        rehost_image(lead_image, source_document_id=doc_id, attribution=result.site)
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


def ingest_candidates(candidates: list[dict]) -> list[int]:
    """Ingest selected Candidates into SourceDocuments. Returns new doc ids."""
    new_ids: list[int] = []
    seen_in_batch: set[str] = set()

    for candidate in candidates or []:
        try:
            url = normalize_url(candidate.get("url") or "")
            if not url or url in seen_in_batch:
                continue
            seen_in_batch.add(url)

            doc_id, result, thumbnail = _store_candidate(candidate)
            if doc_id is None:
                continue
            # Document committed; safe to re-host media in fresh sessions.
            try:
                _rehost_doc_media(doc_id, result, thumbnail)
            except Exception as exc:  # noqa: BLE001 - media is best-effort
                logger.warning("media rehost failed for doc %d: %s", doc_id, exc)
            new_ids.append(doc_id)
        except Exception as exc:  # noqa: BLE001 - isolate per-candidate failures
            logger.warning(
                "ingest failed for %r: %s", candidate.get("url") if candidate else None, exc
            )

    return new_ids
