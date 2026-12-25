"""Support metrics for scoring cited answers against deterministic truth.

Pure-stdlib implementations of the statistics SPEC section 8 requires:
citation precision at the claim-citation pair level, claim support recall,
their F1, trap/probe detection rates, and Wilson score intervals. Every
function is a pure function of aligned boolean sequences or counts, so any
number the study reports can be recomputed from the saved run JSONL by
anyone, with no third-party dependency and no model anywhere in the loop.
"""

from __future__ import annotations

import math
from collections.abc import Sequence


def _rate(flags: Sequence[bool], name: str) -> float:
    """Return the fraction of True flags, or raise on empty input.

    Args:
        flags: Per-item boolean outcomes.
        name: Metric name, used in the error message.

    Returns:
        The fraction of items that are True, in [0, 1].

    Raises:
        ValueError: If the sequence is empty; a rate over no items is
            undefined, and returning 0.0 would silently fabricate a score.
    """
    if len(flags) == 0:
        raise ValueError(f"{name} is undefined for empty inputs")
    return sum(1 for flag in flags if flag) / len(flags)


def citation_precision(pair_supported: Sequence[bool]) -> float:
    """Return the fraction of claim-citation pairs that support their claim.

    The pair is the unit: one flag per (claim, cited passage) pair, True
    iff the passage's fact set contains the claim's triple (SPEC section
    8). Contradicting and merely non-supporting pairs both count False
    here; the failure split between them is reported separately from the
    label counts, never merged into this number's definition.

    Args:
        pair_supported: One flag per claim-citation pair.

    Returns:
        Supported pairs / all pairs, in [0, 1].
    """
    return _rate(pair_supported, "citation precision")


def claim_support_recall(claim_supported: Sequence[bool]) -> float:
    """Return the fraction of claims fully supported by their citations.

    One flag per claim, True iff at least one of the claim's cited
    passages contains the claim's triple (SPEC section 8). The
    unsupported-claim rate reported alongside is 1 minus this value.

    Args:
        claim_supported: One flag per claim.

    Returns:
        Supported claims / all claims, in [0, 1].
    """
    return _rate(claim_supported, "claim support recall")


def support_f1(precision: float, recall: float) -> float:
    """Return the harmonic mean of citation precision and support recall.

    Args:
        precision: Citation precision in [0, 1].
        recall: Claim support recall in [0, 1].

    Returns:
        The F1 score; 0.0 when both inputs are 0 (the harmonic mean's
        limit), rather than a division error.
    """
    if precision + recall == 0.0:
        return 0.0
    return 2 * precision * recall / (precision + recall)


def detection_rate(detected: Sequence[bool]) -> float:
    """Return the fraction of planted traps a checker detected.

    One flag per planted trap (an unsupported claim, a swapped citation,
    a contradiction), True iff the checker flagged it. Used for the
    probe strata of SPEC section 6; the flags' labels are known by
    construction, never judged.

    Args:
        detected: One flag per planted trap.

    Returns:
        Detected traps / all planted traps, in [0, 1].
    """
    return _rate(detected, "detection rate")


def false_alarm_rate(flagged_clean: Sequence[bool]) -> float:
    """Return the fraction of clean items a checker incorrectly flagged.

    One flag per item whose sealed label is clean (supporting pair, no
    trap), True iff the checker flagged it anyway. Reported next to
    detection_rate so a checker that flags everything cannot look good.

    Args:
        flagged_clean: One flag per clean item.

    Returns:
        Flagged clean items / all clean items, in [0, 1].
    """
    return _rate(flagged_clean, "false alarm rate")


def wilson_interval(successes: int, n: int, z: float = 1.96) -> tuple[float, float]:
    """Return the Wilson score interval for a binomial proportion.

    The program's standard interval for every reported proportion
    (SPEC section 8): it behaves at small n and at the boundaries,
    where the normal approximation does not.

    Args:
        successes: Number of successes, 0 <= successes <= n.
        n: Number of trials, n >= 1.
        z: Standard-normal quantile; 1.96 for a 95% interval.

    Returns:
        The (lower, upper) interval bounds, clamped to [0, 1].

    Raises:
        ValueError: If n < 1 or successes is outside [0, n].
    """
    if n < 1:
        raise ValueError(f"wilson interval needs n >= 1, got {n}")
    if not 0 <= successes <= n:
        raise ValueError(f"successes {successes} outside [0, {n}]")
    p = successes / n
    z2 = z * z
    denominator = 1 + z2 / n
    centre = (p + z2 / (2 * n)) / denominator
    margin = z * math.sqrt(p * (1 - p) / n + z2 / (4 * n * n)) / denominator
    return (max(0.0, centre - margin), min(1.0, centre + margin))
