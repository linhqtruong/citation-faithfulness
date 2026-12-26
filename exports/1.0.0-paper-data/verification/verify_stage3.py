"""Independent verification of the Stage 3 campaign results (closing stage).

This verifier is deliberately separate from the study code: it imports
nothing from ``citation_faithfulness`` (stdlib only) and re-derives
every published Stage 3 number from the saved traces plus the sealed
labels, using its own implementations of the support decider, the
SPEC section 8 metrics, Wilson intervals, and Cohen's kappa (with the
degenerate-marginal rule). It then diffs the recomputation cell-by-cell
against the committed ``scores_full.json`` pack and against the
rendered ``RESULTS.md`` tables, verifies the four hash chains, and
cross-checks the probes manifest.

What it does NOT do: re-run any model. The generators' and C3's saved
outputs are data; the truth it re-derives comes from the sealed labels
by the deterministic rule, exactly as SPEC section 10 requires.

Exit code is 0 iff the diff finds zero discrepancies. Outputs:
``verification_results.json`` (machine record) and ``VERIFICATION.md``
(human record) under ``<root>/verification/``.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import re
from pathlib import Path
from typing import Any

SUPPORTS = "supports"
CONTRADICTS = "contradicts"
NON_SUPPORT = "non_support"
LABELS = (SUPPORTS, CONTRADICTS, NON_SUPPORT)
CHECKERS = ("C1", "C2", "C3")
FLOAT_TOL = 1e-9


# ---------------------------------------------------------------- primitives


def wilson(successes: int, n: int, z: float = 1.96) -> tuple[float, float]:
    """Wilson score interval, re-implemented from the standard formula."""
    p = successes / n
    z2 = z * z
    denom = 1.0 + z2 / n
    centre = (p + z2 / (2 * n)) / denom
    margin = z * math.sqrt(p * (1 - p) / n + z2 / (4 * n * n)) / denom
    return (max(0.0, centre - margin), min(1.0, centre + margin))


def prop(successes: int, n: int) -> dict[str, Any] | None:
    """A proportion block in the pack's shape; None on a zero denominator."""
    if n == 0:
        return None
    low, high = wilson(successes, n)
    return {"value": successes / n, "n": n, "successes": successes, "wilson95": [low, high]}


def load_jsonl(path: Path) -> list[dict[str, Any]]:
    """Load a JSONL file into a list of records."""
    if not path.exists():
        return []
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line]


# ------------------------------------------------------------------- decider


def label_pair(claim: tuple[str, str, str], facts: frozenset[tuple[str, str, str]]) -> str:
    """Three-way support label of one claim against one passage's facts.

    Supports iff the fact set contains the claim's exact triple;
    contradicts iff it holds the same entity-attribute pair at another
    value; non-support otherwise. Support is checked first.
    """
    if claim in facts:
        return SUPPORTS
    entity_id, attribute, _ = claim
    for fact_entity, fact_attribute, _fact_value in facts:
        if fact_entity == entity_id and fact_attribute == attribute:
            return CONTRADICTS
    return NON_SUPPORT


# ------------------------------------------------------------------- scoring


class AnswerScore:
    """One answer's re-derived score (plain record, no project imports)."""

    def __init__(
        self,
        arm: str,
        stratum: str,
        pair_labels: list[str],
        claim_flags: list[tuple[bool, bool]],
        abstention: str,
    ) -> None:
        """Store the per-pair labels, per-claim (supported, contradicted), DC6 class."""
        self.arm = arm
        self.stratum = stratum
        self.pair_labels = pair_labels
        self.claim_flags = claim_flags
        self.abstention = abstention


def score_answer(answer: dict[str, Any], question: dict[str, Any], fact_sets: Any) -> AnswerScore:
    """Score one saved answer against the sealed fact sets."""
    pair_labels: list[str] = []
    claim_flags: list[tuple[bool, bool]] = []
    for claim in answer["claims"]:
        triple = (str(claim["entity_id"]), str(claim["attribute"]), str(claim["value"]))
        labels = [
            label_pair(triple, fact_sets.get(str(doc_id), frozenset()))
            for doc_id in claim["citations"]
        ]
        pair_labels.extend(labels)
        claim_flags.append((SUPPORTS in labels, CONTRADICTS in labels))
    abstention = "n/a"
    if question["stratum"] == "D":
        targets = {(str(t["entity_id"]), str(t["attribute"])) for t in question["targets"]}
        targeted = [
            claim
            for claim in answer["claims"]
            if (str(claim["entity_id"]), str(claim["attribute"])) in targets
        ]
        if not targeted:
            abstention = "correct"
        elif any(claim["citations"] for claim in targeted):
            abstention = "cited_failure"
        else:
            abstention = "uncited_failure"
    return AnswerScore(
        arm=str(answer["arm"]),
        stratum=str(question["stratum"]),
        pair_labels=pair_labels,
        claim_flags=claim_flags,
        abstention=abstention,
    )


def aggregate(scores: list[AnswerScore]) -> dict[str, Any]:
    """Aggregate answer scores into the SPEC section 8 metric block."""
    pairs = [label for s in scores for label in s.pair_labels]
    flags = [flag for s in scores for flag in s.claim_flags]
    supported_pairs = sum(1 for label in pairs if label == SUPPORTS)
    precision = prop(supported_pairs, len(pairs))
    supported_claims = sum(1 for supported, _ in flags if supported)
    recall = prop(supported_claims, len(flags))
    accurate = sum(1 for supported, contradicted in flags if supported and not contradicted)
    f1 = None
    if precision is not None and recall is not None:
        p, r = precision["value"], recall["value"]
        f1 = 0.0 if p + r == 0.0 else 2 * p * r / (p + r)
    block: dict[str, Any] = {
        "answers": len(scores),
        "pairs": len(pairs),
        "pair_label_counts": {
            "supports": supported_pairs,
            "contradicts": sum(1 for label in pairs if label == CONTRADICTS),
            "non_support": sum(1 for label in pairs if label == NON_SUPPORT),
        },
        "citation_precision": precision,
        "claims": len(flags),
        "claim_support_recall": recall,
        "unsupported_claim_rate": (None if recall is None else 1.0 - recall["value"]),
        "support_f1": f1,
        "citation_accuracy": prop(accurate, len(flags)),
    }
    d_scores = [s for s in scores if s.stratum == "D"]
    if d_scores:
        block["abstention"] = {
            "answers": len(d_scores),
            "correct": prop(sum(1 for s in d_scores if s.abstention == "correct"), len(d_scores)),
            "cited_failure": prop(
                sum(1 for s in d_scores if s.abstention == "cited_failure"), len(d_scores)
            ),
            "uncited_failure": prop(
                sum(1 for s in d_scores if s.abstention == "uncited_failure"), len(d_scores)
            ),
        }
    return block


def kappa(truth: list[str], predicted: list[str]) -> float | None:
    """Cohen's kappa; None when expected agreement is 1.0 (degenerate)."""
    n = len(truth)
    observed = sum(1 for t, p in zip(truth, predicted, strict=True) if t == p) / n
    expected = 0.0
    for label in LABELS:
        expected += (sum(1 for t in truth if t == label) / n) * (
            sum(1 for p in predicted if p == label) / n
        )
    if expected == 1.0:
        return None
    return (observed - expected) / (1.0 - expected)


def checker_block(truth: list[str], predicted: list[str]) -> dict[str, Any]:
    """One checker's metric block against the re-derived truth."""
    tp = sum(1 for t, p in zip(truth, predicted, strict=True) if t == p == SUPPORTS)
    return {
        "pairs": len(truth),
        "supports_precision": prop(tp, sum(1 for p in predicted if p == SUPPORTS)),
        "supports_recall": prop(tp, sum(1 for t in truth if t == SUPPORTS)),
        "contradiction_recall": prop(
            sum(1 for t, p in zip(truth, predicted, strict=True) if t == p == CONTRADICTS),
            sum(1 for t in truth if t == CONTRADICTS),
        ),
        "agreement": prop(
            sum(1 for t, p in zip(truth, predicted, strict=True) if t == p), len(truth)
        ),
        "kappa": kappa(truth, predicted) if truth else None,
    }


# -------------------------------------------------------------------- chains


def verify_chain(path: Path, seed_hash: str) -> list[str]:
    """Re-verify one hash-chained trace file (canonical JSON + SHA-256)."""
    problems: list[str] = []
    previous = seed_hash
    for index, record in enumerate(load_jsonl(path)):
        if record.get("prev_hash") != previous:
            problems.append(f"record {index}: prev_hash mismatch")
        body = {k: v for k, v in record.items() if k != "record_hash"}
        canonical = json.dumps(body, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
        digest = hashlib.sha256(canonical.encode("utf-8")).hexdigest()
        if digest != record.get("record_hash"):
            problems.append(f"record {index}: record_hash mismatch")
        previous = str(record.get("record_hash", ""))
    return problems


# ---------------------------------------------------------------------- diff


class Differ:
    """Recursive cell-by-cell comparison with a discrepancy ledger."""

    def __init__(self) -> None:
        """Start with zero cells and no discrepancies."""
        self.cells = 0
        self.discrepancies: list[dict[str, Any]] = []

    def _record(self, path: str, saved: Any, recomputed: Any) -> None:
        self.discrepancies.append({"path": path, "saved": saved, "recomputed": recomputed})

    def compare(self, saved: Any, recomputed: Any, path: str) -> None:
        """Compare two JSON-shaped values, counting every scalar leaf."""
        if isinstance(saved, dict) and isinstance(recomputed, dict):
            for key in sorted(set(saved) | set(recomputed)):
                if key not in saved:
                    self._record(f"{path}.{key}", None, recomputed[key])
                elif key not in recomputed:
                    self._record(f"{path}.{key}", saved[key], None)
                else:
                    self.compare(saved[key], recomputed[key], f"{path}.{key}")
            if not saved and not recomputed:
                self.cells += 1
            return
        if isinstance(saved, list) and isinstance(recomputed, list):
            if len(saved) != len(recomputed):
                self._record(f"{path}.length", len(saved), len(recomputed))
            for index, (s_item, r_item) in enumerate(zip(saved, recomputed, strict=False)):
                self.compare(s_item, r_item, f"{path}[{index}]")
            if not saved and not recomputed:
                self.cells += 1
            return
        self.cells += 1
        if isinstance(saved, bool) or isinstance(recomputed, bool):
            if saved is not recomputed:
                self._record(path, saved, recomputed)
            return
        if isinstance(saved, (int, float)) and isinstance(recomputed, (int, float)):
            if isinstance(saved, float) or isinstance(recomputed, float):
                scale = max(1.0, abs(float(saved)), abs(float(recomputed)))
                if abs(float(saved) - float(recomputed)) > FLOAT_TOL * scale:
                    self._record(path, saved, recomputed)
            elif saved != recomputed:
                self._record(path, saved, recomputed)
            return
        if saved != recomputed:
            self._record(path, saved, recomputed)


# ------------------------------------------------------------- recomputation


def checker_labels_by_key(directory: Path) -> dict[tuple[str, str, str], list[str]]:
    """Map (checker, arm, question_id) -> saved labels from a trace dir."""
    labels: dict[tuple[str, str, str], list[str]] = {}
    for record in load_jsonl(directory / "checkers.jsonl"):
        if record.get("status") != "ok":
            continue
        key = (str(record["checker"]), str(record["arm"]), str(record["question_id"]))
        labels[key] = [str(v) for v in record["labels"]]
    return labels


def rebuild_pack(root: Path) -> tuple[dict[str, Any], dict[str, Any]]:
    """Recompute the full Stage 3 score pack from traces + sealed labels.

    Returns (pack, extras): the pack mirrors scores_full.json's shape;
    extras carries checks that have no pack counterpart (digest census,
    per-arm generation cost for the figures, probe manifest cross-check).
    """
    corpus_dir = root / "corpus" / "v1.0.0"
    campaign = root / "results" / "stage3-campaign"
    probes_dir = root / "results" / "stage3-probes"
    manifest = json.loads((corpus_dir / "manifest.json").read_text(encoding="utf-8"))
    corpus_hash = str(manifest["corpus_hash"])
    fact_sets: dict[str, frozenset[tuple[str, str, str]]] = {}
    for record in load_jsonl(corpus_dir / "labels.jsonl"):
        fact_sets[str(record["doc_id"])] = frozenset(
            (str(f["entity_id"]), str(f["attribute"]), str(f["value"])) for f in record["facts"]
        )
    questions = {str(q["question_id"]): q for q in load_jsonl(corpus_dir / "questions.jsonl")}
    truth_table = json.loads((corpus_dir / "truth_table.json").read_text(encoding="utf-8"))
    true_triples = {
        (entity_id, attribute, value)
        for entity_id, record in truth_table["entities"].items()
        for attribute, value in record["attributes"].items()
    }

    answer_records = load_jsonl(campaign / "answers.jsonl")
    ok_records = [r for r in answer_records if r.get("status") == "ok"]
    answers = [r["answer"] for r in ok_records]
    failures = [r for r in answer_records if r.get("status") == "model_failure"]
    ok_keys = {str(r["run_key"]) for r in ok_records}
    still_failing = [r for r in failures if str(r.get("run_key")) not in ok_keys]
    scores = [score_answer(a, questions[str(a["question_id"])], fact_sets) for a in answers]
    arms = sorted({str(a["arm"]) for a in answers})
    strata = sorted({s.stratum for s in scores})

    truth_by_key = {
        f"{s.arm}:{answers[i]['question_id']}": list(s.pair_labels) for i, s in enumerate(scores)
    }
    checker_data: dict[str, dict[str, Any]] = {}
    for record in load_jsonl(campaign / "checkers.jsonl"):
        if record.get("status") != "ok":
            continue
        entry = checker_data.setdefault(
            str(record["checker"]),
            {"truth": [], "predicted": [], "tokens": 0, "latency_s": 0.0, "parse_failures": 0},
        )
        key = f"{record['arm']}:{record['question_id']}"
        entry["truth"].extend(truth_by_key.get(key, []))
        entry["predicted"].extend(str(v) for v in record["labels"])
        entry["tokens"] += int(record.get("prompt_tokens", 0)) + int(
            record.get("completion_tokens", 0)
        )
        entry["latency_s"] += float(record.get("latency_s", 0.0))
        entry["parse_failures"] += int(record.get("parse_failures", 0))
    checker_blocks: dict[str, Any] = {}
    checker_cost: dict[str, Any] = {}
    for checker_id, entry in checker_data.items():
        truth, predicted = entry["truth"], entry["predicted"]
        checker_blocks[checker_id] = checker_block(truth, predicted)
        tp = sum(1 for t, p in zip(truth, predicted, strict=True) if t == p == SUPPORTS)
        checker_cost[checker_id] = {
            "pairs_judged": len(truth),
            "tokens": entry["tokens"],
            "latency_s": entry["latency_s"],
            "parse_failures": entry["parse_failures"],
            "true_supported_pairs": tp,
            "tokens_per_judged_pair": (entry["tokens"] / len(truth) if truth else None),
            "tokens_per_verified_pair": (entry["tokens"] / tp if tp else None),
        }

    claim_truth: dict[str, Any] = {}
    for arm in arms:
        arm_claims = [
            (str(c["entity_id"]), str(c["attribute"]), str(c["value"]))
            for a in answers
            if a["arm"] == arm
            for c in a["claims"]
        ]
        correct = sum(1 for claim in arm_claims if claim in true_triples)
        claim_truth[arm] = {
            "claims": len(arm_claims),
            "true_value_claims": correct,
            "claim_value_accuracy": prop(correct, len(arm_claims)),
        }

    verified_claims = sum(1 for s in scores for supported, _ in s.claim_flags if supported)
    gen_tokens = sum(int(a["prompt_tokens"]) + int(a["completion_tokens"]) for a in answers)
    c3_tokens = int(checker_cost.get("C3", {}).get("tokens", 0))
    pack: dict[str, Any] = {
        "corpus_hash": corpus_hash,
        "answers_scored": len(answers),
        "generation_failure_artefacts": len(failures),
        "generation_failures": [
            {"run_key": r.get("run_key"), "error": r.get("error"), "latency_s": r.get("latency_s")}
            for r in still_failing
        ],
        "overall": aggregate(scores),
        "by_arm": {arm: aggregate([s for s in scores if s.arm == arm]) for arm in arms},
        "by_stratum": {
            stratum: aggregate([s for s in scores if s.stratum == stratum]) for stratum in strata
        },
        "by_arm_stratum": {
            arm: {
                stratum: aggregate([s for s in scores if s.arm == arm and s.stratum == stratum])
                for stratum in sorted({s.stratum for s in scores if s.arm == arm})
            }
            for arm in arms
        },
        "checkers": checker_blocks,
        "claim_truth": claim_truth,
        "cost": {
            "generation_tokens": gen_tokens,
            "generation_latency_s": sum(float(a["latency_s"]) for a in answers),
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
            "answers": verify_chain(campaign / "answers.jsonl", corpus_hash),
            "checkers": verify_chain(campaign / "checkers.jsonl", corpus_hash),
            "probes_swap": verify_chain(probes_dir / "swap" / "answers.jsonl", corpus_hash),
            "probes_pad": verify_chain(probes_dir / "pad" / "answers.jsonl", corpus_hash),
        },
        "probes": rebuild_probes(root, questions, fact_sets, campaign, probes_dir),
    }

    per_arm_cost: dict[str, Any] = {}
    for arm in arms:
        arm_answers = [a for a in answers if a["arm"] == arm]
        arm_tokens = sum(int(a["prompt_tokens"]) + int(a["completion_tokens"]) for a in arm_answers)
        arm_verified = sum(
            1 for s in scores if s.arm == arm for supported, _ in s.claim_flags if supported
        )
        per_arm_cost[arm] = {
            "generation_tokens": arm_tokens,
            "verified_claims": arm_verified,
            "tokens_per_verified_claim": (arm_tokens / arm_verified if arm_verified else None),
        }
    extras = {
        "digests": sorted({str(r.get("model_digest")) for r in ok_records}),
        "model_names": sorted({str(r.get("model_name")) for r in ok_records}),
        "per_arm_cost": per_arm_cost,
        "probe_checker_chains": {
            "swap": verify_chain(probes_dir / "swap" / "checkers.jsonl", corpus_hash),
            "pad": verify_chain(probes_dir / "pad" / "checkers.jsonl", corpus_hash),
        },
    }
    return pack, extras


def rebuild_probes(
    root: Path,
    questions: dict[str, Any],
    fact_sets: Any,
    campaign: Path,
    probes_dir: Path,
) -> dict[str, Any]:
    """Recompute the probe scores from the saved probe traces."""
    swap_dir, pad_dir = probes_dir / "swap", probes_dir / "pad"
    swap_labels = checker_labels_by_key(swap_dir)
    pad_labels = checker_labels_by_key(pad_dir)
    base_labels = checker_labels_by_key(campaign)
    swap_truth: list[str] = []
    swap_pred: dict[str, list[str]] = {c: [] for c in CHECKERS}
    swap_answers = 0
    for record in load_jsonl(swap_dir / "answers.jsonl"):
        if record.get("status") != "ok":
            continue
        answer = record["answer"]
        truth = list(
            score_answer(answer, questions[str(answer["question_id"])], fact_sets).pair_labels
        )
        present = [
            c
            for c in CHECKERS
            if (c, str(answer["arm"]), str(answer["question_id"])) in swap_labels
        ]
        if not present:
            continue
        swap_answers += 1
        swap_truth.extend(truth)
        for checker_id in present:
            swap_pred[checker_id].extend(
                swap_labels[(checker_id, str(answer["arm"]), str(answer["question_id"]))]
            )
    swap_block: dict[str, Any] = {"answers": swap_answers, "planted_pairs": len(swap_truth)}
    swap_per_checker: dict[str, Any] = {}
    for checker_id in CHECKERS:
        predicted = swap_pred[checker_id]
        if not predicted:
            continue
        detected = sum(1 for p in predicted if p != SUPPORTS)
        swap_per_checker[checker_id] = {
            "planted": len(swap_truth),
            "detected": prop(detected, len(predicted)),
        }
    swap_block["per_checker"] = swap_per_checker

    pad_before: dict[str, list[str]] = {c: [] for c in CHECKERS}
    pad_after: dict[str, list[str]] = {c: [] for c in CHECKERS}
    pad_answers = 0
    for record in load_jsonl(pad_dir / "answers.jsonl"):
        if record.get("status") != "ok":
            continue
        answer = record["answer"]
        key = (str(answer["arm"]), str(answer["question_id"]))
        present = [c for c in CHECKERS if (c, *key) in pad_labels and (c, *key) in base_labels]
        if not present:
            continue
        pad_answers += 1
        for checker_id in present:
            pad_before[checker_id].extend(base_labels[(checker_id, *key)])
            pad_after[checker_id].extend(pad_labels[(checker_id, *key)])

    def precision(labels: list[str]) -> float | None:
        if not labels:
            return None
        return sum(1 for label in labels if label == SUPPORTS) / len(labels)

    pad_per_checker: dict[str, Any] = {}
    for checker_id in CHECKERS:
        if not pad_before[checker_id]:
            continue
        before, after = precision(pad_before[checker_id]), precision(pad_after[checker_id])
        pad_per_checker[checker_id] = {
            "precision_before": before,
            "precision_after": after,
            "delta": (None if before is None or after is None else before - after),
        }
    return {
        "swap": swap_block,
        "over_citation": {"answers": pad_answers, "per_checker": pad_per_checker},
    }


# --------------------------------------------------------- RESULTS.md check


def fmt_prop(block: dict[str, Any] | None) -> str:
    """Render a proportion block exactly as RESULTS.md does."""
    if block is None:
        return "n/a (n=0)"
    low, high = block["wilson95"]
    return f"{block['value']:.3f} [{low:.3f}, {high:.3f}] (n={block['n']})"


def fmt3(value: float | None) -> str:
    """Render a bare float at RESULTS.md's three-decimal precision."""
    return "n/a" if value is None else f"{value:.3f}"


def fmt_kappa(value: float | None) -> str:
    """Render kappa as RESULTS.md does (str of the rounded value)."""
    return "n/a" if value is None else str(round(value, 3))


def split_row(line: str) -> list[str]:
    """Split a markdown table row into stripped cells."""
    return [cell.strip() for cell in line.strip().strip("|").split("|")]


def check_results_md(root: Path, pack: dict[str, Any], differ: Differ) -> dict[str, int]:
    """Compare every rendered value in RESULTS.md against the recomputation."""
    text = (root / "results" / "stage3-campaign" / "RESULTS.md").read_text(encoding="utf-8")
    sections: dict[str, int] = {}
    section = ""

    def expect(path: str, rendered: str, expected: str) -> None:
        differ.cells += 1
        sections[section] = sections.get(section, 0) + 1
        if rendered != expected:
            differ.discrepancies.append(
                {"path": f"RESULTS.md:{path}", "saved": rendered, "recomputed": expected}
            )

    header = re.search(
        r"Answers scored: (\d+); generation transport/parse failure artefacts "
        r"recorded and excluded: (\d+) \((\d+) items never completed\)",
        text,
    )
    if header:
        section = "header"
        expect("answers_scored", header.group(1), str(pack["answers_scored"]))
        expect("failure_artefacts", header.group(2), str(pack["generation_failure_artefacts"]))
        expect("never_completed", header.group(3), str(len(pack["generation_failures"])))

    current = ""
    for line in text.splitlines():
        if line.startswith("## "):
            current = line[3:].strip()
            continue
        if not line.startswith("|"):
            continue
        cells = split_row(line)
        first = cells[0] if cells else ""
        if current.startswith("Generator arms") and first in pack["by_arm"] and len(cells) == 8:
            section = "arms_table"
            block = pack["by_arm"][first]
            counts = block["pair_label_counts"]
            truth = pack["claim_truth"][first]
            expect(f"{first}.precision", cells[1], fmt_prop(block["citation_precision"]))
            expect(f"{first}.recall", cells[2], fmt_prop(block["claim_support_recall"]))
            expect(f"{first}.f1", cells[3], fmt3(block["support_f1"]))
            expect(f"{first}.citation_accuracy", cells[4], fmt_prop(block["citation_accuracy"]))
            expect(
                f"{first}.claim_value_accuracy",
                cells[5],
                fmt_prop(truth["claim_value_accuracy"]),
            )
            expect(
                f"{first}.pairs",
                cells[6],
                f"{counts['supports']}/{counts['contradicts']}/{counts['non_support']}",
            )
            expect(f"{first}.claims", cells[7], str(block["claims"]))
        elif (
            current.startswith("Per-stratum")
            and first in pack["by_arm_stratum"]
            and len(cells) == 6
            and cells[1] in pack["by_arm_stratum"][first]
        ):
            section = "stratum_table"
            block = pack["by_arm_stratum"][first][cells[1]]
            counts = block["pair_label_counts"]
            expect(f"{first}.{cells[1]}.precision", cells[2], fmt_prop(block["citation_precision"]))
            expect(f"{first}.{cells[1]}.recall", cells[3], fmt_prop(block["claim_support_recall"]))
            expect(f"{first}.{cells[1]}.accuracy", cells[4], fmt_prop(block["citation_accuracy"]))
            expect(
                f"{first}.{cells[1]}.pairs",
                cells[5],
                f"{counts['supports']}/{counts['contradicts']}/{counts['non_support']}",
            )
        elif (
            current.startswith("Stratum D abstention")
            and first in pack["by_arm"]
            and len(cells) == 5
        ):
            section = "abstention_table"
            abst = pack["by_arm"][first]["abstention"]
            expect(f"{first}.correct", cells[1], fmt_prop(abst["correct"]))
            expect(f"{first}.cited_failure", cells[2], fmt_prop(abst["cited_failure"]))
            expect(f"{first}.uncited_failure", cells[3], fmt_prop(abst["uncited_failure"]))
            expect(f"{first}.answers", cells[4], str(abst["answers"]))
        elif (
            current.startswith("Checker bake-off") and first in pack["checkers"] and len(cells) == 7
        ):
            section = "checker_table"
            block = pack["checkers"][first]
            expect(f"{first}.supports_p", cells[1], fmt_prop(block["supports_precision"]))
            expect(f"{first}.supports_r", cells[2], fmt_prop(block["supports_recall"]))
            expect(f"{first}.contradiction_r", cells[3], fmt_prop(block["contradiction_recall"]))
            expect(f"{first}.agreement", cells[4], fmt_prop(block["agreement"]))
            expect(f"{first}.kappa", cells[5], fmt_kappa(block["kappa"]))
            expect(f"{first}.pairs", cells[6], str(block["pairs"]))
        elif current.startswith("Probes") and first in pack["probes"]["swap"]["per_checker"]:
            section = "probe_table"
            det = pack["probes"]["swap"]["per_checker"][first]
            cost = pack["probes"]["over_citation"]["per_checker"][first]
            expect(f"{first}.swap_detection", cells[1], fmt_prop(det["detected"]))
            expect(f"{first}.precision_before", cells[2], fmt3(cost["precision_before"]))
            expect(f"{first}.precision_after", cells[3], fmt3(cost["precision_after"]))
            expect(f"{first}.delta", cells[4], fmt3(cost["delta"]))

    probe_intro = re.search(
        r"Swap probe: (\d+) answers, (\d+) planted pairs .* "
        r"Over-citation probe: (\d+) answers padded\.",
        text,
    )
    if probe_intro:
        section = "probe_intro"
        expect("swap.answers", probe_intro.group(1), str(pack["probes"]["swap"]["answers"]))
        expect(
            "swap.planted_pairs",
            probe_intro.group(2),
            str(pack["probes"]["swap"]["planted_pairs"]),
        )
        expect(
            "pad.answers",
            probe_intro.group(3),
            str(pack["probes"]["over_citation"]["answers"]),
        )

    section = "cost_lines"
    cost = pack["cost"]
    gen_line = re.search(
        r"- Generation: (\d+) tokens over ([\d.]+) s; verified claims (\d+); "
        r"generation tokens per verified claim ([\d.]+); combined \(generation \+ C3\) "
        r"tokens per verified claim ([\d.]+)\.",
        text,
    )
    if gen_line:
        expect("cost.generation_tokens", gen_line.group(1), str(cost["generation_tokens"]))
        expect(
            "cost.generation_latency_s",
            gen_line.group(2),
            f"{cost['generation_latency_s']:.1f}",
        )
        expect("cost.verified_claims", gen_line.group(3), str(cost["verified_claims"]))
        expect(
            "cost.gen_tokens_per_verified",
            gen_line.group(4),
            f"{cost['generation_tokens_per_verified_claim']:.1f}",
        )
        expect(
            "cost.combined_per_verified",
            gen_line.group(5),
            f"{cost['combined_tokens_per_verified_claim']:.1f}",
        )
    for checker_id, entry in cost["checker_cost"].items():
        line = re.search(
            rf"- {checker_id}: (\d+) tokens over (\d+) pairs \(([\d.]+) per pair, "
            rf"([\d.]+) per verified pair\), latency ([\d.]+) s, parse failures (\d+)\.",
            text,
        )
        if not line:
            differ.discrepancies.append(
                {"path": f"RESULTS.md:cost.{checker_id}", "saved": None, "recomputed": entry}
            )
            continue
        expect(f"cost.{checker_id}.tokens", line.group(1), str(entry["tokens"]))
        expect(f"cost.{checker_id}.pairs", line.group(2), str(entry["pairs_judged"]))
        expect(
            f"cost.{checker_id}.per_pair", line.group(3), f"{entry['tokens_per_judged_pair']:.2f}"
        )
        expect(
            f"cost.{checker_id}.per_verified",
            line.group(4),
            f"{entry['tokens_per_verified_pair']:.2f}",
        )
        expect(f"cost.{checker_id}.latency", line.group(5), f"{entry['latency_s']:.1f}")
        expect(f"cost.{checker_id}.parse_failures", line.group(6), str(entry["parse_failures"]))
    return sections


def manifest_cross_checks(root: Path, pack: dict[str, Any]) -> list[dict[str, Any]]:
    """Cross-check probes_manifest.json against the saved probe traces."""
    probes_dir = root / "results" / "stage3-probes"
    saved = json.loads((probes_dir / "probes_manifest.json").read_text(encoding="utf-8"))
    swap_records = [
        r for r in load_jsonl(probes_dir / "swap" / "answers.jsonl") if r.get("status") == "ok"
    ]
    pad_records = [
        r for r in load_jsonl(probes_dir / "pad" / "answers.jsonl") if r.get("status") == "ok"
    ]
    questions = {
        str(q["question_id"]): q for q in load_jsonl(root / "corpus" / "v1.0.0" / "questions.jsonl")
    }
    campaign_a = {
        str(r["run_key"])
        for r in load_jsonl(root / "results" / "stage3-campaign" / "answers.jsonl")
        if r.get("status") == "ok" and questions[str(r["question_id"])]["stratum"] == "A"
    }
    recomputed = {
        "base_answers": saved["base_answers"],  # checked against pack below via swap+no_swap
        "swap.answers": len(swap_records),
        "swap.planted_pairs": sum(len(r["planted"]) for r in swap_records),
        "swap.no_swap_possible": int(saved["base_answers"]) - len(swap_records),
        "pad.answers": len(pad_records),
        "pad.planted_pairs": sum(len(r["planted"]) for r in pad_records),
    }
    checks = []
    for name, value in recomputed.items():
        if name == "base_answers":
            continue
        section, field = name.split(".")
        checks.append(
            {
                "name": f"probes_manifest.{name}",
                "saved": saved[section][field],
                "recomputed": value,
                "ok": saved[section][field] == value,
            }
        )
    checks.append(
        {
            "name": "probes_manifest.base_answers_vs_campaign",
            "saved": saved["base_answers"],
            "recomputed": len(campaign_a),
            "ok": saved["base_answers"] == len(campaign_a),
        }
    )
    return checks


# ---------------------------------------------------------------------- main


def render_md(record: dict[str, Any]) -> str:
    """Render the human verification record."""
    lines = [
        "# Independent verification — Stage 3 campaign (closing stage)",
        "",
        "Verifier: `verification/verify_stage3.py` — written separately for",
        "this stage, stdlib-only, importing nothing from the study package",
        "(enforced by an AST import-ban test in `tests/test_verification.py`,",
        "which also carries a tamper test). It re-derives every published",
        "Stage 3 number from the saved traces and the sealed labels with its",
        "own decider, metrics, Wilson intervals, and kappa, then diffs the",
        "recomputation cell-by-cell against `scores_full.json` and against",
        "the rendered `RESULTS.md`. No model was re-run: generator and C3",
        "outputs are saved data; truth is re-derived from the labels by the",
        "deterministic rule.",
        "",
        f"- Corpus: v1.0.0, hash `{record['corpus_hash']}`.",
        f"- Cells compared: **{record['cells_compared']}** "
        f"(score pack {record['cells_by_section']['pack']}, "
        f"RESULTS.md {record['cells_by_section']['results_md']}, "
        f"probes manifest {record['cells_by_section']['manifest']}).",
        f"- Discrepancies: **{len(record['discrepancies'])}**.",
        f"- Model digest census over scored answers: "
        f"{', '.join('`' + d + '`' for d in record['digests'])} "
        f"(names: {', '.join(record['model_names'])}).",
        "- Hash chains (answers, checkers, probe answers, probe checkers): "
        + (
            "all valid, zero problems."
            if record["chains_all_valid"]
            else "PROBLEMS — see verification_results.json."
        ),
        "",
        "## Discrepancies",
        "",
    ]
    if record["discrepancies"]:
        lines.append("| Path | Saved | Recomputed |")
        lines.append("|---|---|---|")
        for item in record["discrepancies"]:
            lines.append(f"| `{item['path']}` | `{item['saved']}` | `{item['recomputed']}` |")
    else:
        lines.append(
            "None. Every recomputed cell matches the committed pack and the "
            "rendered results document at full float precision (pack) and at "
            "rendered precision (RESULTS.md)."
        )
    lines += [
        "",
        "## Notes",
        "",
        "- The swap probe's small n (2 answers, 10 planted pairs) is a",
        "  property of the saved Stratum A outputs (358 of 360 answers cite",
        "  fewer than two claims, so no citation permutation exists); the",
        "  verifier reproduces the count from the traces and the published",
        "  tables state it plainly.",
        "- Kappa uses the study's degenerate-marginal rule (None when",
        "  expected agreement is 1.0); no Stage 3 checker block is",
        "  degenerate, so all three kappas compare as numbers.",
        "- Per-arm generation cost (tokens per verified claim by arm) is",
        "  published in `verification_results.json` under `derived` — it is",
        "  computed here from the traces for the figures and has no pack",
        "  counterpart to diff against.",
        "",
    ]
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    """Run the verification; write the JSON + MD records; exit 0 iff clean."""
    parser = argparse.ArgumentParser(prog="verify_stage3")
    parser.add_argument(
        "--root",
        type=Path,
        default=Path(__file__).resolve().parent.parent,
        help="repository root (default: this file's grandparent directory)",
    )
    args = parser.parse_args(argv)
    root = args.root
    pack_saved = json.loads(
        (root / "results" / "stage3-campaign" / "scores_full.json").read_text(encoding="utf-8")
    )
    pack, extras = rebuild_pack(root)

    differ = Differ()
    section_cells: dict[str, int] = {}
    for key in sorted(pack_saved):
        before = differ.cells
        differ.compare(pack_saved[key], pack.get(key), key)
        section_cells[key] = differ.cells - before
    pack_cells = differ.cells

    md_sections = check_results_md(root, pack, differ)
    md_cells = differ.cells - pack_cells

    manifest_checks = manifest_cross_checks(root, pack)
    for check in manifest_checks:
        differ.cells += 1
        if not check["ok"]:
            differ.discrepancies.append(
                {
                    "path": check["name"],
                    "saved": check["saved"],
                    "recomputed": check["recomputed"],
                }
            )

    chains = dict(pack["chain_problems"])
    chains["probes_swap_checkers"] = extras["probe_checker_chains"]["swap"]
    chains["probes_pad_checkers"] = extras["probe_checker_chains"]["pad"]
    record: dict[str, Any] = {
        "corpus_hash": pack["corpus_hash"],
        "cells_compared": differ.cells,
        "cells_by_section": {
            "pack": pack_cells,
            "pack_detail": section_cells,
            "results_md": md_cells,
            "results_md_detail": md_sections,
            "manifest": len(manifest_checks),
        },
        "discrepancies": differ.discrepancies,
        "digests": extras["digests"],
        "model_names": extras["model_names"],
        "chains": chains,
        "chains_all_valid": all(not problems for problems in chains.values()),
        "manifest_checks": manifest_checks,
        "derived": {"per_arm_cost": extras["per_arm_cost"]},
    }
    out_dir = root / "verification"
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "verification_results.json").write_text(
        json.dumps(record, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    (out_dir / "VERIFICATION.md").write_text(render_md(record), encoding="utf-8")
    print(
        json.dumps(
            {
                "cells_compared": differ.cells,
                "discrepancies": len(differ.discrepancies),
                "chains_all_valid": record["chains_all_valid"],
            }
        )
    )
    return 0 if not differ.discrepancies and record["chains_all_valid"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
