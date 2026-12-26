# Paper-data pack 1.0.0 — Citation Faithfulness (Project 11)

Everything a paper on this study would be written from, frozen and
hash-manifested: the corpus, the campaign traces and summaries, the
probe records, the independent verification record, and the figures
with their source data. No paper is included; writing one is a
separate decision.

## The study in one paragraph

A frozen synthetic corpus (36 invented entities, 180 facts, 548
documents, 320 questions in strata A–D) whose truth is known by
construction. Three generator arms (G0 plain RAG, G1 verification-
instructed RAG, G2 closed-book generation + post-hoc citation
attachment) answered all 320 questions; every claim–citation pair was
labelled supports / contradicts / non-support by a deterministic
decider against the sealed fact sets. Three checkers (C1 lexical, C2
the decider itself, C3 an LLM judge) were scored against that truth,
plus citation-swap and over-citation probes. Headline results:
G0 F1 0.722; G1 F1 0.694 with 99 contradicting pairs to G0's 1; G2
0.000 (a negative result — post-hoc attachment never produced a
supported claim); C3 contradiction recall 0.277, κ 0.251; C1
contradiction recall 0.000 by construction; 539 generation tokens per
verified claim (849.5 including the C3 judge).

## Provenance

- **Corpus:** v1.0.0, hash
  `f3ad76ff591631f6673084ec059777e2bf8c68790ab13ba945d5df781452da28`
  (`corpus/manifest.json`); rebuilt from seed 20261225 it reproduces
  byte-for-byte (test-proven in the repository).
- **Model:** `qwen3-vl:8b-instruct`, digest
  `367f8577c5bed4ca5fd016207ce7b069010734f599fd717d8833444373a9a318`,
  temperature 0 — generator for all three arms and judge for C3. The
  digest was verified per item: every one of the 960 scored answer
  records carries it (census in the verification record). The same
  model *name* on the other host carries a different digest and was
  never mixed into a cell.
- **Hosts and transport:** the campaign ran on the project machine
  (Mac M1) against an Ollama server on the RTX host (192.168.68.45).
  The direct route between them flapped mid-campaign (Errno 65, "No
  route to host"): **1,932 transport-failure artefacts were recorded
  and excluded from scoring; 0 items were lost** — every cell completed
  on a later pass. Later passes reached the same RTX server through an
  SSH tunnel (M1 `127.0.0.1:18134` → coordinator VM → M2 → RTX), which
  is why later host strings in `campaign/manifest.json` show the
  tunnel endpoint. `campaign/host_evidence.txt` holds the serving
  host's `/api/ps` and `/api/tags` capture, including the digest.
- **Swap probe, small n stated plainly:** only **2 of the 360 Stratum
  A answers** carried two or more citations that could be permuted
  (the other 358 have no swap), so the swap probe rests on **10
  planted pairs**. Its detection rates (C2 1.000, C1/C3 0.400) carry
  that n everywhere they are reported. The over-citation probe covers
  all 360 Stratum A answers with 386 planted pairs.
- **Verification:** an independently written, stdlib-only verifier
  (`verification/verify_stage3.py`, included) re-derived every
  published number from these traces and the sealed labels and diffed
  it cell-by-cell against `campaign/scores_full.json` and
  `campaign/RESULTS.md`: **885 cells compared, 0 discrepancies**; all
  hash chains valid. Re-run it from the repository with
  `make verify`, or read `verification/VERIFICATION.md`.

## Layout

- `corpus/` — the frozen corpus: documents, sealed labels, questions,
  truth table, manifest.
- `campaign/` — the Stage 3 traces (`answers.jsonl`,
  `checkers.jsonl`, hash-chained), the score packs (`scores.json`,
  `scores_full.json`), `RESULTS.md`, the run manifest, and the host
  evidence capture.
- `probes/` — swap and padding probe traces plus their manifest.
- `verification/` — the verifier, its machine record, and its human
  record.
- `figures/` — F1–F6 as PDF/SVG/PNG, their source CSVs under
  `figures/data/`, and the inspection record `figures/FIGURES.md`.
- `MANIFEST.sha256` — SHA-256 of every file above. Verify with
  `make export-verify` in the repository (which re-hashes in Python
  and again with the system `shasum -a 256 -c MANIFEST.sha256`).

## License

MIT (see the repository's `LICENSE`). The corpus is synthetic and
invented throughout; no real person, place, or organisation is named.
