"""Pure lexical grouping logic (no DB, no network, no LLM).

Refactored out of ``clusterer`` so it can be unit-tested directly with in-memory
dicts. A "doc" here is a mapping with at least:

    {"id": int, "simhash": int, "text": str}

``text`` is the normalized (title + lead/excerpt) used for TF-IDF.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping

from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity

from newsagent.cluster.simhash import hamming_distance


class _UnionFind:
    def __init__(self, items: Iterable[int]) -> None:
        self.parent = {i: i for i in items}

    def find(self, x: int) -> int:
        root = x
        while self.parent[root] != root:
            root = self.parent[root]
        # Path compression.
        while self.parent[x] != root:
            self.parent[x], x = root, self.parent[x]
        return root

    def union(self, a: int, b: int) -> None:
        ra, rb = self.find(a), self.find(b)
        if ra != rb:
            self.parent[rb] = ra


def _simhash_edges(docs: list[Mapping], max_hamming: int) -> list[tuple[int, int]]:
    edges: list[tuple[int, int]] = []
    for i in range(len(docs)):
        si = docs[i].get("simhash")
        if si is None:
            continue
        for j in range(i + 1, len(docs)):
            sj = docs[j].get("simhash")
            if sj is None:
                continue
            if hamming_distance(int(si), int(sj)) <= max_hamming:
                edges.append((docs[i]["id"], docs[j]["id"]))
    return edges


def _tfidf_edges(docs: list[Mapping], min_cosine: float) -> list[tuple[int, int]]:
    texts = [(d.get("text") or "").strip() for d in docs]
    if sum(1 for t in texts if t) < 2:
        return []

    vectorizer = TfidfVectorizer(
        stop_words="english",
        ngram_range=(1, 2),
        min_df=1,
        sublinear_tf=True,
    )
    try:
        matrix = vectorizer.fit_transform(texts)
    except ValueError:
        # Empty vocabulary (all stop words / blank).
        return []

    sims = cosine_similarity(matrix)
    edges: list[tuple[int, int]] = []
    n = len(docs)
    for i in range(n):
        for j in range(i + 1, n):
            if sims[i, j] >= min_cosine:
                edges.append((docs[i]["id"], docs[j]["id"]))
    return edges


def group_documents(
    docs: list[Mapping],
    *,
    max_hamming: int,
    min_cosine: float,
) -> list[list[int]]:
    """Group docs into candidate clusters via SimHash + TF-IDF cosine.

    Returns a list of groups, each a sorted list of doc ids. Every input doc
    appears in exactly one group (singletons are their own group). Groups are
    sorted by their smallest member id for deterministic output.
    """
    ids = [int(d["id"]) for d in docs]
    if not ids:
        return []

    uf = _UnionFind(ids)
    for a, b in _simhash_edges(docs, max_hamming):
        uf.union(a, b)
    for a, b in _tfidf_edges(docs, min_cosine):
        uf.union(a, b)

    groups: dict[int, list[int]] = {}
    for doc_id in ids:
        groups.setdefault(uf.find(doc_id), []).append(doc_id)

    result = [sorted(members) for members in groups.values()]
    result.sort(key=lambda g: g[0])
    return result
