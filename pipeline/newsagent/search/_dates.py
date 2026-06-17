"""Date parsing helper: parse ISO-8601 / RFC822 into aware UTC datetimes.

Mirrors the crawler's ``_parse_datetime`` so search-origin docs get the same
timestamp handling. Kept tiny and pure so it can be unit-tested without network.
"""

from __future__ import annotations

from datetime import datetime, timezone


def parse_datetime(value: str | None) -> datetime | None:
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
