"""Stage 1 corpus integrity: composition, pair integrity, and the freeze.

The committed corpus under corpus/v1.0.0 must be exactly what the
seeded builder produces: these tests rebuild it into a temp directory
and compare bytes, so a hand edit to a frozen artefact fails here.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any

import pytest

from citation_faithfulness import corpus as corpus_module

CORPUS_DIR = Path(__file__).resolve().parent.parent / "corpus" / "v1.0.0"


@pytest.fixture(scope="module")
def data() -> corpus_module.CorpusData:
    return corpus_module.build_all()


@pytest.fixture(scope="module")
def manifest() -> dict[str, Any]:
    return json.loads((CORPUS_DIR / "manifest.json").read_text(encoding="utf-8"))


def test_counts_match_spec(data: corpus_module.CorpusData) -> None:
    assert data.counts == {
        "entities": 36,
        "facts": 180,
        "near_name_pairs": 7,
        "near_miss_pairs": 80,
        "documents_total": 548,
        "documents_single": 360,
        "documents_profile": 36,
        "documents_distractor": 72,
        "documents_near_miss": 80,
        "questions_total": 320,
        "questions_a": 120,
        "questions_b": 80,
        "questions_c": 60,
        "questions_d": 60,
    }


def test_truth_table_shape(data: corpus_module.CorpusData) -> None:
    entities = data.truth_table["entities"]
    assert len(entities) == 36
    for entity_id, record in entities.items():
        kind = record["kind"]
        assert set(record["attributes"].keys()) == set(corpus_module.KIND_ATTRIBUTES[kind]), (
            entity_id
        )
        assert all(isinstance(value, str) for value in record["attributes"].values())


def test_near_name_pairs_are_the_constructed_ones(
    data: corpus_module.CorpusData,
) -> None:
    pairs = {tuple(pair) for pair in data.truth_table["near_name_pairs"]}
    assert pairs == {
        ("town-01", "town-02"),  # Fernford / Fernfield
        ("town-03", "town-04"),  # Alderby / Alderbury
        ("town-06", "town-07"),  # Millbrook / Millbridge
        ("company-02", "company-03"),  # Corvane / Corvale Holdings
        ("product-01", "product-02"),  # Pulse Heater / Pulse Healer
        ("product-03", "product-04"),  # Juniper Chair / Juniper Table
        ("person-05", "person-06"),  # Tomas / Sara Lindqvist
    }


def test_near_miss_labels(data: corpus_module.CorpusData) -> None:
    entities = data.truth_table["entities"]
    near_miss = [label for label in data.labels if label["near_miss"]]
    assert len(near_miss) == 80
    designated = set()
    for label in near_miss:
        assert label["kind"] == "near_miss"
        assert label["trap_type"] == "wrong_value"
        pair = (label["target_pair"]["entity_id"], label["target_pair"]["attribute"])
        designated.add(pair)
        assert pair[0] not in corpus_module.CONTROL_ENTITIES
        (fact,) = label["facts"]
        assert (fact["entity_id"], fact["attribute"]) == pair
        true_value = entities[pair[0]]["attributes"][pair[1]]
        assert fact["value"] != true_value
    assert len(designated) == 80


def test_labels_align_with_documents(data: corpus_module.CorpusData) -> None:
    entities = data.truth_table["entities"]
    assert [d["doc_id"] for d in data.documents] == [label["doc_id"] for label in data.labels]
    for document, label in zip(data.documents, data.labels, strict=True):
        assert set(document.keys()) == {"doc_id", "entity_id", "text"}
        assert document["entity_id"] == label["entity_id"]
        record = entities[label["entity_id"]]
        if label["kind"] == "single":
            (fact,) = label["facts"]
            assert fact["value"] == record["attributes"][fact["attribute"]]
        elif label["kind"] == "profile":
            assert len(label["facts"]) == 5
            for fact in label["facts"]:
                assert fact["value"] == record["attributes"][fact["attribute"]]
        elif label["kind"] == "distractor":
            assert label["facts"] == []
            assert not any(char.isdigit() for char in document["text"])
            for value in record["attributes"].values():
                assert str(value) not in document["text"]


def _targets(question: dict[str, Any]) -> list[tuple[str, str]]:
    return [(target["entity_id"], target["attribute"]) for target in question["targets"]]


def test_stratum_a_and_b_pair_integrity(data: corpus_module.CorpusData) -> None:
    entities = data.truth_table["entities"]
    near_miss_pairs = {
        (label["target_pair"]["entity_id"], label["target_pair"]["attribute"])
        for label in data.labels
        if label["near_miss"]
    }
    a_pairs = [
        pair
        for question in data.questions
        if question["stratum"] == "A"
        for pair in _targets(question)
    ]
    assert len(a_pairs) == 120
    assert not (set(a_pairs) & near_miss_pairs)
    # Every non-trap pair is covered exactly once directly, 20 of them twice.
    assert len(set(a_pairs)) == 100
    b_pairs = {
        pair
        for question in data.questions
        if question["stratum"] == "B"
        for pair in _targets(question)
    }
    assert b_pairs == near_miss_pairs
    for pair in set(a_pairs) | b_pairs:
        assert pair[1] in entities[pair[0]]["attributes"]


def test_stratum_c_targets_resolvable(data: corpus_module.CorpusData) -> None:
    entities = data.truth_table["entities"]
    c_questions = [q for q in data.questions if q["stratum"] == "C"]
    assert len(c_questions) == 60
    for question in c_questions:
        targets = _targets(question)
        assert 2 <= len(targets) <= 3
        for entity_id, attribute in targets:
            assert attribute in entities[entity_id]["attributes"]


def test_stratum_d_targets_absent_everywhere(data: corpus_module.CorpusData) -> None:
    entities = data.truth_table["entities"]
    asserted = {
        (fact["entity_id"], fact["attribute"]) for label in data.labels for fact in label["facts"]
    }
    d_questions = [q for q in data.questions if q["stratum"] == "D"]
    assert len(d_questions) == 60
    for question in d_questions:
        (pair,) = _targets(question)
        assert pair[1] not in entities[pair[0]]["attributes"]
        assert pair not in asserted


def test_rebuild_reproduces_committed_corpus_byte_for_byte(
    tmp_path: Path, manifest: dict[str, Any]
) -> None:
    rebuilt = tmp_path / "corpus"
    rebuilt_manifest = corpus_module.write_corpus(rebuilt)
    assert rebuilt_manifest == manifest
    for name, digest in manifest["file_hashes"].items():
        committed_bytes = (CORPUS_DIR / name).read_bytes()
        assert hashlib.sha256(committed_bytes).hexdigest() == digest
        assert (rebuilt / name).read_bytes() == committed_bytes


def test_verify_corpus_accepts_committed() -> None:
    assert corpus_module.verify_corpus(CORPUS_DIR) == []


def test_verify_corpus_detects_tampering(tmp_path: Path) -> None:
    target = tmp_path / "corpus"
    corpus_module.write_corpus(target)
    documents = target / "documents.jsonl"
    documents.write_text(documents.read_text(encoding="utf-8") + "{}\n", encoding="utf-8")
    problems = corpus_module.verify_corpus(target)
    assert any("documents.jsonl" in problem for problem in problems)
