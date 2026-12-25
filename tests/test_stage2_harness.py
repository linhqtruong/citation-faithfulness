"""Stage 2 harness tests: retrieval, rendering/extraction, emission."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from citation_faithfulness.answers import parse_emission
from citation_faithfulness.data import load_corpus
from citation_faithfulness.decider import Triple
from citation_faithfulness.rendering import extract_facts, render_claim
from citation_faithfulness.retrieval import BM25Index

CORPUS_DIR = Path(__file__).resolve().parent.parent / "corpus" / "v1.0.0"


@pytest.fixture(scope="module")
def corpus():  # type: ignore[no-untyped-def]
    return load_corpus(CORPUS_DIR)


def test_corpus_loads_and_verifies(corpus) -> None:  # type: ignore[no-untyped-def]
    assert corpus.corpus_hash == "f3ad76ff591631f6673084ec059777e2bf8c68790ab13ba945d5df781452da28"
    assert len(corpus.documents) == 548
    assert len(corpus.questions) == 320


def test_drifted_corpus_is_refused(tmp_path: Path) -> None:
    import shutil

    target = tmp_path / "corpus"
    shutil.copytree(CORPUS_DIR, target)
    doc_path = target / "documents.jsonl"
    doc_path.write_text(doc_path.read_text(encoding="utf-8") + "\n", encoding="utf-8")
    with pytest.raises(ValueError, match="failed verification"):
        load_corpus(target)


def test_bm25_ranks_a_supporting_doc_first(corpus) -> None:  # type: ignore[no-untyped-def]
    index = BM25Index({d.doc_id: d.text for d in corpus.documents.values()})
    question = corpus.question("q000001")
    top = index.search(question.text, top_k=5)
    assert len(top) == 5
    top_facts = corpus.fact_sets[top[0][0]]
    assert Triple("town-01", "population", "52411") in top_facts


def test_render_claim_uses_corpus_template(corpus) -> None:  # type: ignore[no-untyped-def]
    claim = Triple("town-01", "population", "52411")
    assert render_claim(claim, corpus.entity_names["town-01"]) == (
        "The population of Fernford is 52411."
    )


def test_extractor_recovers_every_document_fact_set(corpus) -> None:  # type: ignore[no-untyped-def]
    for doc in corpus.documents.values():
        extracted = extract_facts(doc.text, doc.entity_id, corpus.entity_names[doc.entity_id])
        assert extracted == corpus.fact_sets[doc.doc_id], doc.doc_id


def test_parse_emission_round_trip() -> None:
    text = json.dumps(
        {
            "abstain": False,
            "claims": [
                {
                    "entity_id": "town-01",
                    "attribute": "population",
                    "value": "52411",
                    "citations": ["d000001"],
                }
            ],
        }
    )
    answer = parse_emission(text, "q000001", "G0")
    assert answer.claims[0].triple == Triple("town-01", "population", "52411")
    assert answer.claims[0].citations == ("d000001",)
    assert answer.pairs()[0][1] == "d000001"


def test_parse_emission_rejects_garbage() -> None:
    with pytest.raises(ValueError):
        parse_emission("the population is 52411", "q000001", "G0")
    with pytest.raises(ValueError):
        parse_emission('{"claims": [{"entity_id": "town-01"}]}', "q000001", "G0")
