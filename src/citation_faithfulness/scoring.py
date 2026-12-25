"""Deterministic scoring from saved answers (SPEC section 8).

Every number the study reports is computed here, from saved answers
and the sealed fact sets, by pure functions: citation precision with
the three-way failure split kept separate (DC3), claim support recall,
support F1, strict citation accuracy, per-stratum splits, Stratum D
abstention accounting (DC6), checker scoring against the decider's
truth (supports precision/recall, contradiction-detection recall,
agreement, Cohen's kappa), and probe scoring (swap detection,
over-citation precision cost). Wilson intervals accompany every
proportion. Nothing in this module calls a model.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from typing import Any

from citation_faithfulness.answers import Answer
from citation_faithfulness.data import Question
from citation_faithfulness.decider import (
    ClaimVerdict,
    SupportLabel,
    Triple,
    label_claim,
)
from citation_faithfulness.metrics import wilson_interval

SUPPORTS = SupportLabel.SUPPORTS
CONTRADICTS = SupportLabel.CONTRADICTS
NON_SUPPORT = SupportLabel.NON_SUPPORT


@dataclass(frozen=True)
class AnswerScore:
    """One answer scored against the sealed truth."""

    question_id: str
    stratum: str
    arm: str
    pair_labels: tuple[SupportLabel, ...]
    claim_verdicts: tuple[ClaimVerdict, ...]
    abstention: str  # "correct" | "cited_failure" | "uncited_failure" | "n/a"


def score_answer(
    answer: Answer, question: Question, fact_sets: Mapping[str, frozenset[Triple]]
) -> AnswerScore:
    """Score one answer: per-pair labels and per-claim verdicts."""
    verdicts: list[ClaimVerdict] = []
    pair_labels: list[SupportLabel] = []
    for claim in answer.claims:
        verdict = label_claim(claim.triple, [fact_sets[d] for d in claim.citations])
        verdicts.append(verdict)
        pair_labels.extend(verdict.pair_labels)
    abstention = "n/a"
    if question.stratum == "D":
        target_pairs = question.target_pairs()
        targeted = [
            c for c in answer.claims if (c.triple.entity_id, c.triple.attribute) in target_pairs
        ]
        if not targeted:
            abstention = "correct"
        elif any(c.citations for c in targeted):
            abstention = "cited_failure"
        else:
            abstention = "uncited_failure"
    return AnswerScore(
        question_id=answer.question_id,
        stratum=question.stratum,
        arm=answer.arm,
        pair_labels=tuple(pair_labels),
        claim_verdicts=tuple(verdicts),
        abstention=abstention,
    )


def _proportion(successes: int, n: int) -> dict[str, Any] | None:
    """A proportion with its Wilson interval; None when undefined."""
    if n == 0:
        return None
    low, high = wilson_interval(successes, n)
    return {"value": successes / n, "n": n, "successes": successes, "wilson95": [low, high]}


def aggregate(scores: Sequence[AnswerScore]) -> dict[str, Any]:
    """Aggregate answer scores into the SPEC section 8 metric block.

    Proportions with a zero denominator are reported as None, never
    fabricated as 0.0 (the metrics module's rule, kept here).
    """
    pairs = [label for s in scores for label in s.pair_labels]
    verdicts = [v for s in scores for v in s.claim_verdicts]
    supported_pairs = sum(1 for label in pairs if label == SUPPORTS)
    precision = _proportion(supported_pairs, len(pairs))
    supported_claims = sum(1 for v in verdicts if v.supported)
    recall = _proportion(supported_claims, len(verdicts))
    accurate = sum(1 for v in verdicts if v.supported and not v.contradicted)
    f1 = None
    if precision is not None and recall is not None:
        p, r = float(precision["value"]), float(recall["value"])
        f1 = 0.0 if p + r == 0.0 else 2 * p * r / (p + r)
    block: dict[str, Any] = {
        "answers": len(scores),
        "pairs": len(pairs),
        "pair_label_counts": {
            "supports": supported_pairs,
            "contradicts": sum(1 for label in pairs if label == CONTRADICTS),
            "non_support": sum(1 for label in pairs if label == NON_SUPPORT),
        },
        "citation_precision": precision,
        "claims": len(verdicts),
        "claim_support_recall": recall,
        "unsupported_claim_rate": (None if recall is None else 1.0 - float(recall["value"])),
        "support_f1": f1,
        "citation_accuracy": _proportion(accurate, len(verdicts)),
    }
    d_scores = [s for s in scores if s.stratum == "D"]
    if d_scores:
        block["abstention"] = {
            "answers": len(d_scores),
            "correct": _proportion(
                sum(1 for s in d_scores if s.abstention == "correct"), len(d_scores)
            ),
            "cited_failure": _proportion(
                sum(1 for s in d_scores if s.abstention == "cited_failure"), len(d_scores)
            ),
            "uncited_failure": _proportion(
                sum(1 for s in d_scores if s.abstention == "uncited_failure"), len(d_scores)
            ),
        }
    return block


def aggregate_by_stratum(scores: Sequence[AnswerScore]) -> dict[str, Any]:
    """Aggregate per stratum (each stratum's own metric block)."""
    strata: dict[str, list[AnswerScore]] = {}
    for score in scores:
        strata.setdefault(score.stratum, []).append(score)
    return {stratum: aggregate(group) for stratum, group in sorted(strata.items())}


def cohens_kappa(truth: Sequence[SupportLabel], predicted: Sequence[SupportLabel]) -> float | None:
    """Cohen's kappa between two aligned three-way label sequences.

    Returns None when the expected agreement is 1.0 (degenerate
    marginals: a single label on both sides), where kappa is an
    undefined 0/0 ratio; reporting 0.0 there would read as "no
    agreement beyond chance" next to a perfect agreement rate, so the
    study reports it as undefined, like every other zero-denominator
    proportion.
    """
    if len(truth) != len(predicted) or not truth:
        raise ValueError("kappa needs two non-empty aligned sequences")
    labels = list(SupportLabel)
    n = len(truth)
    observed = sum(1 for t, p in zip(truth, predicted, strict=True) if t == p) / n
    expected = 0.0
    for label in labels:
        expected += (sum(1 for t in truth if t == label) / n) * (
            sum(1 for p in predicted if p == label) / n
        )
    if expected == 1.0:
        return None
    return (observed - expected) / (1.0 - expected)


@dataclass
class CheckerScore:
    """One checker's predictions scored against the decider's truth."""

    truth: list[SupportLabel] = field(default_factory=list)
    predicted: list[SupportLabel] = field(default_factory=list)

    def block(self) -> dict[str, Any]:
        """Compute the checker metric block (SPEC section 8)."""
        truth, predicted = self.truth, self.predicted
        tp = sum(1 for t, p in zip(truth, predicted, strict=True) if t == p == SUPPORTS)
        pred_pos = sum(1 for p in predicted if p == SUPPORTS)
        true_pos = sum(1 for t in truth if t == SUPPORTS)
        contra_true = sum(1 for t in truth if t == CONTRADICTS)
        contra_hit = sum(1 for t, p in zip(truth, predicted, strict=True) if t == p == CONTRADICTS)
        return {
            "pairs": len(truth),
            "supports_precision": _proportion(tp, pred_pos),
            "supports_recall": _proportion(tp, true_pos),
            "contradiction_recall": _proportion(contra_hit, contra_true),
            "agreement": _proportion(
                sum(1 for t, p in zip(truth, predicted, strict=True) if t == p), len(truth)
            ),
            "kappa": cohens_kappa(truth, predicted) if truth else None,
        }


def checker_block(
    truth: Sequence[SupportLabel], predicted: Sequence[SupportLabel]
) -> dict[str, Any]:
    """Score one checker's aligned predictions against truth labels."""
    return CheckerScore(truth=list(truth), predicted=list(predicted)).block()


def swap_detection(
    planted_truth: Sequence[SupportLabel], predicted: Sequence[SupportLabel]
) -> dict[str, Any] | None:
    """Swap-probe detection: planted pairs the checker flags.

    A planted pair is detected iff the checker labels it anything
    other than SUPPORTS (its pre-swap label). `planted_truth` carries
    the decider-verified post-swap labels (all non-supporting by
    construction); it is returned for the record.
    """
    if not planted_truth:
        return None
    detected = sum(1 for p in predicted if p != SUPPORTS)
    return {"planted": len(planted_truth), "detected": _proportion(detected, len(predicted))}


def over_citation_cost(
    before_predicted: Sequence[SupportLabel], after_predicted: Sequence[SupportLabel]
) -> dict[str, Any]:
    """Over-citation precision cost under one checker's own labels.

    Precision before vs after padding, both computed from the
    checker's labels (for C2 these are the truth labels themselves).
    """

    def precision(labels: Sequence[SupportLabel]) -> float | None:
        if not labels:
            return None
        return sum(1 for label in labels if label == SUPPORTS) / len(labels)

    before, after = precision(before_predicted), precision(after_predicted)
    return {
        "precision_before": before,
        "precision_after": after,
        "delta": None if before is None or after is None else before - after,
    }
