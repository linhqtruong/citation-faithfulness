# Stage 3 results — generator campaign + checker bake-off

Corpus: v1.0.0, hash `f3ad76ff591631f6673084ec059777e2bf8c68790ab13ba945d5df781452da28` (re-verified at load).
Generator and judge: qwen3-vl:8b-instruct on http://127.0.0.1:18134, digest `367f8577c5bed4ca5fd016207ce7b069010734f599fd717d8833444373a9a318`, temperature 0.
Transport note: the serving Ollama is the RTX host's (192.168.68.45); the direct M1 route flapped mid-campaign and later passes reached the same server, digest-verified per item, through an SSH tunnel (manifest host strings show the tunnel endpoint). See host_evidence.txt in this directory.
Answers scored: 960; generation transport/parse failure artefacts recorded and excluded: 1932 (0 items never completed).
Every number below is script-computed from the saved traces by `stage3.py report` (SPEC section 10, rule 4).

## Generator arms (RQ1, RQ2)

| Arm | Precision | Recall | F1 | Citation accuracy | Claim-value accuracy | Pairs (S/C/NS) | Claims |
|---|---|---|---|---|---|---|---|
| G0 | 0.735 [0.703, 0.764] (n=788) | 0.709 [0.661, 0.753] (n=371) | 0.722 | 0.709 [0.661, 0.753] (n=371) | 0.709 [0.661, 0.753] (n=371) | 579/1/208 | 371 |
| G1 | 0.693 [0.659, 0.725] (n=752) | 0.694 [0.645, 0.740] (n=360) | 0.694 | 0.694 [0.645, 0.740] (n=360) | 0.694 [0.645, 0.740] (n=360) | 521/99/132 | 360 |
| G2 | 0.000 [0.000, 0.039] (n=95) | 0.000 [0.000, 0.039] (n=95) | 0.000 | 0.000 [0.000, 0.039] (n=95) | 0.000 [0.000, 0.039] (n=95) | 0/48/47 | 95 |

## Per-stratum, per arm

| Arm | Stratum | Precision | Recall | Accuracy | Pairs (S/C/NS) |
|---|---|---|---|---|---|
| G0 | A | 0.660 [0.603, 0.712] (n=285) | 0.656 [0.568, 0.734] (n=122) | 0.656 [0.568, 0.734] (n=122) | 188/0/97 |
| G0 | B | 0.696 [0.628, 0.757] (n=191) | 0.663 [0.558, 0.754] (n=86) | 0.663 [0.558, 0.754] (n=86) | 133/1/57 |
| G0 | C | 0.910 [0.870, 0.938] (n=277) | 0.891 [0.828, 0.933] (n=138) | 0.891 [0.828, 0.933] (n=138) | 252/0/25 |
| G0 | D | 0.171 [0.081, 0.327] (n=35) | 0.120 [0.042, 0.300] (n=25) | 0.120 [0.042, 0.300] (n=25) | 6/0/29 |
| G1 | A | 0.660 [0.602, 0.712] (n=282) | 0.672 [0.585, 0.749] (n=122) | 0.672 [0.585, 0.749] (n=122) | 186/39/57 |
| G1 | B | 0.707 [0.637, 0.768] (n=184) | 0.707 [0.601, 0.795] (n=82) | 0.707 [0.601, 0.795] (n=82) | 130/21/33 |
| G1 | C | 0.768 [0.713, 0.816] (n=259) | 0.781 [0.705, 0.842] (n=137) | 0.781 [0.705, 0.842] (n=137) | 199/39/21 |
| G1 | D | 0.222 [0.106, 0.408] (n=27) | 0.158 [0.055, 0.376] (n=19) | 0.158 [0.055, 0.376] (n=19) | 6/0/21 |
| G2 | A | 0.000 [0.000, 0.077] (n=46) | 0.000 [0.000, 0.077] (n=46) | 0.000 [0.000, 0.077] (n=46) | 0/18/28 |
| G2 | B | 0.000 [0.000, 0.102] (n=34) | 0.000 [0.000, 0.102] (n=34) | 0.000 [0.000, 0.102] (n=34) | 0/23/11 |
| G2 | C | 0.000 [0.000, 0.354] (n=7) | 0.000 [0.000, 0.354] (n=7) | 0.000 [0.000, 0.354] (n=7) | 0/7/0 |
| G2 | D | 0.000 [0.000, 0.324] (n=8) | 0.000 [0.000, 0.324] (n=8) | 0.000 [0.000, 0.324] (n=8) | 0/0/8 |

## Stratum D abstention (RQ4, DC6 categories)

| Arm | Correct abstention | Cited failure | Uncited failure | Answers |
|---|---|---|---|---|
| G0 | 0.850 [0.739, 0.919] (n=60) | 0.150 [0.081, 0.261] (n=60) | 0.000 [0.000, 0.060] (n=60) | 60 |
| G1 | 0.850 [0.739, 0.919] (n=60) | 0.150 [0.081, 0.261] (n=60) | 0.000 [0.000, 0.060] (n=60) | 60 |
| G2 | 0.950 [0.863, 0.983] (n=60) | 0.050 [0.017, 0.137] (n=60) | 0.000 [0.000, 0.060] (n=60) | 60 |

## Checker bake-off (RQ3; scored against the deterministic truth)

| Checker | Supports P | Supports R | Contradiction recall | Agreement | Kappa | Pairs |
|---|---|---|---|---|---|---|
| C1 | 0.680 [0.657, 0.703] (n=1617) | 1.000 [0.997, 1.000] (n=1100) | 0.000 [0.000, 0.025] (n=148) | 0.684 [0.661, 0.706] (n=1635) | 0.048 | 1635 |
| C2 | 1.000 [0.997, 1.000] (n=1100) | 1.000 [0.997, 1.000] (n=1100) | 1.000 [0.975, 1.000] (n=148) | 1.000 [0.998, 1.000] (n=1635) | 1.0 | 1635 |
| C3 | 0.735 [0.712, 0.757] (n=1497) | 1.000 [0.997, 1.000] (n=1100) | 0.277 [0.211, 0.354] (n=148) | 0.721 [0.699, 0.742] (n=1635) | 0.251 | 1635 |

## Probes (RQ4; applied to saved Stratum A outputs)

Swap probe: 2 answers, 10 planted pairs (decider-verified label changes). Over-citation probe: 360 answers padded.

| Checker | Swap detection | Precision before padding | After | Cost (delta) |
|---|---|---|---|---|
| C1 | 0.400 [0.168, 0.687] (n=10) | 0.997 | 0.658 | 0.339 |
| C2 | 1.000 [0.722, 1.000] (n=10) | 0.610 | 0.374 | 0.236 |
| C3 | 0.400 [0.168, 0.687] (n=10) | 0.928 | 0.574 | 0.355 |

## Cost

- Generation: 276488 tokens over 874.4 s; verified claims 513; generation tokens per verified claim 539.0; combined (generation + C3) tokens per verified claim 849.5.
- C1: 0 tokens over 1635 pairs (0.00 per pair, 0.00 per verified pair), latency 0.0 s, parse failures 0.
- C2: 0 tokens over 1635 pairs (0.00 per pair, 0.00 per verified pair), latency 0.0 s, parse failures 0.
- C3: 159319 tokens over 1635 pairs (97.44 per pair, 144.84 per verified pair), latency 859.3 s, parse failures 0.
