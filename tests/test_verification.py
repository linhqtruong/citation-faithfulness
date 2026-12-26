"""Guards for the independent Stage 3 verifier (closing stage).

The verifier's evidentiary value rests on two properties, both tested
here: it imports nothing from the study package (checked on its AST,
and every import must be stdlib), and it actually detects tampering —
a changed number in the committed pack, or a changed value in a saved
trace, must turn its verdict to failure.
"""

from __future__ import annotations

import ast
import json
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
VERIFIER = ROOT / "verification" / "verify_stage3.py"


def _run_verifier(root: Path) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, str(VERIFIER), "--root", str(root)],
        capture_output=True,
        text=True,
        timeout=600,
    )


def test_verifier_imports_nothing_from_the_study_package() -> None:
    tree = ast.parse(VERIFIER.read_text(encoding="utf-8"))
    imported: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            imported.update(alias.name.split(".")[0] for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module:
            imported.add(node.module.split(".")[0])
    assert "citation_faithfulness" not in imported
    assert imported <= sys.stdlib_module_names, f"non-stdlib imports: {imported}"


def test_verifier_confirms_the_committed_tree() -> None:
    result = _run_verifier(ROOT)
    assert result.returncode == 0, result.stdout + result.stderr
    summary = json.loads(result.stdout.strip().splitlines()[-1])
    assert summary["discrepancies"] == 0
    assert summary["cells_compared"] > 0
    assert summary["chains_all_valid"] is True


def _copy_tree(tmp_path: Path) -> Path:
    for name in ("corpus", "results"):
        shutil.copytree(ROOT / name, tmp_path / name)
    return tmp_path


def test_verifier_detects_a_tampered_pack_value(tmp_path: Path) -> None:
    root = _copy_tree(tmp_path)
    pack_path = root / "results" / "stage3-campaign" / "scores_full.json"
    pack = json.loads(pack_path.read_text(encoding="utf-8"))
    pack["by_arm"]["G0"]["support_f1"] += 0.05
    pack_path.write_text(json.dumps(pack, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    result = _run_verifier(root)
    assert result.returncode == 1
    record = json.loads(
        (root / "verification" / "verification_results.json").read_text(encoding="utf-8")
    )
    paths = {item["path"] for item in record["discrepancies"]}
    assert "by_arm.G0.support_f1" in paths


def test_verifier_detects_a_tampered_trace_value(tmp_path: Path) -> None:
    root = _copy_tree(tmp_path)
    answers_path = root / "results" / "stage3-campaign" / "answers.jsonl"
    lines = answers_path.read_text(encoding="utf-8").splitlines()
    record = json.loads(lines[0])
    record["answer"]["claims"][0]["value"] = "999999"
    lines[0] = json.dumps(record, sort_keys=True)
    answers_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    result = _run_verifier(root)
    assert result.returncode == 1
    record_out = json.loads(
        (root / "verification" / "verification_results.json").read_text(encoding="utf-8")
    )
    assert record_out["discrepancies"] or not record_out["chains_all_valid"]
