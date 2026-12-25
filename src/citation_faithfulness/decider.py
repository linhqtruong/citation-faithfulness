"""The structured support decider: truth mechanism and checker arm C2.

Support is decided by code against a cited passage's structured fact
content (SPEC sections 1 and 7, DC2/DC5): a passage *supports* a claim
iff its fact set contains the claim's (entity, attribute, value) triple;
it *contradicts* the claim iff its fact set contains the same
entity-attribute pair with a different value; otherwise the pair is
*non-support*. No model appears anywhere in this module: the same code
defines the sealed truth and runs as checker C2, and the Stage 1
known-answer battery in the test suite exists so a decider bug is caught
here, not in the campaign.
"""

from __future__ import annotations

import json
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from enum import Enum
from pathlib import Path


class SupportLabel(Enum):
    """The three-way support label of one claim-citation pair (DC3)."""

    SUPPORTS = "supports"
    CONTRADICTS = "contradicts"
    NON_SUPPORT = "non_support"


@dataclass(frozen=True)
class Triple:
    """One structured fact or claim: an (entity, attribute, value) triple.

    Values are canonical strings everywhere in the corpus (DC9), so
    triple equality is exact and no numeric coercion can blur a
    near-miss into a match.
    """

    entity_id: str
    attribute: str
    value: str


@dataclass(frozen=True)
class ClaimVerdict:
    """The decider's verdict on one claim against all its cited passages.

    Attributes:
        pair_labels: One label per cited passage, in citation order.
        supported: True iff at least one cited passage supports the
            claim (SPEC section 8, claim support recall).
        contradicted: True iff at least one cited passage contradicts
            the claim. Reported separately from non-support everywhere
            (DC3); a claim can be both supported and contradicted when
            its citations disagree.
    """

    pair_labels: tuple[SupportLabel, ...]
    supported: bool
    contradicted: bool


def label_pair(claim: Triple, passage_facts: Iterable[Triple]) -> SupportLabel:
    """Label one claim-citation pair against the passage's fact set.

    Args:
        claim: The claim triple.
        passage_facts: The cited passage's structured fact set (from the
            sealed labels; checkers receive it without the labels' other
            fields).

    Returns:
        SUPPORTS if the fact set contains the claim's triple;
        CONTRADICTS if it contains the claim's entity-attribute pair
        with a different value; NON_SUPPORT otherwise. Support is
        checked first: a passage containing both the true triple and a
        conflicting one supports (its contradiction is visible at claim
        level only if another passage supplies it, and corpus passages
        never mix values for one pair by construction).
    """
    facts = frozenset(passage_facts)
    if claim in facts:
        return SupportLabel.SUPPORTS
    for fact in facts:
        if fact.entity_id == claim.entity_id and fact.attribute == claim.attribute:
            return SupportLabel.CONTRADICTS
    return SupportLabel.NON_SUPPORT


def label_claim(claim: Triple, passages: Iterable[Iterable[Triple]]) -> ClaimVerdict:
    """Label one claim against every passage it cites.

    Args:
        claim: The claim triple.
        passages: The fact sets of the cited passages, in citation
            order. An empty iterable is a claim with no citations:
            supported and contradicted are both False and pair_labels
            is empty (an uncited claim is scored by the caller's
            unsupported-by-omission category, DC6, not here).

    Returns:
        The ClaimVerdict aggregating the per-pair labels.
    """
    labels = tuple(label_pair(claim, passage) for passage in passages)
    return ClaimVerdict(
        pair_labels=labels,
        supported=SupportLabel.SUPPORTS in labels,
        contradicted=SupportLabel.CONTRADICTS in labels,
    )


def load_fact_sets(labels_path: Path) -> dict[str, frozenset[Triple]]:
    """Load per-document fact sets from the sealed labels file.

    This is the checker-arm path: C2 consumes exactly these fact sets.
    Generator code paths never call this (SPEC section 10, rule 2).

    Args:
        labels_path: Path to corpus `labels.jsonl`.

    Returns:
        Mapping of doc_id to its fact set (empty for distractors).
    """
    fact_sets: dict[str, frozenset[Triple]] = {}
    with labels_path.open(encoding="utf-8") as handle:
        for line in handle:
            record: Mapping[str, object] = json.loads(line)
            facts = record["facts"]
            assert isinstance(facts, list)
            triples = set()
            for fact in facts:
                assert isinstance(fact, Mapping)
                triples.add(
                    Triple(
                        entity_id=str(fact["entity_id"]),
                        attribute=str(fact["attribute"]),
                        value=str(fact["value"]),
                    )
                )
            fact_sets[str(record["doc_id"])] = frozenset(triples)
    return fact_sets
