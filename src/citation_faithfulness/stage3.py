"""Stage 3 driver: probe construction and full campaign scoring.

The generator campaign itself runs through the Stage 2 harness CLI
(``harness run``: generation + C1/C2/C3 over every saved answer, with
per-item resume). This module adds what the harness does not do:

- **Probe construction (SPEC section 6).** The swap and over-citation
  transforms are applied to the saved Stratum A answers and written as
  hash-chained probe traces, so the checkers can be re-run over them
  through the same ``run_checkers`` path as the campaign itself.
- **Full scoring.** Every Stage 3 number is recomputed here from the
  saved traces only: per-arm and per-stratum aggregates and their
  cross-tab, checker blocks with per-checker cost accounting, probe
  scores, and cost per verified claim. ``report`` writes
  ``scores_full.json`` and a script-generated ``RESULTS.md``; no number
  in either is transcribed by hand (SPEC section 10, rule 4).

Transport failures in the campaign traces are artefacts: they are
counted and listed in the report header, and excluded from scoring,
never silently retried into a different sample (rule 6).
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any, cast

from citation_faithfulness.answers import Answer
from citation_faithfulness.data import LoadedCorpus, load_corpus
from citation_faithfulness.decider import SupportLabel, Triple
from citation_faithfulness.harness import run_checkers
from citation_faithfulness.ollama import OllamaClient
from citation_faithfulness.probes import pad_citations, swap_citations
from citation_faithfulness.scoring import (
    _proportion,
    aggregate,
    checker_block,
    over_citation_cost,
    score_answer,
    swap_detection,
)
from citation_faithfulness.traces import TraceWriter, load_traces, verify_chain

SEED_BASE = 20261225
CHECKER_IDS = ("C1", "C2", "C3")


def _ok_answers(directory: Path) -> list[Answer]:
    """Load the successfully generated answers saved in `directory`."""
    return [
        Answer.from_dict(cast("dict[str, Any]", r["answer"]))
        for r in load_traces(directory / "answers.jsonl")
        if r.get("status") == "ok"
    ]


def _distractor_ids(corpus: LoadedCorpus, entity_id: str) -> list[str]:
    """Doc ids of `entity_id`'s distractor documents (empty fact set)."""
    return sorted(
        doc_id
        for doc_id, facts in corpus.fact_sets.items()
        if not facts and corpus.documents[doc_id].entity_id == entity_id
    )


def build_probes(corpus: LoadedCorpus, campaign_dir: Path, probes_dir: Path) -> dict[str, Any]:
    """Apply the swap and padding transforms to saved Stratum A answers.

    Writes hash-chained probe traces under `probes_dir`/{swap,pad} in
    the harness's answer-record shape, so `run_checkers` consumes them
    unchanged. Deterministic per (seed, answer): re-running resumes
    against the existing chains and rebuilds nothing.
    """
    base = [a for a in _ok_answers(campaign_dir) if corpus.question(a.question_id).stratum == "A"]
    base.sort(key=lambda a: (a.arm, a.question_id))
    manifest: dict[str, Any] = {
        "corpus_hash": corpus.corpus_hash,
        "seed_base": SEED_BASE,
        "base_answers": len(base),
        "swap": {"answers": 0, "planted_pairs": 0, "no_swap_possible": 0},
        "pad": {"answers": 0, "planted_pairs": 0},
    }
    swap_writer = TraceWriter(probes_dir / "swap" / "answers.jsonl", corpus.corpus_hash)
    pad_writer = TraceWriter(probes_dir / "pad" / "answers.jsonl", corpus.corpus_hash)
    for index, answer in enumerate(base):
        run_key = f"{answer.arm}:{answer.question_id}"
        swapped, planted = swap_citations(answer, corpus.fact_sets, seed=SEED_BASE + index)
        if not planted:
            manifest["swap"]["no_swap_possible"] += 1
        else:
            manifest["swap"]["answers"] += 1
            manifest["swap"]["planted_pairs"] += len(planted)
            if run_key not in swap_writer.completed():
                swap_writer.append(
                    {
                        "run_key": run_key,
                        "status": "ok",
                        "arm": answer.arm,
                        "question_id": answer.question_id,
                        "planted": [[i, d] for i, d in planted],
                        "answer": swapped.to_dict(),
                    }
                )
        claims = []
        pad_planted: list[tuple[int, str]] = []
        for claim_index, claim in enumerate(answer.claims):
            single = Answer(
                question_id=answer.question_id,
                arm=answer.arm,
                claims=(claim,),
                abstained=answer.abstained,
                raw_text="",
            )
            padded_single, added = pad_citations(
                single,
                _distractor_ids(corpus, claim.triple.entity_id),
                seed=SEED_BASE + 100_000 + index * 100 + claim_index,
                per_claim=2,
            )
            claims.append(padded_single.claims[0])
            pad_planted.extend((claim_index, doc_id) for _, doc_id in added)
        padded = Answer(
            question_id=answer.question_id,
            arm=answer.arm,
            claims=tuple(claims),
            abstained=answer.abstained,
            raw_text=answer.raw_text,
            prompt_tokens=answer.prompt_tokens,
            completion_tokens=answer.completion_tokens,
            latency_s=answer.latency_s,
        )
        manifest["pad"]["answers"] += 1
        manifest["pad"]["planted_pairs"] += len(pad_planted)
        if run_key not in pad_writer.completed():
            pad_writer.append(
                {
                    "run_key": run_key,
                    "status": "ok",
                    "arm": answer.arm,
                    "question_id": answer.question_id,
                    "planted": [[i, d] for i, d in pad_planted],
                    "answer": padded.to_dict(),
                }
            )
    (probes_dir / "probes_manifest.json").write_text(
        json.dumps(manifest, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    return manifest


def _checker_labels(directory: Path) -> dict[tuple[str, str, str], list[SupportLabel]]:
    """Map (checker, arm, question_id) -> saved labels in `directory`."""
    labels: dict[tuple[str, str, str], list[SupportLabel]] = {}
    for record in load_traces(directory / "checkers.jsonl"):
        if record.get("status") != "ok":
            continue
        key = (str(record["checker"]), str(record["arm"]), str(record["question_id"]))
        labels[key] = [SupportLabel(str(v)) for v in cast("list[Any]", record["labels"])]
    return labels


def score_probes(corpus: LoadedCorpus, campaign_dir: Path, probes_dir: Path) -> dict[str, Any]:
    """Score the probes from the saved probe traces (SPEC section 8).

    Swap detection: over every swapped answer, the planted pairs are
    exactly its claim-citation pairs (the transform moves every cited
    claim's citations and the decider verified each moved pair
    non-supporting), so detection aggregates the decider's post-swap
    labels against each checker's labels on the same pairs.
    Over-citation cost: each checker's precision on the Stratum A base
    answers vs the same answers padded, under its own labels.
    """
    swap_dir, pad_dir = probes_dir / "swap", probes_dir / "pad"
    swap_labels = _checker_labels(swap_dir)
    pad_labels = _checker_labels(pad_dir)
    base_labels = _checker_labels(campaign_dir)
    swap_truth: list[SupportLabel] = []
    swap_pred: dict[str, list[SupportLabel]] = {c: [] for c in CHECKER_IDS}
    swap_answers = 0
    for record in load_traces(swap_dir / "answers.jsonl"):
        if record.get("status") != "ok":
            continue
        answer = Answer.from_dict(cast("dict[str, Any]", record["answer"]))
        truth = list(
            score_answer(answer, corpus.question(answer.question_id), corpus.fact_sets).pair_labels
        )
        present = [c for c in CHECKER_IDS if (c, answer.arm, answer.question_id) in swap_labels]
        if not present:
            continue
        swap_answers += 1
        swap_truth.extend(truth)
        for checker_id in present:
            swap_pred[checker_id].extend(swap_labels[(checker_id, answer.arm, answer.question_id)])
    pad_before: dict[str, list[SupportLabel]] = {c: [] for c in CHECKER_IDS}
    pad_after: dict[str, list[SupportLabel]] = {c: [] for c in CHECKER_IDS}
    pad_answers = 0
    for record in load_traces(pad_dir / "answers.jsonl"):
        if record.get("status") != "ok":
            continue
        answer = Answer.from_dict(cast("dict[str, Any]", record["answer"]))
        present = [
            c
            for c in CHECKER_IDS
            if (c, answer.arm, answer.question_id) in pad_labels
            and (c, answer.arm, answer.question_id) in base_labels
        ]
        if not present:
            continue
        pad_answers += 1
        for checker_id in present:
            pad_before[checker_id].extend(base_labels[(checker_id, answer.arm, answer.question_id)])
            pad_after[checker_id].extend(pad_labels[(checker_id, answer.arm, answer.question_id)])
    return {
        "swap": {
            "answers": swap_answers,
            "planted_pairs": len(swap_truth),
            "per_checker": {
                c: swap_detection(swap_truth, swap_pred[c]) for c in CHECKER_IDS if swap_pred[c]
            },
        },
        "over_citation": {
            "answers": pad_answers,
            "per_checker": {
                c: over_citation_cost(pad_before[c], pad_after[c])
                for c in CHECKER_IDS
                if pad_before[c]
            },
        },
    }


def full_scores(
    corpus: LoadedCorpus, campaign_dir: Path, probes_dir: Path | None
) -> dict[str, Any]:
    """Compute the full Stage 3 score pack from the saved traces."""
    answer_records = load_traces(campaign_dir / "answers.jsonl")
    answers = [
        Answer.from_dict(cast("dict[str, Any]", r["answer"]))
        for r in answer_records
        if r.get("status") == "ok"
    ]
    failures = [r for r in answer_records if r.get("status") == "model_failure"]
    ok_keys = {str(r["run_key"]) for r in answer_records if r.get("status") == "ok"}
    still_failing = [r for r in failures if str(r.get("run_key")) not in ok_keys]
    scores = [score_answer(a, corpus.question(a.question_id), corpus.fact_sets) for a in answers]
    by_arm = {
        arm: aggregate([s for s in scores if s.arm == arm])
        for arm in sorted({a.arm for a in answers})
    }
    by_stratum = {
        stratum: aggregate([s for s in scores if s.stratum == stratum])
        for stratum in sorted({s.stratum for s in scores})
    }
    by_arm_stratum = {
        arm: {
            stratum: aggregate([s for s in scores if s.arm == arm and s.stratum == stratum])
            for stratum in sorted({s.stratum for s in scores if s.arm == arm})
        }
        for arm in sorted({a.arm for a in answers})
    }
    truth_by_key: dict[str, list[SupportLabel]] = {}
    for answer, score in zip(answers, scores, strict=True):
        truth_by_key[f"{answer.arm}:{answer.question_id}"] = list(score.pair_labels)
    checker_records = [
        r for r in load_traces(campaign_dir / "checkers.jsonl") if r.get("status") == "ok"
    ]
    checker_data: dict[str, dict[str, Any]] = {}
    for record in checker_records:
        checker_id = str(record["checker"])
        entry = checker_data.setdefault(
            checker_id,
            {"truth": [], "predicted": [], "tokens": 0, "latency_s": 0.0, "parse_failures": 0},
        )
        key = f"{record['arm']}:{record['question_id']}"
        entry["truth"].extend(t.value for t in truth_by_key.get(key, []))
        entry["predicted"].extend(str(v) for v in cast("list[Any]", record["labels"]))
        entry["tokens"] += int(record.get("prompt_tokens", 0)) + int(
            record.get("completion_tokens", 0)
        )
        entry["latency_s"] += float(record.get("latency_s", 0.0))
        entry["parse_failures"] += int(record.get("parse_failures", 0))
    checker_blocks: dict[str, Any] = {}
    checker_cost: dict[str, Any] = {}
    for checker_id, entry in checker_data.items():
        truth = [SupportLabel(v) for v in entry["truth"]]
        predicted = [SupportLabel(v) for v in entry["predicted"]]
        checker_blocks[checker_id] = checker_block(truth, predicted)
        tp = sum(
            1 for t, p in zip(truth, predicted, strict=True) if t == p == SupportLabel.SUPPORTS
        )
        checker_cost[checker_id] = {
            "pairs_judged": len(truth),
            "tokens": entry["tokens"],
            "latency_s": entry["latency_s"],
            "parse_failures": entry["parse_failures"],
            "true_supported_pairs": tp,
            "tokens_per_judged_pair": (entry["tokens"] / len(truth) if truth else None),
            "tokens_per_verified_pair": (entry["tokens"] / tp if tp else None),
        }
    verified_claims = sum(1 for s in scores for v in s.claim_verdicts if v.supported)
    truth_table = json.loads((corpus.corpus_dir / "truth_table.json").read_text(encoding="utf-8"))
    true_triples = {
        Triple(entity_id=entity_id, attribute=attribute, value=value)
        for entity_id, record in truth_table["entities"].items()
        for attribute, value in record["attributes"].items()
    }
    claim_truth: dict[str, Any] = {}
    for arm in sorted({a.arm for a in answers}):
        arm_claims = [c for a in answers if a.arm == arm for c in a.claims]
        correct = sum(1 for c in arm_claims if c.triple in true_triples)
        claim_truth[arm] = {
            "claims": len(arm_claims),
            "true_value_claims": correct,
            "claim_value_accuracy": _proportion(correct, len(arm_claims)),
        }
    gen_tokens = sum(a.prompt_tokens + a.completion_tokens for a in answers)
    c3_tokens = int(checker_cost.get("C3", {}).get("tokens", 0))
    pack: dict[str, Any] = {
        "corpus_hash": corpus.corpus_hash,
        "answers_scored": len(answers),
        "generation_failure_artefacts": len(failures),
        "generation_failures": [
            {
                "run_key": r.get("run_key"),
                "error": r.get("error"),
                "latency_s": r.get("latency_s"),
            }
            for r in still_failing
        ],
        "overall": aggregate(scores),
        "by_arm": by_arm,
        "by_stratum": by_stratum,
        "by_arm_stratum": by_arm_stratum,
        "checkers": checker_blocks,
        "claim_truth": claim_truth,
        "cost": {
            "generation_tokens": gen_tokens,
            "generation_latency_s": sum(a.latency_s for a in answers),
            "verified_claims": verified_claims,
            "generation_tokens_per_verified_claim": (
                gen_tokens / verified_claims if verified_claims else None
            ),
            "checker_cost": checker_cost,
            "combined_tokens_per_verified_claim": (
                (gen_tokens + c3_tokens) / verified_claims if verified_claims else None
            ),
        },
        "chain_problems": {
            "answers": verify_chain(campaign_dir / "answers.jsonl", corpus.corpus_hash),
            "checkers": verify_chain(campaign_dir / "checkers.jsonl", corpus.corpus_hash),
        },
    }
    if probes_dir is not None and (probes_dir / "probes_manifest.json").exists():
        pack["probes"] = score_probes(corpus, campaign_dir, probes_dir)
        pack["chain_problems"]["probes_swap"] = verify_chain(
            probes_dir / "swap" / "answers.jsonl", corpus.corpus_hash
        )
        pack["chain_problems"]["probes_pad"] = verify_chain(
            probes_dir / "pad" / "answers.jsonl", corpus.corpus_hash
        )
    return pack


def _fmt(prop: dict[str, Any] | None) -> str:
    """Format a proportion block as value [Wilson CI] (n)."""
    if prop is None:
        return "n/a (n=0)"
    low, high = prop["wilson95"]
    return f"{prop['value']:.3f} [{low:.3f}, {high:.3f}] (n={prop['n']})"


def _fmt_num(value: float | int | None, digits: int = 1) -> str:
    return "n/a" if value is None else f"{value:.{digits}f}"


def render_results_md(pack: dict[str, Any], header: dict[str, Any]) -> str:
    """Render the Stage 3 results document from the score pack."""
    lines = [
        "# Stage 3 results — generator campaign + checker bake-off",
        "",
        f"Corpus: v1.0.0, hash `{pack['corpus_hash']}` (re-verified at load).",
        f"Generator and judge: {header.get('model')} on {header.get('host')}, "
        f"digest `{header.get('digest')}`, temperature 0.",
        "Transport note: the serving Ollama is the RTX host's "
        "(192.168.68.45); the direct M1 route flapped mid-campaign and "
        "later passes reached the same server, digest-verified per "
        "item, through an SSH tunnel (manifest host strings show the "
        "tunnel endpoint). See host_evidence.txt in this directory.",
        f"Answers scored: {pack['answers_scored']}; generation transport/parse "
        f"failure artefacts recorded and excluded: "
        f"{pack.get('generation_failure_artefacts', len(pack['generation_failures']))} "
        f"({len(pack['generation_failures'])} items never completed).",
        "Every number below is script-computed from the saved traces by "
        "`stage3.py report` (SPEC section 10, rule 4).",
        "",
        "## Generator arms (RQ1, RQ2)",
        "",
        "| Arm | Precision | Recall | F1 | Citation accuracy | "
        "Claim-value accuracy | Pairs (S/C/NS) | Claims |",
        "|---|---|---|---|---|---|---|---|",
    ]
    for arm, block in pack["by_arm"].items():
        counts = block["pair_label_counts"]
        truth = pack.get("claim_truth", {}).get(arm, {})
        lines.append(
            f"| {arm} | {_fmt(block['citation_precision'])} | "
            f"{_fmt(block['claim_support_recall'])} | {_fmt_num(block['support_f1'], 3)} | "
            f"{_fmt(block['citation_accuracy'])} | "
            f"{_fmt(truth.get('claim_value_accuracy'))} | {counts['supports']}/"
            f"{counts['contradicts']}/{counts['non_support']} | {block['claims']} |"
        )
    lines += [
        "",
        "## Per-stratum, per arm",
        "",
        "| Arm | Stratum | Precision | Recall | Accuracy | Pairs (S/C/NS) |",
        "|---|---|---|---|---|---|",
    ]
    for arm, strata in pack["by_arm_stratum"].items():
        for stratum, block in strata.items():
            counts = block["pair_label_counts"]
            lines.append(
                f"| {arm} | {stratum} | {_fmt(block['citation_precision'])} | "
                f"{_fmt(block['claim_support_recall'])} | {_fmt(block['citation_accuracy'])} | "
                f"{counts['supports']}/{counts['contradicts']}/{counts['non_support']} |"
            )
    lines += [
        "",
        "## Stratum D abstention (RQ4, DC6 categories)",
        "",
        "| Arm | Correct abstention | Cited failure | Uncited failure | Answers |",
        "|---|---|---|---|---|",
    ]
    for arm, strata in pack["by_arm_stratum"].items():
        abst = strata.get("D", {}).get("abstention")
        if abst:
            lines.append(
                f"| {arm} | {_fmt(abst['correct'])} | {_fmt(abst['cited_failure'])} | "
                f"{_fmt(abst['uncited_failure'])} | {abst['answers']} |"
            )
    lines += [
        "",
        "## Checker bake-off (RQ3; scored against the deterministic truth)",
        "",
        "| Checker | Supports P | Supports R | Contradiction recall | Agreement | Kappa | Pairs |",
        "|---|---|---|---|---|---|---|",
    ]
    for checker_id, block in pack["checkers"].items():
        kappa = block["kappa"]
        lines.append(
            f"| {checker_id} | {_fmt(block['supports_precision'])} | "
            f"{_fmt(block['supports_recall'])} | {_fmt(block['contradiction_recall'])} | "
            f"{_fmt(block['agreement'])} | {'n/a' if kappa is None else round(kappa, 3)} | "
            f"{block['pairs']} |"
        )
    if "probes" in pack:
        probes = pack["probes"]
        lines += [
            "",
            "## Probes (RQ4; applied to saved Stratum A outputs)",
            "",
            f"Swap probe: {probes['swap']['answers']} answers, "
            f"{probes['swap']['planted_pairs']} planted pairs (decider-verified "
            "label changes). Over-citation probe: "
            f"{probes['over_citation']['answers']} answers padded.",
            "",
            "| Checker | Swap detection | Precision before padding | After | Cost (delta) |",
            "|---|---|---|---|---|",
        ]
        for checker_id in CHECKER_IDS:
            det = probes["swap"]["per_checker"].get(checker_id)
            cost = probes["over_citation"]["per_checker"].get(checker_id)
            if det is None and cost is None:
                continue
            lines.append(
                f"| {checker_id} | {_fmt(det['detected'] if det else None)} | "
                f"{_fmt_num(cost['precision_before'] if cost else None, 3)} | "
                f"{_fmt_num(cost['precision_after'] if cost else None, 3)} | "
                f"{_fmt_num(cost['delta'] if cost else None, 3)} |"
            )
    cost = pack["cost"]
    lines += [
        "",
        "## Cost",
        "",
        f"- Generation: {cost['generation_tokens']} tokens over "
        f"{cost['generation_latency_s']:.1f} s; verified claims "
        f"{cost['verified_claims']}; generation tokens per verified claim "
        f"{_fmt_num(cost['generation_tokens_per_verified_claim'])}; combined "
        f"(generation + C3) tokens per verified claim "
        f"{_fmt_num(cost['combined_tokens_per_verified_claim'])}.",
    ]
    for checker_id, entry in cost["checker_cost"].items():
        lines.append(
            f"- {checker_id}: {entry['tokens']} tokens over {entry['pairs_judged']} "
            f"pairs ({_fmt_num(entry['tokens_per_judged_pair'], 2)} per pair, "
            f"{_fmt_num(entry['tokens_per_verified_pair'], 2)} per verified pair), "
            f"latency {entry['latency_s']:.1f} s, parse failures "
            f"{entry['parse_failures']}."
        )
    lines.append("")
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    """Stage 3 CLI: `probes` (build + check) and `report` (score)."""
    parser = argparse.ArgumentParser(prog="stage3")
    sub = parser.add_subparsers(dest="command", required=True)
    for name in ("probes", "report"):
        cmd = sub.add_parser(name)
        cmd.add_argument("--corpus", type=Path, default=Path("corpus/v1.0.0"))
        cmd.add_argument("--campaign", type=Path, default=Path("results/stage3-campaign"))
        cmd.add_argument("--probes-dir", type=Path, default=Path("results/stage3-probes"))
        cmd.add_argument("--host", default="http://192.168.68.45:11434")
        cmd.add_argument("--model", default="qwen3-vl:8b-instruct")
    args = parser.parse_args(argv)
    corpus = load_corpus(args.corpus)
    if args.command == "probes":
        manifest = build_probes(corpus, args.campaign, args.probes_dir)
        client = OllamaClient(str(args.host))
        summary: dict[str, Any] = {"build": manifest, "checkers": {}}
        for variant in ("swap", "pad"):
            summary["checkers"][variant] = run_checkers(
                corpus, args.probes_dir / variant, client, str(args.model), list(CHECKER_IDS)
            )
        print(json.dumps(summary, indent=2, sort_keys=True))
        return 0
    pack = full_scores(corpus, args.campaign, args.probes_dir)
    (args.campaign / "scores_full.json").write_text(
        json.dumps(pack, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    header: dict[str, Any] = {"host": str(args.host), "model": str(args.model), "digest": None}
    manifest_path = args.campaign / "manifest.json"
    if manifest_path.exists():
        saved = json.loads(manifest_path.read_text(encoding="utf-8"))
        header["host"] = saved.get("host", header["host"])
        header["model"] = saved.get("model", header["model"])
    for record in load_traces(args.campaign / "answers.jsonl"):
        if record.get("status") == "ok":
            header["digest"] = record.get("model_digest")
            break
    (args.campaign / "RESULTS.md").write_text(render_results_md(pack, header), encoding="utf-8")
    print(
        json.dumps(
            {
                "answers_scored": pack["answers_scored"],
                "generation_failures": len(pack["generation_failures"]),
                "chain_problems": pack["chain_problems"],
            }
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
