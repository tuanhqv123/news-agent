"""SearXNG metasearch client.

Queries the SearXNG JSON API at ``settings.searxng_url`` and maps each result
into a ``Candidate`` dict (see CONTRACTS.md "Search-driven discovery"). The
result->Candidate mapping is factored into the pure ``map_result`` function so
it can be unit-tested without any network access.

Robust by design: any failure (timeout, non-200, bad JSON) yields ``[]`` so the
discovery pipeline keeps running on the rest of the queries.
"""

from __future__ import annotations

import logging
from urllib.parse import urlsplit

import httpx
from tenacity import (
    retry,
    retry_if_exception_type,
    stop_after_attempt,
    wait_exponential,
)

from newsagent.config import settings

logger = logging.getLogger(__name__)

_TIMEOUT = httpx.Timeout(20.0, connect=10.0)
_USER_AGENT = "newsagent-search/1.0 (+https://localhost)"

# SearXNG accepts these for the time_range param ("" == no constraint).
_VALID_TIME_RANGES = {"day", "week", "month", "year", ""}


def domain_of(url: str) -> str:
    """Extract a bare hostname (no leading www.) from a URL. '' if unparseable."""
    if not url:
        return ""
    try:
        host = urlsplit(url).netloc.lower()
    except ValueError:
        return ""
    # Strip an optional userinfo@ and :port if present.
    if "@" in host:
        host = host.rsplit("@", 1)[-1]
    if ":" in host:
        host = host.split(":", 1)[0]
    if host.startswith("www."):
        host = host[4:]
    return host


def map_result(result: dict) -> dict | None:
    """Map a single SearXNG JSON result into a Candidate dict.

    Pure function (no I/O). Returns ``None`` if the result has no usable URL so
    callers can drop it. The shape conforms exactly to CONTRACTS.md ``Candidate``.
    """
    if not isinstance(result, dict):
        return None
    url = (result.get("url") or "").strip()
    if not url:
        return None

    engine = result.get("engine")
    engines = [engine] if engine else []

    score = result.get("score")
    try:
        score = float(score) if score is not None else None
    except (TypeError, ValueError):
        score = None

    return {
        "url": url,
        "title": result.get("title") or "",
        "content": result.get("content"),
        "published": result.get("publishedDate"),
        "domain": domain_of(url),
        "category": None,  # SearXNG 'category' is a search category, not our 5-enum
        "engines": engines,
        "score": score,
        "thumbnail": result.get("thumbnail"),
    }


@retry(
    reraise=True,
    stop=stop_after_attempt(3),
    wait=wait_exponential(multiplier=0.5, min=0.5, max=8),
    retry=retry_if_exception_type((httpx.HTTPError,)),
)
def _get_json(params: dict) -> dict:
    endpoint = f"{settings.searxng_url.rstrip('/')}/search"
    resp = httpx.get(
        endpoint,
        params=params,
        timeout=_TIMEOUT,
        headers={"User-Agent": _USER_AGENT},
        follow_redirects=True,
    )
    resp.raise_for_status()
    return resp.json()


def search_news(
    query: str,
    *,
    category: str = "news",
    time_range: str | None = None,
    language: str | None = None,
    pages: int = 1,
) -> list[dict]:
    """Query the SearXNG JSON API and return ``Candidate`` dicts.

    Defaults pulled from ``settings`` (search_time_range, search_language).
    Returns ``[]`` on any failure so the discovery loop never aborts.
    """
    query = (query or "").strip()
    if not query:
        return []

    tr = time_range if time_range is not None else settings.search_time_range
    if tr not in _VALID_TIME_RANGES:
        tr = settings.search_time_range if settings.search_time_range in _VALID_TIME_RANGES else "day"
    lang = language or settings.search_language
    pages = max(1, int(pages or 1))

    candidates: list[dict] = []
    for pageno in range(1, pages + 1):
        params = {
            "q": query,
            "format": "json",
            "categories": category,
            "language": lang,
            "pageno": pageno,
        }
        if tr:
            params["time_range"] = tr
        try:
            data = _get_json(params)
        except Exception as exc:  # noqa: BLE001 - degrade gracefully
            logger.warning("searxng query failed q=%r page=%d: %s", query, pageno, exc)
            break  # later pages will likely fail too; stop early

        results = data.get("results") if isinstance(data, dict) else None
        if not results:
            break
        for raw in results:
            candidate = map_result(raw)
            if candidate is not None:
                candidates.append(candidate)

    return candidates
