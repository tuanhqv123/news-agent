"""Trending discovery: hot topics + breaking-article candidates.

Free, no-API-key sources (Google Trends RSS, Google News RSS, GDELT DOC API)
that feed the search-driven ingestion path. See CONTRACTS.md
"Search-driven discovery".
"""

from __future__ import annotations

from newsagent.trending.trending import breaking_urls, trending_queries

__all__ = ["trending_queries", "breaking_urls"]
