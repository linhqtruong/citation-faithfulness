"""Build and verify the 1.0.0 paper-data export (SPEC section 9, Stage 5).

The export is a frozen, self-describing copy of everything a paper
would be written from: the corpus, the campaign traces and summaries,
the probe records, the independent verification record, and the
figures with their data CSVs. ``build`` copies the artefacts from
their live locations and (re)writes ``MANIFEST.sha256`` over every
file in the pack; ``--verify`` re-hashes the pack against the manifest
and fails on any mismatch, missing file, or unlisted file. The
Makefile's ``export-verify`` target additionally checks the manifest
with the system ``shasum`` — an implementation independent of this
script — so the pack's integrity does not rest on one code path.
"""

from __future__ import annotations

import argparse
import hashlib
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
EXPORT = ROOT / "exports" / "1.0.0-paper-data"
MANIFEST_NAME = "MANIFEST.sha256"

COPIES: list[tuple[str, str]] = [
    ("corpus/v1.0.0/documents.jsonl", "corpus/documents.jsonl"),
    ("corpus/v1.0.0/labels.jsonl", "corpus/labels.jsonl"),
    ("corpus/v1.0.0/questions.jsonl", "corpus/questions.jsonl"),
    ("corpus/v1.0.0/truth_table.json", "corpus/truth_table.json"),
    ("corpus/v1.0.0/manifest.json", "corpus/manifest.json"),
    ("results/stage3-campaign/answers.jsonl", "campaign/answers.jsonl"),
    ("results/stage3-campaign/checkers.jsonl", "campaign/checkers.jsonl"),
    ("results/stage3-campaign/scores.json", "campaign/scores.json"),
    ("results/stage3-campaign/scores_full.json", "campaign/scores_full.json"),
    ("results/stage3-campaign/RESULTS.md", "campaign/RESULTS.md"),
    ("results/stage3-campaign/manifest.json", "campaign/manifest.json"),
    ("results/stage3-campaign/host_evidence.txt", "campaign/host_evidence.txt"),
    ("results/stage3-probes/probes_manifest.json", "probes/probes_manifest.json"),
    ("results/stage3-probes/swap/answers.jsonl", "probes/swap/answers.jsonl"),
    ("results/stage3-probes/swap/checkers.jsonl", "probes/swap/checkers.jsonl"),
    ("results/stage3-probes/pad/answers.jsonl", "probes/pad/answers.jsonl"),
    ("results/stage3-probes/pad/checkers.jsonl", "probes/pad/checkers.jsonl"),
    ("verification/verify_stage3.py", "verification/verify_stage3.py"),
    ("verification/verification_results.json", "verification/verification_results.json"),
    ("verification/VERIFICATION.md", "verification/VERIFICATION.md"),
    ("figures/FIGURES.md", "figures/FIGURES.md"),
]


def sha256_of(path: Path) -> str:
    """SHA-256 of a file's bytes, read in chunks."""
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def pack_files() -> list[Path]:
    """All files in the export except the manifest itself, sorted."""
    return sorted(p for p in EXPORT.rglob("*") if p.is_file() and p.name != MANIFEST_NAME)


def build() -> int:
    """Copy the artefacts into the export and rewrite the manifest."""
    for source, target in COPIES:
        destination = EXPORT / target
        destination.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(ROOT / source, destination)
    figures_dir = ROOT / "figures"
    for pattern in ("fig*.pdf", "fig*.svg", "fig*.png"):
        for source in sorted(figures_dir.glob(pattern)):
            shutil.copyfile(source, EXPORT / "figures" / source.name)
    for source in sorted((figures_dir / "data").glob("*.csv")):
        target = EXPORT / "figures" / "data" / source.name
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(source, target)
    lines = [f"{sha256_of(path)}  {path.relative_to(EXPORT).as_posix()}" for path in pack_files()]
    (EXPORT / MANIFEST_NAME).write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"export built: {len(lines)} files, manifest {sha256_of(EXPORT / MANIFEST_NAME)}")
    return 0


def verify() -> int:
    """Re-hash the export against its manifest; fail on any drift."""
    manifest_path = EXPORT / MANIFEST_NAME
    if not manifest_path.exists():
        print("no manifest; run make export first", file=sys.stderr)
        return 1
    listed: dict[str, str] = {}
    for line in manifest_path.read_text(encoding="utf-8").splitlines():
        if line:
            digest, _, rel = line.partition("  ")
            listed[rel] = digest
    problems: list[str] = []
    for rel, digest in listed.items():
        path = EXPORT / rel
        if not path.exists():
            problems.append(f"missing: {rel}")
        elif sha256_of(path) != digest:
            problems.append(f"hash mismatch: {rel}")
    for path in pack_files():
        rel = path.relative_to(EXPORT).as_posix()
        if rel not in listed:
            problems.append(f"unlisted file: {rel}")
    if problems:
        for problem in problems:
            print(problem, file=sys.stderr)
        return 1
    print(f"export verified: {len(listed)} files, all hashes match")
    return 0


def main(argv: list[str] | None = None) -> int:
    """Build the export, or verify it with ``--verify``."""
    parser = argparse.ArgumentParser(prog="make_export")
    parser.add_argument("--verify", action="store_true", help="verify only, do not build")
    args = parser.parse_args(argv)
    return verify() if args.verify else build()


if __name__ == "__main__":
    raise SystemExit(main())
