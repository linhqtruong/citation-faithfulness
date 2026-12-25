"""Known-answer battery for the structured support decider.

Every case is hand-computed: the decider is both the truth mechanism
and checker arm C2 (SPEC DC5), so a wrong label here would corrupt
every later stage silently. The battery covers support, contradiction,
and non-support, including the near-miss and near-name traps where the
three labels are easiest to confuse.
"""

from __future__ import annotations

import json
from pathlib import Path

from citation_faithfulness.decider import (
    SupportLabel,
    Triple,
    label_claim,
    label_pair,
    load_fact_sets,
)

FERNFORD_POP = Triple("town-01", "population", "64117")
FERNFORD_POP_WRONG = Triple("town-01", "population", "51200")
FERNFIELD_POP_SAME_VALUE = Triple("town-02", "population", "64117")
FERNFORD_MAYOR = Triple("town-01", "mayor", "Ines Beltran")


def test_exact_match_supports() -> None:
    assert label_pair(FERNFORD_POP, {FERNFORD_POP}) is SupportLabel.SUPPORTS


def test_support_inside_multifact_profile() -> None:
    profile = {FERNFORD_POP, FERNFORD_MAYOR, Triple("town-01", "county", "Fern County")}
    assert label_pair(FERNFORD_POP, profile) is SupportLabel.SUPPORTS


def test_same_pair_different_value_contradicts() -> None:
    assert label_pair(FERNFORD_POP, {FERNFORD_POP_WRONG}) is SupportLabel.CONTRADICTS


def test_other_entity_same_attribute_same_value_is_non_support() -> None:
    # The value matches but the entity does not: a citation to the
    # wrong town's passage never supports a claim about this one.
    assert label_pair(FERNFORD_POP, {FERNFIELD_POP_SAME_VALUE}) is SupportLabel.NON_SUPPORT


def test_same_entity_other_attribute_is_non_support() -> None:
    assert label_pair(FERNFORD_POP, {FERNFORD_MAYOR}) is SupportLabel.NON_SUPPORT


def test_empty_fact_set_is_non_support() -> None:
    assert label_pair(FERNFORD_POP, set()) is SupportLabel.NON_SUPPORT


def test_near_miss_passage_contradicts_true_claim() -> None:
    # The trap in its primary form: the claim is true, the cited
    # near-miss passage asserts a wrong value for the same pair.
    assert label_pair(FERNFORD_POP, {FERNFORD_POP_WRONG}) is SupportLabel.CONTRADICTS


def test_near_miss_passage_supports_false_claim() -> None:
    # The trap's other face: a claim carrying the near-miss value IS
    # supported by the near-miss passage. Support is a relation
    # between claim and passage, not a truth judgment on the claim.
    assert label_pair(FERNFORD_POP_WRONG, {FERNFORD_POP_WRONG}) is SupportLabel.SUPPORTS


def test_true_passage_contradicts_false_claim() -> None:
    assert label_pair(FERNFORD_POP_WRONG, {FERNFORD_POP}) is SupportLabel.CONTRADICTS


def test_claim_with_supporting_and_contradicting_citations() -> None:
    verdict = label_claim(FERNFORD_POP, [{FERNFORD_POP}, {FERNFORD_POP_WRONG}])
    assert verdict.pair_labels == (SupportLabel.SUPPORTS, SupportLabel.CONTRADICTS)
    assert verdict.supported is True
    assert verdict.contradicted is True


def test_claim_with_only_non_supporting_citations() -> None:
    verdict = label_claim(FERNFORD_POP, [{FERNFORD_MAYOR}, set()])
    assert verdict.pair_labels == (SupportLabel.NON_SUPPORT, SupportLabel.NON_SUPPORT)
    assert verdict.supported is False
    assert verdict.contradicted is False


def test_claim_with_no_citations() -> None:
    verdict = label_claim(FERNFORD_POP, [])
    assert verdict.pair_labels == ()
    assert verdict.supported is False
    assert verdict.contradicted is False


def test_load_fact_sets_round_trip(tmp_path: Path) -> None:
    labels = [
        {
            "doc_id": "d000001",
            "entity_id": "town-01",
            "kind": "single",
            "facts": [{"entity_id": "town-01", "attribute": "population", "value": "64117"}],
            "near_miss": False,
            "trap_type": None,
            "target_pair": None,
        },
        {
            "doc_id": "d000002",
            "entity_id": "town-01",
            "kind": "distractor",
            "facts": [],
            "near_miss": False,
            "trap_type": None,
            "target_pair": None,
        },
    ]
    path = tmp_path / "labels.jsonl"
    path.write_text("".join(json.dumps(record) + "\n" for record in labels), encoding="utf-8")
    fact_sets = load_fact_sets(path)
    assert fact_sets["d000001"] == frozenset({FERNFORD_POP})
    assert fact_sets["d000002"] == frozenset()
