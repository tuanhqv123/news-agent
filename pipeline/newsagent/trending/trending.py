"""Trending discovery — what is HOT and UP-TO-DATE right now.

Free, key-less, not-hardcoded-outlets sources:

* ``trending_queries()`` — Google Trends daily trending RSS, optionally
  expanded/categorized by ONE batched pipeline-LLM call.
* ``breaking_urls()`` — breaking-article ``Candidate`` dicts from Google News
  RSS top stories + the GDELT DOC API (``timespan=1d``).

Every source is wrapped in its own ``try/except`` so a single failing endpoint
(blocked network, rate limit, HTML error page) never aborts the whole run; the
function simply returns whatever the working sources produced.

A ``Candidate`` is a plain dict (CONTRACTS.md "Search-driven discovery"):

    {"url", "title", "content", "published", "domain",
     "category", "engines", "score", "thumbnail"}
"""

from __future__ import annotations

import json
import logging
import re
from datetime import datetime, timezone
from urllib.parse import urlsplit

import feedparser
import httpx

from newsagent.config import settings
from newsagent.llm import langfuse_handler, pipeline_llm, strip_reasoning

logger = logging.getLogger(__name__)

__all__ = ["trending_queries", "breaking_urls"]

# The 5 fixed category enum keys (CONTRACTS.md "Categories").
_CATEGORIES = {
    "tech_science",
    "business",
    "arts_culture",
    "sports",
    "entertainment",
}

_USER_AGENT = "newsagent-trending/1.0 (+https://localhost)"
_TIMEOUT = httpx.Timeout(20.0, connect=10.0)

# Sensible caps so one cycle stays bounded.
_MAX_TRENDS = 25
_MAX_BREAKING = 40
_MAX_GOOGLE_NEWS = 30
_MAX_GDELT = 50

# Google Trends daily trending RSS — current endpoint first, legacy fallback.
_TRENDS_URLS = (
    "https://trends.google.com/trending/rss?geo={geo}",
    "https://trends.google.com/trends/trendingsearches/daily/rss?geo={geo}",
)

# GDELT DOC API: broad recent top stories, newest first.
_GDELT_URL = (
    "https://api.gdeltproject.org/api/v2/doc/doc"
    "?query={query}&mode=artlist&format=json"
    "&timespan=1d&maxrecords={maxrecords}&sort=DateDesc"
)
# Broad query so GDELT returns top recent articles rather than a narrow topic.
_GDELT_QUERY = "sourcelang:english"


# --------------------------------------------------------------------------- #
# Helpers
# --------------------------------------------------------------------------- #
def _domain(url: str) -> str:
    """Return the host of ``url`` without scheme or a leading ``www.``."""
    if not url:
        return ""
    host = urlsplit(url).netloc or ""
    if not host and "//" not in url:
        # Bare host (e.g. GDELT's "domain" field is already a hostname).
        host = urlsplit("//" + url).netloc or url
    host = host.split("@")[-1]  # strip any userinfo
    host = host.split(":")[0]  # strip any port
    if host.startswith("www."):
        host = host[4:]
    return host.lower()


def _http_get(url: str) -> httpx.Response | None:
    try:
        return httpx.get(
            url,
            headers={"User-Agent": _USER_AGENT},
            timeout=_TIMEOUT,
            follow_redirects=True,
        )
    except Exception as exc:  # noqa: BLE001
        logger.warning("trending fetch failed for %s: %s", url, exc)
        return None


def _entry_published_iso(entry) -> str | None:
    """Best-effort ISO-8601 (UTC) timestamp from a feedparser entry."""
    parsed = entry.get("published_parsed") or entry.get("updated_parsed")
    if parsed:
        try:
            dt = datetime(*parsed[:6], tzinfo=timezone.utc)
            return dt.isoformat()
        except (TypeError, ValueError):
            pass
    return None


def _gdelt_seendate_iso(value: str | None) -> str | None:
    """GDELT ``seendate`` is ``YYYYMMDDTHHMMSSZ`` -> ISO-8601 UTC."""
    if not value:
        return None
    try:
        dt = datetime.strptime(value, "%Y%m%dT%H%M%SZ")
        return dt.replace(tzinfo=timezone.utc).isoformat()
    except (TypeError, ValueError):
        return None


def _candidate(
    *,
    url: str,
    title: str | None,
    engines: list[str],
    published: str | None = None,
    content: str | None = None,
    category: str | None = None,
    thumbnail: str | None = None,
    domain: str | None = None,
) -> dict:
    """Build a CONTRACTS-shaped Candidate dict."""
    return {
        "url": url,
        "title": title,
        "content": content,
        "published": published,
        "domain": domain if domain is not None else _domain(url),
        "category": category,
        "engines": engines,
        "score": None,
        "thumbnail": thumbnail,
    }


# --------------------------------------------------------------------------- #
# Feed parsing (pure — unit-tested against inline fixtures)
# --------------------------------------------------------------------------- #
def _parse_trends_feed(raw: bytes | str) -> list[str]:
    """Extract trend terms (``<item><title>``) from a Trends RSS document."""
    parsed = feedparser.parse(raw)
    terms: list[str] = []
    for entry in parsed.entries:
        title = (entry.get("title") or "").strip()
        if title:
            terms.append(title)
    return terms


def _parse_google_news_feed(raw: bytes | str) -> list[dict]:
    """Parse Google News top-stories RSS into Candidate dicts.

    Google News links are redirect URLs (news.google.com/...); we keep them as
    the downstream extractor/ingest follows redirects. The real publisher name
    is often in the ``source`` element, but the URL host is the redirector, so
    we derive ``domain`` from the URL per the Candidate contract.
    """
    parsed = feedparser.parse(raw)
    candidates: list[dict] = []
    for entry in parsed.entries[:_MAX_GOOGLE_NEWS]:
        link = (entry.get("link") or "").strip()
        if not link:
            continue
        candidates.append(
            _candidate(
                url=link,
                title=(entry.get("title") or "").strip() or None,
                engines=["google-news"],
                published=_entry_published_iso(entry),
                content=(entry.get("summary") or "").strip() or None,
            )
        )
    return candidates


def _parse_gdelt_json(raw: bytes | str) -> list[dict]:
    """Parse a GDELT DOC API ``artlist`` JSON payload into Candidate dicts.

    GDELT occasionally returns an HTML error page or empty body instead of
    JSON (rate limiting / bad query); handle that gracefully by returning [].
    """
    if isinstance(raw, (bytes, bytearray)):
        text = raw.decode("utf-8", errors="replace")
    else:
        text = raw or ""
    text = text.strip()
    if not text or text[0] not in "{[":
        return []
    try:
        data = json.loads(text)
    except (json.JSONDecodeError, ValueError):
        return []

    articles = data.get("articles") if isinstance(data, dict) else None
    if not isinstance(articles, list):
        return []

    candidates: list[dict] = []
    for art in articles[:_MAX_GDELT]:
        if not isinstance(art, dict):
            continue
        url = (art.get("url") or "").strip()
        if not url:
            continue
        domain = (art.get("domain") or "").strip()
        candidates.append(
            _candidate(
                url=url,
                title=(art.get("title") or "").strip() or None,
                engines=["gdelt"],
                published=_gdelt_seendate_iso(art.get("seendate")),
                thumbnail=(art.get("socialimage") or "").strip() or None,
                domain=_domain(domain or url),
            )
        )
    return candidates


# --------------------------------------------------------------------------- #
# LLM expansion / categorization (one batched call, optional)
# --------------------------------------------------------------------------- #
_EXPAND_SYSTEM = (
    "You are a news-desk assistant. For each trending search term you are given, "
    "produce a concise news search query and assign the single most likely "
    "category. Categories MUST be one of exactly: tech_science, business, "
    "arts_culture, sports, entertainment. If none clearly fit, use null. "
    "Reply with ONLY a JSON array, one object per input term in the SAME order, "
    'each shaped {"query": "<refined news query>", "category": "<key|null>"}. '
    "No prose, no markdown fences."
)


def _extract_json_array(text: str) -> list | None:
    """Tolerantly pull a JSON array out of an LLM response."""
    if not text:
        return None
    cleaned = strip_reasoning(text).strip()
    # Strip ```json ... ``` fences if present.
    if cleaned.startswith("```"):
        cleaned = re.sub(r"^```[a-zA-Z]*\n?", "", cleaned)
        cleaned = re.sub(r"\n?```$", "", cleaned).strip()
    try:
        data = json.loads(cleaned)
        if isinstance(data, list):
            return data
    except (json.JSONDecodeError, ValueError):
        pass
    # Fallback: grab the first bracketed array substring.
    match = re.search(r"\[.*\]", cleaned, re.DOTALL)
    if match:
        try:
            data = json.loads(match.group(0))
            if isinstance(data, list):
                return data
        except (json.JSONDecodeError, ValueError):
            return None
    return None


def _coerce_category(value) -> str | None:
    if isinstance(value, str):
        key = value.strip().lower()
        if key in _CATEGORIES:
            return key
    return None


def _expand_terms_with_llm(terms: list[str]) -> list[dict] | None:
    """One batched LLM call mapping terms -> refined query + category.

    Returns a list aligned with ``terms`` on success, or ``None`` on any
    failure so the caller can fall back to the raw terms.
    """
    if not terms:
        return []
    try:
        from langchain_core.messages import HumanMessage, SystemMessage

        llm = pipeline_llm(temperature=0.0, max_tokens=1500).client()
        config: dict = {"run_name": "trending-queries"}
        handler = langfuse_handler()
        if handler is not None:
            config["callbacks"] = [handler]

        numbered = "\n".join(f"{i + 1}. {t}" for i, t in enumerate(terms))
        messages = [
            SystemMessage(content=_EXPAND_SYSTEM),
            HumanMessage(content=f"Trending terms:\n{numbered}"),
        ]
        response = llm.invoke(messages, config=config)
        raw = response.content if hasattr(response, "content") else str(response)
        if isinstance(raw, list):
            raw = "".join(p if isinstance(p, str) else p.get("text", "") for p in raw)

        parsed = _extract_json_array(raw)
        if parsed is None:
            logger.warning("trending LLM expansion: unparseable response")
            return None

        out: list[dict] = []
        for i, term in enumerate(terms):
            item = parsed[i] if i < len(parsed) and isinstance(parsed[i], dict) else {}
            query = (item.get("query") or "").strip() if isinstance(item, dict) else ""
            category = _coerce_category(item.get("category")) if isinstance(item, dict) else None
            out.append({"query": query or term, "category": category})
        return out
    except Exception as exc:  # noqa: BLE001
        logger.warning("trending LLM expansion failed: %s", exc)
        return None


# --------------------------------------------------------------------------- #
# Public entrypoints
# --------------------------------------------------------------------------- #
def trending_queries() -> list[dict]:
    """Hot topics to search now.

    Each item: ``{"query": str, "category": str | None}``.

    Pulls Google Trends daily trending RSS (geo = ``settings.trending_geo``),
    trying the current endpoint then the legacy one. Optionally expands and
    categorizes the terms with ONE batched pipeline-LLM call; if the LLM is
    unavailable or returns garbage, falls back to the raw trend terms with
    ``category=None``.
    """
    terms: list[str] = []
    for template in _TRENDS_URLS:
        url = template.format(geo=settings.trending_geo)
        try:
            resp = _http_get(url)
            if resp is None or resp.status_code >= 400:
                continue
            terms = _parse_trends_feed(resp.content)
            if terms:
                break
        except Exception as exc:  # noqa: BLE001
            logger.warning("trends source %s failed: %s", url, exc)

    # Dedup (case-insensitive) preserving order, then cap.
    seen: set[str] = set()
    deduped: list[str] = []
    for term in terms:
        key = term.lower()
        if key and key not in seen:
            seen.add(key)
            deduped.append(term)
    deduped = deduped[:_MAX_TRENDS]

    if not deduped:
        logger.warning("trending_queries: no trend terms (all sources blocked/empty)")
        return []

    expanded = _expand_terms_with_llm(deduped)
    if expanded is not None:
        return expanded

    # LLM unavailable/failed: raw terms, no category.
    return [{"query": term, "category": None} for term in deduped]


def breaking_urls() -> list[dict]:
    """Breaking-article ``Candidate`` dicts from Google News RSS + GDELT.

    Sources (each isolated; one failing does not abort the other):

    * Google News RSS top stories (``engines=["google-news"]``) — links are
      redirect URLs, kept as-is for the downstream extractor to follow.
    * GDELT DOC API ``artlist`` over the last day (``engines=["gdelt"]``).

    Deduplicated by URL and capped at ``_MAX_BREAKING``.
    """
    candidates: list[dict] = []

    # --- Google News RSS top stories ---------------------------------------- #
    try:
        lang = settings.search_language or "en"
        geo = settings.trending_geo or "US"
        gn_url = (
            f"https://news.google.com/rss?hl={lang}-{geo}&gl={geo}&ceid={geo}:{lang}"
        )
        resp = _http_get(gn_url)
        if resp is not None and resp.status_code < 400:
            candidates.extend(_parse_google_news_feed(resp.content))
        else:
            logger.warning("google-news RSS unavailable")
    except Exception as exc:  # noqa: BLE001
        logger.warning("google-news source failed: %s", exc)

    # --- GDELT DOC API ------------------------------------------------------ #
    try:
        gdelt_url = _GDELT_URL.format(query=_GDELT_QUERY, maxrecords=_MAX_GDELT)
        resp = _http_get(gdelt_url)
        if resp is not None and resp.status_code < 400:
            candidates.extend(_parse_gdelt_json(resp.content))
        else:
            logger.warning("gdelt DOC API unavailable")
    except Exception as exc:  # noqa: BLE001
        logger.warning("gdelt source failed: %s", exc)

    # Dedup by URL (preserve order), then cap.
    seen: set[str] = set()
    out: list[dict] = []
    for cand in candidates:
        url = cand.get("url")
        if not url or url in seen:
            continue
        seen.add(url)
        out.append(cand)
        if len(out) >= _MAX_BREAKING:
            break
    return out
