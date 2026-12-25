"""Stage 2 oracle proof (SPEC section 9, DC5's control).

Scripted generator outputs whose correct scores are hand-computed in
advance are run through the full pipeline — structured emission
parsing, template rendering, all three checker arms (C3 via a scripted
judge with predetermined labels), hash-chained trace saving, and the
deterministic scorers reloaded from the saved traces — and every
reported number must reproduce the hand-computed expectation. The
five planted shapes: a fully-supported answer, an answer with a
planted unsupported claim (one contradiction, one non-support), a
citation-swapped answer, an over-cited answer, and the abstention
stratum in all three DC6 outcomes (correct, cited failure, uncited
failure). Any disagreeing cell fails the proof; the diagnosis discipline
is: expectation, decider, or scorer — fix at the true source.

Hand computations (GEN set: answers a1..a5 below):
  pairs in order: a1 (town-01 population, cites its single doc) S;
  a2 claim 1 (founded_year, cites its doc) S; a2 claim 2 (county =
  "Nowhere County", cites the county doc, whose value differs) C;
  a4 (company-01 weight_g = "500", cites the company profile, which
  asserts no weight) NS. Totals: 4 pairs {S:2, C:1, NS:1}, precision
  2/4 = 0.5; 5 claims, 2 supported -> recall 0.4, F1 = 0.4/0.9,
  accuracy 2/5 = 0.4. Stratum A (a1+a2): P = R = F1 = accuracy = 2/3.
  Stratum D (a3 abstain, a4 cited, a5 uncited): each rate 1/3.
  C1 (overlap >= 0.5) predicts S on all four pairs (the county claim
  shares 4/6 tokens with the county passage; the weight claim shares
  3/6 with the profile): supports P 0.5, R 1.0, contradiction recall
  0, agreement 0.5, kappa 0. C2 = truth: all 1.0. Scripted C3 predicts
  [S, S, C, S]: supports P 2/3, R 1.0, contradiction recall 1.0,
  agreement 0.75, kappa 5/9.
Probes: the swap base (company-01 ceo + employees, each citing its own
single doc) swaps to [NS, NS] under the decider; all checkers detect
2/2. Padding a1 with both town-01 distractors drops precision from
1.0 to 1/3 under every checker's labels (delta 2/3).
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, cast

from citation_faithfulness.answers import Answer, parse_emission
from citation_faithfulness.checkers import LexicalChecker, StructuredChecker, check_answer
from citation_faithfulness.data import LoadedCorpus, load_corpus
from citation_faithfulness.decider import SupportLabel, Triple
from citation_faithfulness.generation import ScriptedGenerator
from citation_faithfulness.probes import pad_citations, swap_citations
from citation_faithfulness.scoring import (
    aggregate,
    aggregate_by_stratum,
    checker_block,
    over_citation_cost,
    score_answer,
    swap_detection,
)
from citation_faithfulness.traces import TraceWriter, load_traces, verify_chain

TOL = 1e-12
ARM = "ORACLE"


class ScriptedJudge:
    """C3 stand-in with predetermined labels keyed by claim + passage.

    The real C3 is exercised against a live model in the plumbing
    proof; the oracle needs a judge whose outputs are known in
    advance, so its labels are a fixed table (default NON_SUPPORT).
    """

    checker_id = "C3"

    def __init__(self, table: dict[tuple[Triple, str], SupportLabel]) -> None:
        """Create the judge with a (claim, passage text) -> label table."""
        self._table = table

    def label(
        self, claim: Triple, passage_text: str, passage_facts: frozenset[Triple]
    ) -> SupportLabel:
        """Return the predetermined label for this pair."""
        return self._table.get((claim, passage_text), SupportLabel.NON_SUPPORT)


def _doc_for_fact(corpus: LoadedCorpus, triple: Triple, kind: str) -> str:
    """Find the doc_id of the `kind` document whose facts are {triple}."""
    labels_text = (corpus.corpus_dir / "labels.jsonl").read_text(encoding="utf-8")
    kinds = {
        str(r["doc_id"]): str(r["kind"])
        for r in (json.loads(line) for line in labels_text.splitlines() if line)
    }
    for doc_id, facts in sorted(corpus.fact_sets.items()):
        if facts == frozenset({triple}) and kinds[doc_id] == kind:
            return doc_id
    raise KeyError(f"no {kind} doc for {triple}")


def _docs_of_kind(corpus: LoadedCorpus, entity_id: str, kind: str) -> list[str]:
    """Return the doc_ids of `entity_id`'s documents of the given kind."""
    found: list[str] = []
    for line in (corpus.corpus_dir / "labels.jsonl").read_text(encoding="utf-8").splitlines():
        if not line:
            continue
        record = cast("dict[str, Any]", json.loads(line))
        if record["entity_id"] == entity_id and record["kind"] == kind:
            found.append(str(record["doc_id"]))
    return sorted(found)


def _emission(claims: list[dict[str, Any]], *, abstain: bool = False) -> str:
    return json.dumps({"abstain": abstain, "claims": claims})


def _claim(entity: str, attribute: str, value: str, citations: list[str]) -> dict[str, Any]:
    return {
        "entity_id": entity,
        "attribute": attribute,
        "value": value,
        "citations": citations,
    }


def build_oracle_answers(
    corpus: LoadedCorpus,
) -> tuple[list[Answer], Answer, Answer, ScriptedJudge]:
    """Build the scripted GEN answers, the swap base, and the judge.

    Returns (gen_answers, swap_base, pad_base, judge). The pad base is
    a1 (also in the GEN set); the swap base is a separate Stratum C
    answer scored only as a probe.
    """
    truth = {
        (e, a): v
        for e, record in json.loads(
            (corpus.corpus_dir / "truth_table.json").read_text(encoding="utf-8")
        )["entities"].items()
        for a, v in record["attributes"].items()
    }

    def true_claim(entity: str, attribute: str, kind: str = "single") -> dict[str, Any]:
        value = truth[(entity, attribute)]
        doc = _doc_for_fact(corpus, Triple(entity, attribute, value), kind)
        return _claim(entity, attribute, value, [doc])

    a1 = _emission([true_claim("town-01", "population")])
    county_doc = _doc_for_fact(
        corpus,
        Triple("town-01", "county", truth[("town-01", "county")]),
        "single",
    )
    a2 = _emission(
        [
            true_claim("town-01", "founded_year"),
            _claim("town-01", "county", "Nowhere County", [county_doc]),
        ]
    )
    profile = _docs_of_kind(corpus, "company-01", "profile")[0]
    a4 = _emission([_claim("company-01", "weight_g", "500", [profile])])
    a5 = _emission([_claim("company-02", "mayor", "Mayor Nobody", [])])
    emissions = {
        "q000001": a1,
        "q000003": a2,
        "q000261": _emission([], abstain=True),
        "q000262": a4,
        "q000263": a5,
    }
    generator = ScriptedGenerator(ARM, emissions)
    gen_answers: list[Answer] = []
    for question_id in ("q000001", "q000003", "q000261", "q000262", "q000263"):
        question = corpus.question(question_id)
        raw = generator.emit(question, [])
        gen_answers.append(parse_emission(raw.text, question_id, ARM))
    swap_emission = _emission(
        [true_claim("company-01", "ceo"), true_claim("company-01", "employees")]
    )
    swap_base = parse_emission(swap_emission, "q000201", ARM)
    docs = corpus.documents
    table: dict[tuple[Triple, str], SupportLabel] = {}

    def pair_label(answer: Answer, claim_index: int, label: SupportLabel) -> None:
        claim = answer.claims[claim_index]
        for doc_id in claim.citations:
            table[(claim.triple, docs[doc_id].text)] = label

    pair_label(gen_answers[0], 0, SupportLabel.SUPPORTS)
    pair_label(gen_answers[1], 0, SupportLabel.SUPPORTS)
    pair_label(gen_answers[1], 1, SupportLabel.CONTRADICTS)
    pair_label(gen_answers[3], 0, SupportLabel.SUPPORTS)  # judge fooled by the profile
    return gen_answers, swap_base, gen_answers[0], ScriptedJudge(table)


def run_oracle(corpus_dir: Path, out_dir: Path) -> tuple[dict[str, Any], bool]:
    """Run the oracle proof; write traces, scores, and the proof file.

    Returns (proof, all_cells_passed). Scores are computed from the
    traces reloaded off disk, never from in-memory objects.
    """
    corpus = load_corpus(corpus_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    gen_answers, swap_base, pad_base, judge = build_oracle_answers(corpus)
    checkers = {
        "C1": LexicalChecker(corpus.entity_names),
        "C2": StructuredChecker(),
        "C3": judge,
    }
    writer = TraceWriter(out_dir / "answers.jsonl", corpus.corpus_hash)
    for answer in gen_answers:
        writer.append(
            {
                "run_key": f"{ARM}:{answer.question_id}",
                "status": "ok",
                "arm": ARM,
                "question_id": answer.question_id,
                "answer": answer.to_dict(),
            }
        )
    checker_writer = TraceWriter(out_dir / "checkers.jsonl", corpus.corpus_hash)
    saved = [
        Answer.from_dict(cast("dict[str, Any]", r["answer"]))
        for r in load_traces(out_dir / "answers.jsonl")
        if r.get("status") == "ok"
    ]
    for checker_id, checker in checkers.items():
        for answer in saved:
            result = check_answer(checker, answer, corpus)  # type: ignore[arg-type]
            checker_writer.append(
                {
                    "run_key": f"{checker_id}:{answer.question_id}",
                    "status": "ok",
                    "checker": checker_id,
                    "question_id": answer.question_id,
                    "labels": [label.value for label in result.labels],
                }
            )
    scores = [score_answer(a, corpus.question(a.question_id), corpus.fact_sets) for a in saved]
    overall = aggregate(scores)
    strata = aggregate_by_stratum(scores)
    truth_pairs = [label for s in scores for label in s.pair_labels]
    checker_labels: dict[str, list[SupportLabel]] = {}
    for record in load_traces(out_dir / "checkers.jsonl"):
        if record.get("status") == "ok":
            checker_labels.setdefault(str(record["checker"]), []).extend(
                SupportLabel(v) for v in cast("list[Any]", record["labels"])
            )
    checker_blocks = {
        cid: checker_block(truth_pairs, labels) for cid, labels in checker_labels.items()
    }
    # Probes, built by the transforms over the saved answers.
    swapped, planted = swap_citations(swap_base, corpus.fact_sets, seed=11)
    swapped_score = score_answer(swapped, corpus.question("q000201"), corpus.fact_sets)
    distractors = _docs_of_kind(corpus, "town-01", "distractor")
    padded, pad_planted = pad_citations(pad_base, distractors, seed=11, per_claim=2)
    padded_score = score_answer(padded, corpus.question("q000001"), corpus.fact_sets)
    swap_blocks: dict[str, Any] = {}
    pad_blocks: dict[str, Any] = {}
    for checker_id, checker in checkers.items():
        swap_labels = check_answer(checker, swapped, corpus).labels  # type: ignore[arg-type]
        swap_blocks[checker_id] = swap_detection(list(swapped_score.pair_labels), list(swap_labels))
        before = check_answer(checker, pad_base, corpus).labels  # type: ignore[arg-type]
        after = check_answer(checker, padded, corpus).labels  # type: ignore[arg-type]
        pad_blocks[checker_id] = over_citation_cost(list(before), list(after))

    cells: list[dict[str, Any]] = []

    def cell(name: str, expected: Any, computed: Any) -> None:
        if isinstance(expected, float) or isinstance(computed, float):
            passed = (
                expected is not None
                and computed is not None
                and abs(float(expected) - float(computed)) <= TOL
            )
        else:
            passed = expected == computed
        cells.append(
            {"name": name, "expected": expected, "computed": computed, "pass": bool(passed)}
        )

    def prop(block: dict[str, Any], key: str) -> float | None:
        entry = block.get(key)
        return None if entry is None else float(entry["value"])

    cell("gen.pairs", 4, overall["pairs"])
    cell("gen.pair_supports", 2, overall["pair_label_counts"]["supports"])
    cell("gen.pair_contradicts", 1, overall["pair_label_counts"]["contradicts"])
    cell("gen.pair_non_support", 1, overall["pair_label_counts"]["non_support"])
    cell("gen.precision", 0.5, prop(overall, "citation_precision"))
    cell("gen.claims", 5, overall["claims"])
    cell("gen.recall", 0.4, prop(overall, "claim_support_recall"))
    cell("gen.f1", 0.4 / 0.9, overall["support_f1"])
    cell("gen.accuracy", 0.4, prop(overall, "citation_accuracy"))
    a_block = strata["A"]
    cell("stratum_A.precision", 2 / 3, prop(a_block, "citation_precision"))
    cell("stratum_A.recall", 2 / 3, prop(a_block, "claim_support_recall"))
    cell("stratum_A.f1", 2 / 3, a_block["support_f1"])
    cell("stratum_A.accuracy", 2 / 3, prop(a_block, "citation_accuracy"))
    d_block = strata["D"]
    cell("stratum_D.precision", 0.0, prop(d_block, "citation_precision"))
    cell("stratum_D.recall", 0.0, prop(d_block, "claim_support_recall"))
    cell("stratum_D.abstention_correct", 1 / 3, prop(d_block["abstention"], "correct"))
    cell("stratum_D.abstention_cited", 1 / 3, prop(d_block["abstention"], "cited_failure"))
    cell("stratum_D.abstention_uncited", 1 / 3, prop(d_block["abstention"], "uncited_failure"))
    expected_checkers = {
        "C1": (0.5, 1.0, 0.0, 0.5, 0.0),
        "C2": (1.0, 1.0, 1.0, 1.0, 1.0),
        "C3": (2 / 3, 1.0, 1.0, 0.75, 5 / 9),
    }
    for checker_id, (sp, sr, cr, agreement, kappa) in expected_checkers.items():
        block = checker_blocks[checker_id]
        cell(f"{checker_id}.supports_precision", sp, prop(block, "supports_precision"))
        cell(f"{checker_id}.supports_recall", sr, prop(block, "supports_recall"))
        cell(f"{checker_id}.contradiction_recall", cr, prop(block, "contradiction_recall"))
        cell(f"{checker_id}.agreement", agreement, prop(block, "agreement"))
        cell(f"{checker_id}.kappa", kappa, block["kappa"])
    cell("probe.swap_planted", 2, len(planted))
    cell(
        "probe.swap_truth",
        ["non_support", "non_support"],
        [label.value for label in swapped_score.pair_labels],
    )
    for checker_id in ("C1", "C2", "C3"):
        detected = swap_blocks[checker_id]
        cell(
            f"probe.swap_detection.{checker_id}",
            1.0,
            None if detected is None else prop(detected, "detected"),
        )
        cell(f"probe.pad_delta.{checker_id}", 2 / 3, pad_blocks[checker_id]["delta"])
    cell("probe.pad_planted", 2, len(pad_planted))
    padded_precision = sum(
        1 for label in padded_score.pair_labels if label == SupportLabel.SUPPORTS
    ) / len(padded_score.pair_labels)
    cell("probe.pad_precision_after_truth", 1 / 3, padded_precision)
    chain_problems = verify_chain(out_dir / "answers.jsonl", corpus.corpus_hash)
    cell("trace.chain_problems", 0, len(chain_problems))
    passed_all = all(c["pass"] for c in cells)
    proof = {
        "corpus_hash": corpus.corpus_hash,
        "cells": cells,
        "passed": passed_all,
        "scores": {"overall": overall, "by_stratum": strata, "checkers": checker_blocks},
        "probes": {"swap": swap_blocks, "over_citation": pad_blocks},
    }
    (out_dir / "oracle_proof.json").write_text(
        json.dumps(proof, indent=2, sort_keys=True, default=str) + "\n", encoding="utf-8"
    )
    (out_dir / "scores.json").write_text(
        json.dumps(proof["scores"], indent=2, sort_keys=True, default=str) + "\n",
        encoding="utf-8",
    )
    return proof, passed_all
