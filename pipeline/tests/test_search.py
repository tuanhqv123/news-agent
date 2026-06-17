"""Pure unit tests for the search module (no network / DB).

Covers the SearXNG result -> Candidate mapping, the date helper, URL
normalization, and the URL-dedup / engine-merge logic in the orchestrator.
"""

from __future__ import annotations

from datetime import timezone

from newsagent.search._dates import parse_datetime
from newsagent.search.ingest import normalize_url
from newsagent.search.searcher import _dedup_by_url
from newsagent.search.searxng import domain_of, map_result

SAMPLE_RESULT = {
    "url": "https://www.reuters.com/tech/some-article",
    "title": "Chinese AI stocks surge",
    "content": "A search snippet about the story.",
    "publishedDate": "2026-06-15T10:00:00Z",
    "engine": "google news",
    "score": 1.5,
    "thumbnail": "https://www.reuters.com/thumb.jpg",
    "category": "news",
}


# --------------------------------------------------------------- mapping
def test_map_result_conforms_to_candidate_shape():
    candidate = map_result(SAMPLE_RESULT)
    assert candidate is not None
    assert set(candidate.keys()) == {
        "url",
        "title",
        "content",
        "published",
        "domain",
        "category",
        "engines",
        "score",
        "thumbnail",
    }
    assert candidate["url"] == SAMPLE_RESULT["url"]
    assert candidate["title"] == "Chinese AI stocks surge"
    assert candidate["content"] == "A search snippet about the story."
    assert candidate["published"] == "2026-06-15T10:00:00Z"
    assert candidate["domain"] == "reuters.com"  # www. stripped
    assert candidate["category"] is None  # SearXNG category != our 5-enum
    assert candidate["engines"] == ["google news"]
    assert candidate["score"] == 1.5
    assert candidate["thumbnail"] == "https://www.reuters.com/thumb.jpg"


def test_map_result_drops_results_without_url():
    assert map_result({"title": "no url"}) is None
    assert map_result({"url": "   "}) is None
    assert map_result("not a dict") is None


def test_map_result_handles_missing_optional_fields():
    candidate = map_result({"url": "https://example.com/x"})
    assert candidate["engines"] == []
    assert candidate["score"] is None
    assert candidate["thumbnail"] is None
    assert candidate["content"] is None
    assert candidate["domain"] == "example.com"


def test_map_result_bad_score_becomes_none():
    candidate = map_result({"url": "https://example.com/x", "score": "not-a-number"})
    assert candidate["score"] is None


# --------------------------------------------------------------- domain_of
def test_domain_of_variants():
    assert domain_of("https://www.example.com/path?q=1") == "example.com"
    assert domain_of("http://sub.example.co.uk/a") == "sub.example.co.uk"
    assert domain_of("https://user:pass@host.com:8443/x") == "host.com"
    assert domain_of("") == ""


# --------------------------------------------------------------- dates
def test_parse_datetime_iso_and_z():
    dt = parse_datetime("2026-06-15T10:00:00Z")
    assert dt is not None
    assert dt.tzinfo is not None
    assert dt.utcoffset() == timezone.utc.utcoffset(None)
    assert dt.year == 2026 and dt.hour == 10


def test_parse_datetime_rfc822():
    dt = parse_datetime("Mon, 15 Jun 2026 10:00:00 GMT")
    assert dt is not None
    assert dt.year == 2026


def test_parse_datetime_naive_becomes_utc():
    dt = parse_datetime("2026-06-15T10:00:00")
    assert dt is not None
    assert dt.tzinfo is not None


def test_parse_datetime_none_and_garbage():
    assert parse_datetime(None) is None
    assert parse_datetime("") is None
    assert parse_datetime("   ") is None
    assert parse_datetime("not a date") is None


# --------------------------------------------------------------- normalize_url
def test_normalize_url():
    assert normalize_url(" https://x.com/a/ ") == "https://x.com/a"
    assert normalize_url("https://x.com/a") == "https://x.com/a"
    assert normalize_url("") == ""


# --------------------------------------------------------------- dedup
def test_dedup_by_url_collapses_and_merges_engines():
    candidates = [
        {"url": "https://x.com/a", "engines": ["google news"]},
        {"url": "https://x.com/a/", "engines": ["bing news"]},  # dup (trailing slash)
        {"url": "https://x.com/b", "engines": ["duckduckgo"]},
        {"url": "", "engines": ["junk"]},  # dropped (no url)
        "not-a-dict",  # dropped
    ]
    out = _dedup_by_url(candidates)
    urls = sorted(c["url"] for c in out)
    assert urls == ["https://x.com/a", "https://x.com/b"]
    a = next(c for c in out if c["url"] == "https://x.com/a")
    # First occurrence kept, second engine merged in.
    assert a["engines"] == ["google news", "bing news"]
