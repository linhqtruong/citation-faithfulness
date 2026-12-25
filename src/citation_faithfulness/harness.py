"""Stage 2 harness driver: generation, checking, and scoring runs.

Pipeline (SPEC sections 5, 6, 8, 9): verify the frozen corpus ->
retrieve top-5 -> generate per arm (structured emission; G2 closed
book + deterministic attacher) -> save hash-chained answer traces with
per-item resume -> run checker arms over the saved answers -> score
everything from the saved traces with the deterministic scorers. A
model missing on its host records the whole run not_run with the
``/api/tags`` evidence; transport and parse failures record per-item
model_failure artefacts that are excluded from scoring and reported,
never silently retried into a different sample.
"""

from __future__ import annotations

import argparse
import json
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, cast

from citation_faithfulness.answers import Answer
from citation_faithfulness.checkers import (
    LexicalChecker,
    LLMJudgeChecker,
    StructuredChecker,
    check_answer,
)
from citation_faithfulness.data import LoadedCorpus, load_corpus
from citation_faithfulness.decider import SupportLabel
from citation_faithfulness.generation import Attacher, OllamaGenerator, run_generator
from citation_faithfulness.ollama import OllamaClient
from citation_faithfulness.retrieval import BM25Index
from citation_faithfulness.scoring import (
    aggregate,
    aggregate_by_stratum,
    checker_block,
    score_answer,
)
from citation_faithfulness.traces import TraceWriter, load_traces, verify_chain

CHECKER_IDS = ("C1", "C2", "C3")


@dataclass
class RunOutcome:
    """Counts and artefacts of one generation pass."""

    completed: int = 0
    skipped: int = 0
    failures: list[dict[str, Any]] = field(default_factory=list)
    not_run: dict[str, Any] | None = None


def build_generator(client: OllamaClient, model: str, arm: str) -> OllamaGenerator:
    """Build the Ollama generator for one arm."""
    return OllamaGenerator(client, model, arm)


def run_generation(
    corpus: LoadedCorpus,
    out_dir: Path,
    client: OllamaClient,
    model: str,
    arms: list[str],
    question_ids: list[str],
) -> RunOutcome:
    """Generate answers for `arms` x `question_ids` into `out_dir`.

    The corpus hash was verified at load; the model digest is resolved
    before any item runs, and a missing model aborts the pass as a
    recorded not_run (SPEC section 10, rule 5).
    """
    outcome = RunOutcome()
    try:
        ref = client.model_ref(model)
    except LookupError:
        outcome.not_run = {
            "reason": f"model {model!r} not served by the host",
            "tags_evidence": [
                {"name": m.get("name"), "digest": m.get("digest")} for m in client.tags()
            ],
        }
        return outcome
    index = BM25Index({d.doc_id: d.text for d in corpus.documents.values()})
    attacher = Attacher(corpus.entity_names)
    writer = TraceWriter(out_dir / "answers.jsonl", corpus.corpus_hash)
    existing = {str(r["run_key"]): r for r in load_traces(out_dir / "answers.jsonl")}
    ok_keys = {k for k, r in existing.items() if r.get("status") == "ok"}
    for arm in arms:
        generator = build_generator(client, ref.name, arm)
        for question_id in question_ids:
            run_key = f"{arm}:{question_id}"
            if run_key in ok_keys:
                outcome.skipped += 1
                continue
            question = corpus.question(question_id)
            passages = [corpus.documents[d] for d, _ in index.search(question.text)]
            started = time.monotonic()
            try:
                answer = run_generator(generator, question, passages, attacher)
            except Exception as exc:  # transport or parse failure: artefact
                record = {
                    "run_key": run_key,
                    "status": "model_failure",
                    "arm": arm,
                    "question_id": question_id,
                    "error": f"{type(exc).__name__}: {exc}",
                    "latency_s": time.monotonic() - started,
                }
                writer.append(record)
                outcome.failures.append(record)
                continue
            writer.append(
                {
                    "run_key": run_key,
                    "status": "ok",
                    "arm": arm,
                    "question_id": question_id,
                    "model_name": ref.name,
                    "model_digest": ref.digest,
                    "retrieved": [p.doc_id for p in passages],
                    "answer": answer.to_dict(),
                }
            )
            outcome.completed += 1
    return outcome


def run_checkers(
    corpus: LoadedCorpus,
    out_dir: Path,
    client: OllamaClient | None,
    model: str | None,
    checker_ids: list[str],
) -> dict[str, Any]:
    """Run checker arms over the saved answers; returns a summary.

    C3 needs a model: its digest is resolved first, and a missing
    model records C3 not_run with tags evidence while C1/C2 proceed.
    A transport failure on an item records a model_failure artefact
    for that item (excluded from scoring, re-runnable on resume);
    non-transport exceptions are bugs and propagate.
    """
    answers = [
        Answer.from_dict(cast("dict[str, Any]", r["answer"]))
        for r in load_traces(out_dir / "answers.jsonl")
        if r.get("status") == "ok"
    ]
    writer = TraceWriter(out_dir / "checkers.jsonl", corpus.corpus_hash)
    existing = {str(r["run_key"]): r for r in load_traces(out_dir / "checkers.jsonl")}
    ok_keys = {k for k, r in existing.items() if r.get("status") == "ok"}
    summary: dict[str, Any] = {"completed": 0, "skipped": 0, "not_run": {}, "failures": []}
    checkers: dict[str, Any] = {
        "C1": LexicalChecker(corpus.entity_names),
        "C2": StructuredChecker(),
    }
    if "C3" in checker_ids:
        if client is None or model is None:
            summary["not_run"]["C3"] = {"reason": "no judge client configured"}
        else:
            try:
                ref = client.model_ref(model)
                checkers["C3"] = LLMJudgeChecker(client, ref.name, corpus.entity_names)
            except LookupError:
                summary["not_run"]["C3"] = {
                    "reason": f"judge model {model!r} not served by the host",
                    "tags_evidence": [
                        {"name": m.get("name"), "digest": m.get("digest")} for m in client.tags()
                    ],
                }
    for checker_id in checker_ids:
        checker = checkers.get(checker_id)
        if checker is None:
            continue
        for answer in answers:
            run_key = f"{checker_id}:{answer.arm}:{answer.question_id}"
            if run_key in ok_keys:
                summary["skipped"] += 1
                continue
            try:
                result = check_answer(checker, answer, corpus)
            except OSError as exc:  # transport failure (C3): artefact
                record = {
                    "run_key": run_key,
                    "status": "model_failure",
                    "checker": checker_id,
                    "arm": answer.arm,
                    "question_id": answer.question_id,
                    "error": f"{type(exc).__name__}: {exc}",
                }
                writer.append(record)
                summary.setdefault("failures", []).append(record)
                continue
            writer.append(
                {
                    "run_key": run_key,
                    "status": "ok",
                    "checker": checker_id,
                    "arm": answer.arm,
                    "question_id": answer.question_id,
                    "labels": [label.value for label in result.labels],
                    "prompt_tokens": result.prompt_tokens,
                    "completion_tokens": result.completion_tokens,
                    "latency_s": result.latency_s,
                    "parse_failures": result.parse_failures,
                }
            )
            summary["completed"] += 1
    return summary


def score_saved(out_dir: Path, corpus: LoadedCorpus) -> dict[str, Any]:
    """Score a run purely from its saved traces (SPEC section 8)."""
    answer_records = [r for r in load_traces(out_dir / "answers.jsonl") if r.get("status") == "ok"]
    answers = [Answer.from_dict(cast("dict[str, Any]", r["answer"])) for r in answer_records]
    scores = [
        score_answer(answer, corpus.question(answer.question_id), corpus.fact_sets)
        for answer in answers
    ]
    truth_by_answer: dict[str, list[SupportLabel]] = {}
    for answer, score in zip(answers, scores, strict=True):
        truth_by_answer[f"{answer.arm}:{answer.question_id}"] = list(score.pair_labels)
    checker_scores: dict[str, Any] = {}
    for record in load_traces(out_dir / "checkers.jsonl"):
        if record.get("status") != "ok":
            continue
        key = f"{record['arm']}:{record['question_id']}"
        entry = checker_scores.setdefault(str(record["checker"]), {"truth": [], "predicted": []})
        entry["truth"].extend(t.value for t in truth_by_answer.get(key, []))
        entry["predicted"].extend(str(v) for v in cast("list[Any]", record["labels"]))
    checker_blocks: dict[str, Any] = {}
    for checker_id, entry in checker_scores.items():
        truth = [SupportLabel(v) for v in entry["truth"]]
        predicted = [SupportLabel(v) for v in entry["predicted"]]
        checker_blocks[checker_id] = checker_block(truth, predicted)
    by_arm: dict[str, Any] = {}
    for arm in sorted({a.arm for a in answers}):
        by_arm[arm] = aggregate([s for s in scores if s.arm == arm])
    verified = sum(1 for s in scores for v in s.claim_verdicts if v.supported)
    gen_tokens = sum(a.prompt_tokens + a.completion_tokens for a in answers)
    return {
        "corpus_hash": corpus.corpus_hash,
        "overall": aggregate(scores),
        "by_stratum": aggregate_by_stratum(scores),
        "by_arm": by_arm,
        "checkers": checker_blocks,
        "cost": {
            "generation_tokens": gen_tokens,
            "generation_latency_s": sum(a.latency_s for a in answers),
            "verified_claims": verified,
            "generation_tokens_per_verified_claim": (gen_tokens / verified if verified else None),
        },
    }


def write_scores(out_dir: Path, corpus: LoadedCorpus) -> dict[str, Any]:
    """Score the saved run and write scores.json + a run manifest."""
    scores = score_saved(out_dir, corpus)
    (out_dir / "scores.json").write_text(
        json.dumps(scores, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    return scores


def main(argv: list[str] | None = None) -> int:
    """Harness CLI: `plumbing` (small real-model proof) or `oracle`."""
    parser = argparse.ArgumentParser(prog="harness")
    sub = parser.add_subparsers(dest="command", required=True)
    for name in ("plumbing", "run"):
        cmd = sub.add_parser(name)
        cmd.add_argument("--corpus", type=Path, default=Path("corpus/v1.0.0"))
        cmd.add_argument("--out", type=Path, required=True)
        cmd.add_argument("--host", required=True)
        cmd.add_argument("--model", required=True)
        cmd.add_argument("--arms", default="G0,G1,G2")
        cmd.add_argument("--checkers", default="C1,C2,C3")
        cmd.add_argument("--questions", default="")
    sub.add_parser("oracle").add_argument("--corpus", type=Path, default=Path("corpus/v1.0.0"))
    sub.choices["oracle"].add_argument(
        "--out", type=Path, default=Path("results/stage2-oracle-proof")
    )
    args = parser.parse_args(argv)
    if args.command == "oracle":
        from citation_faithfulness.oracle import run_oracle

        proof, passed = run_oracle(args.corpus, args.out)
        print(json.dumps({"oracle_passed": passed, "cells": len(proof["cells"])}))
        return 0 if passed else 1
    corpus = load_corpus(args.corpus)
    client = OllamaClient(args.host)
    arms = [a.strip() for a in str(args.arms).split(",") if a.strip()]
    checker_ids = [c.strip() for c in str(args.checkers).split(",") if c.strip()]
    if args.command == "plumbing":
        question_ids = ["q000001", "q000121", "q000202", "q000263"]
    else:
        question_ids = (
            [q.strip() for q in str(args.questions).split(",") if q.strip()]
            if args.questions
            else [q.question_id for q in corpus.questions]
        )
    args.out.mkdir(parents=True, exist_ok=True)
    outcome = run_generation(corpus, args.out, client, str(args.model), arms, question_ids)
    manifest: dict[str, Any] = {
        "corpus_hash": corpus.corpus_hash,
        "host": args.host,
        "model": args.model,
        "arms": arms,
        "questions": question_ids,
        "generation": {
            "completed": outcome.completed,
            "skipped": outcome.skipped,
            "failures": outcome.failures,
            "not_run": outcome.not_run,
        },
    }
    if outcome.not_run is None:
        manifest["checkers"] = run_checkers(corpus, args.out, client, str(args.model), checker_ids)
        manifest["scores"] = write_scores(args.out, corpus)
        manifest["chain_problems"] = verify_chain(args.out / "answers.jsonl", corpus.corpus_hash)
    (args.out / "manifest.json").write_text(
        json.dumps(manifest, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    print(json.dumps({"completed": outcome.completed, "not_run": outcome.not_run is not None}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
