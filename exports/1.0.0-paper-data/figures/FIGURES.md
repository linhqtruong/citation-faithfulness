# Figures — inspection record (closing stage)

All figures are scripted from the independently verified Stage 3
numbers only: `figures/build_data.py` reads
`results/stage3-campaign/scores_full.json` plus the verifier's derived
per-arm costs, and **refuses to run unless
`verification/verification_results.json` records zero discrepancies and
valid chains**. `make figures` re-runs verification first, then the CSV
builder, then every figure script. Each figure ships as PDF + SVG +
300-dpi PNG; its data is the CSV of the same number under
`figures/data/`.

| Figure | File | Data | Content |
|---|---|---|---|
| F1 | `fig1-arm-support` | `fig1_arm_support.csv` | Per-arm citation precision (pair level) and claim support recall with Wilson 95% whiskers; support F1 as diamonds. G0 0.735/0.709/0.722, G1 0.693/0.694/0.694, G2 0.000 across the board. |
| F2 | `fig2-contradictions` | `fig2_pair_splits.csv` | Left: per-arm pair outcome split (supports / non-support / contradicts, DC3 kept separate). Right: contradicting pairs by stratum — G1 manufactures them everywhere (A 39, B 21, C 39), G0 has exactly 1 (Stratum B), G2's are part of its collapse (A 18, B 23, C 7). |
| F3 | `fig3-checkers` | `fig3_checkers.csv` | Checker bake-off: supports precision / recall / contradiction recall with Wilson whiskers, κ in the axis labels (C1 0.048, C2 1.000, C3 0.251). C1 contradiction recall 0.000 by construction; C3's is 0.277. |
| F4 | `fig4-probes` | `fig4_probes.csv` | Left: swap detection per checker (C2 1.000, C1/C3 0.400) with Wilson whiskers; the title states the small n plainly (10 planted pairs, 2 answers). Right: over-citation precision before/after padding per checker, cost in the axis labels (C1 0.339, C2 0.236, C3 0.355). |
| F5 | `fig5-abstention` | `fig5_abstention.csv` | Stratum D DC6 categories per arm, stacked: correct abstention (G0/G1 0.850, G2 0.950) + cited failure (0.150/0.150/0.050); uncited failures are 0 in every arm (title). Wilson whisker on the correct share. |
| F6 | `fig6-cost` | `fig6_cost.csv` | Left: per-arm generation tokens per verified claim vs claim support recall (G0 418.3 @ 0.709; G1 467.5 @ 0.694); G2 marked with an × on the floor — 0 verified claims, so its cost per verified claim is undefined and is never plotted at a fabricated coordinate. Right: pooled stack — generation 539.0, + C3 judge 310.6, = 849.5 tokens per verified claim; C1/C2 cost 0 tokens. |
| F7 | (SPEC section 11) | — | Harness UML class diagram: carried by the README's "Harness design (UML)" section, drawn from `src/citation_faithfulness/`; no separate figure file. |

## Inspection

Every PNG was rendered by `make figures`, downloaded, and read at
full size by the coordinator (not sampled, not assumed). Three rounds:

- **Round 1** found: F2's G0 contradiction label clipped at the panel
  edge (its segment is 1 of 788 pairs) and a stray "S 0" label on G2's
  zero-width supports segment; F3's κ annotations collided with the
  legend; F4's in-bar cost labels overflowed their bars and its right
  title clipped; F5's cited-failure labels overflowed the narrow
  column-width bars; F6's two point labels overlapped.
- **Round 2** fixes: segment labels are placed by width (thin segments
  labelled inside the neighbouring segment in the semantic colour,
  zero-width segments unlabelled); κ moved into F3's axis labels and
  its legend above the axes; F4's costs moved into its axis labels and
  its right panel given headroom; F5 rebuilt at full width; F6's point
  labels staggered above/below. Re-inspection found F3's relocated
  legend now clear, F4 clean, F5 clean, F6 clean; F2's "C 1" label sat
  against the panel title.
- **Round 3**: F2's thin-segment label moved inside the bar (red, at
  the segment boundary; it reads adjacent to the NS count, in a
  different colour, no overlap). Final renders of all six figures
  re-inspected: values match the CSVs cell for cell, whiskers sit on
  the correct bars, no clipped or overlapping text remains.

House style: slate/ink structure, teal = supported/verified, red =
contradiction/failure, DejaVu Sans; palette and geometry helpers in
`figures/style.py`, shared with Projects 09/10's figure suites.
