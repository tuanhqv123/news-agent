"""Unit tests for source/article evaluation pure helpers (no network, no LLM).

Run: cd pipeline && python -m pytest -q tests/test_source_eval.py

We load source_eval.py directly from its path so the test stays as light as
possible: importing via the ``newsagent.evaluate`` package would trigger that
package's __init__ (which pulls in the DB / synthesis stack via evaluator.py).
source_eval.py itself only needs newsagent.config + newsagent.llm, both light.
"""

from __future__ import annotations

import importlib.util
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

_PATH =Path(__file__).resolve().parents[1] / "newsagent" / "evaluate" / "source_eval.py"
_spec = importlib.util.spec_from_file_location("newsagent_source_eval", _PATH)
se = importlib.util.module_from_spec(_spec)
se.__name__ = _spec.name
sys.modules[_spec.name] = se
_spec.loader.exec_module(se)


# --------------------------------------------------------------------------- #
# normalize_url
# --------------------------------------------------------------------------- #
def test_normalize_url_strips_tracking_and_trailing_slash():
    a = se.normalize_url("https://Example.com/Story/?utm_source=x&id=5#frag")
    b = se.normalize_url("https://example.com/Story?id=5")
    assert a == b
    assert "utm_source" not in a
    assert "#frag" not in a


def test_normalize_url_trailing_slash_equiv():
    assert se.normalize_url("http://a.com/p/") == se.normalize_url("http://a.com/p")


def test_normalize_url_empty():
    assert se.normalize_url("") == ""
    assert se.normalize_url(None) == ""


# --------------------------------------------------------------------------- #
# title_key
# --------------------------------------------------------------------------- #
def test_title_key_collapses_ws_and_case():
    assert se.title_key("  Big   NEWS Today! ") == se.title_key("big news today")


# --------------------------------------------------------------------------- #
# dedup_candidates — unions engines, removes dup titles and urls
# --------------------------------------------------------------------------- #
def test_dedup_unions_engines_on_same_url():
    cands = [
        {"url": "https://a.com/x?utm_source=z", "title": "T1", "engines": ["bing"]},
        {"url": "https://a.com/x/", "title": "Different title", "engines": ["google", "bing"]},
    ]
    out = se.dedup_candidates(cands)
    assert len(out) == 1
    assert set(out[0]["engines"]) == {"bing", "google"}


def test_dedup_removes_duplicate_titles_and_unions_engines():
    cands = [
        {"url": "https://a.com/1", "title": "Hello World!", "engines": ["bing"]},
        {"url": "https://b.com/2", "title": "hello   world", "engines": ["duckduckgo"]},
    ]
    out = se.dedup_candidates(cands)
    assert len(out) == 1
    assert set(out[0]["engines"]) == {"bing", "duckduckgo"}


def test_dedup_keeps_distinct_candidates():
    cands = [
        {"url": "https://a.com/1", "title": "Alpha", "engines": ["bing"]},
        {"url": "https://b.com/2", "title": "Beta", "engines": ["google"]},
    ]
    out = se.dedup_candidates(cands)
    assert len(out) == 2


def test_dedup_fills_missing_published_from_duplicate():
    cands = [
        {"url": "https://a.com/x", "title": "T", "engines": ["bing"], "published": None},
        {"url": "https://a.com/x", "title": "T", "engines": ["g"], "published": "2026-06-16T00:00:00Z"},
    ]
    out = se.dedup_candidates(cands)
    assert out[0]["published"] == "2026-06-16T00:00:00Z"


# --------------------------------------------------------------------------- #
# Hard filters — paywall/junk domains, non-http, missing title, stale
# --------------------------------------------------------------------------- #
def test_paywall_and_social_domains_filtered():
    now = datetime(2026, 6, 16, tzinfo=timezone.utc)
    cands = [
        {"url": "https://www.wsj.com/a", "title": "Paywalled"},
        {"url": "https://youtube.com/watch?v=1", "title": "Video"},
        {"url": "https://x.com/post", "title": "Tweet"},
        {"url": "https://reuters.com/world/a", "title": "Real news"},
    ]
    kept = se.apply_hard_filters(cands, now=now)
    domains = {se.registrable_domain(c["url"]) for c in kept}
    assert domains == {"reuters.com"}


def test_non_http_and_missing_title_dropped():
    now = datetime(2026, 6, 16, tzinfo=timezone.utc)
    cands = [
        {"url": "ftp://a.com/x", "title": "Has title"},
        {"url": "https://a.com/y", "title": ""},
        {"url": "https://a.com/z", "title": "Good"},
    ]
    kept = se.apply_hard_filters(cands, now=now)
    assert [c["url"] for c in kept] == ["https://a.com/z"]


def test_stale_articles_dropped_but_undated_kept():
    now = datetime(2026, 6, 16, 12, 0, tzinfo=timezone.utc)
    horizon = se.settings.search_freshness_hours
    old = (now - timedelta(hours=horizon + 10)).isoformat()
    fresh = (now - timedelta(hours=1)).isoformat()
    cands = [
        {"url": "https://a.com/old", "title": "Old", "published": old},
        {"url": "https://a.com/fresh", "title": "Fresh", "published": fresh},
        {"url": "https://a.com/undated", "title": "Undated", "published": None},
    ]
    kept = {c["url"] for c in se.apply_hard_filters(cands, now=now)}
    assert kept == {"https://a.com/fresh", "https://a.com/undated"}


# --------------------------------------------------------------------------- #
# freshness_score — monotonic decay, unknown=0.5
# --------------------------------------------------------------------------- #
def test_freshness_unknown_is_half():
    assert se.freshness_score(None) == 0.5


def test_freshness_decay_monotonic():
    now = datetime(2026, 6, 16, 12, 0, tzinfo=timezone.utc)
    horizon = 48
    scores = []
    for age in [0, 6, 12, 24, 36, 47, 48, 60]:
        dt = (now - timedelta(hours=age)).isoformat()
        scores.append(se.freshness_score(dt, now=now, horizon_hours=horizon))
    # non-increasing
    for earlier, later in zip(scores, scores[1:]):
        assert later <= earlier + 1e-9
    assert scores[0] == 1.0          # brand new
    assert scores[-1] == 0.0         # past horizon
    assert 0.0 < scores[3] < 1.0     # mid-range strictly between


def test_freshness_future_clamps_to_one():
    now = datetime(2026, 6, 16, 12, 0, tzinfo=timezone.utc)
    future = (now + timedelta(hours=5)).isoformat()
    assert se.freshness_score(future, now=now) == 1.0


# --------------------------------------------------------------------------- #
# consensus_score
# --------------------------------------------------------------------------- #
def test_consensus_more_engines_higher_and_saturates():
    assert se.consensus_score([]) == 0.0
    assert se.consensus_score(["a"]) < se.consensus_score(["a", "b"])
    assert se.consensus_score(["a", "b", "c"]) == 1.0
    assert se.consensus_score(["a", "b", "c", "d"]) == 1.0
    # distinct only
    assert se.consensus_score(["a", "a"]) == se.consensus_score(["a"])


# --------------------------------------------------------------------------- #
# credibility_prior
# --------------------------------------------------------------------------- #
def test_credibility_prior_known_vs_unknown():
    assert se.credibility_prior("reuters.com") > se.credibility_prior("randomblog.xyz")
    assert se.credibility_prior("randomblog.xyz") == se.DEFAULT_TRUST
    assert se.credibility_prior("https://www.reuters.com/world/x") == se.DOMAIN_TRUST["reuters.com"]


# --------------------------------------------------------------------------- #
# combine_score — weights + ordering
# --------------------------------------------------------------------------- #
def test_combine_score_weights_sum_to_one():
    assert abs(
        se.W_RELEVANCE + se.W_CREDIBILITY + se.W_FRESHNESS + se.W_CONSENSUS - 1.0
    ) < 1e-9


def test_combine_score_all_max_is_one_all_min_is_zero():
    assert se.combine_score(relevance=1, credibility=1, freshness=1, consensus=1) == pytest.approx(1.0)
    assert se.combine_score(relevance=0, credibility=0, freshness=0, consensus=0) == pytest.approx(0.0)


def test_combine_score_ordering_relevance_dominates_consensus():
    high_rel = se.combine_score(relevance=1, credibility=0.5, freshness=0.5, consensus=0)
    high_cons = se.combine_score(relevance=0, credibility=0.5, freshness=0.5, consensus=1)
    # relevance weight (0.35) > consensus weight (0.15) -> relevance wins
    assert high_rel > high_cons


# --------------------------------------------------------------------------- #
# select_candidates end-to-end (LLM judge stubbed -> heuristic-only path)
# --------------------------------------------------------------------------- #
def test_select_candidates_heuristic_only_path(monkeypatch):
    # Force the LLM judge to fail so we exercise the deterministic fallback.
    def boom(_cands):
        raise RuntimeError("no network in tests")

    monkeypatch.setattr(se, "llm_judge", boom)

    now = datetime.now(timezone.utc)
    recent = (now - timedelta(hours=1)).isoformat()
    cands = [
        {"url": "https://reuters.com/a", "title": "Reuters wire", "engines": ["bing", "google", "ddg"], "published": recent},
        {"url": "https://randomblog.xyz/b", "title": "Random blog", "engines": ["bing"], "published": recent},
        {"url": "https://www.wsj.com/c", "title": "Paywalled", "engines": ["bing"], "published": recent},
        {"url": "https://reuters.com/a/?utm_source=x", "title": "Reuters wire", "engines": ["yahoo"], "published": recent},
    ]
    out = se.select_candidates(cands, limit=10)

    urls = [c["url"] for c in out]
    # paywall dropped; reuters dedup'd to one
    assert not any("wsj.com" in u for u in urls)
    assert len(out) == 2
    # reuters (high trust + 4 engines after union) ranks above random blog
    assert se.registrable_domain(out[0]["url"]) == "reuters.com"
    # enrichment keys present
    for c in out:
        for k in ("credibility", "relevance", "freshness", "select_score"):
            assert k in c and isinstance(c[k], float)
    # all original keys preserved
    assert out[0]["title"] == "Reuters wire"


def test_select_candidates_respects_limit_and_sorts(monkeypatch):
    monkeypatch.setattr(se, "llm_judge", lambda _c: {})
    now = datetime.now(timezone.utc)
    recent = (now - timedelta(hours=1)).isoformat()
    cands = [
        {"url": f"https://reuters.com/{i}", "title": f"Story {i}", "engines": ["bing"], "published": recent}
        for i in range(5)
    ]
    out = se.select_candidates(cands, limit=2)
    assert len(out) == 2
    scores = [c["select_score"] for c in out]
    assert scores == sorted(scores, reverse=True)


def test_select_candidates_empty():
    assert se.select_candidates([], limit=5) == []
