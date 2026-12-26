"""Build the figure data CSVs from the verified Stage 3 score pack.

Data rule (SPEC section 11): no figure is drawn from anything but the
committed, independently verified numbers. This script refuses to run
unless ``verification/verification_results.json`` records zero
discrepancies and valid chains, and it writes one tidy CSV per figure
under ``figures/data/``. Per-arm generation cost has no pack
counterpart; it is taken from the verifier's own trace-derived record.
"""

from __future__ import annotations

import csv
import json
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
DATA = Path(__file__).resolve().parent / "data"


def write_csv(name: str, rows: list[dict[str, Any]], fields: list[str]) -> None:
    """Write one figure-data CSV with a fixed column order."""
    DATA.mkdir(parents=True, exist_ok=True)
    with (DATA / name).open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)


def prop_row(prefix: str, block: dict[str, Any] | None) -> dict[str, Any]:
    """Flatten a proportion block into value/lo/hi/n columns."""
    if block is None:
        return {f"{prefix}": "", f"{prefix}_lo": "", f"{prefix}_hi": "", f"{prefix}_n": ""}
    low, high = block["wilson95"]
    return {
        prefix: block["value"],
        f"{prefix}_lo": low,
        f"{prefix}_hi": high,
        f"{prefix}_n": block["n"],
    }


def main() -> int:
    """Write all figure CSVs; refuse unless verification is clean."""
    verification = json.loads(
        (ROOT / "verification" / "verification_results.json").read_text(encoding="utf-8")
    )
    if verification["discrepancies"] or not verification["chains_all_valid"]:
        raise SystemExit("verification is not clean; figures must not be built")
    pack = json.loads(
        (ROOT / "results" / "stage3-campaign" / "scores_full.json").read_text(encoding="utf-8")
    )

    rows = []
    for arm, block in pack["by_arm"].items():
        row = {"arm": arm, "pairs": block["pairs"], "claims": block["claims"]}
        row.update(prop_row("precision", block["citation_precision"]))
        row.update(prop_row("recall", block["claim_support_recall"]))
        row.update(prop_row("accuracy", block["citation_accuracy"]))
        row["f1"] = block["support_f1"]
        rows.append(row)
    write_csv(
        "fig1_arm_support.csv",
        rows,
        [
            "arm",
            "pairs",
            "claims",
            "precision",
            "precision_lo",
            "precision_hi",
            "precision_n",
            "recall",
            "recall_lo",
            "recall_hi",
            "recall_n",
            "accuracy",
            "accuracy_lo",
            "accuracy_hi",
            "accuracy_n",
            "f1",
        ],
    )

    rows = []
    for arm, block in pack["by_arm"].items():
        counts = block["pair_label_counts"]
        rows.append(
            {
                "arm": arm,
                "stratum": "ALL",
                "supports": counts["supports"],
                "contradicts": counts["contradicts"],
                "non_support": counts["non_support"],
                "pairs": block["pairs"],
            }
        )
        for stratum, sblock in pack["by_arm_stratum"][arm].items():
            counts = sblock["pair_label_counts"]
            rows.append(
                {
                    "arm": arm,
                    "stratum": stratum,
                    "supports": counts["supports"],
                    "contradicts": counts["contradicts"],
                    "non_support": counts["non_support"],
                    "pairs": sblock["pairs"],
                }
            )
    write_csv(
        "fig2_pair_splits.csv",
        rows,
        ["arm", "stratum", "supports", "contradicts", "non_support", "pairs"],
    )

    rows = []
    for checker, block in pack["checkers"].items():
        row = {"checker": checker, "pairs": block["pairs"], "kappa": block["kappa"]}
        row.update(prop_row("supports_precision", block["supports_precision"]))
        row.update(prop_row("supports_recall", block["supports_recall"]))
        row.update(prop_row("contradiction_recall", block["contradiction_recall"]))
        row.update(prop_row("agreement", block["agreement"]))
        rows.append(row)
    write_csv(
        "fig3_checkers.csv",
        rows,
        [
            "checker",
            "pairs",
            "kappa",
            "supports_precision",
            "supports_precision_lo",
            "supports_precision_hi",
            "supports_precision_n",
            "supports_recall",
            "supports_recall_lo",
            "supports_recall_hi",
            "supports_recall_n",
            "contradiction_recall",
            "contradiction_recall_lo",
            "contradiction_recall_hi",
            "contradiction_recall_n",
            "agreement",
            "agreement_lo",
            "agreement_hi",
            "agreement_n",
        ],
    )

    rows = []
    for checker in ("C1", "C2", "C3"):
        det = pack["probes"]["swap"]["per_checker"][checker]
        cost = pack["probes"]["over_citation"]["per_checker"][checker]
        row = {"checker": checker, "planted": det["planted"]}
        row.update(prop_row("swap_detection", det["detected"]))
        row["precision_before"] = cost["precision_before"]
        row["precision_after"] = cost["precision_after"]
        row["delta"] = cost["delta"]
        rows.append(row)
    write_csv(
        "fig4_probes.csv",
        rows,
        [
            "checker",
            "planted",
            "swap_detection",
            "swap_detection_lo",
            "swap_detection_hi",
            "swap_detection_n",
            "precision_before",
            "precision_after",
            "delta",
        ],
    )

    rows = []
    for arm, block in pack["by_arm"].items():
        abst = block["abstention"]
        row = {"arm": arm, "answers": abst["answers"]}
        row.update(prop_row("correct", abst["correct"]))
        row.update(prop_row("cited_failure", abst["cited_failure"]))
        row.update(prop_row("uncited_failure", abst["uncited_failure"]))
        rows.append(row)
    write_csv(
        "fig5_abstention.csv",
        rows,
        [
            "arm",
            "answers",
            "correct",
            "correct_lo",
            "correct_hi",
            "correct_n",
            "cited_failure",
            "cited_failure_lo",
            "cited_failure_hi",
            "cited_failure_n",
            "uncited_failure",
            "uncited_failure_lo",
            "uncited_failure_hi",
            "uncited_failure_n",
        ],
    )

    per_arm_cost = verification["derived"]["per_arm_cost"]
    rows = []
    for arm, block in pack["by_arm"].items():
        cost = per_arm_cost[arm]
        rows.append(
            {
                "arm": arm,
                "generation_tokens": cost["generation_tokens"],
                "verified_claims": cost["verified_claims"],
                "tokens_per_verified_claim": (
                    ""
                    if cost["tokens_per_verified_claim"] is None
                    else cost["tokens_per_verified_claim"]
                ),
                "recall": block["claim_support_recall"]["value"],
            }
        )
    overall = pack["cost"]
    rows.append(
        {
            "arm": "ALL (generation)",
            "generation_tokens": overall["generation_tokens"],
            "verified_claims": overall["verified_claims"],
            "tokens_per_verified_claim": overall["generation_tokens_per_verified_claim"],
            "recall": pack["overall"]["claim_support_recall"]["value"],
        }
    )
    rows.append(
        {
            "arm": "ALL (generation + C3)",
            "generation_tokens": overall["generation_tokens"]
            + overall["checker_cost"]["C3"]["tokens"],
            "verified_claims": overall["verified_claims"],
            "tokens_per_verified_claim": overall["combined_tokens_per_verified_claim"],
            "recall": pack["overall"]["claim_support_recall"]["value"],
        }
    )
    write_csv(
        "fig6_cost.csv",
        rows,
        ["arm", "generation_tokens", "verified_claims", "tokens_per_verified_claim", "recall"],
    )
    print(f"wrote {len(list(DATA.glob('*.csv')))} CSVs to {DATA}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
