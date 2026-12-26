# Independent verification — Stage 3 campaign (closing stage)

Verifier: `verification/verify_stage3.py` — written separately for
this stage, stdlib-only, importing nothing from the study package
(enforced by an AST import-ban test in `tests/test_verification.py`,
which also carries a tamper test). It re-derives every published
Stage 3 number from the saved traces and the sealed labels with its
own decider, metrics, Wilson intervals, and kappa, then diffs the
recomputation cell-by-cell against `scores_full.json` and against
the rendered `RESULTS.md`. No model was re-run: generator and C3
outputs are saved data; truth is re-derived from the labels by the
deterministic rule.

- Corpus: v1.0.0, hash `f3ad76ff591631f6673084ec059777e2bf8c68790ab13ba945d5df781452da28`.
- Cells compared: **885** (score pack 739, RESULTS.md 140, probes manifest 6).
- Discrepancies: **0**.
- Model digest census over scored answers: `367f8577c5bed4ca5fd016207ce7b069010734f599fd717d8833444373a9a318` (names: qwen3-vl:8b-instruct).
- Hash chains (answers, checkers, probe answers, probe checkers): all valid, zero problems.

## Discrepancies

None. Every recomputed cell matches the committed pack and the rendered results document at full float precision (pack) and at rendered precision (RESULTS.md).

## Notes

- The swap probe's small n (2 answers, 10 planted pairs) is a
  property of the saved Stratum A outputs (358 of 360 answers cite
  fewer than two claims, so no citation permutation exists); the
  verifier reproduces the count from the traces and the published
  tables state it plainly.
- Kappa uses the study's degenerate-marginal rule (None when
  expected agreement is 1.0); no Stage 3 checker block is
  degenerate, so all three kappas compare as numbers.
- Per-arm generation cost (tokens per verified claim by arm) is
  published in `verification_results.json` under `derived` — it is
  computed here from the traces for the figures and has no pack
  counterpart to diff against.
