"""Stage 3 tests: C3 per-answer accounting and the probe pipeline.

The C3 judge instance is shared across answers, so check_answer must
report per-answer token deltas, not the judge's cumulative counters —
otherwise every later trace record recounts earlier answers and the
campaign's cost accounting is corrupt. The probe test drives the real
frozen corpus: two fabricated Stratum A answers are saved as a campaign
trace, the transforms are built, C1/C2 are run over the probe traces
through the harness path, and the probe scores must show C2 (the
decider) detecting every planted swap.
"""

from __future__ import annotations

import json
from pathlib import Path

from citation_faithfulness.answers import Answer, Claim
from citation_faithfulness.checkers import LexicalChecker, LLMJudgeChecker, check_answer
from citation_faithfulness.data import Document, LoadedCorpus, load_corpus
from citation_faithfulness.decider import SupportLabel, Triple
from citation_faithfulness.generation import Attacher
from citation_faithfulness.harness import run_checkers
from citation_faithfulness.ollama import OllamaClient
from citation_faithfulness.stage3 import build_probes, full_scores, score_probes
from citation_faithfulness.traces import TraceWriter

CORPUS_DIR = Path(__file__).resolve().parent.parent / "corpus" / "v1.0.0"
POP = Triple("town-01", "population", "52411")


def _fake_client() -> OllamaClient:
    def transport(url: str, body: bytes | None, timeout: float) -> bytes:
        return json.dumps(
            {"response": "supports", "prompt_eval_count": 10, "eval_count": 3}
        ).encode()

    return OllamaClient("http://unused.invalid", transport=transport)


def test_c3_accounting_is_per_answer_not_cumulative(tmp_path: Path) -> None:
    corpus = LoadedCorpus(
        corpus_dir=tmp_path,
        corpus_hash="test",
        documents={
            "d000001": Document("d000001", "town-01", "The population of Fernford is 52411.")
        },
        questions=(),
        entity_names={"town-01": "Fernford"},
        fact_sets={"d000001": frozenset({POP})},
    )
    judge = LLMJudgeChecker(_fake_client(), "fake", corpus.entity_names)
    answer = Answer(
        question_id="q000001",
        arm="G0",
        claims=(Claim(POP, ("d000001",)),),
        abstained=False,
        raw_text="",
    )
    first = check_answer(judge, answer, corpus)
    second = check_answer(judge, answer, corpus)
    assert (first.prompt_tokens, first.completion_tokens) == (10, 3)
    assert (second.prompt_tokens, second.completion_tokens) == (10, 3)


def _single_fact_doc(corpus: LoadedCorpus, triple: Triple) -> str:
    for doc_id, facts in sorted(corpus.fact_sets.items()):
        if facts == frozenset({triple}):
            return doc_id
    raise KeyError(triple)


def test_probe_pipeline_against_frozen_corpus(tmp_path: Path) -> None:
    corpus = load_corpus(CORPUS_DIR)
    a_questions = [q for q in corpus.questions if q.stratum == "A"][:2]
    campaign = tmp_path / "campaign"
    writer = TraceWriter(campaign / "answers.jsonl", corpus.corpus_hash)
    for question in a_questions:
        target = question.targets[0]
        triple = next(
            t
            for facts in corpus.fact_sets.values()
            for t in facts
            if (t.entity_id, t.attribute) == (target.entity_id, target.attribute)
        )
        doc_id = _single_fact_doc(corpus, triple)
        answer = Answer(
            question_id=question.question_id,
            arm="G0",
            claims=(Claim(triple, (doc_id,)),),
            abstained=False,
            raw_text="",
        )
        writer.append(
            {
                "run_key": f"G0:{question.question_id}",
                "status": "ok",
                "arm": "G0",
                "question_id": question.question_id,
                "answer": answer.to_dict(),
            }
        )
    run_checkers(corpus, campaign, None, None, ["C1", "C2"])
    probes_dir = tmp_path / "probes"
    manifest = build_probes(corpus, campaign, probes_dir)
    assert manifest["base_answers"] == 2
    assert manifest["pad"]["answers"] == 2
    assert manifest["pad"]["planted_pairs"] == 4  # 2 claims x 2 distractors
    for variant in ("swap", "pad"):
        run_checkers(corpus, probes_dir / variant, None, None, ["C1", "C2"])
    pack = full_scores(corpus, campaign, probes_dir)
    probes = pack["probes"]
    if probes["swap"]["answers"]:
        assert probes["swap"]["per_checker"]["C2"]["detected"]["value"] == 1.0
    cost = probes["over_citation"]["per_checker"]["C2"]
    assert cost["precision_before"] == 1.0
    assert cost["precision_after"] is not None and cost["precision_after"] < 1.0
    assert pack["chain_problems"]["answers"] == []
    assert pack["by_arm"]["G0"]["citation_precision"]["value"] == 1.0
    scored = score_probes(corpus, campaign, probes_dir)
    assert scored["over_citation"]["answers"] == 2


def test_checker_transport_failure_is_an_artefact_not_a_crash(tmp_path: Path) -> None:
    import urllib.error

    def transport(url: str, body: bytes | None, timeout: float) -> bytes:
        if url.endswith("/api/tags"):
            return json.dumps({"models": [{"name": "fake", "digest": "abc123"}]}).encode()
        raise urllib.error.URLError("No route to host")

    corpus = load_corpus(CORPUS_DIR)
    campaign = tmp_path / "campaign"
    writer = TraceWriter(campaign / "answers.jsonl", corpus.corpus_hash)
    question = corpus.questions[0]
    target = question.targets[0]
    triple = next(
        t
        for facts in corpus.fact_sets.values()
        for t in facts
        if (t.entity_id, t.attribute) == (target.entity_id, target.attribute)
    )
    doc_id = _single_fact_doc(corpus, triple)
    answer = Answer(
        question_id=question.question_id,
        arm="G0",
        claims=(Claim(triple, (doc_id,)),),
        abstained=False,
        raw_text="",
    )
    writer.append(
        {
            "run_key": f"G0:{question.question_id}",
            "status": "ok",
            "arm": "G0",
            "question_id": question.question_id,
            "answer": answer.to_dict(),
        }
    )
    client = OllamaClient("http://unused.invalid", transport=transport)
    summary = run_checkers(corpus, campaign, client, "fake", ["C1", "C2", "C3"])
    assert summary["completed"] == 2  # C1 and C2 finished
    assert len(summary["failures"]) == 1  # C3 recorded, not raised
    assert summary["failures"][0]["checker"] == "C3"


def test_unknown_entity_id_is_data_not_a_crash(tmp_path: Path) -> None:
    """A model that emits a display name as entity_id errs; it must not crash.

    The campaign met this at scale: the closed-book arm answered with
    the entity name from the question text (e.g. "Fernford") in place
    of the id ("town-01"), and both the attacher and the checkers died
    with KeyError. An out-of-vocabulary entity_id is a scorable model
    error (its claims match no fact set), never a harness crash.
    """
    corpus = LoadedCorpus(
        corpus_dir=tmp_path,
        corpus_hash="test",
        documents={
            "d000001": Document("d000001", "town-01", "The population of Fernford is 52411.")
        },
        questions=(),
        entity_names={"town-01": "Fernford"},
        fact_sets={"d000001": frozenset({POP})},
    )
    bad = Triple("Fernford", "population", "52411")
    answer = Answer(
        question_id="q000001",
        arm="G2",
        claims=(Claim(bad, ("d000001",)),),
        abstained=False,
        raw_text="",
    )
    lexical = LexicalChecker(corpus.entity_names)
    assert lexical.label(bad, corpus.documents["d000001"].text, frozenset()) in (
        SupportLabel.SUPPORTS,
        SupportLabel.NON_SUPPORT,
    )
    judge = LLMJudgeChecker(_fake_client(), "fake", corpus.entity_names)
    assert check_answer(judge, answer, corpus).labels == (SupportLabel.SUPPORTS,)
    attached = Attacher(corpus.entity_names).attach(
        Answer(
            question_id="q000001",
            arm="G2",
            claims=(Claim(bad, ()),),
            abstained=False,
            raw_text="",
        ),
        [corpus.documents["d000001"]],
    )
    assert attached.claims[0].triple.entity_id == "Fernford"
