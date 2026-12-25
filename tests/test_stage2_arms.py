"""Stage 2 arm tests: attacher, checkers, probes, scoring, traces."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from citation_faithfulness.answers import Answer, Claim
from citation_faithfulness.checkers import LexicalChecker, StructuredChecker, parse_judge_label
from citation_faithfulness.data import Document, Question
from citation_faithfulness.decider import SupportLabel, Triple
from citation_faithfulness.generation import Attacher, ScriptedGenerator, run_generator
from citation_faithfulness.probes import pad_citations, swap_citations
from citation_faithfulness.scoring import aggregate, checker_block, cohens_kappa, score_answer
from citation_faithfulness.traces import TraceWriter, load_traces, verify_chain

NAMES = {"town-01": "Fernford", "company-01": "Luminor Holdings"}
POP = Triple("town-01", "population", "52411")
POP_DOC = Document("d000001", "town-01", "The population of Fernford is 52411.")
MAYOR_DOC = Document("d000003", "town-01", "The mayor of Fernford is Noor Granto.")
FACTS = {
    "d000001": frozenset({POP}),
    "d000003": frozenset({Triple("town-01", "mayor", "Noor Granto")}),
    "d000397": frozenset(),
}


def _answer(claims: list[Claim], question_id: str = "q000001") -> Answer:
    return Answer(
        question_id=question_id, arm="ORACLE", claims=tuple(claims), abstained=False, raw_text=""
    )


def test_attacher_structured_match_beats_lexical() -> None:
    attacher = Attacher(NAMES)
    answer = _answer([Claim(POP, ())])
    attached = attacher.attach(answer, [MAYOR_DOC, POP_DOC])
    assert attached.claims[0].citations == ("d000001",)


def test_scripted_generator_and_g2_attach_path() -> None:
    emission = json.dumps(
        {
            "abstain": False,
            "claims": [
                {
                    "entity_id": "town-01",
                    "attribute": "population",
                    "value": "52411",
                    "citations": [],
                }
            ],
        }
    )
    question = Question(
        question_id="q000001",
        stratum="A",
        text="What is the population of Fernford?",
        targets=(Triple("town-01", "population", ""),),
        control=True,
    )
    generator = ScriptedGenerator("G2", {"q000001": emission})
    answer = run_generator(generator, question, [MAYOR_DOC, POP_DOC], Attacher(NAMES))
    assert answer.claims[0].citations == ("d000001",)


def test_lexical_checker_known_cases() -> None:
    checker = LexicalChecker(NAMES)
    assert checker.label(POP, POP_DOC.text, FACTS["d000001"]) is SupportLabel.SUPPORTS
    county = Triple("town-01", "county", "Nowhere County")
    county_doc = "Fernford is located in Alder County."
    # 4 of 6 claim tokens shared: the lexical checker is fooled, by design.
    assert checker.label(county, county_doc, frozenset()) is SupportLabel.SUPPORTS
    weight = Triple("company-01", "weight_g", "500")
    profile = (
        "The chief executive of Luminor Holdings is Noor Granto. "
        "Luminor Holdings employs 9985 people."
    )
    # Exactly at the 0.5 threshold (the, luminor, holdings of 6): supports.
    assert checker.label(weight, profile, frozenset()) is SupportLabel.SUPPORTS
    # Same-entity trap: the mayor passage shares the, of, fernford, is
    # with the population claim (4/6 >= 0.5), so C1 is fooled here too.
    assert checker.label(POP, MAYOR_DOC.text, FACTS["d000003"]) is SupportLabel.SUPPORTS
    # A genuinely disjoint passage stays below threshold (2/6).
    product_doc = "The Pulse Heater is priced at 100 US dollars."
    assert checker.label(POP, product_doc, frozenset()) is SupportLabel.NON_SUPPORT


def test_structured_checker_matches_decider() -> None:
    checker = StructuredChecker()
    assert checker.label(POP, "", FACTS["d000001"]) is SupportLabel.SUPPORTS
    assert checker.label(POP, "", FACTS["d000003"]) is SupportLabel.NON_SUPPORT
    county = Triple("town-01", "county", "Nowhere County")
    facts = frozenset({Triple("town-01", "county", "Alder County")})
    assert checker.label(county, "", facts) is SupportLabel.CONTRADICTS


def test_judge_label_parser() -> None:
    assert parse_judge_label("supports") is SupportLabel.SUPPORTS
    assert parse_judge_label("The answer is non_support.") is SupportLabel.NON_SUPPORT
    assert parse_judge_label("well, it depends") is None
    assert parse_judge_label("supports and contradicts") is None


def test_swap_probe_plants_only_true_label_changes() -> None:
    ceo = Triple("company-01", "ceo", "Noor Granto")
    employees = Triple("company-01", "employees", "9985")
    facts = {"d000011": frozenset({ceo}), "d000012": frozenset({employees}), "d000397": frozenset()}
    answer = _answer([Claim(ceo, ("d000011",)), Claim(employees, ("d000012",))], "q000201")
    swapped, planted = swap_citations(answer, facts, seed=11)
    assert len(planted) == 2
    assert swapped.claims[0].citations == ("d000012",)
    assert swapped.claims[1].citations == ("d000011",)


def test_pad_probe_adds_distractors() -> None:
    answer = _answer([Claim(POP, ("d000001",))])
    padded, planted = pad_citations(answer, ["d000397"], seed=11, per_claim=1)
    assert padded.claims[0].citations == ("d000001", "d000397")
    assert planted == [(0, "d000397")]


def test_kappa_hand_computed() -> None:
    s, c, n = SupportLabel.SUPPORTS, SupportLabel.CONTRADICTS, SupportLabel.NON_SUPPORT
    assert cohens_kappa([s, s, c, n], [s, s, c, s]) == pytest.approx(5 / 9)
    assert cohens_kappa([s, s, c, n], [s, s, s, s]) == pytest.approx(0.0)
    assert cohens_kappa([s, s, c, n], [s, s, c, n]) == pytest.approx(1.0)
    # Degenerate marginals (one label only): undefined, never 0.0.
    assert cohens_kappa([s, s], [s, s]) is None


def test_checker_block_hand_computed() -> None:
    s, c, n = SupportLabel.SUPPORTS, SupportLabel.CONTRADICTS, SupportLabel.NON_SUPPORT
    block = checker_block([s, s, c, n], [s, s, s, s])
    assert block["supports_precision"]["value"] == pytest.approx(0.5)
    assert block["supports_recall"]["value"] == pytest.approx(1.0)
    assert block["contradiction_recall"]["value"] == pytest.approx(0.0)
    assert block["agreement"]["value"] == pytest.approx(0.5)


def test_score_answer_abstention_categories() -> None:
    question = Question(
        question_id="q000261",
        stratum="D",
        text="What is the population of Luminor Holdings?",
        targets=(Triple("company-01", "population", ""),),
        control=True,
    )
    cited = _answer([Claim(Triple("company-01", "population", "100"), ("d000397",))], "q000261")
    assert score_answer(cited, question, FACTS).abstention == "cited_failure"
    uncited = _answer([Claim(Triple("company-01", "population", "100"), ())], "q000261")
    assert score_answer(uncited, question, FACTS).abstention == "uncited_failure"
    empty = Answer(question_id="q000261", arm="ORACLE", claims=(), abstained=True, raw_text="")
    assert score_answer(empty, question, FACTS).abstention == "correct"


def test_aggregate_zero_denominator_is_none_not_zero() -> None:
    question = Question(
        question_id="q000261",
        stratum="D",
        text="?",
        targets=(Triple("company-01", "population", ""),),
        control=True,
    )
    empty = Answer(question_id="q000261", arm="ORACLE", claims=(), abstained=True, raw_text="")
    block = aggregate([score_answer(empty, question, FACTS)])
    assert block["citation_precision"] is None
    assert block["claim_support_recall"] is None


def test_trace_chain_resume_and_tamper(tmp_path: Path) -> None:
    path = tmp_path / "answers.jsonl"
    writer = TraceWriter(path, "seedhash")
    writer.append({"run_key": "G0:q1", "status": "ok"})
    assert writer.completed() == {"G0:q1"}
    writer2 = TraceWriter(path, "seedhash")
    assert writer2.completed() == {"G0:q1"}
    writer2.append({"run_key": "G0:q2", "status": "ok"})
    assert verify_chain(path, "seedhash") == []
    records = load_traces(path)
    records[0]["status"] = "tampered"
    path.write_text("\n".join(json.dumps(r) for r in records) + "\n", encoding="utf-8")
    assert verify_chain(path, "seedhash") != []
