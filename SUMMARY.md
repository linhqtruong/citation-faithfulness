# Project 11 — Summary of Findings

**Question.** When an AI answer attaches a citation to a claim, does
the cited passage actually say what the claim says? This project
measured that against truth that cannot be argued with: an invented
world of 180 facts, where the correct value of every fact is known
because we made it up, and a piece of code — not another AI — decides
whether each citation supports, contradicts, or simply fails to
support the claim it is attached to.

**Setup.** 320 questions about the invented world, in four flavours:
clean questions, questions with a tempting wrong-value passage nearby,
questions needing several facts, and questions whose answer does not
exist in the corpus at all. Three ways of producing cited answers:
plain retrieval-augmented generation (G0); the same, with an
instruction to verify each claim against its citation before answering
(G1); and generate-first, attach-citations-afterwards (G2) — the
workflow behind many "cited report" products. One local model
(qwen3-vl:8b-instruct, pinned by digest) ran everything. Three
checkers were then graded against the code-decided truth: a word-
overlap checker (C1), the structured decider itself (C2), and an LLM
judge (C3). Afterwards, an independently written program re-derived
every number in the results from the saved traces and matched all 885
checked values exactly. Full record:
`results/stage3-campaign/RESULTS.md`; bundle:
`exports/1.0.0-paper-data/`.

## Findings

1. **Plain RAG is decent, and still far from clean.** G0's citations
   support their claims 73.5% of the time at pair level, and 70.9% of
   its claims are fully supported — which means roughly three claims
   in ten carry a citation that does not back them. Contradictions,
   though, are almost absent: 1 pair in 788. → RESULTS arms table;
   Figure F1.

2. **"Verify your citations" backfired — measurably.** G1, told to
   check claims against sources, ended slightly *worse* overall
   (F1 0.694 vs 0.722) and produced **99 contradicting citation pairs
   to G0's 1**, spread across every question stratum. The mechanism is
   visible in the traces: reaching for the near-miss passages the
   corpus plants — passages about the right entity and attribute with
   a *wrong value* — the verifying model copied those values into its
   claims and cited the very passages that refute them. A
   verification instruction is not a verification mechanism. →
   RESULTS per-stratum table; Figure F2.

3. **Attach-citations-afterwards collapsed completely.** G2 scored
   0.000 on precision, recall, and claim-value accuracy: of its 95
   claims, not one was supported by the citations attached to it
   (48 contradicted, 47 non-supporting). The mechanism is structural:
   generating closed-book over an invented corpus means guessing
   values; the deterministic attacher then honestly matched those
   guesses to the passages asserting the *true* values — so the
   citations refute the claims they decorate. On facts a model
   happens to know, this workflow would look better; truth by
   construction shows the citations themselves add no support. →
   RESULTS arms table; Figure F1.

4. **Checkers have hard ceilings, and the popular one is low.** The
   word-overlap checker C1 *cannot* flag a contradiction — it has no
   such output — so its contradiction recall is 0.000 by construction
   and its agreement with truth is barely above chance (κ 0.048),
   fooled by exactly the near-miss passages it cannot read. The LLM
   judge C3 catches only **27.7% of contradictions** (κ 0.251) and
   costs 97 tokens per pair to do it. The structured decider C2 is
   exact — but only because this corpus carries structured facts;
   it is the yardstick, not a deployable checker for arbitrary text.
   → RESULTS checker table; Figure F3.

5. **When the model invents an answer, it invents the citation too.**
   On the 60 questions whose answer does not exist, all three arms
   mostly abstain correctly (0.85 / 0.85 / 0.95). Every failure is a
   *cited* failure — a claim about the unanswerable attribute, with
   citations attached. Uncited failures: zero, in every arm. The
   citation is part of the fabrication, not a check on it. →
   RESULTS abstention table; Figure F5.

6. **Padding citations taxes everyone, including the truth.** Adding
   two distractor citations to every Stratum A answer cut measured
   citation precision by 0.34 (C1's labels), 0.36 (C3's), and 0.24
   under the decider's own labels (0.610 → 0.374). Precision counts
   pairs, so decorative citations are not free even when a perfect
   checker is watching. The swap probe points the same way (the
   decider catches every swapped citation; C1/C3 catch 40%) — but it
   rests on only 10 planted pairs from 2 answers, because few saved
   answers had two citations to swap, and it is reported with that n
   everywhere. → RESULTS probes table; Figure F4.

7. **Verification has a price, and it is countable.** Generation cost
   539 tokens per claim that ended up verified; adding the LLM judge
   raises the bill to 849.5 tokens per verified claim. The two
   deterministic checkers cost no tokens at all. → RESULTS cost
   section; Figure F6.

## What this does not show

One small local model, one frozen corpus of atomic invented facts.
Real passages argue, hedge, and partially support; real support is
messier than a three-way label on a triple, and a stronger generator
would score higher. What the design buys is that none of these
numbers routes through a judge's opinion — including the judges'
own grades.
