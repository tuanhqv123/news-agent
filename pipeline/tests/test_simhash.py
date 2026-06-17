"""Pure unit tests for the SimHash helpers (no network / DB)."""

from __future__ import annotations

from newsagent.cluster.simhash import compute_simhash, hamming_distance


def test_empty_text_hashes_to_zero():
    assert compute_simhash("") == 0
    assert compute_simhash("   ") == 0


def test_identical_text_has_zero_distance():
    a = compute_simhash("Anthropic sends staff to Washington for AI talks")
    b = compute_simhash("Anthropic sends staff to Washington for AI talks")
    assert a == b
    assert hamming_distance(a, b) == 0


def test_near_duplicate_distance_smaller_than_unrelated():
    # SimHash discriminates better on realistic title+lead length text. The
    # invariant that matters: a near-duplicate is much closer than an unrelated
    # document.
    base = (
        "Chinese AI stocks surge after a sweeping export ban reshuffles the "
        "global semiconductor market and forces chipmakers to rethink supply chains"
    )
    near = (
        "Chinese AI stocks surge as a sweeping export ban reshuffles the global "
        "semiconductor market, forcing chipmakers to rethink their supply chains"
    )
    unrelated = (
        "A newly launched space telescope captures the deepest and most detailed "
        "image yet of the early universe, astronomers announced on Tuesday"
    )
    a, b, c = compute_simhash(base), compute_simhash(near), compute_simhash(unrelated)
    near_dist = hamming_distance(a, b)
    unrelated_dist = hamming_distance(a, c)
    # The core invariant: a near-duplicate is markedly closer than an unrelated
    # document, with a clear separating margin.
    assert near_dist < unrelated_dist
    assert unrelated_dist - near_dist >= 5
    assert near_dist <= 12


def test_unrelated_text_has_large_distance():
    a = compute_simhash(
        "Local football club wins the regional championship final in dramatic "
        "fashion after a last-minute goal seals the title for the home side"
    )
    b = compute_simhash(
        "A new space telescope captures the deepest image yet of the early "
        "universe, revealing thousands of previously unseen distant galaxies"
    )
    assert hamming_distance(a, b) > 8


def test_hamming_is_symmetric_and_bounded():
    a = compute_simhash("alpha beta gamma delta epsilon zeta eta theta")
    b = compute_simhash("completely different words here entirely unrelated phrasing now")
    assert hamming_distance(a, b) == hamming_distance(b, a)
    assert 0 <= hamming_distance(a, b) <= 64
