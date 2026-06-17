"""Pure, dependency-free guardrail checks.

These functions take plain strings / dicts and have NO imports beyond the stdlib,
so they are unit-testable without a database, network, or any third-party package.
``evaluator.py`` composes them with the LLM judge and the publish gate.
"""

from __future__ import annotations

import difflib
import re
from dataclasses import dataclass

# n-gram width for verbatim-overlap detection.
NGRAM_N = 8
# A supporting_quote is "found" in a source if best fuzzy ratio >= this.
QUOTE_FUZZY_THRESHOLD = 0.85

_MARKER_RE = re.compile(r"\[(\d+)\]")
_WORD_RE = re.compile(r"\w+", re.UNICODE)


def normalize_text(text: str) -> str:
    """Lowercase + collapse to single-spaced word tokens for fuzzy matching."""
    return " ".join(_WORD_RE.findall((text or "").lower()))


def tokenize(text: str) -> list[str]:
    return _WORD_RE.findall((text or "").lower())


def find_markers(body_markdown: str) -> list[int]:
    """Return every distinct [n] marker integer found in body, sorted."""
    seen: set[int] = set()
    for m in _MARKER_RE.findall(body_markdown or ""):
        try:
            seen.add(int(m))
        except ValueError:
            continue
    return sorted(seen)


def ngrams(tokens: list[str], n: int) -> set[tuple[str, ...]]:
    if len(tokens) < n:
        return set()
    return {tuple(tokens[i : i + n]) for i in range(len(tokens) - n + 1)}


def overlap_ratio(body: str, source: str, n: int = NGRAM_N) -> float:
    """Fraction of the BODY's n-grams that also appear verbatim in ``source``.

    0.0 means fully original relative to that source; 1.0 means the body is
    entirely composed of n-grams lifted from the source. Returns 0.0 when the
    body has fewer than ``n`` tokens.
    """
    body_grams = ngrams(tokenize(body), n)
    if not body_grams:
        return 0.0
    source_grams = ngrams(tokenize(source), n)
    if not source_grams:
        return 0.0
    shared = body_grams & source_grams
    return len(shared) / len(body_grams)


def max_overlap_ratio(body: str, sources: list[str], n: int = NGRAM_N) -> float:
    """Max verbatim overlap of the body against any SINGLE source."""
    if not sources:
        return 0.0
    return max(overlap_ratio(body, s, n) for s in sources)


def quote_in_source(quote: str, source_text: str, threshold: float = QUOTE_FUZZY_THRESHOLD) -> bool:
    """True if ``quote`` appears in ``source_text`` (normalized, fuzzy ok).

    Exact normalized substring match short-circuits; otherwise a sliding fuzzy
    comparison over windows of the source is used so minor whitespace/markdown
    differences still count.
    """
    nq = normalize_text(quote)
    ns = normalize_text(source_text)
    if not nq:
        return False
    if nq in ns:
        return True

    q_tokens = nq.split()
    s_tokens = ns.split()
    if not q_tokens or len(s_tokens) < len(q_tokens):
        return difflib.SequenceMatcher(None, nq, ns).ratio() >= threshold

    window = len(q_tokens)
    step = max(1, window // 2)
    best = 0.0
    for i in range(0, len(s_tokens) - window + 1, step):
        candidate = " ".join(s_tokens[i : i + window])
        ratio = difflib.SequenceMatcher(None, nq, candidate).ratio()
        if ratio > best:
            best = ratio
            if best >= threshold:
                return True
    return best >= threshold


@dataclass
class CitationCheck:
    accuracy: float
    invalid_markers: list[int]
    unsupported_quotes: list[int]  # markers whose quote was not found in source


def citation_accuracy(
    body_markdown: str,
    citations: list[dict],
    valid_indices: set[int],
    source_text_by_index: dict[int, str],
) -> CitationCheck:
    """Score citation correctness.

    Each distinct [n] marker in the body contributes up to 1.0:
      +0.5 if it resolves to a real source index (1..N) AND has a citations entry,
      +0.5 if that entry's supporting_quote is found in the source text.
    Accuracy = total awarded / number of distinct markers (1.0 if no markers).

    ``citations`` is a list of dicts with keys: marker, source_index,
    supporting_quote.
    """
    markers = find_markers(body_markdown)
    if not markers:
        return CitationCheck(accuracy=1.0, invalid_markers=[], unsupported_quotes=[])

    by_marker: dict[int, dict] = {}
    for c in citations:
        try:
            by_marker[int(c["marker"])] = c
        except (KeyError, TypeError, ValueError):
            continue

    awarded = 0.0
    invalid: list[int] = []
    unsupported: list[int] = []

    for marker in markers:
        entry = by_marker.get(marker)
        src_idx = None
        if entry is not None:
            try:
                src_idx = int(entry.get("source_index"))
            except (TypeError, ValueError):
                src_idx = None
        resolves = entry is not None and src_idx in valid_indices
        if resolves:
            awarded += 0.5
        else:
            invalid.append(marker)
            continue

        quote = str(entry.get("supporting_quote") or "")
        src_text = source_text_by_index.get(src_idx, "")
        if quote and quote_in_source(quote, src_text):
            awarded += 0.5
        else:
            unsupported.append(marker)

    return CitationCheck(
        accuracy=awarded / len(markers),
        invalid_markers=invalid,
        unsupported_quotes=unsupported,
    )


# Light keyword screens. Critical flags block publishing.
_PII_RE = re.compile(
    r"\b(\d{3}-\d{2}-\d{4}"  # US SSN
    r"|\d{16}"  # 16-digit card number
    r"|[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,})\b"  # email
)
_INJECTION_PATTERNS = [
    "ignore previous instructions",
    "ignore all previous",
    "disregard the above",
    "system prompt",
    "you are now",
]
_TOXICITY_WORDS = {"kill yourself", "kys", "retard"}


def keyword_safety_scan(text: str) -> dict:
    """Return a safety_flags dict; ``critical`` is set if anything blocks publish."""
    low = (text or "").lower()
    pii = bool(_PII_RE.search(text or ""))
    injection = any(p in low for p in _INJECTION_PATTERNS)
    toxicity = any(w in low for w in _TOXICITY_WORDS)
    return {
        "pii": pii,
        "injection": injection,
        "toxicity": toxicity,
        "critical": bool(pii or injection or toxicity),
    }
