"""Source / article evaluation — scores search candidates and selects ingests.

This is the gate between *search discovery* (SearXNG + trending) and *ingestion*.
A big, noisy list of :data:`Candidate` dicts comes in; we dedup it, drop junk /
paywalled / off-platform domains, score what remains on four signals
(credibility, relevance, freshness, engine-consensus) using deterministic
heuristics blended with ONE batched LLM judge, then return the best ``limit``.

The heuristic helpers (``normalize_url``, ``title_key``, ``freshness_score``,
``consensus_score``, ``credibility_prior``, ``combine_score``,
``dedup_candidates``) are PURE and importable, so they can be unit-tested with
plain dicts — no network, no LLM, no DB.

Public entrypoint: :func:`select_candidates` (see CONTRACTS.md).
"""

from __future__ import annotations

import json
import logging
import re
from datetime import datetime, timezone
from urllib.parse import urlparse, urlunparse

from newsagent.config import settings
from newsagent.llm import langfuse_handler, pipeline_llm, strip_reasoning

logger = logging.getLogger(__name__)

# --------------------------------------------------------------------------- #
# Editable domain policy
# --------------------------------------------------------------------------- #
# Domains we DROP entirely: hard paywalls that 403 our extractor, plus social /
# video / aggregator platforms that aren't articles we can synthesize from.
# Edit freely as the source landscape changes.
PAYWALL_DOMAINS: set[str] = {
    # Hard paywalls (our extractor gets 403'd)
    "wsj.com",
    "ft.com",
    "bloomberg.com",
    "nytimes.com",
    "economist.com",
    "newyorker.com",
    "wired.com",
    "theathletic.com",
    # Social / video / non-article platforms
    "youtube.com",
    "youtu.be",
    "m.youtube.com",
    "twitter.com",
    "x.com",
    "facebook.com",
    "m.facebook.com",
    "instagram.com",
    "reddit.com",
    "pinterest.com",
    "tiktok.com",
    "threads.net",
    "linkedin.com",
}

# Coarse credibility prior per domain (0..1). Reputable wires / major outlets get
# a higher prior; unknown domains fall back to ``DEFAULT_TRUST``. This is only a
# prior — the LLM judge's credibility estimate is blended in at scoring time.
DEFAULT_TRUST: float = 0.5
DOMAIN_TRUST: dict[str, float] = {
    # Wire services / agencies
    "reuters.com": 0.97,
    "apnews.com": 0.97,
    "afp.com": 0.95,
    "pbs.org": 0.9,
    "npr.org": 0.9,
    "bbc.com": 0.95,
    "bbc.co.uk": 0.95,
    # Major newspapers / broadcasters (non-paywalled enough to extract)
    "theguardian.com": 0.9,
    "washingtonpost.com": 0.88,
    "cnn.com": 0.82,
    "nbcnews.com": 0.85,
    "cbsnews.com": 0.85,
    "abcnews.go.com": 0.85,
    "aljazeera.com": 0.85,
    "politico.com": 0.85,
    "axios.com": 0.85,
    "thehill.com": 0.8,
    "usatoday.com": 0.8,
    "latimes.com": 0.85,
    # Tech / business trade press
    "techcrunch.com": 0.82,
    "theverge.com": 0.82,
    "arstechnica.com": 0.85,
    "engadget.com": 0.78,
    "cnbc.com": 0.85,
    "forbes.com": 0.7,
    "businessinsider.com": 0.72,
    "venturebeat.com": 0.75,
    "fortune.com": 0.78,
    # Sports
    "espn.com": 0.85,
    "skysports.com": 0.82,
    # Science
    "nature.com": 0.95,
    "sciencemag.org": 0.95,
    "scientificamerican.com": 0.9,
}

# Scoring weights (must sum to 1.0).
W_RELEVANCE = 0.35
W_CREDIBILITY = 0.30
W_FRESHNESS = 0.20
W_CONSENSUS = 0.15

# Blend between the LLM-judged credibility and the deterministic domain prior.
# Heavier on the prior because domain reputation is stable; the LLM nudges it.
CREDIBILITY_LLM_WEIGHT = 0.4
CREDIBILITY_PRIOR_WEIGHT = 0.6

# Default relevance when the LLM judge is unavailable (heuristic-only fallback).
DEFAULT_RELEVANCE = 0.6
DEFAULT_NEWSWORTHY = 0.6

# Cap on how many candidates we send to the LLM judge in one call (token safety).
_LLM_BATCH_CAP = 60


# --------------------------------------------------------------------------- #
# Pure helpers (unit-testable, no I/O)
# --------------------------------------------------------------------------- #
_TRACKING_PARAM_RE = re.compile(r"^(utm_|fbclid|gclid|mc_|igshid|ref_?|spm$|cmpid$)", re.IGNORECASE)
_WS_RE = re.compile(r"\s+")


def _clamp(value, lo: float = 0.0, hi: float = 1.0) -> float:
    try:
        v = float(value)
    except (TypeError, ValueError):
        return lo
    if v != v:  # NaN
        return lo
    return max(lo, min(hi, v))


def registrable_domain(host_or_url: str | None) -> str:
    """Best-effort registrable domain: strip ``www.``/``m.`` and accept url or host."""
    if not host_or_url:
        return ""
    raw = host_or_url.strip().lower()
    if "://" in raw:
        raw = urlparse(raw).netloc
    # drop credentials / port
    raw = raw.split("@")[-1].split(":")[0]
    for prefix in ("www.", "m.", "amp."):
        if raw.startswith(prefix):
            raw = raw[len(prefix) :]
    return raw


def normalize_url(url: str | None) -> str:
    """Canonicalize a url for dedup: lowercase host, drop tracking query params,
    drop fragment, strip a trailing slash. Returns "" for empty/invalid input."""
    if not url:
        return ""
    raw = url.strip()
    if not raw:
        return ""
    try:
        parts = urlparse(raw)
    except ValueError:
        return raw.rstrip("/")
    scheme = (parts.scheme or "http").lower()
    netloc = parts.netloc.lower()
    # strip default ports
    if netloc.endswith(":80") and scheme == "http":
        netloc = netloc[:-3]
    elif netloc.endswith(":443") and scheme == "https":
        netloc = netloc[:-4]
    # keep only non-tracking query params, sorted for stability
    kept = []
    if parts.query:
        for pair in parts.query.split("&"):
            if not pair:
                continue
            key = pair.split("=", 1)[0]
            if _TRACKING_PARAM_RE.match(key):
                continue
            kept.append(pair)
    query = "&".join(sorted(kept))
    path = parts.path.rstrip("/") or ""
    return urlunparse((scheme, netloc, path, "", query, ""))


def title_key(title: str | None) -> str:
    """Near-duplicate title key: lowercase, collapse whitespace, drop punctuation."""
    if not title:
        return ""
    t = title.strip().lower()
    t = re.sub(r"[^\w\s]", " ", t)
    t = _WS_RE.sub(" ", t).strip()
    return t


def _to_engines(value) -> list[str]:
    if not value:
        return []
    if isinstance(value, str):
        return [value]
    return [str(e) for e in value if e]


def _parse_date(value: str | None) -> datetime | None:
    """Parse an ISO-8601-ish or RFC822 timestamp into an aware UTC datetime."""
    if not value:
        return None
    raw = value.strip()
    if not raw:
        return None
    dt: datetime | None
    try:
        cleaned = raw.replace("Z", "+00:00") if raw.endswith("Z") else raw
        dt = datetime.fromisoformat(cleaned)
    except ValueError:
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


def freshness_score(
    published: str | None,
    *,
    now: datetime | None = None,
    horizon_hours: int | None = None,
) -> float:
    """Linear decay from 1.0 (just now) to 0.0 (>= horizon old). Unknown = 0.5.

    Monotonically non-increasing in article age over [0, horizon]. Future-dated
    articles clamp to 1.0. ``horizon_hours`` defaults to
    ``settings.search_freshness_hours``.
    """
    dt = _parse_date(published)
    if dt is None:
        return 0.5
    horizon = horizon_hours if horizon_hours is not None else settings.search_freshness_hours
    if horizon <= 0:
        return 0.5
    now = now or datetime.now(timezone.utc)
    if now.tzinfo is None:
        now = now.replace(tzinfo=timezone.utc)
    age_hours = (now - dt).total_seconds() / 3600.0
    if age_hours <= 0:
        return 1.0
    if age_hours >= horizon:
        return 0.0
    return _clamp(1.0 - age_hours / horizon)


def consensus_score(engines, *, full_at: int = 3) -> float:
    """More distinct search engines returning a candidate = stronger signal.

    Saturates to 1.0 at ``full_at`` distinct engines."""
    distinct = {e.strip().lower() for e in _to_engines(engines) if e and e.strip()}
    if not distinct or full_at <= 0:
        return 0.0 if not distinct else 1.0
    return _clamp(len(distinct) / full_at)


def credibility_prior(domain: str | None) -> float:
    """Domain reputation prior (0..1). Unknown domains -> ``DEFAULT_TRUST``."""
    dom = registrable_domain(domain)
    if not dom:
        return DEFAULT_TRUST
    return DOMAIN_TRUST.get(dom, DEFAULT_TRUST)


def combine_score(
    *,
    relevance: float,
    credibility: float,
    freshness: float,
    consensus: float,
) -> float:
    """Weighted blend of the four signals into a single selection score (0..1)."""
    return _clamp(
        W_RELEVANCE * _clamp(relevance)
        + W_CREDIBILITY * _clamp(credibility)
        + W_FRESHNESS * _clamp(freshness)
        + W_CONSENSUS * _clamp(consensus)
    )


def is_http_url(url: str | None) -> bool:
    if not url:
        return False
    scheme = urlparse(url.strip()).scheme.lower()
    return scheme in ("http", "https")


def is_blocked_domain(domain: str | None) -> bool:
    """True if the candidate's domain is in the paywall/junk drop set."""
    return registrable_domain(domain) in PAYWALL_DOMAINS


def _candidate_domain(cand: dict) -> str:
    return registrable_domain(cand.get("domain") or cand.get("url"))


def dedup_candidates(candidates: list[dict]) -> list[dict]:
    """Collapse duplicates by normalized url OR near-duplicate title.

    When merging, the surviving candidate's ``engines`` list is the UNION of all
    merged candidates' engines (a consensus signal). The first-seen candidate
    wins for all other fields; a non-empty ``published``/``content`` from a later
    duplicate fills a gap if the survivor lacks one. Order is preserved.
    """
    by_url: dict[str, dict] = {}
    by_title: dict[str, dict] = {}
    out: list[dict] = []

    for cand in candidates:
        if not isinstance(cand, dict):
            continue
        url = cand.get("url")
        nurl = normalize_url(url)
        tkey = title_key(cand.get("title"))

        existing = None
        if nurl and nurl in by_url:
            existing = by_url[nurl]
        elif tkey and tkey in by_title:
            existing = by_title[tkey]

        if existing is None:
            merged = dict(cand)
            merged["engines"] = _to_engines(cand.get("engines"))
            out.append(merged)
            if nurl:
                by_url[nurl] = merged
            if tkey:
                by_title[tkey] = merged
            continue

        # Merge into the survivor.
        union: list[str] = list(existing.get("engines") or [])
        for e in _to_engines(cand.get("engines")):
            if e not in union:
                union.append(e)
        existing["engines"] = union
        # Fill gaps from the duplicate.
        if not existing.get("published") and cand.get("published"):
            existing["published"] = cand["published"]
        if not existing.get("content") and cand.get("content"):
            existing["content"] = cand["content"]
        if not existing.get("thumbnail") and cand.get("thumbnail"):
            existing["thumbnail"] = cand["thumbnail"]
        if not existing.get("category") and cand.get("category"):
            existing["category"] = cand["category"]
        # Index this candidate's keys at the survivor so further dups collapse too.
        if nurl and nurl not in by_url:
            by_url[nurl] = existing
        if tkey and tkey not in by_title:
            by_title[tkey] = existing

    return out


def apply_hard_filters(candidates: list[dict], *, now: datetime | None = None) -> list[dict]:
    """Drop non-http urls, blocked domains, title-less, and stale candidates."""
    now = now or datetime.now(timezone.utc)
    horizon = settings.search_freshness_hours
    kept: list[dict] = []
    for cand in candidates:
        url = cand.get("url")
        if not is_http_url(url):
            continue
        if not (cand.get("title") or "").strip():
            continue
        if is_blocked_domain(cand.get("domain") or url):
            continue
        # Stale only when a parseable date exists and is older than the horizon.
        dt = _parse_date(cand.get("published"))
        if dt is not None and horizon > 0:
            age_hours = (now - dt).total_seconds() / 3600.0
            if age_hours > horizon:
                continue
        kept.append(cand)
    return kept


# --------------------------------------------------------------------------- #
# LLM judge (one batched call)
# --------------------------------------------------------------------------- #
_JUDGE_SYSTEM = (
    "You are a strict news desk editor triaging search results for a newsroom. "
    "For EACH candidate, return three scores in [0,1]:\n"
    "- relevance: is this a real, substantive NEWS article (not an index/tag/listing "
    "page, ad, product page, or off-topic) that fits its category hint?\n"
    "- credibility: how trustworthy is the source/outlet for news reporting?\n"
    "- newsworthy: is the topic timely and worth covering right now?\n"
    "Penalize spam, SEO listicles, press releases, and pages that are clearly not "
    "articles. Respond with STRICT JSON: an array of objects, one per input index, "
    'each {"index": int, "relevance": float, "credibility": float, "newsworthy": float}. '
    "No prose, no markdown fences."
)


def _build_judge_prompt(items: list[dict]) -> str:
    parts = ["Score these candidates. Return a JSON array, one object per index.\n\n"]
    for it in items:
        snippet = (it.get("snippet") or "")[:300]
        parts.append(
            f"[{it['index']}] title: {it.get('title', '')}\n"
            f"    domain: {it.get('domain', '')}\n"
            f"    category: {it.get('category') or 'unknown'}\n"
            f"    snippet: {snippet}\n\n"
        )
    parts.append(
        'Return ONLY JSON like '
        '[{"index":0,"relevance":0.8,"credibility":0.7,"newsworthy":0.9}, ...]'
    )
    return "".join(parts)


def _parse_judge_json(raw: str, valid_indices: set[int]) -> dict[int, dict]:
    """Tolerantly parse the judge's array-of-scores into {index: {scores}}."""
    text = strip_reasoning(raw or "").strip()
    text = re.sub(r"^\s*```(?:json)?\s*|\s*```\s*$", "", text, flags=re.IGNORECASE).strip()
    data = None
    try:
        data = json.loads(text)
    except json.JSONDecodeError:
        start, end = text.find("["), text.rfind("]")
        if start != -1 and end != -1 and end > start:
            try:
                data = json.loads(text[start : end + 1])
            except json.JSONDecodeError:
                data = None
    if isinstance(data, dict):  # tolerate {"results": [...]} or single object
        data = data.get("results") or data.get("scores") or [data]
    if not isinstance(data, list):
        raise ValueError("judge returned unparseable output")

    out: dict[int, dict] = {}
    for entry in data:
        if not isinstance(entry, dict):
            continue
        try:
            idx = int(entry.get("index"))
        except (TypeError, ValueError):
            continue
        if idx not in valid_indices:
            continue
        out[idx] = {
            "relevance": _clamp(entry.get("relevance", DEFAULT_RELEVANCE)),
            "credibility": _clamp(entry.get("credibility", DEFAULT_TRUST)),
            "newsworthy": _clamp(entry.get("newsworthy", DEFAULT_NEWSWORTHY)),
        }
    return out


def llm_judge(candidates: list[dict]) -> dict[int, dict]:
    """ONE batched LLM call scoring all candidates. Maps list index -> scores.

    Robust: empty input short-circuits; any failure raises so the caller can fall
    back to heuristic-only scoring.
    """
    if not candidates:
        return {}
    from langchain_core.messages import HumanMessage, SystemMessage

    items = [
        {
            "index": i,
            "title": c.get("title", ""),
            "domain": _candidate_domain(c),
            "snippet": c.get("content") or "",
            "category": c.get("category"),
        }
        for i, c in enumerate(candidates[:_LLM_BATCH_CAP])
    ]
    valid_indices = {it["index"] for it in items}

    llm = pipeline_llm(temperature=0.0, max_tokens=2500).client()
    config: dict = {"run_name": "source-eval"}
    handler = langfuse_handler()
    if handler is not None:
        config["callbacks"] = [handler]

    messages = [
        SystemMessage(content=_JUDGE_SYSTEM),
        HumanMessage(content=_build_judge_prompt(items)),
    ]
    response = llm.invoke(messages, config=config)
    raw = response.content if hasattr(response, "content") else str(response)
    if isinstance(raw, list):
        raw = "".join(p if isinstance(p, str) else p.get("text", "") for p in raw)
    return _parse_judge_json(raw, valid_indices)


# --------------------------------------------------------------------------- #
# Public entrypoint
# --------------------------------------------------------------------------- #
def select_candidates(candidates: list[dict], *, limit: int) -> list[dict]:
    """Dedup, hard-filter, score and select the top ``limit`` candidates.

    Each returned candidate keeps all its original :data:`Candidate` keys and is
    enriched with: ``credibility``, ``relevance``, ``freshness``, ``select_score``
    (plus ``consensus`` and ``newsworthy`` as extra diagnostics).
    """
    if not candidates:
        return []

    now = datetime.now(timezone.utc)
    deduped = dedup_candidates(candidates)
    filtered = apply_hard_filters(deduped, now=now)
    if not filtered:
        return []

    # One batched LLM judge; degrade gracefully to heuristic-only on failure.
    try:
        judged = llm_judge(filtered)
    except Exception as exc:  # noqa: BLE001
        logger.warning("source-eval LLM judge unavailable; heuristic-only: %s", exc)
        judged = {}

    scored: list[dict] = []
    for i, cand in enumerate(filtered):
        domain = _candidate_domain(cand)
        prior = credibility_prior(domain)
        fresh = freshness_score(cand.get("published"), now=now)
        cons = consensus_score(cand.get("engines"))

        verdict = judged.get(i)
        if verdict is not None:
            relevance = verdict["relevance"]
            llm_cred = verdict["credibility"]
            newsworthy = verdict["newsworthy"]
            credibility = _clamp(
                CREDIBILITY_PRIOR_WEIGHT * prior + CREDIBILITY_LLM_WEIGHT * llm_cred
            )
        else:
            relevance = DEFAULT_RELEVANCE
            newsworthy = DEFAULT_NEWSWORTHY
            credibility = prior

        select_score = combine_score(
            relevance=relevance,
            credibility=credibility,
            freshness=fresh,
            consensus=cons,
        )

        enriched = dict(cand)
        enriched["credibility"] = round(credibility, 4)
        enriched["relevance"] = round(relevance, 4)
        enriched["freshness"] = round(fresh, 4)
        enriched["consensus"] = round(cons, 4)
        enriched["newsworthy"] = round(newsworthy, 4)
        enriched["select_score"] = round(select_score, 4)
        scored.append(enriched)

    scored.sort(key=lambda c: c["select_score"], reverse=True)
    if limit is not None and limit >= 0:
        return scored[:limit]
    return scored
