"""Pure unit tests for lexical candidate grouping (sklearn only, no DB/LLM)."""

from __future__ import annotations

from newsagent.cluster.grouping import group_documents
from newsagent.cluster.simhash import compute_simhash


def _doc(doc_id: int, text: str) -> dict:
    return {"id": doc_id, "simhash": compute_simhash(text), "text": text}


def _group_containing(groups, doc_id):
    for g in groups:
        if doc_id in g:
            return g
    raise AssertionError(f"{doc_id} not found in any group")


def test_near_identical_titles_group_together():
    docs = [
        _doc(1, "Chinese AI stocks surge as export ban reshuffles global AI markets"),
        _doc(2, "Chinese AI stocks surge after export ban reshuffles global AI market"),
        _doc(3, "Local high school basketball team wins state championship tonight"),
    ]
    groups = group_documents(docs, max_hamming=8, min_cosine=0.45)

    g1 = _group_containing(groups, 1)
    assert 2 in g1, "near-identical AI-stock headlines should be grouped"
    g3 = _group_containing(groups, 3)
    assert g3 == [3], "the unrelated sports headline must stay separate"


def test_unrelated_docs_each_form_singletons():
    docs = [
        _doc(1, "New telescope captures the deepest image of the early universe"),
        _doc(2, "Central bank raises interest rates to curb persistent inflation"),
        _doc(3, "Pop star announces surprise world tour across forty cities"),
    ]
    groups = group_documents(docs, max_hamming=8, min_cosine=0.45)
    assert sorted(groups) == [[1], [2], [3]]


def test_every_doc_appears_exactly_once():
    docs = [
        _doc(1, "Anthropic sends staff to Washington for AI policy talks"),
        _doc(2, "Anthropic dispatches staff to Washington for AI policy discussions"),
        _doc(3, "Tennis champion announces retirement after grand slam victory"),
        _doc(4, "Quarterly earnings beat expectations as cloud revenue climbs"),
    ]
    groups = group_documents(docs, max_hamming=8, min_cosine=0.45)
    flat = sorted(i for g in groups for i in g)
    assert flat == [1, 2, 3, 4]
    assert 2 in _group_containing(groups, 1)


def test_empty_input_returns_empty():
    assert group_documents([], max_hamming=8, min_cosine=0.45) == []
