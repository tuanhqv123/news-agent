"""Pure, dependency-light helpers used by the API serializers.

Kept free of SQLAlchemy / FastAPI imports so they are trivially unit-testable.
"""

from __future__ import annotations

from urllib.parse import urlparse


def domain_from_url(url: str | None) -> str | None:
    """Extract the bare registered-ish domain (host without leading ``www.``).

    Returns ``None`` for empty / unparseable input.
    """
    if not url:
        return None
    candidate = url.strip()
    if not candidate:
        return None
    # urlparse needs a scheme to populate netloc; add one if missing.
    if "://" not in candidate:
        candidate = "//" + candidate
    netloc = urlparse(candidate).netloc or urlparse(candidate).path
    # Drop any userinfo@ and :port
    netloc = netloc.split("@")[-1].split(":")[0].strip().lower()
    if not netloc:
        return None
    if netloc.startswith("www."):
        netloc = netloc[4:]
    return netloc or None


def favicon_for(favicon_url: str | None, domain: str | None) -> str | None:
    """Return the stored favicon, else derive a Google s2 favicon from domain."""
    if favicon_url:
        return favicon_url
    if domain:
        return f"https://www.google.com/s2/favicons?domain={domain}&sz=64"
    return None
