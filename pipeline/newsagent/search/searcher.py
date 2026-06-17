"""Search-driven discovery orchestrator.

Combines trending topics + breaking URLs into SearXNG queries, merges and
dedups the resulting Candidates, ranks them via ``select_candidates`` and
ingests the winners. This is the second ingestion path alongside the RSS
crawler; ``cli.run_once`` calls both before clustering.

Trending and source-eval modules are imported lazily inside the function so this
module imports cleanly even before those sibling agents have landed their code.
Robust: a failure in any single stage degrades to an empty result for that stage
rather than aborting the cycle.
"""

from __future__ import annotations

import logging

from newsagent.config import settings

from .ingest import ingest_candidates, normalize_url
from .searxng import map_result, search_news

logger = logging.getLogger(__name__)

__all__ = ["discover_and_ingest"]

# Broad fallback queries per category, used when trending discovery yields little.
# These keep the pipeline producing fresh candidates even if trending endpoints
# are down. Categories match the fixed 5-enum in CONTRACTS.md.
_FALLBACK_QUERIES: list[dict] = [
    {"query": "technology news", "category": "tech_science"},
    {"query": "science breakthrough", "category": "tech_science"},
    {"query": "business news", "category": "business"},
    {"query": "stock market", "category": "business"},
    {"query": "arts and culture", "category": "arts_culture"},
    {"query": "sports news", "category": "sports"},
    {"query": "entertainment news", "category": "entertainment"},
]


def _safe_trending_queries() -> list[dict]:
    try:
        from newsagent.trending.trending import trending_queries

        queries = trending_queries() or []
    except Exception as exc:  # noqa: BLE001 - module may be absent / endpoint down
        logger.info("trending_queries unavailable: %s", exc)
        return []
    return [q for q in queries if isinstance(q, dict) and q.get("query")]


def _safe_breaking_urls() -> list[dict]:
    try:
        from newsagent.trending.trending import breaking_urls

        urls = breaking_urls() or []
    except Exception as exc:  # noqa: BLE001 - module may be absent / endpoint down
        logger.info("breaking_urls unavailable: %s", exc)
        return []
    # breaking_urls already returns Candidate-shaped dicts; normalize lightly.
    out: list[dict] = []
    for raw in urls:
        if not isinstance(raw, dict):
            continue
        candidate = map_result(raw) if "engine" in raw else raw
        if candidate and candidate.get("url"):
            out.append(candidate)
    return out


def _safe_select(candidates: list[dict], *, limit: int) -> list[dict]:
    try:
        from newsagent.evaluate.source_eval import select_candidates

        return select_candidates(candidates, limit=limit) or []
    except Exception as exc:  # noqa: BLE001 - fall back to a freshness-naive cap
        logger.info("select_candidates unavailable, using fallback cap: %s", exc)
        return candidates[:limit]


def _dedup_by_url(candidates: list[dict]) -> list[dict]:
    """Keep first occurrence per normalized URL; merge engine lists for dups."""
    seen: dict[str, dict] = {}
    for c in candidates:
        if not isinstance(c, dict):
            continue
        url = normalize_url(c.get("url") or "")
        if not url:
            continue
        if url in seen:
            # Merge engine consensus signal across duplicate hits.
            existing = seen[url]
            engines = list(existing.get("engines") or [])
            for e in c.get("engines") or []:
                if e and e not in engines:
                    engines.append(e)
            existing["engines"] = engines
            continue
        merged = dict(c)
        merged["url"] = url
        seen[url] = merged
    return list(seen.values())


def discover_and_ingest() -> list[int]:
    """Orchestrate trending + breaking -> search -> select -> ingest.

    Returns the list of newly-created SourceDocument ids. No direct LLM calls are
    made here (select_candidates owns the batched LLM judge), so no langfuse
    handler is wired at this layer; tracing happens inside the LLM-bearing
    siblings per CONTRACTS.md.
    """
    queries = _safe_trending_queries()
    if not queries:
        logger.info("no trending queries; using fallback broad queries")
        queries = list(_FALLBACK_QUERIES)
    else:
        # Always blend in fallbacks so every category gets some coverage.
        queries = list(queries) + list(_FALLBACK_QUERIES)

    all_candidates: list[dict] = []

    for q in queries:
        query = q.get("query")
        if not query:
            continue
        category_hint = q.get("category")
        try:
            results = search_news(query)
        except Exception as exc:  # noqa: BLE001 - search_news is already robust
            logger.warning("search_news raised for %r: %s", query, exc)
            continue
        for c in results:
            # Stamp the trending category hint when SearXNG gave us none.
            if category_hint and not c.get("category"):
                c["category"] = category_hint
            all_candidates.append(c)

    all_candidates.extend(_safe_breaking_urls())

    merged = _dedup_by_url(all_candidates)
    logger.info(
        "discovery: %d raw candidates -> %d unique", len(all_candidates), len(merged)
    )
    if not merged:
        return []

    selected = _safe_select(merged, limit=settings.search_max_articles_per_cycle)
    logger.info("selected %d candidates for ingest", len(selected))

    new_ids = ingest_candidates(selected)
    logger.info("ingested %d new documents", len(new_ids))
    return new_ids
