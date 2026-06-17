"""HTTP client for the Defuddle extractor sidecar.

Calls `POST {EXTRACTOR_URL}/extract` and maps the JSON response into an
``ExtractResult`` dataclass. Returns ``None`` on a 422 ("could not extract")
or any other failure after retries.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field

import httpx
from tenacity import (
    retry,
    retry_if_exception_type,
    stop_after_attempt,
    wait_exponential,
)

from newsagent.config import settings

logger = logging.getLogger(__name__)

_TIMEOUT = httpx.Timeout(30.0, connect=10.0)


@dataclass
class ExtractResult:
    """Mirrors the extractor HTTP response (see CONTRACTS.md)."""

    url: str
    title: str | None = None
    author: str | None = None
    published: str | None = None
    description: str | None = None
    site: str | None = None
    domain: str | None = None
    lang: str | None = None
    image: str | None = None
    favicon: str | None = None
    content: str | None = None
    word_count: int | None = None
    schema_org: dict | None = None
    media: list[dict] = field(default_factory=list)

    @classmethod
    def from_json(cls, data: dict) -> ExtractResult:
        media = data.get("media") or []
        if not isinstance(media, list):
            media = []
        return cls(
            url=data.get("url") or "",
            title=data.get("title"),
            author=data.get("author"),
            published=data.get("published"),
            description=data.get("description"),
            site=data.get("site"),
            domain=data.get("domain"),
            lang=data.get("lang"),
            image=data.get("image"),
            favicon=data.get("favicon"),
            content=data.get("content"),
            word_count=data.get("wordCount"),
            schema_org=data.get("schemaOrgData"),
            media=[m for m in media if isinstance(m, dict)],
        )


class _Unextractable(Exception):
    """Raised for a 422 so tenacity does NOT retry it."""


@retry(
    reraise=True,
    stop=stop_after_attempt(3),
    wait=wait_exponential(multiplier=0.5, min=0.5, max=8),
    retry=retry_if_exception_type((httpx.HTTPError,)),
)
def _post_extract(url: str) -> dict | None:
    """POST to the sidecar. Returns parsed JSON, or None for a 422.

    Raises ``httpx.HTTPError`` for transient / server errors so tenacity retries.
    """
    endpoint = f"{settings.extractor_url.rstrip('/')}/extract"
    resp = httpx.post(endpoint, json={"url": url}, timeout=_TIMEOUT)
    if resp.status_code == 422:
        # Permanent: the extractor cannot parse this page. Do not retry.
        raise _Unextractable(resp.text)
    resp.raise_for_status()
    return resp.json()


def extract(url: str) -> ExtractResult | None:
    """Extract clean content + metadata for ``url`` via the sidecar.

    Returns an ``ExtractResult`` on success, or ``None`` if the page could not
    be extracted (422) or all retries failed.
    """
    try:
        data = _post_extract(url)
    except _Unextractable as exc:
        logger.warning("extractor returned 422 for %s: %s", url, exc)
        return None
    except Exception as exc:  # noqa: BLE001 - log and degrade gracefully
        logger.warning("extract failed for %s: %s", url, exc)
        return None

    if not data:
        return None
    try:
        return ExtractResult.from_json(data)
    except Exception as exc:  # noqa: BLE001
        logger.warning("could not parse extractor response for %s: %s", url, exc)
        return None
