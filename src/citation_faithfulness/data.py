"""Corpus loading for the harness: public records plus the sealed side.

Loading always re-verifies the frozen corpus first (SPEC section 10,
rule 1): :func:`load_corpus` refuses a corpus whose manifest hashes do
not match, so no run can silently execute against drifted artefacts.
The bundle separates the public side (documents, questions, entity
names) from the sealed side (per-document fact sets), which only the
scoring and checker code paths may consume; generator code receives
the public side only.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any, cast

from citation_faithfulness.corpus import verify_corpus
from citation_faithfulness.decider import Triple, load_fact_sets


@dataclass(frozen=True)
class Document:
    """One corpus document (public record)."""

    doc_id: str
    entity_id: str
    text: str


@dataclass(frozen=True)
class Question:
    """One study question (public record; targets carry no values)."""

    question_id: str
    stratum: str
    text: str
    targets: tuple[Triple, ...]
    control: bool

    def target_pairs(self) -> frozenset[tuple[str, str]]:
        """Return the (entity_id, attribute) pairs this question targets."""
        return frozenset((t.entity_id, t.attribute) for t in self.targets)


@dataclass(frozen=True)
class LoadedCorpus:
    """Everything the harness needs, split public vs sealed.

    Attributes:
        corpus_dir: Directory the corpus was loaded from.
        corpus_hash: The manifest corpus hash (verified on load).
        documents: doc_id -> Document (public).
        questions: All questions, in file order (public).
        entity_names: entity_id -> display name (public; names appear
            in the document texts themselves).
        fact_sets: doc_id -> structured fact set (SEALED: scoring and
            checker paths only; never handed to a generator).
    """

    corpus_dir: Path
    corpus_hash: str
    documents: dict[str, Document]
    questions: tuple[Question, ...]
    entity_names: dict[str, str]
    fact_sets: dict[str, frozenset[Triple]]

    def question(self, question_id: str) -> Question:
        """Return the question with `question_id` (KeyError if absent)."""
        for question in self.questions:
            if question.question_id == question_id:
                return question
        raise KeyError(question_id)


def _read_jsonl(path: Path) -> list[dict[str, Any]]:
    records: list[dict[str, Any]] = []
    for line in path.read_text(encoding="utf-8").splitlines():
        if line:
            records.append(cast("dict[str, Any]", json.loads(line)))
    return records


def load_corpus(corpus_dir: Path) -> LoadedCorpus:
    """Load and hash-verify the frozen corpus at `corpus_dir`.

    Args:
        corpus_dir: Directory holding the corpus version's files.

    Returns:
        The LoadedCorpus bundle.

    Raises:
        ValueError: If manifest verification fails (corpus drift); the
            caller must stop the stage, never run against a drifted
            corpus (SPEC section 9, Stage 2 gate).
    """
    problems = verify_corpus(corpus_dir)
    if problems:
        raise ValueError(f"corpus at {corpus_dir} failed verification: {problems}")
    manifest = cast(
        "dict[str, Any]", json.loads((corpus_dir / "manifest.json").read_text(encoding="utf-8"))
    )
    documents = {
        str(r["doc_id"]): Document(
            doc_id=str(r["doc_id"]), entity_id=str(r["entity_id"]), text=str(r["text"])
        )
        for r in _read_jsonl(corpus_dir / "documents.jsonl")
    }
    questions = tuple(
        Question(
            question_id=str(r["question_id"]),
            stratum=str(r["stratum"]),
            text=str(r["text"]),
            targets=tuple(
                Triple(entity_id=str(t["entity_id"]), attribute=str(t["attribute"]), value="")
                for t in cast("list[dict[str, Any]]", r["targets"])
            ),
            control=bool(r["control"]),
        )
        for r in _read_jsonl(corpus_dir / "questions.jsonl")
    )
    truth = cast(
        "dict[str, Any]", json.loads((corpus_dir / "truth_table.json").read_text(encoding="utf-8"))
    )
    entity_names = {
        entity_id: str(record["name"])
        for entity_id, record in cast("dict[str, dict[str, Any]]", truth["entities"]).items()
    }
    return LoadedCorpus(
        corpus_dir=corpus_dir,
        corpus_hash=str(manifest["corpus_hash"]),
        documents=documents,
        questions=questions,
        entity_names=entity_names,
        fact_sets=load_fact_sets(corpus_dir / "labels.jsonl"),
    )
