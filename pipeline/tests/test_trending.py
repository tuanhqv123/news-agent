"""Pure unit tests for trending discovery (no network / DB / LLM).

Covers ``_domain`` normalization and the feed/JSON parsers against small
inline fixtures matching the real Google Trends RSS, Google News RSS and
GDELT DOC API response shapes.
"""

from __future__ import annotations

from newsagent.trending.trending import (
    _domain,
    _parse_gdelt_json,
    _parse_google_news_feed,
    _parse_trends_feed,
)

# --------------------------------------------------------------------------- #
# _domain
# --------------------------------------------------------------------------- #


def test_domain_strips_scheme_and_www():
    assert _domain("https://www.reuters.com/world/article") == "reuters.com"
    assert _domain("http://example.com/x") == "example.com"


def test_domain_strips_port_and_userinfo_and_lowercases():
    assert _domain("https://User@Sub.Example.COM:8443/path") == "sub.example.com"


def test_domain_handles_bare_host():
    # GDELT's "domain" field is a bare hostname, not a full URL.
    assert _domain("www.bbc.co.uk") == "bbc.co.uk"
    assert _domain("nytimes.com") == "nytimes.com"


def test_domain_empty():
    assert _domain("") == ""


# --------------------------------------------------------------------------- #
# Google Trends RSS parsing
# --------------------------------------------------------------------------- #

_TRENDS_RSS = """<?xml version="1.0" encoding="UTF-8"?>
<rss version="2.0">
  <channel>
    <title>Daily Search Trends</title>
    <item>
      <title>Lakers vs Celtics</title>
      <ht:approx_traffic xmlns:ht="x">200000+</ht:approx_traffic>
    </item>
    <item>
      <title>New iPhone launch</title>
    </item>
    <item>
      <title>  </title>
    </item>
  </channel>
</rss>
"""


def test_parse_trends_feed_extracts_item_titles():
    terms = _parse_trends_feed(_TRENDS_RSS)
    assert terms == ["Lakers vs Celtics", "New iPhone launch"]


# --------------------------------------------------------------------------- #
# Google News RSS parsing
# --------------------------------------------------------------------------- #

_GOOGLE_NEWS_RSS = """<?xml version="1.0" encoding="UTF-8"?>
<rss version="2.0">
  <channel>
    <title>Top stories - Google News</title>
    <item>
      <title>Markets rally on rate news</title>
      <link>https://news.google.com/rss/articles/CBxyz?oc=5</link>
      <pubDate>Mon, 16 Jun 2025 12:00:00 GMT</pubDate>
      <description>Stocks climbed today.</description>
      <source url="https://www.reuters.com">Reuters</source>
    </item>
    <item>
      <title>No link here</title>
    </item>
  </channel>
</rss>
"""


def test_parse_google_news_feed_shape():
    cands = _parse_google_news_feed(_GOOGLE_NEWS_RSS)
    assert len(cands) == 1  # entry without a link is dropped
    c = cands[0]
    assert c["url"] == "https://news.google.com/rss/articles/CBxyz?oc=5"
    assert c["title"] == "Markets rally on rate news"
    assert c["engines"] == ["google-news"]
    assert c["domain"] == "news.google.com"  # redirect host, kept per contract
    assert c["content"] == "Stocks climbed today."
    assert c["published"] == "2025-06-16T12:00:00+00:00"
    # Full Candidate shape present.
    assert set(c.keys()) == {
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
    assert c["score"] is None
    assert c["category"] is None


# --------------------------------------------------------------------------- #
# GDELT DOC API JSON parsing
# --------------------------------------------------------------------------- #

_GDELT_JSON = """
{
  "articles": [
    {
      "url": "https://www.bbc.com/news/world-123",
      "title": "Breaking world event",
      "seendate": "20250616T093000Z",
      "domain": "bbc.com",
      "socialimage": "https://ichef.bbci.co.uk/x.jpg",
      "language": "English"
    },
    {
      "url": "",
      "title": "no url -> dropped"
    }
  ]
}
"""


def test_parse_gdelt_json_shape():
    cands = _parse_gdelt_json(_GDELT_JSON)
    assert len(cands) == 1  # entry without a url is dropped
    c = cands[0]
    assert c["url"] == "https://www.bbc.com/news/world-123"
    assert c["title"] == "Breaking world event"
    assert c["engines"] == ["gdelt"]
    assert c["domain"] == "bbc.com"
    assert c["thumbnail"] == "https://ichef.bbci.co.uk/x.jpg"
    assert c["published"] == "2025-06-16T09:30:00+00:00"
    assert c["score"] is None


def test_parse_gdelt_json_handles_html_error_page():
    # GDELT sometimes returns an HTML error page instead of JSON.
    assert _parse_gdelt_json("<html><body>rate limited</body></html>") == []
    assert _parse_gdelt_json("") == []
    assert _parse_gdelt_json("not json") == []


def test_parse_gdelt_json_handles_missing_articles_key():
    assert _parse_gdelt_json('{"status": "ok"}') == []
