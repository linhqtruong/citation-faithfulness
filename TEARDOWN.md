# TEARDOWN — Citation Faithfulness in Deep-Research and RAG Systems

**Project 11 — Citation Faithfulness (bench topic #5)**
**Date:** December 25, 2026 · **Stage:** light stages (teardown → SPEC → scaffold). No runs yet.
**Method note:** every load-bearing number below was checked against its primary
source (the paper itself, its arXiv abstract page, or the publisher's own text)
during this teardown. Numbers that rest on a single secondary source are marked
**[single-source]** wherever they appear and collected again in §8. Ranges from
different studies are never averaged together: each study's oracle (human
annotation, NLI model, LLM judge) is named next to its numbers, because the
oracle *is* the result in this literature.

---

## 1. The question this project turns on

Deep-research products and RAG systems present answers decorated with inline
citations. A citation is a *claim about a source*: "this passage supports this
statement." The question is how often that claim is true — and, separately,
whether anyone (the producing system, a checker, the reader) can tell.

Three distinct failures hide inside one bracketed number:

1. **Non-support** — the cited passage does not entail the statement
   (extrapolation beyond what the source says).
2. **Contradiction** — the cited passage asserts something incompatible with
   the statement.
3. **Phantom reference** — the cited source does not exist at all
   (fabricated/broken URL), so support is not even checkable.

And one failure of the *process*, invisible in the output alone:

4. **Post-rationalization** — the citation supports the statement, but the
   model did not derive the statement from that source; it answered from
   parametric memory and attached a plausible source afterwards
   (Wallat et al., §5).

A measurement program that cannot separate these four cannot say what it
measured. Most published programs cannot separate them — see §6.

## 2. How citation accuracy is measured today

### 2.1 AIS — Attributable to Identified Sources (Rashkin et al., 2021/2023)

The definitional foundation. A statement is AIS with respect to source *P* if a
generic hearer would affirm "**According to P, s**" — judged against the source
alone, never against the judge's background knowledge. Two-stage human
annotation (interpretability first, attribution second), validated on
conversational QA, summarization, and table-to-text. AIS is a *framework for
human judgment*, not an automatic metric: it defines what support means and
leaves the judging to people. (Rashkin et al., *Computational Linguistics*
49(4), 2023; arXiv:2112.12870.)

### 2.2 Verifiability in generative search engines (Liu, Zhang & Liang, 2023)

The direct ancestor of every product audit. Human annotators scored the outputs
of four commercial generative search engines (Bing Chat, NeevaAI,
perplexity.ai, YouChat; ~1,450 queries) on:

- **Citation recall** — share of verification-worthy statements *fully
  supported* by their citations.
- **Citation precision** — share of citations that support their associated
  statement.

Headline (paper's abstract, verified): **51.5% of generated sentences were
fully supported by citations; only 74.5% of citations supported their
associated sentence.** Per system, recall ranged from 11.1% (YouChat) to 68.7%
(Perplexity); precision from 63.6% to 89.5% (Bing Chat). The paper is explicit
that verifiability is not factuality — a statement can be fully supported by a
wrong source — and that sentence-level units are a simplification.
(Liu et al., Findings of EMNLP 2023; arXiv:2304.09848.)

### 2.3 ALCE (Gao, Yen, Yu & Chen, 2023)

The first *automatic* benchmark for citation quality (ASQA, QAMPARI, ELI5).
Citation recall/precision as in §2.2, but the support judge is an NLI model
(TRUE): a statement has recall credit iff the concatenation of its cited
passages entails it; a citation is *irrelevant* (precision failure) iff it does
not entail the statement alone and removing it leaves the rest entailing it.

Headline numbers (paper, verified): on ELI5, ChatGPT with 5 retrieved passages
reaches **citation recall 51.1% and citation precision 50.0%**; the abstract's
summary is that "even the best models lack complete citation support 50% of
the time." The closed-book + post-hoc-citation control is the important
experiment: correctness barely moves (ASQA EM recall 38.3 vs 40.4) while
citation recall collapses (73.6% → **26.7%**) — systems can sound right and
cite decoratively.

ALCE also validates its own checker against human labels — and this is the
number the rest of the literature tends to skip: the automatic metric agrees
with humans at **85.1% accuracy (κ = 0.698) for recall but only 77.6%
(κ = 0.525) for precision**. The measuring instrument itself mislabels roughly
one citation-precision judgment in five. (Gao et al., EMNLP 2023;
arXiv:2305.14627.)

### 2.4 AttrScore (Yue et al., 2023)

Replaces the binary support label with a three-way taxonomy — **Attributable /
Extrapolatory / Contradictory** — separating "the source doesn't say enough"
from "the source says the opposite," which binary schemes conflate. Evaluators
(prompted GPT-4; fine-tuned Flan-T5/LLaMA) are tested on simulated and
repurposed testbeds (AttrEval-Simulation, 4,000 items; AttrEval-GenSearch,
from real generative-search outputs). Finding that matters for checker design:
evaluators fail disproportionately on **fine-grained comparisons — numerical
values and symbolic operations** — i.e., exactly the claims a reader most
needs a checker to catch. (Yue et al., Findings of EMNLP 2023;
arXiv:2305.06311.)

### 2.5 FActScore (Min et al., 2023)

Decomposes long-form generations into **atomic facts** and reports the fraction
supported by a knowledge source (Wikipedia). Human-evaluated FActScores on
people biographies: **InstructGPT 42.5%, ChatGPT 58.3%, PerplexityAI 71.5%**;
support falls steeply with entity rarity (ChatGPT ≈80% → 16%). Two structural
limits the paper states itself: it measures **precision only** (no recall —
saying less scores better) and **does not penalize abstention** (ChatGPT
declined 14.2% of prompts, excluded from its average). It also checks facts
against a knowledge base, not against *the passages the system cited* — a
different question from citation faithfulness. (Min et al., EMNLP 2023;
arXiv:2305.14251.)

### 2.6 RAGAS faithfulness (Es et al., 2023)

The practitioner standard. *Faithfulness* = fraction of answer claims an LLM
judge deems inferable from the retrieved context; the answer is decomposed
into statements by an LLM, and each statement is verified by an LLM. No
reference answer is needed, which is why it is everywhere — and why its scores
inherit the judge: change the judge model and the same pipeline's faithfulness
score moves. RAGAS faithfulness is a *relative diagnostic*, not a measurement
against ground truth; the framework's own documentation treats scores as
judge-dependent estimates. (Es et al., EACL 2024 demo; arXiv:2309.15217.)

### 2.7 TREC RAG track support assessment (2024–2025)

The IR community's version: graded support labels (full / partial / none) per
(sentence, cited segment) pair, with weighted precision/recall. Notable for
checker-reliability data: GPT-4o labels matched human labels exactly on the
3-level scale only ~56% of the time from scratch (~72% with post-editing)
**[single-source: a secondary methods survey; the underlying TREC overview is
arXiv:2504.15205 — verify before citing in a paper]**.

### 2.8 DeepResearch Bench — FACT (Du et al., 2025; ICLR 2026)

The benchmark built for deep-research agents: 100 PhD-level tasks, 22 domains.
Its FACT framework extracts every statement–URL pair from a report, fetches
the cited page, and asks a judge model whether the page supports the
statement; *citation accuracy* = share of pairs that survive, reported next to
*effective citation count* (supported citations per task).

Citation accuracy, ICLR 2026 version (verified against the proceedings text):
**Claude-3.7-Sonnet with search 93.68%** (32.48 effective citations),
**Perplexity Deep Research 82.63%**, **Gemini-2.5-Pro Deep Research 78.30%**
(165.34 effective citations — the volume leader and the accuracy laggard of
the top group), **OpenAI Deep Research 75.01%**. Two cautions travel with
these numbers: the judge is an LLM (Gemini-2.5-Flash) checking *live fetched
pages* — fetch failures and page drift are inside the measurement — and the
numbers moved between the arXiv v1 and the ICLR version (e.g. Perplexity DR
90.24% in v1-era reporting vs 82.63% at ICLR). A December 2025 re-run by the
FINDER team with stricter prompts reportedly dropped Gemini DR's accuracy
from 81.44% to 57.09% **[single-source: secondary blog summary — do not cite
without the primary]**. Judge and prompt sensitivity of this size is not a
footnote; it is the finding. (Du et al., arXiv:2506.11763; ICLR 2026.)

### 2.9 DeepTRACE (2025; ICLR 2026)

An audit framework (8 dimensions) over generative search engines and
deep-research configurations, using statement-level decomposition and an
LLM judge validated against human raters. Headline (proceedings text,
verified): **citation accuracy ranges 40–80% across systems**, and unsupported
statement rates stay high in deep-research modes — the paper names
**YouChat (DR) 74.6% and Perplexity (DR) 97.5%** of statements unsupported by
their listed sources. Deep-research configurations improved citation
thoroughness while still emitting large fractions of unsupported statements.
(DeepTRACE, ICLR 2026; arXiv:2509.04499.)

### 2.10 "Cited but Not Verified" (Onweller & Lumer, 2026)

The most product-shaped academic audit: an AST parser extracts inline
citations from Markdown deep-research reports at scale; each citation is
scored on three dimensions — **Link Works, Relevant Content, Fact Check** —
by rubric-based LLM judges calibrated against human review, across 14 models.
Abstract (verified): the strongest frontier models keep link validity above
94% and relevance above 80%, yet reach only **39–77% factual accuracy**; and
as tool-call budget scales from 2 to 150, Fact Check accuracy **drops ~42% on
average** — more research produces *less* accurate citations. The three-way
split is the lesson: link validity and topical relevance are the easy
dimensions and the ones products implicitly advertise; support is the hard
one and it is the one that fails. (Onweller & Lumer, arXiv:2605.06635.)

## 3. What the published numbers actually say

Read together, with oracles kept separate:

| Study | Oracle | Population | Support result |
|---|---|---|---|
| Liu et al. 2023 | Human annotation | 4 search engines, 2023 | 51.5% of statements fully supported; 74.5% of citations support |
| ALCE 2023 | NLI (TRUE), human-validated | ChatGPT/GPT-4 RAG, ELI5 | Citation recall 51.1%, precision 50.0% (ChatGPT) |
| FActScore 2023 | Human annotation | Biographies vs Wikipedia | 42.5–71.5% of atomic facts supported (precision only) |
| CJR Tow Center 2025 | Human annotation | 8 AI search tools, news excerpts | >60% of source identifications incorrect; see §4 |
| DeepResearch Bench 2025/26 | LLM judge, live pages | Deep-research agents | Citation accuracy 75.0–93.7% (top group) |
| DeepTRACE 2026 | LLM judge, human-validated | Search + DR configs | Citation accuracy 40–80%; up to 97.5% statements unsupported (worst config) |
| Onweller & Lumer 2026 | LLM judges, human-calibrated | 14 models, DR reports | Fact-check accuracy 39–77% despite >94% link validity |
| Rao et al. 2026 | Wayback Machine (deterministic) | 10 models/agents, 221k URLs | 3–13% of citation URLs hallucinated; 5–18% non-resolving |

Three robust conclusions survive every oracle change:

1. **Unsupported claims are the norm, not the tail.** Depending on population
   and oracle, a quarter to a half of cited statements in ordinary RAG/search
   output are not fully supported by the passages cited for them; in the worst
   measured deep-research configuration, nearly all statements were
   unsupported by the system's own listed sources.
2. **The cheap checks pass while the expensive check fails.** Links resolve
   (>94%), pages are on-topic (>80%), and then the page does not say what the
   report says it says (39–77%). Any evaluation that stops at link validity or
   relevance certifies the failure mode that matters least.
3. **Volume trades against accuracy.** The highest-volume deep-research
   system posts the most supported citations *and* a middling accuracy;
   accuracy falls as tool-call budgets grow (Onweller & Lumer) and
   deep-research agents hallucinate URLs at roughly double the pooled rate of
   search-augmented chat (10.7% vs 4.8%, Rao et al. — pooled figures as
   reported in the paper).

And one conclusion about the *measurements*:

4. **Every large-scale support number routes through a fallible judge.**
   ALCE's NLI checker disagrees with humans on ~22% of precision judgments;
   TREC's GPT-4o grader matches humans exactly ~56–72% of the time
   [single-source]; FACT's numbers moved materially between versions of the
   same benchmark. The field's central quantity — "does this passage support
   this claim?" — has never been measured at scale against ground truth that
   is true *by construction*. It has only ever been judged.

## 4. The product surface: presentation vs verification

What the user sees, across the major deep-research and AI-search products, is
a citation *presentation* layer: inline markers, source lists, favicons, and
(in some products) hover previews of the cited page. What the user does not
see is any evidence of a verification step between generation and display:

- **No major vendor publishes a citation-accuracy figure** for its
  deep-research product against any benchmark **[verified only as an absence:
  no such figure appears in the vendor materials surveyed for this teardown;
  treat as "none found," not "none exists"]**. OpenAI's Deep Research launch
  post says the system "can sometimes hallucinate facts in responses or make
  incorrect inferences" — a qualitative admission with no rate attached.
- The audits that exist are all **third-party and post-hoc** (academic
  benchmarks, the Tow Center, PwC's team) — none is run by the product on its
  own output before display, and none can be: the products' citation pipelines
  are closed, so even the audit frameworks (§2.8–2.10) must reconstruct
  statement–citation pairs from the rendered report.
- The Tow Center study (Jaźwińska & Chandrasekar, *Columbia Journalism
  Review*, March 6, 2025) shows what the presentation layer conceals in the
  adjacent task of source identification: eight tools, 1,600 excerpt queries,
  **incorrect answers to more than 60% of queries** (Perplexity 37%, Grok 3
  94%); **more than half of Gemini's and Grok 3's responses cited fabricated
  or broken URLs** (154 of Grok 3's 200 citations led to error pages);
  DeepSeek misattributed 115 of 200 excerpts; and the tools almost never
  declined or hedged — ChatGPT signalled low confidence 15 times in 200
  responses while misidentifying 134 articles. Confident, unhedged, cited —
  and wrong — is the default presentation.

The gap between presentation and verification is the product story: citations
are rendered with the visual grammar of scholarly apparatus, which invites
trust, while the support relation they assert is checked by nobody.

## 5. The faithfulness problem: correctness is not enough

Wallat, Heuss, de Rijke & Anand (arXiv:2412.18004; ICTIR 2025) separate
*citation correctness* (the cited document supports the statement) from
*citation faithfulness* (the model actually used that document to produce the
statement). Their controlled experiment — comparing citations produced with
the document in context against citations attached to answers generated
without it — finds **post-rationalization is prevalent: up to 57% of
citations lack faithfulness**. ALCE's post-hoc control (§2.3) is the same
phenomenon from the other side: attach citations after the fact and
correctness-of-answer survives while support collapses.

Implication for study design: a support checker, however perfect, measures
correctness only. Faithfulness requires a *process* probe — e.g. a
post-hoc-attachment arm whose citations are attached by construction after
generation — so the study must build the unfaithful condition into the design
rather than hope to detect it in outputs.

## 6. The measurement gap — where a deterministic study fits

Every framework in §2 shares at least one of four structural limits:

1. **The judge is a model.** NLI or LLM support judgments carry 8–44%
   disagreement with humans depending on the judgment type (§2.3, §2.7), and
   benchmark rankings move when the judge or its prompt changes (§2.8).
2. **The corpus is the live web or a natural corpus.** Ground truth about
   what a passage *says* must itself be annotated, so "support" ground truth
   is another judgment, not a fact. Page drift and fetch failure contaminate
   re-measurement (§2.8).
3. **Claims are extracted, not known.** Statement decomposition is done by
   humans (slow, small-n) or by an LLM (another judge in the pipeline), so
   claim-level precision/recall is computed over units whose boundaries are
   themselves model output.
4. **Failure strata are observed, not planted.** Natural outputs mix
   non-support, contradiction, phantom references, and over-citation in
   unknown proportions; no published study plants *known* traps —
   unsupported claims carrying plausible citations, deliberately swapped
   citations, padded citation lists — and scores whether systems or checkers
   catch them. Abstention is likewise unscored or excluded (FActScore
   excludes abstentions; Liu et al. note abstention rates from <0.5% to
   22.7% across systems, making cross-system support numbers non-comparable).

**The gap:** a study in which (a) the corpus is frozen and synthetic, with
every fact known by construction; (b) claims are emitted in structured form,
so claim segmentation is exact and no LLM touches the truth pipeline;
(c) support, contradiction, and non-support of every claim–citation pair are
*decidable deterministically* from the corpus's structured fact content;
(d) trap strata are planted with known labels — near-miss values (right
entity, wrong value), citation swaps applied post-generation by a seeded
deterministic transform, over-citation padding, and questions whose target
attribute is absent from the corpus so the only faithful behaviour is
abstention; and (e) checkers (lexical, structured, LLM-judge) are themselves
scored against the deterministic truth, so the study measures the measurers
on the same items. Adjacent benchmarks (CiteEval, AttributionBench) classify
attribution on natural text with model/human labels; none is outcome-grounded
by construction in this sense.

That is the study Project 11 specifies. Its cost is ecological validity —
synthetic facts, structured claim emission — and the SPEC states that cost
as a limitation rather than hiding it. Its gain is that every number it
reports is recomputable from saved artefacts by a script, with no judge
anywhere in the truth pipeline.

## 7. Design implications carried into the SPEC

1. **Corpus by construction** (mirroring Project 10's pattern): invented
   entities, one true value per (entity, attribute), documents generated
   deterministically from a fact table, plus near-miss documents asserting
   wrong values — the trap material — labelled in a separate sealed file.
2. **Structured claim emission**: the generator harness requires claims as
   (entity, attribute, value) records rendered into prose by template, so
   the claim set of every answer is exact.
3. **Support is a fact-match, not a judgment**: a cited passage supports a
   claim iff its structured fact set contains the claim's triple;
   contradiction iff it contains the same (entity, attribute) with a
   different value; otherwise non-support. Three-way labels, per AttrScore's
   lesson, computed by code.
4. **Arms that isolate mechanisms**: vanilla RAG; citation-constrained
   prompting; post-hoc citation attachment (the faithfulness probe, §5);
   checkers: none / lexical overlap / structured fact-match / LLM judge
   (the last scored against deterministic truth, never part of it).
5. **Probes applied to saved outputs**: seeded citation swaps and
   over-citation padding transform saved answers; detection is scored per
   checker with known labels.
6. **Abstention is a scored stratum**: questions over absent attributes,
   where a cited factual answer is wrong *by construction* and abstention
   (or an explicitly uncited "not in the sources" answer) is the only
   correct behaviour.

## 8. Source-verification register

**Primary-verified in this teardown** (paper/abstract/proceedings text read
directly): Liu et al. 2023 headline and per-system ranges; ALCE headline
numbers, post-hoc control, and checker-vs-human agreement; FActScore human
scores and stated limits; AttrScore taxonomy and evaluator failure modes; AIS
definition and two-stage pipeline; FActScore abstention rates; Wallat et al.
57% post-rationalization figure; DeepResearch Bench FACT citation accuracies
(ICLR 2026 version); DeepTRACE 40–80% range and named unsupported rates;
Onweller & Lumer abstract figures (39–77%, >94%, ~42% depth drop); Rao et
al. abstract ranges (3–13% hallucinated, 5–18% non-resolving); CJR Tow
Center figures (via the study's own text as republished with counts).

**Single secondary source — flagged, do not cite in a paper without the
primary:** TREC GPT-4o-vs-human exact-match rates (56%/72%); the FINDER
re-run of DeepResearch Bench (Gemini 81.44% → 57.09%); FACT judge-vs-human
agreement (96%/92% on 100 pairs); Rao et al. pooled per-class rates
(10.7% vs 4.8%) beyond the abstract's ranges; "no vendor publishes a
citation-accuracy figure" (an absence claim, §4).

**Version caution:** DeepResearch Bench numbers differ between arXiv v1 and
the ICLR 2026 version; this teardown cites the ICLR version and treats the
drift itself as evidence for §3, conclusion 4.

## References

- Rashkin, H. et al. (2023). Measuring Attribution in Natural Language
  Generation Models. *Computational Linguistics* 49(4). arXiv:2112.12870.
- Liu, N. F., Zhang, T., & Liang, P. (2023). Evaluating Verifiability in
  Generative Search Engines. *Findings of EMNLP 2023*. arXiv:2304.09848.
- Gao, T., Yen, H., Yu, J., & Chen, D. (2023). Enabling Large Language Models
  to Generate Text with Citations (ALCE). *EMNLP 2023*. arXiv:2305.14627.
- Yue, X. et al. (2023). Automatic Evaluation of Attribution by Large
  Language Models (AttrScore). *Findings of EMNLP 2023*. arXiv:2305.06311.
- Min, S. et al. (2023). FActScore: Fine-grained Atomic Evaluation of
  Factual Precision in Long Form Text Generation. *EMNLP 2023*.
  arXiv:2305.14251.
- Es, S. et al. (2023). RAGAS: Automated Evaluation of Retrieval Augmented
  Generation. *EACL 2024 (demo)*. arXiv:2309.15217.
- Wallat, J., Heuss, M., de Rijke, M., & Anand, A. (2025). Correctness is
  not Faithfulness in Retrieval Augmented Generation Attributions.
  *ICTIR 2025*. arXiv:2412.18004.
- Jaźwińska, K. & Chandrasekar, A. (2025). AI Search Has a Citation Problem.
  Tow Center for Digital Journalism, *Columbia Journalism Review*, Mar 6, 2025.
- Du, M. et al. (2026). DeepResearch Bench: A Comprehensive Benchmark for
  Deep Research Agents. *ICLR 2026*. arXiv:2506.11763.
- DeepTRACE: Auditing Deep Research AI Systems for Tracking Reliability
  Across Citations and Evidence. *ICLR 2026*. arXiv:2509.04499.
- Onweller, H. & Lumer, E. (2026). Cited but Not Verified: Parsing and
  Evaluating Source Attribution in LLM Deep Research Agents.
  arXiv:2605.06635.
- Rao, D., Wong, E., & Callison-Burch, C. (2026). Detecting and Correcting
  Reference Hallucinations in Commercial LLMs and Deep Research Agents.
  arXiv:2604.03173.
