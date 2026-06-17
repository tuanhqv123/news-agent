"""SearXNG search + ingest module (search-driven discovery).

Public entrypoints (see CONTRACTS.md "Search-driven discovery"):
  - search_news        : query SearXNG -> Candidate dicts
  - get_or_create_source : resolve/create a Source by domain
  - ingest_candidates  : Candidates -> SourceDocuments (+ re-hosted media)
  - discover_and_ingest: full orchestration (trending -> search -> select -> ingest)
"""

from __future__ import annotations

from .ingest import get_or_create_source, ingest_candidates
from .searcher import discover_and_ingest
from .searxng import search_news

__all__ = [
    "search_news",
    "discover_and_ingest",
    "get_or_create_source",
    "ingest_candidates",
]
