"""64-bit SimHash + Hamming distance helpers (pure, dependency-free).

Used to bucket near-duplicate documents by their (title + lead) text. Kept in
its own module so both the crawler and the clusterer can import it without a
circular dependency.
"""

from __future__ import annotations

import hashlib
import re

_BITS = 64
_MASK = (1 << _BITS) - 1
_TOKEN_RE = re.compile(r"[a-z0-9]+")


def _tokens(text: str) -> list[str]:
    return _TOKEN_RE.findall((text or "").lower())


def _hash_token(token: str) -> int:
    digest = hashlib.blake2b(token.encode("utf-8"), digest_size=8).digest()
    return int.from_bytes(digest, "big") & _MASK


def compute_simhash(text: str) -> int:
    """Return a 64-bit SimHash of ``text``.

    Empty / token-less text hashes to 0. Uses term-frequency weighting so the
    common newsworthy words dominate the fingerprint.
    """
    tokens = _tokens(text)
    if not tokens:
        return 0

    vector = [0] * _BITS
    for token in tokens:
        h = _hash_token(token)
        for i in range(_BITS):
            if (h >> i) & 1:
                vector[i] += 1
            else:
                vector[i] -= 1

    fingerprint = 0
    for i in range(_BITS):
        if vector[i] > 0:
            fingerprint |= 1 << i
    return _to_signed64(fingerprint)


def _to_signed64(value: int) -> int:
    """Map an unsigned 64-bit fingerprint into the signed range.

    The DB column is a signed ``BIGINT`` (max 2**63-1), but a raw SimHash is an
    unsigned 64-bit value that can exceed it. Two's-complement folding preserves
    the exact bit pattern, so XOR-based :func:`hamming_distance` is unaffected.
    """
    value &= _MASK
    return value - (1 << _BITS) if value >> (_BITS - 1) else value


def hamming_distance(a: int, b: int) -> int:
    """Number of differing bits between two 64-bit fingerprints."""
    return ((a ^ b) & _MASK).bit_count()
