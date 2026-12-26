# Citation Faithfulness — Cited Answers Scored Against Deterministic Ground Truth

A study of whether the citations in retrieval-augmented answers actually
support the claims they are attached to — measured against ground truth
that is true **by construction**, with no model anywhere in the truth
pipeline.

**Status:** Complete. The generator campaign (320 questions x
G0/G1/G2, digest-pinned local model), the checker bake-off, and the
probes are run and scored; the closing stage added an independent
verification of every published number (885 cells re-derived, 0
discrepancies), figures F1-F6, and the paper-data export
`exports/1.0.0-paper-data/` (46 files, sha256-manifested). No paper
has been started; that is a separate decision. Plain-language
findings: `SUMMARY.md`.

## What this project measures

A generator answers questions over a frozen synthetic corpus whose facts
are known exactly (invented entities, one true value per
entity–attribute pair). Every claim is emitted in structured form — an
(entity, attribute, value) triple rendered into prose — so the claim set
of each answer is exact. For every claim–citation pair, code decides the
support label against the cited passage's structured fact content:

- **supports** — the passage's fact set contains the claim's triple;
- **contradicts** — it contains the same entity–attribute with a
  different value;
- **non-support** — neither.

On top of clean questions, the study plants traps with known labels —
near-miss passages asserting wrong values, citation swaps applied to
saved answers, over-citation padding, and questions whose answer is
absent from the corpus — and scores generators, citation strategies
(including deliberately post-hoc citation attachment), and checkers
against the deterministic truth.

## Why it matters

The published record (TEARDOWN.md) is consistent across a decade of
oracles: roughly a quarter to a half of cited statements in RAG/search
output are not fully supported by the passages cited for them; links
resolve and pages are on-topic while the page does not say what the
report claims (factual support 39–77% in the strongest recent audit);
and deep-research products present citations with scholarly visual
grammar while no vendor publishes a citation-accuracy figure. Every
large-scale number in that literature routes through a fallible judge —
an NLI model or LLM whose disagreement with humans runs from ~8% to
~44% depending on the judgment. This project removes the judge from the
truth pipeline so the support relation can be measured, and the judges
themselves scored, on the same items.

## Results

Full script-computed record: `results/stage3-campaign/RESULTS.md`;
figures: `figures/` (F1-F6, each with its source CSV); independent
verification: `verification/VERIFICATION.md`; frozen paper-data pack:
`exports/1.0.0-paper-data/`.

Generator arms (960 answers; Wilson 95% intervals in RESULTS.md):

| Arm | Precision | Recall | F1 | Claim-value accuracy | Contradicting pairs |
|---|---|---|---|---|---|
| G0 plain RAG | 0.735 | 0.709 | 0.722 | 0.709 | 1 / 788 |
| G1 verification-instructed | 0.693 | 0.694 | 0.694 | 0.694 | 99 / 752 |
| G2 post-hoc attachment | 0.000 | 0.000 | 0.000 | 0.000 | 48 / 95 |

Checkers against the deterministic truth (1,635 pairs):

| Checker | Supports P | Supports R | Contradiction recall | Kappa | Cost |
|---|---|---|---|---|---|
| C1 lexical | 0.680 | 1.000 | 0.000 (by construction) | 0.048 | 0 tokens |
| C2 decider | 1.000 | 1.000 | 1.000 | 1.000 | 0 tokens (truth by construction) |
| C3 LLM judge | 0.735 | 1.000 | 0.277 | 0.251 | 159,319 tokens (97.4 / pair) |

- **The G1 contradiction trap.** The verification instruction made
  its arm slightly worse overall and manufactured 99 contradicting
  pairs to G0's 1, by copying near-miss passages' wrong values into
  claims that then cite the passages refuting them.
- **The G2 collapse is a negative result, recorded as one.** Post-hoc
  citation attachment produced zero supported claims: closed-book
  generation over an invented corpus guesses values, and the honest
  attacher matched those guesses to passages asserting different
  values (48 contradicting, 47 non-supporting of 95 claims).
- **Abstention (Stratum D, DC6).** Correct abstention 0.850 (G0),
  0.850 (G1), 0.950 (G2); every failure is a cited failure - uncited
  failures are 0 in all arms.
- **Probes.** Swap detection: C2 1.000, C1/C3 0.400 - on a small n
  (10 planted pairs, 2 answers; only 2 of 360 Stratum A answers had
  two citations to permute), stated wherever the number appears.
  Over-citation padding (360 answers, 386 planted pairs) cost
  0.236-0.355 precision under every checker's own labels.
- **Cost.** Generation: 276,488 tokens, 513 verified claims, 539.0
  tokens per verified claim; with the C3 judge, 849.5.

## System architecture

```mermaid
flowchart LR
    subgraph Frozen inputs
        FT[Fact table<br/>180 facts, seeded] --> CB[Corpus builder]
        CB --> CORP[(Corpus v1.0.0<br/>documents + manifest)]
        CB --> SEAL[(Sealed labels<br/>fact sets, near-miss flags)]
    end
    Q[Questions<br/>strata A-D] --> RET[BM25 retriever]
    CORP --> RET
    RET --> GEN[Generator arms<br/>G0 vanilla / G1 constrained / G2 post-hoc]
    GEN --> ANS[(Saved answers<br/>claims + citations, hash-chained)]
    ANS --> CHK[Checker arms<br/>C1 lexical / C2 structured / C3 LLM judge]
    ANS --> PROBE[Probes<br/>seeded swaps + padding]
    PROBE --> CHK
    CHK --> SCORE[Deterministic scorer]
    ANS --> SCORE
    SEAL -.->|scoring only| SCORE
    SCORE --> OUT[(Scores + manifests<br/>results/)]
```

The sealed labels reach only the scorer. Generator and checker code
paths never read them (SPEC §10, rule 2; enforced by a leak test from
Stage 1).

## Evaluation workflow

```mermaid
sequenceDiagram
    participant R as Retriever
    participant G as Generator
    participant A as Attacher (G2 only)
    participant C as Checker
    participant S as Scorer
    R->>G: top-k passages (G0/G1) or none (G2)
    G->>G: emit structured claims + citations
    G-->>A: claim set, no passages seen (G2)
    A->>A: deterministic best-match attachment
    G->>C: saved answer (claims, citations, passage texts)
    C->>C: label every claim-citation pair
    C->>S: pair labels
    S->>S: join with sealed truth, compute metrics (SPEC S8)
```

## Harness design (UML)

The class diagram is the design contract for Stages 1–4; classes marked
*(Stage n)* do not exist yet and nothing in the current package pretends
otherwise.

```mermaid
classDiagram
    class FactTable {
        +seed: int
        +facts: list~Fact~
        +value_of(entity, attribute) Value
    }
    class Fact {
        +entity: str
        +attribute: str
        +value: str
    }
    class Corpus {
        +version: str
        +manifest_hash: str
        +documents: list~Document~
        +verify() bool
    }
    class Document {
        +doc_id: str
        +text: str
    }
    class Claim {
        +entity: str
        +attribute: str
        +value: str
        +citations: list~str~
    }
    class Answer {
        +question_id: str
        +arm: str
        +claims: list~Claim~
        +abstained: bool
    }
    class SupportDecider {
        +label(claim, doc_facts) Label
    }
    class Generator {
        <<interface>>
        +answer(question, passages) Answer
    }
    class Checker {
        <<interface>>
        +label_pairs(answer, passages) list~PairLabel~
    }
    class Scorer {
        +score(answers, sealed_truth) ScoreReport
    }
    FactTable "1" *-- "180" Fact
    Corpus "1" *-- "many" Document
    Answer "1" *-- "many" Claim
    SupportDecider ..> Fact : compares triples
    Generator ..> Answer : emits
    Checker ..> Answer : labels pairs
    Scorer ..> SupportDecider : reuses as truth
    Scorer ..> Answer : joins with sealed truth
```

## Repository layout

```
SPEC.md          the study design (normative)
TEARDOWN.md      the landscape, the published numbers, the gap
src/citation_faithfulness/
    metrics.py   support precision/recall, F1, detection rates, Wilson intervals
tests/           known-answer tests for the metrics module
corpus/          (Stage 1) frozen corpus versions with manifests
results/         run artefacts and score packs (Stage 2 proofs; Stage 3 campaign + probes)
verification/    the independent verifier and its records (closing stage)
figures/         F1-F6 (PDF/SVG/PNG) with source CSVs and the inspection record
exports/         paper-data pack 1.0.0 with sha256 manifest (closing stage)
SUMMARY.md       the findings in plain language
```

## Roadmap

| Stage | Content | Gate |
|---|---|---|
| 0 | Teardown, SPEC, scaffold, metrics | tests green |
| 1 | Corpus v1.0.0 freeze | manifest verifies; leak scan clean |
| 2 | Harness + oracle proof | scripted outputs reproduce hand-computed scores exactly (done: 44/44 cells) |
| 3 | Generator campaign (G0/G1/G2 × strata A–D) | corpus hash re-verified; cells complete or recorded not_run (done: 960/960, `results/stage3-campaign/`) |
| 4 | Checker bake-off + swap/padding probes | probe labels verified by the decider before scoring (done with Stage 3; swap probe reached 2/360 A answers — reported with its n) |
| 5 | Export + paper data pack | figures drawn only from committed score files (done: `exports/1.0.0-paper-data/`, manifest-verified; closing stage first re-verified every number independently - 885 cells, 0 discrepancies) |

## Integrity rules (summary; SPEC §10 is normative)

- Frozen, hashed corpus; a change is a new version, never an edit.
- Sealed truth; generators and checkers never read the labels.
- No LLM in the truth pipeline — the LLM judge (C3) is a measured arm,
  and its labels are data, never truth.
- Every reported number is recomputed by a script from saved JSONL.
- Models pinned by name + digest + host; a missing model records the
  arm not_run, never a silent substitution.
- No GitHub push without Linh's explicit authorization.

## Provenance

Bench topic #5 (deep-research citation faithfulness, scored 17/20) from
the research program's topic bench; design follows the program's
standing pattern established by Projects 09 (judges scored against
deterministic truth) and 10 (frozen synthetic corpus, deterministic
scorers). The teardown's source-verification register (TEARDOWN §8)
records which published numbers were checked against primary sources
and which rest on a single secondary source.

## License

MIT — see `LICENSE`.
