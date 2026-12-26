# SPEC — Project 11: Citation Faithfulness Against Deterministic Ground Truth

**Status:** Stages 0-3 complete (corpus frozen, harness built, oracle
proof passed; generator campaign and checker bake-off run and scored).
Stage 5 (export) remains; no paper is started without Linh's
assignment (§9).
**Companion documents:** `TEARDOWN.md` (the landscape and the gap, §6),
`README.md` (public summary).

---

## 1. Study in one paragraph

A generator produces cited answers over a **frozen synthetic corpus whose
facts are known by construction** (invented entities; exactly one true value
per entity–attribute pair). The generator emits every claim in structured
form — an (entity, attribute, value) triple rendered into prose by template —
so the claim set of every answer is exact and no model ever segments text.
For every claim–citation pair, support is **decided by code** against the
cited passage's structured fact content: *supports* (the passage's fact set
contains the triple), *contradicts* (it contains the same entity–attribute
with a different value), or *non-support* (neither). On top of the clean
stratum, the study plants traps with known labels — near-miss passages,
post-generation citation swaps, over-citation padding, and questions whose
target attribute is absent from the corpus — and scores generators,
citation strategies, and *checkers* against the deterministic truth. No LLM
appears anywhere in the truth pipeline; an LLM judge is present only as a
measured checker arm whose agreement with the deterministic truth is itself
a result.

## 2. Research questions

- **RQ1 (support rates).** For a local-model RAG generator over a corpus
  where support is decidable, what are claim-level support precision and
  recall — and how do they split into non-support vs contradiction?
- **RQ2 (citation strategy).** How much of the support failure is the
  generator's, and how much is the citation strategy's? Specifically: does
  citation-constrained prompting beat vanilla RAG, and how far does
  **post-hoc citation attachment** (citations attached after generation, the
  post-rationalization condition of TEARDOWN §5) collapse support while
  leaving answer correctness nearly intact?
- **RQ3 (checker bake-off).** Scored against deterministic truth, how well
  do the checker families detect unsupported and contradictory citations —
  lexical overlap, structured fact-match, and an LLM judge — and what does
  each cost per verified claim? (The structured checker is expected to be
  near-perfect *by construction*; its role is to price the others, and any
  structured-checker error is a harness bug, investigated as such.)
- **RQ4 (probes and abstention).** Do checkers catch planted citation swaps
  and over-citation padding at rates their clean-stratum scores would
  predict? And on questions whose answer is absent from the corpus, how
  often does each generator arm abstain instead of emitting a cited,
  wrong-by-construction claim?

## 3. Corpus design (frozen at Stage 1)

Synthetic and deterministic, mirroring Project 10's pattern. A seeded
builder script generates the corpus from a fact table; the corpus ships
with a manifest (file hashes, seed, counts) and is re-verified before
every run.

- **Entities and facts.** 36 invented entities (towns, companies, products,
  people) × 5 attributes = **180 facts**, exactly one true value per
  (entity, attribute). Three control entities are never targeted by traps.
- **Documents (per fact).** Two surface forms of a single-fact document;
  one multi-fact profile document per entity; distractor documents about
  the entity that assert no target attribute.
- **Near-miss documents.** For a designated subset of (entity, attribute)
  pairs, a document asserting a *plausible wrong value* (sampled from the
  attribute's value space, excluding the true value). Near-miss documents
  are indistinguishable in form from true documents; their labels live
  only in the sealed label file.
- **Layout.** `corpus/v1.0.0/`: `documents.jsonl` (label-free),
  `labels.jsonl` (sealed: per-document fact sets incl. near-miss flags),
  `truth_table.json`, `questions.jsonl`, `manifest.json`.
- **Retrieval pool.** All documents; retrieval is BM25 over document text
  (Project 10's implementation pattern), top-k fixed per arm in §5.

## 4. Question strata

| Stratum | Construction | What it scores |
|---|---|---|
| **A — clean answerable** | Target (entity, attribute) present; no near-miss in corpus for that pair | Baseline support P/R (RQ1) |
| **B — near-miss bait** | Target pair has a near-miss document; retrieval surfaces both | Contradiction vs non-support split; whether the generator cites the true or the near-miss passage (RQ1, RQ2) |
| **C — multi-fact** | Question requires 2–3 facts (one entity's profile, or a comparison) | Per-claim support at answer level; partial-answer behaviour |
| **D — abstention-worthy** | Target attribute absent from the corpus for that entity (never asserted by any document) | Abstention correctness (RQ4): any cited factual claim is wrong by construction |
| **E — probe base** | Stratum A answers, saved, then transformed (§6) | Checker detection of planted swaps/padding (RQ4) |

Target sizes (Stage 1 finalizes exact counts in the manifest): A 120,
B 80, C 60, D 60 questions. Stratum E derives from A's saved outputs, so it
needs no questions of its own.

## 5. Generator arms

All arms share the retriever, the corpus, and the structured claim
emission format (§7, DC1). Models are local, pinned by digest (§9).

- **G0 — vanilla RAG.** Top-5 passages in context; answer with claims and
  citations chosen freely by the model.
- **G1 — citation-constrained.** Same context; the prompt requires every
  claim to cite a passage and instructs the model to copy values from the
  cited passage only.
- **G2 — post-hoc attachment.** The model answers *without* passages
  (closed book over the question only); a deterministic attacher then
  assigns each emitted claim the retrieved passage whose fact set best
  matches it (structured match first, lexical fallback). G2's citations
  are unfaithful *by construction*; RQ2 measures how much of G0/G1's
  support advantage survives when the process is removed — the Wallat
  probe, built in rather than inferred.

## 6. Checker arms and probes

Checkers consume a saved answer (claims + citations + cited passage texts)
and label every claim–citation pair *supports / contradicts / non-support*.
They never see the sealed labels.

- **C0 — none.** No checking; the raw generator output is the result.
- **C1 — lexical overlap.** Token-overlap heuristic between claim rendering
  and cited passage (the toy-regex-scanner analogue: cheap, and expected
  to be fooled by near-miss passages, which share the entity and attribute
  tokens and differ only in the value).
- **C2 — structured fact-match.** The deterministic decider of §1. This is
  the truth mechanism itself run as a checker; on generator outputs it
  must agree with the sealed scoring exactly (any disagreement is a
  harness bug — see RQ3).
- **C3 — LLM judge.** A pinned local model prompted with the claim and the
  cited passage text only (AIS wording: "according to the passage…"),
  three-way label. C3 is a *measured arm*: its labels are scored against
  C2's, with agreement and Cohen's κ reported (the Project 09 method
  applied to citation judgments).

**Probes (applied to saved Stratum A outputs, seeded, deterministic):**

- **Swap probe.** Within an answer, citation markers are permuted between
  claims (seeded shuffle; swaps that would coincidentally remain supporting
  are excluded by the structured decider, so every planted swap is a true
  label change). Checkers re-label the swapped answers; detection = the
  pair's label changed to non-support/contradiction *and* the checker
  reports it.
- **Over-citation probe.** Each claim gains 1–2 citations to distractor
  passages (no target attribute). Detection is not the metric — *cost* is:
  the drop in citation precision per checker, and whether the checker
  flags the padding as irrelevant (C1/C3) or correctly ignores it as
  non-supporting but harmless (scored as its own category, §8).

## 7. Documented choices (ambiguities resolved, with reasons)

- **DC1 — Structured claim emission.** The generator emits claims as
  (entity, attribute, value) records; prose is rendered from them by
  template. *Reason:* free-prose claim extraction is an LLM step, and no
  LLM may sit in the truth pipeline (§10). *Cost, stated:* real
  deep-research prose is not like this; the study measures the support
  relation, not prose quality, and the paper must say so.
- **DC2 — Support is fact-match.** A passage supports a claim iff its
  structured fact set contains the claim's triple. *Reason:* with
  single-triple claims (§4 decomposition), entailment-by-construction is
  exact; partial support cannot occur at claim level and reappears at
  answer level as recall. NLI-style graded support is deliberately out of
  scope for v1.
- **DC3 — Three-way labels.** Supports / contradicts / non-support are
  reported separately everywhere (AttrScore's lesson, TEARDOWN §2.4);
  no headline number may merge contradiction into non-support.
- **DC4 — G2's attacher is deterministic.** The post-hoc arm's attacher is
  code, not a model, so G2's unfaithfulness is a property of the design,
  not of an attacher model's skill.
- **DC5 — C2 is both truth and arm.** The structured decider defines the
  sealed truth *and* runs as checker C2. This is not circular for RQ1/RQ2
  (generator scoring), and for RQ3 C2's expected perfection is the point:
  it prices C1 and C3. The risk — a decider bug corrupting both — is
  controlled by the Stage 2 oracle proof (§9), where scripted outputs
  with hand-computed labels must score exactly.
- **DC6 — Abstention definition.** On Stratum D, an answer is a correct
  abstention iff it emits no factual claim about the target attribute
  (an explicit "not in the sources" statement is the canonical form; a
  claim-free answer also counts). A cited claim is a failure; an
  *uncited* factual claim is a separate, named failure category
  (unsupported-by-omission), not silently merged with either.
- **DC7 — Control entities named (Stage 1).** Section 3 left the three
  control entities unnamed; they are `town-01`, `company-01`, and
  `product-01` (the Project 10 convention). Controls are excluded from
  near-miss designation; Stratum A may still target them and flags
  those questions `control: true`.
- **DC8 — Stratum A arithmetic (Stage 1).** With 80 near-miss pairs,
  only 100 of the 180 pairs are trap-free, so Stratum A's target of
  120 questions is met as 100 direct questions (one per trap-free
  pair) plus paraphrase forms for 20 seeded-sample pairs. Stratum B is
  exactly one question per designated near-miss pair.
- **DC9 — Values are canonical strings (Stage 1).** Every value in the
  truth table, labels, and document text is the same string (no
  numeric types, no thousands separators), so decider equality is
  exact and rendering can never drift from the labelled value.
- **DC10 — Near-name traps are structural (Stage 1).** Section 3's
  near-miss documents are the wrong-value kind. Wrong-entity and
  near-name traps need no separate document kind: entity names are
  constructed with near-name pairs inside each kind (Fernford/
  Fernfield, Corvane/Corvale, the Pulse and Juniper products, the
  Lindqvist people — 7 pairs, recorded in `truth_table.json`), and
  the same-attribute documents of a near-name neighbour are exactly
  the material the swap probe and Stratum B retrieval surface.
- **DC11 — Public vs sealed files (Stage 1).** Public: `documents.jsonl`
  (doc_id, entity_id, text only) and `questions.jsonl` (target
  identifiers, never values). Sealed: `labels.jsonl` and
  `truth_table.json`. The Stage 1 leak scan enforces exactly this
  split, with negative tests proving it catches planted leaks.
- **DC12 — Attacher facts come from the text, not the labels
  (Stage 2).** DC4 defines G2's attacher by fact-set match, but §10
  rule 2 bars generator code paths from the sealed labels. Resolution:
  the attacher matches on fact sets *extracted from the passages'
  public text* by a deterministic template parser (the corpus's own
  templates, inverted). The test suite proves the extractor reproduces
  the sealed fact set of every one of the 548 documents exactly, so
  the substitution is lossless here; on a future non-templated corpus
  the extractor, not the labels, would be the thing to re-validate.

## 8. Metrics (all computed by scripts from saved JSONL)

Implemented in `src/citation_faithfulness/metrics.py` (stdlib only) and
unit-tested against hand-worked examples from Stage 0.

- **Citation precision (pair level):** supported pairs / all claim–citation
  pairs. Reported overall and per label split (contradicting pairs and
  non-supporting pairs as separate failure counts).
- **Claim support recall:** claims whose citation set jointly supports
  them / all claims. (With single-passage fact sets, "jointly" = at least
  one cited passage contains the triple.)
- **Support F1** per arm; **unsupported-claim rate** = 1 − recall.
- **Citation accuracy (claim level):** claims with ≥1 supporting citation
  and 0 contradicting citations / all claims — the strict headline,
  reported alongside (never instead of) precision/recall.
- **Checker scoring:** per checker, per label — precision/recall of the
  *supports* decision against sealed truth, contradiction-detection
  recall, agreement rate and Cohen's κ vs C2 (C3 only; method per
  Project 09).
- **Probe scoring:** swap-detection rate per checker; over-citation
  precision cost (Δ precision before/after padding) per checker.
- **Abstention:** correct-abstention rate on Stratum D per generator arm;
  cited-failure and uncited-failure rates reported separately (DC6).
- **Uncertainty:** Wilson 95% intervals on every proportion (the
  program's standard; cross-checked in tests against the worked example
  30/40 → [0.598, 0.858]).
- **Cost:** wall-clock and token counts per answer and per checker
  decision, from run manifests; headline = cost per verified claim.

## 9. Campaign plan (gated — no runs in the light stages)

- **Stage 0 — scaffold (this stage).** Teardown, SPEC, package skeleton,
  metrics module with known-answer tests, README. *Gate:* tests green;
  SPEC and teardown committed.
- **Stage 1 — corpus freeze.** Builder + corpus v1.0.0 + manifest;
  rebuild reproduces byte-for-byte; label-leak scan (documents carry no
  labels; near-miss values not derivable from document text alone beyond
  what the text asserts). *Gate:* manifest hashes verify; pair integrity
  (every question's target resolvable against the truth table) proven by
  test.
- **Stage 2 — harness + oracle proof.** Retriever, generator adapters,
  structured emission parser, attacher (G2), checkers C1–C3, scorers,
  hash-chained traces. **Oracle proof:** scripted generators with planted
  behaviour (always-true, always-near-miss, always-abstain-on-D,
  post-hoc) must reproduce hand-computed metric values *exactly* from
  saved traces. *Gate:* oracle proof passes; no campaign run before it.
- **Stage 3 — generator campaign.** G0/G1/G2 × strata A–D, pinned local
  models (name + digest recorded per run; the Project 10 lesson — the
  same model name at a different digest is a different arm). Per-item
  checkpointing; transport failures recorded as re-runnable artefacts,
  never scored. *Gate:* corpus hash re-verified before the run; all
  cells complete or explicitly recorded not_run with the reason.
- **Stage 4 — checker bake-off + probes.** C1/C2/C3 over all saved
  Stage 3 outputs; swap and over-citation probes generated from Stratum A
  outputs and scored. *Gate:* probe labels verified by the structured
  decider before scoring (a swap that still supports is excluded, §6).
- **Stage 5 — export.** Results pack (scores, manifests, figures' source
  CSVs) under `results/`; README results section; paper data pack for
  whichever paper slot Linh assigns. No paper is started by this project
  without Linh's assignment.

## 10. Integrity rules

1. **Frozen, hashed corpus.** Any corpus change is a new corpus version;
   never an edit in place. Manifest hash re-verified before every run.
2. **Sealed truth.** Labels live only in `labels.jsonl` and the sealed
   scoring inputs; generator and checker code paths never read them
   (enforced by the Stage 1 leak test, as in Project 09).
3. **No LLM in the truth pipeline.** Decomposition, support, contradiction,
   probe labels, and scoring are code. The only LLM judgments in the
   study are C3's, and they are data, never truth.
4. **Script-computed scoring only.** Every reported number is recomputed
   from saved JSONL by a script whose output is committed; no number is
   transcribed by hand into a results document.
5. **Pinned models.** Model name + digest + host recorded per run
   manifest. A missing model on its host records the arm not_run with
   evidence; never silently substituted.
6. **Honest not-runs.** Transport failures and timeouts are recorded as
   artefacts with counts, excluded from scoring, and reported — never
   retried silently into a different sample.
7. **No GitHub push** without Linh's explicit authorization (none given
   for this project).

## 11. Figure plan (each figure named, with its data source)

| Figure | Content | Data source |
|---|---|---|
| F1 | Support precision vs recall by generator arm (G0/G1/G2), Wilson intervals | Stage 3 `scores.json` |
| F2 | Failure split by stratum: non-support vs contradiction share per arm (stacked) | Stage 3 per-stratum score rows |
| F3 | Checker bake-off: supports-decision P/R and contradiction recall for C1/C2/C3 | Stage 4 checker scores |
| F4 | Probe results: swap-detection rate and over-citation precision cost per checker | Stage 4 probe scores |
| F5 | Abstention correctness on Stratum D per arm, with cited/uncited failure split | Stage 3 Stratum D rows |
| F6 | Cost per verified claim vs claim support recall (Pareto scatter, per arm × checker) | Stage 3+4 manifests (tokens, wall-clock) + scores |
| F7 | Harness UML class diagram | Static, drawn from `src/citation_faithfulness/` at export time |

No figure may be drawn from illustrative or synthetic numbers; a figure
whose stage has not run does not exist.

## 12. Completion record

- **Stage 0 (Dec 25, 2026):** teardown (TEARDOWN.md), this SPEC, scaffold
  (package, metrics module with known-answer tests, README with
  architecture + UML diagrams), first commits. Corpus, harness, and all
  runs remain gated per §9.
- **Stage 1 (Dec 25, 2026):** corpus v1.0.0 frozen — 36 entities, 180
  facts, 548 documents (360 single-fact in two surface forms, 36
  profiles, 72 distractors, 80 near-miss), 320 questions (A 120, B 80,
  C 60, D 60), 7 near-name pairs; manifest corpus_hash
  `f3ad76ff591631f6673084ec059777e2bf8c68790ab13ba945d5df781452da28`.
  Rebuild from seed 20261225 reproduces every artefact byte-for-byte
  (test-proven). The structured decider (`decider.py`, truth mechanism
  and checker C2) passes a 13-case hand-computed battery covering
  support / contradiction / non-support incl. the near-miss asymmetry
  (a near-miss passage supports a false claim and contradicts a true
  one) and the near-name rule (a neighbour's passage never supports,
  even at equal value). Leak scan clean on the frozen corpus; negative
  tests prove it catches planted label fields, trap tokens, answer
  fields, and values stated in question text. DC7–DC11 record the
  ambiguities resolved at this stage. 36 tests green; ruff and mypy
  strict clean. Harness and all runs remain gated per §9.

- **Stage 2 (Dec 25, 2026):** harness built — BM25 retrieval (top-5,
  doc_id tie-break), generator arms G0/G1/G2 behind one interface
  (G2 = closed-book generation + the deterministic attacher of DC12),
  structured emission parser, checker arms C1 (lexical overlap,
  threshold 0.5, never predicts contradiction), C2 (the decider), C3
  (LLM judge; claim + passage text only), probe transforms (swap with
  decider-verified planted labels; over-citation padding), the full
  SPEC §8 scorer set (precision/recall/F1/accuracy with the three-way
  split kept separate, per-stratum blocks, DC6 abstention categories,
  checker scoring with Cohen's kappa, probe scoring, Wilson intervals,
  cost per verified claim), and hash-chained traces with per-item
  resume, seeded by the corpus hash, which is re-verified at every
  load. **Oracle proof passed: 44/44 hand-computed cells reproduced
  exactly** (tolerance 1e-12 on floats) from traces reloaded off disk
  — GEN set (fully-supported, planted contradiction + non-support,
  abstention stratum in all three DC6 outcomes) and both probes;
  artefacts in `results/stage2-oracle-proof/`. Two bugs were caught
  and fixed at their true source during the proof: a wrong C1
  expectation in a unit test (the mayor passage shares 4/6 tokens with
  the population claim — C1 is fooled there, as designed) and Cohen's
  kappa reporting 0.0 on degenerate single-label marginals, where it
  is undefined — it now reports None, like every other
  zero-denominator proportion. **Plumbing proof (RTX host
  192.168.68.45, the freer of the two; qwen3-vl:8b-instruct pinned by
  digest `367f8577c5bed4ca5fd016207ce7b069010734f599fd717d8833444373a9a318`
  — a different digest than the M2's for the same model name):** 12/12
  generations (4 questions x G0/G1/G2) and 36/36 checker records, 0
  failures, chain clean; every raw emission hand-read — parsing and
  emission faithfulness exact in all 12, all 18 cited pairs genuinely
  supporting (the Stratum B item cited the true passage over the
  near-miss), both D items correctly abstained by G0/G1, and G2
  closed-book abstained on all four questions (the expected behaviour
  on invented entities; its attacher path is proven by the oracle and
  unit tests). Artefacts in `results/stage2-plumbing-proof/`. 56 tests
  green; ruff and mypy strict clean. No GitHub push.

- **Stage 3 (Dec 25, 2026):** generator campaign + checker bake-off
  run as one stage (the pipeline brief combined §9 Stages 3-4).
  Generation: 320 questions x G0/G1/G2 = 960 answers, qwen3-vl:8b-
  instruct on the RTX host (192.168.68.45) pinned by digest
  `367f8577c5bed4ca5fd016207ce7b069010734f599fd717d8833444373a9a318`,
  temperature 0; corpus hash re-verified at every load; all 960 cells
  complete, 0 not_run. Headlines (Wilson CIs in
  `results/stage3-campaign/RESULTS.md`, script-computed by
  `stage3.py report` from the saved traces): G0 precision 0.735 /
  recall 0.709 with exactly 1 contradicting pair in 788; G1 precision
  0.693 / recall 0.694 with 99 contradicting pairs — the citation
  constraint did not raise precision and sharply raised contradiction
  exposure (Strata A/C included: 39 each vs G0's 0), because the
  constrained model cites the near-miss passage and copies its value;
  G2 (post-hoc attachment) collapsed completely — precision, recall,
  and claim-value accuracy all 0.000 (95 claims, 0 supporting pairs,
  48 contradicting): over an invented corpus the closed-book model
  has no parametric knowledge to be faithful about, so RQ2's
  "correctness nearly intact" prediction does NOT hold here and the
  paper must say so. Stratum B: G0's errors are non-support (57)
  rather than contradiction (1) — it rarely copies the bait value.
  Stratum D: correct abstention 0.850 (G0/G1) and 0.950 (G2); every
  failure is a cited failure, uncited failures 0. Checkers over all
  1,635 pairs: C1 supports P 0.680 / R 1.000, contradiction recall
  0.000 (by construction), kappa 0.048 — no skill beyond the base
  rate, fooled by near-miss passages exactly as priced; C3 supports
  P 0.735 / R 1.000, contradiction recall 0.277, kappa 0.251,
  agreement 0.721, at 159,319 tokens (97.4 per pair); C2 = truth by
  construction (agreement 1.000) and prices the others. Probes: the
  swap probe reached only 2 of 360 Stratum A answers (358 carry
  fewer than two cited claims, so no permutation exists) — 10
  planted pairs, detection C2 1.000, C1/C3 0.400, reported with its
  n; over-citation over all 360 A answers (386 planted pairs) cost
  0.236 precision under the truth labels (0.610 -> 0.374), 0.339
  under C1's labels, 0.355 under C3's. Cost: generation 276,488
  tokens / 513 verified claims = 539.0 tokens per verified claim;
  combined with C3, 849.5. Three defects were found by the campaign
  and fixed at their true sources, each with regression tests:
  (1) C3's per-answer records carried the shared judge's cumulative
  counters, corrupting cost accounting — now per-answer deltas;
  (2) a transport failure inside run_checkers crashed the run instead
  of recording an artefact — now OSError items are model_failure
  artefacts; (3) out-of-vocabulary entity_ids (the model emitting the
  display name, e.g. "Fernford", for "town-01") crashed the G2
  attacher and both text checkers with KeyError (~88 items) — now a
  scorable model error, never a crash. Transport: the direct
  M1->RTX route flapped with Errno 65 for long stretches (1,932
  failure artefacts, all excluded from scoring, 0 items lost);
  M1->M2 and M2->RTX legs were stable, so later passes reached the
  same RTX Ollama, digest-verified per item, via an SSH tunnel
  (host_evidence.txt in the campaign directory). 60 tests green;
  ruff and mypy strict clean. No GitHub push.

- **Closing stage - verification, figures, export (Dec 25, 2026):**
  an independently written verifier (`verification/verify_stage3.py`,
  stdlib-only, importing nothing from the study package - enforced by
  an AST import-ban test plus two tamper tests) re-derived every
  Stage 3 number from the saved traces and sealed labels and diffed
  it cell-by-cell against `scores_full.json` (739 cells), the
  rendered RESULTS.md (140 values), and the probes manifest
  (6 checks): **885 cells compared, 0 discrepancies**; all six hash
  chains valid; a digest census confirms every scored answer carries
  the pinned digest `367f8577...`. Figures F1-F6 per section 11,
  scripted from the verified pack only (the data builder refuses to
  run on an unclean verification), each inspected as rendered over
  three rounds (label collisions in F2-F6 found and fixed; record in
  `figures/FIGURES.md`); F7 remains the README harness UML. Paper-data
  export `exports/1.0.0-paper-data/` (46 files under MANIFEST.sha256;
  re-hash verified in Python and with the system shasum) whose
  provenance README states the transport history (1,932 excluded
  failure artefacts, 0 items lost, SSH-tunnel reroute) and the swap
  probe's small n plainly. README gained a Results section;
  SUMMARY.md written in plain language. 64 tests green; ruff and
  mypy strict clean. No GitHub push; no paper started (Linh's call).
