"""AI-driven source discovery.

Rather than hardcoding a seed list, we ask the pipeline LLM to *choose*
reputable news outlets across our categories. Because LLMs are unreliable at
recalling exact RSS URLs, every proposed outlet is then resolved + validated
programmatically: we try the proposed feed, autodiscover ``<link rel=alternate>``
feeds from the homepage, and probe a few conventional feed paths — keeping only
URLs that actually parse into a non-empty feed. This keeps the *selection*
AI-driven while guaranteeing the *feeds* are real and live.
"""

from __future__ import annotations

import json
import logging
from urllib.parse import urljoin, urlparse

import feedparser
import httpx
from bs4 import BeautifulSoup
from langchain_core.messages import HumanMessage, SystemMessage
from sqlalchemy import select

from newsagent.db.models import Source, SourceType
from newsagent.db.session import session_scope
from newsagent.llm import pipeline_llm
from newsagent.observability.scoring import run_config

logger = logging.getLogger(__name__)

_TIMEOUT = httpx.Timeout(15.0, connect=8.0)
_USER_AGENT = "newsagent-discovery/1.0 (+https://localhost)"
_COMMON_FEED_PATHS = ("/rss", "/rss.xml", "/feed", "/feed/", "/index.xml", "/feeds/all.xml", "/atom.xml")

_SYSTEM = (
    "You are a news operations editor assembling a balanced crawl list. "
    "Choose well-known, reputable, currently-operating news outlets that publish "
    "public RSS feeds. Favor outlets with broad, frequently-updated coverage so "
    "the same major events are reported by several of them."
)

_PROMPT_TEMPLATE = (
    "Select {n} reputable news outlets spanning these categories: "
    "Tech & Science, Business, Arts & Culture, Sports, Entertainment, and general "
    "World/Top news. Include several general world-news outlets so big stories are "
    "covered by multiple sources.\n\n"
    "Return ONLY a JSON array. Each item:\n"
    '{{"name": str, "homepage_url": str, "feed_url": str, "category_hint": one of '
    '["tech_science","business","arts_culture","sports","entertainment","world"], '
    '"trust_weight": number 0.5-1.5}}\n'
    "feed_url is your best guess at the outlet's RSS/Atom URL; if unsure, give the "
    "homepage and we will autodiscover. No prose, no code fences."
)


def _strip_json(text: str) -> str:
    t = text.strip()
    if t.startswith("```"):
        t = t.split("```", 2)[1] if "```" in t[3:] else t.strip("`")
        if t.lstrip().startswith("json"):
            t = t.lstrip()[4:]
    return t.strip()


def _propose_outlets(n: int) -> list[dict]:
    """Ask the LLM to choose outlets. Returns parsed proposals (unvalidated)."""
    spec = pipeline_llm(temperature=0.4)
    client = spec.client()
    msg = client.invoke(
        [SystemMessage(content=_SYSTEM), HumanMessage(content=_PROMPT_TEMPLATE.format(n=n))],
        config=run_config("source-discovery"),
    )
    raw = msg.content if isinstance(msg.content, str) else str(msg.content)
    try:
        data = json.loads(_strip_json(raw))
    except (json.JSONDecodeError, ValueError) as exc:
        logger.warning("could not parse LLM outlet proposals: %s", exc)
        return []
    if isinstance(data, dict):
        # tolerate {"outlets": [...]}
        for v in data.values():
            if isinstance(v, list):
                data = v
                break
    return [d for d in data if isinstance(d, dict) and d.get("homepage_url")] if isinstance(data, list) else []


def _validate_feed(url: str) -> int:
    """Return entry count if ``url`` is a live, parseable feed, else 0."""
    if not url or not url.lower().startswith(("http://", "https://")):
        return 0
    try:
        resp = httpx.get(url, timeout=_TIMEOUT, follow_redirects=True,
                         headers={"User-Agent": _USER_AGENT})
        if resp.status_code >= 400:
            return 0
        parsed = feedparser.parse(resp.content)
        entries = [e for e in parsed.entries if e.get("link")]
        return len(entries)
    except Exception as exc:  # noqa: BLE001
        logger.debug("feed validation failed for %s: %s", url, exc)
        return 0


def _autodiscover_from_homepage(homepage_url: str) -> list[str]:
    """Find <link rel=alternate type=...rss/atom...> hrefs on the homepage."""
    try:
        resp = httpx.get(homepage_url, timeout=_TIMEOUT, follow_redirects=True,
                         headers={"User-Agent": _USER_AGENT})
        if resp.status_code >= 400:
            return []
        soup = BeautifulSoup(resp.text, "html.parser")
    except Exception as exc:  # noqa: BLE001
        logger.debug("homepage fetch failed for %s: %s", homepage_url, exc)
        return []
    found: list[str] = []
    for link in soup.find_all("link", rel=lambda v: v and "alternate" in v):
        type_ = (link.get("type") or "").lower()
        href = link.get("href")
        if href and ("rss" in type_ or "atom" in type_ or "xml" in type_):
            found.append(urljoin(homepage_url, href))
    return found


def _resolve_feed(proposal: dict) -> str | None:
    """Find a live feed URL for a proposed outlet, trying multiple strategies."""
    homepage = proposal.get("homepage_url", "")
    candidates: list[str] = []
    if proposal.get("feed_url"):
        candidates.append(proposal["feed_url"])
    candidates.extend(_autodiscover_from_homepage(homepage))
    if homepage:
        base = f"{urlparse(homepage).scheme}://{urlparse(homepage).netloc}"
        candidates.extend(urljoin(base, p) for p in _COMMON_FEED_PATHS)

    seen: set[str] = set()
    for cand in candidates:
        if cand in seen:
            continue
        seen.add(cand)
        if _validate_feed(cand) >= 1:
            return cand
    return None


def discover_sources(max_sources: int = 12) -> list[int]:
    """Use the LLM to choose outlets, validate their feeds, insert new Sources.

    Returns the list of newly-created Source ids. Idempotent on feed_url.
    """
    proposals = _propose_outlets(max_sources)
    if not proposals:
        logger.warning("no outlet proposals from LLM; nothing discovered")
        return []

    with session_scope() as db:
        existing = set(db.scalars(select(Source.feed_url)).all())

    new_ids: list[int] = []
    for p in proposals:
        feed_url = _resolve_feed(p)
        if not feed_url or feed_url in existing:
            if not feed_url:
                logger.info("no live feed found for %s", p.get("name"))
            continue
        try:
            with session_scope() as db:
                if db.scalar(select(Source.id).where(Source.feed_url == feed_url)):
                    continue
                src = Source(
                    name=p.get("name") or urlparse(feed_url).netloc,
                    homepage_url=p.get("homepage_url") or feed_url,
                    feed_url=feed_url,
                    type=SourceType.rss,
                    favicon_url=_favicon_for(p.get("homepage_url") or feed_url),
                    trust_weight=_clamp_trust(p.get("trust_weight")),
                    active=True,
                )
                db.add(src)
                db.flush()
                new_ids.append(src.id)
                existing.add(feed_url)
                logger.info("discovered source: %s -> %s", src.name, feed_url)
        except Exception as exc:  # noqa: BLE001
            logger.warning("failed inserting discovered source %s: %s", p.get("name"), exc)

    logger.info("discovery added %d source(s)", len(new_ids))
    return new_ids


def _favicon_for(url: str) -> str | None:
    netloc = urlparse(url).netloc
    return f"https://www.google.com/s2/favicons?domain={netloc}&sz=64" if netloc else None


def _clamp_trust(value) -> float:
    try:
        return max(0.5, min(1.5, float(value)))
    except (TypeError, ValueError):
        return 1.0
