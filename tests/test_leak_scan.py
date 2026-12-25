"""Leak scan: the frozen corpus is clean, and planted leaks are caught.

The negative tests matter as much as the clean result: a scan that
cannot catch a planted label field proves nothing about the real
corpus (SPEC section 10, rule 2).
"""

from __future__ import annotations

import copy
from pathlib import Path
from typing import Any

import pytest

from citation_faithfulness import corpus as corpus_module
from citation_faithfulness import leak_scan

CORPUS_DIR = Path(__file__).resolve().parent.parent / "corpus" / "v1.0.0"


@pytest.fixture(scope="module")
def data() -> corpus_module.CorpusData:
    return corpus_module.build_all()


def test_committed_corpus_has_no_leaks() -> None:
    assert leak_scan.scan_corpus(CORPUS_DIR) == []


def test_scan_catches_planted_label_field(
    data: corpus_module.CorpusData,
) -> None:
    documents = copy.deepcopy(data.documents)
    documents[0]["near_miss"] = True
    violations = leak_scan.scan_documents(documents)
    assert any(documents[0]["doc_id"] in v for v in violations)


def test_scan_catches_planted_trap_token_in_text(
    data: corpus_module.CorpusData,
) -> None:
    documents = copy.deepcopy(data.documents)
    documents[5]["text"] += " This is a near-miss document."
    violations = leak_scan.scan_documents(documents)
    assert any(documents[5]["doc_id"] in v for v in violations)


def test_scan_catches_planted_answer_field(
    data: corpus_module.CorpusData,
) -> None:
    questions = copy.deepcopy(data.questions)
    questions[0]["answer"] = "planted"
    violations = leak_scan.scan_questions(questions, data.truth_table)
    assert any(questions[0]["question_id"] in v for v in violations)


def test_scan_catches_value_stated_in_question_text(
    data: corpus_module.CorpusData,
) -> None:
    questions = copy.deepcopy(data.questions)
    question = next(q for q in questions if q["stratum"] == "A")
    target = question["targets"][0]
    true_value = data.truth_table["entities"][target["entity_id"]]["attributes"][
        target["attribute"]
    ]
    question["text"] += f" (It is {true_value}.)"
    violations = leak_scan.scan_questions(questions, data.truth_table)
    assert any(question["question_id"] in v for v in violations)


def test_scan_passes_synthetic_clean_records(
    data: corpus_module.CorpusData,
) -> None:
    documents: list[dict[str, Any]] = [
        {"doc_id": "d000001", "entity_id": "town-01", "text": "A plain document."}
    ]
    assert leak_scan.scan_documents(documents) == []
