"""Known-answer tests for the citation-faithfulness metrics module.

Every expected value below is computed by hand in the test's docstring or
comments, independently of the implementation, so a wrong implementation
cannot agree with its own tests by construction.
"""

import pytest

from citation_faithfulness.metrics import (
    citation_precision,
    claim_support_recall,
    detection_rate,
    false_alarm_rate,
    support_f1,
    wilson_interval,
)


def test_worked_example_precision_recall_f1() -> None:
    """Hand-worked example (SPEC section 8 definitions).

    12 claim-citation pairs, 9 supported -> precision 9/12 = 0.75.
    8 claims, 5 supported by their citation sets -> recall 5/8 = 0.625.
    F1 = 2 * 0.75 * 0.625 / (0.75 + 0.625) = 0.9375 / 1.375 = 0.681818...
    """
    pairs = [True] * 9 + [False] * 3
    claims = [True, True, False, True, False, True, True, False]
    assert citation_precision(pairs) == pytest.approx(0.75)
    assert claim_support_recall(claims) == pytest.approx(0.625)
    assert support_f1(0.75, 0.625) == pytest.approx(0.6818181818)


def test_perfect_and_zero_scores() -> None:
    assert citation_precision([True, True, True]) == 1.0
    assert claim_support_recall([False, False]) == 0.0
    assert support_f1(1.0, 1.0) == 1.0
    assert support_f1(0.0, 0.0) == 0.0


def test_detection_and_false_alarm_rates() -> None:
    """10 planted traps, 7 detected -> 0.7; 20 clean items, 2 flagged -> 0.1."""
    detected = [True] * 7 + [False] * 3
    flagged_clean = [True] * 2 + [False] * 18
    assert detection_rate(detected) == pytest.approx(0.7)
    assert false_alarm_rate(flagged_clean) == pytest.approx(0.1)


def test_empty_inputs_raise() -> None:
    """A rate over no items is undefined; it must raise, never return 0."""
    with pytest.raises(ValueError):
        citation_precision([])
    with pytest.raises(ValueError):
        claim_support_recall([])
    with pytest.raises(ValueError):
        detection_rate([])
    with pytest.raises(ValueError):
        false_alarm_rate([])


def test_wilson_interval_cross_check() -> None:
    """Cross-check against the program's published worked examples.

    30/40 -> [0.598, 0.858] and 0/8 -> [0.000, 0.324]: the intervals
    Project 06's paper reports for its 30/40 success rate and its 0/8
    unanswerable stratum, recomputed here from first principles.
    """
    low, high = wilson_interval(30, 40)
    assert low == pytest.approx(0.598, abs=1e-3)
    assert high == pytest.approx(0.858, abs=1e-3)
    low, high = wilson_interval(0, 8)
    assert low == pytest.approx(0.0, abs=1e-3)
    assert high == pytest.approx(0.324, abs=1e-3)


def test_wilson_interval_boundaries_and_validation() -> None:
    low, high = wilson_interval(40, 40)
    assert high == pytest.approx(1.0)
    assert 0.0 <= low < high
    with pytest.raises(ValueError):
        wilson_interval(1, 0)
    with pytest.raises(ValueError):
        wilson_interval(5, 4)
    with pytest.raises(ValueError):
        wilson_interval(-1, 4)
