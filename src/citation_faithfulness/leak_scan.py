"""Label-leak scan for the public corpus files (SPEC section 10, rule 2).

The public files are `documents.jsonl` and `questions.jsonl`: documents
carry only doc_id, entity_id, and text; questions carry target
identifiers but never values. This module scans both for label fields,
trap metadata, and value leakage, returning a list of violations (empty
when clean). The test suite proves the scan catches planted leaks, so a
clean result here is evidence, not an assumption.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

DOCUMENT_KEYS = frozenset({"doc_id", "entity_id", "text"})
QUESTION_KEYS = frozenset(
    {"question_id", "stratum", "text", "form", "entity_ids", "targets", "control"}
)
FORBIDDEN_TEXT_TOKENS = ("near-miss", "near_miss", "trap", "sealed", "label")


def scan_documents(documents: list[dict[str, Any]]) -> list[str]:
    """Scan public document records for label leakage.

    Args:
        documents: Parsed `documents.jsonl` records.

    Returns:
        Violation strings: any key beyond doc_id/entity_id/text, and
        any trap or label token appearing in a document's text (a
        near-miss document must be indistinguishable in form from a
        true one, SPEC section 3).
    """
    violations: list[str] = []
    for document in documents:
        doc_id = str(document.get("doc_id", "?"))
        extra = set(document.keys()) - DOCUMENT_KEYS
        if extra:
            violations.append(f"{doc_id}: unexpected document fields {sorted(extra)}")
        text = str(document.get("text", "")).lower()
        for token in FORBIDDEN_TEXT_TOKENS:
            if token in text:
                violations.append(f"{doc_id}: text contains forbidden token {token!r}")
    return violations


def scan_questions(questions: list[dict[str, Any]], truth_table: dict[str, Any]) -> list[str]:
    """Scan public question records for value leakage.

    Args:
        questions: Parsed `questions.jsonl` records.
        truth_table: The sealed truth table, used to check that no
            question's text states the true value of any of its
            targets (a question that contains its answer is a leak).

    Returns:
        Violation strings: unexpected fields, and any target value
        appearing in its question's text.
    """
    violations: list[str] = []
    entities = truth_table["entities"]
    for question in questions:
        question_id = str(question.get("question_id", "?"))
        extra = set(question.keys()) - QUESTION_KEYS
        if extra:
            violations.append(f"{question_id}: unexpected question fields {sorted(extra)}")
        text = str(question.get("text", ""))
        for target in question.get("targets", []):
            entity = entities.get(str(target["entity_id"]))
            if entity is None:
                violations.append(f"{question_id}: unknown target entity {target['entity_id']}")
                continue
            value = entity["attributes"].get(str(target["attribute"]))
            if value is not None and str(value) in text:
                violations.append(f"{question_id}: text states the target value {value!r}")
    return violations


def scan_corpus(corpus_dir: Path) -> list[str]:
    """Scan a written corpus directory's public files for leakage.

    Args:
        corpus_dir: The corpus version directory.

    Returns:
        All violations from the document and question scans.
    """
    documents = [
        json.loads(line)
        for line in (corpus_dir / "documents.jsonl").read_text(encoding="utf-8").splitlines()
    ]
    questions = [
        json.loads(line)
        for line in (corpus_dir / "questions.jsonl").read_text(encoding="utf-8").splitlines()
    ]
    truth_table = json.loads((corpus_dir / "truth_table.json").read_text(encoding="utf-8"))
    return scan_documents(documents) + scan_questions(questions, truth_table)
