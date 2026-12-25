"""The Stage 2 oracle proof, run as a test against the frozen corpus.

The full proof (scripted answers -> emission parsing -> checkers ->
traces -> scorers reloaded from disk) must reproduce every
hand-computed cell in oracle.EXPECTED behaviour; the module docstring
of citation_faithfulness.oracle carries the hand computations.
"""

from __future__ import annotations

from pathlib import Path

from citation_faithfulness.oracle import run_oracle

CORPUS_DIR = Path(__file__).resolve().parent.parent / "corpus" / "v1.0.0"


def test_oracle_proof_all_cells_pass(tmp_path: Path) -> None:
    proof, passed = run_oracle(CORPUS_DIR, tmp_path / "oracle")
    failures = [c for c in proof["cells"] if not c["pass"]]
    assert passed, f"oracle cells failed: {failures}"
    assert len(proof["cells"]) >= 40
