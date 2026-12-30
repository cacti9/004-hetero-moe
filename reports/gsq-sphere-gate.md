# T345 — isotropic-direction mixture for matched gate/up pages

## Design

Using the T340 real-tile workflow and T156's pinned T155 validation and T097 capture loader, we evaluated the same matched native pages and routed input rows for all methods, not independently sampled contexts. For each of three matched experts and each gate (`w1`) and up (`w3`) matrix, the eight new zero-based (K,N) page pairs are `(9+20j, 4+9j)`, `j=0..7`: 48 32×32 pages per width. Each expert's chronologically last three matched GPU-routed rows were held out; the preceding fit row counts were 7, 5 and 4. The same rows and pages are used for 2- and 4-bit results. This is a small, fixed, observational split, not an independent workload or end-to-end routed output evaluation.

The baseline is T170 native per-group weight-MSE encoding and roundtrip. GSQ uses the fit second moment H; sphere-GSQ uses `0.5 H + 0.5 tr(H)/32 I`. Both use the same T170 220-step Adam/Gumbel procedure, seed 170, identical noise sequence per fit and no tuning. For each objective the best hard native page is selected over all 220 iterations **and the step-zero MSE page**. H is normalized by its mean diagonal before fitting; this common positive scaling preserves the objective and mixture proportions. Fit and held-out SSE below are unnormalized sums of squared projected errors; weight SSE is summed squared page error. Wins are strict per-page SSE comparisons; ties use exact equality.

The mixture is exact: for error matrix D and isotropic direction u of length ||x||, `E[u uᵀ | x] = ||x||² I/32`. Thus replacing x independently half the time gives `E[xxᵀ]/2 + tr(E[xxᵀ]) I/64`, and projected SSE is `tr(Dᵀ H_mix D)`. The runner independently checks the trace expression against the direct original-plus-isotropic second-moment formula before accessing data. No stochastic sphere approximation is used.

## Pooled results

| bits | metric | weight MSE | GSQ(H) | sphere-GSQ |
|---|---|---:|---:|---:|
| 2 | fit SSE | 5.80564838 | 0.42200602 | 1.71953174 |
| 2 | later SSE | 3.50539072 | 2.68585763 | 2.37144031 |
| 2 | weight SSE | 4.75050354 | 6.72877502 | 5.03334045 |
| 4 | fit SSE | 0.13042498 | 0.04327387 | 0.07766386 |
| 4 | later SSE | 0.07817365 | 0.10241512 | 0.06702806 |
| 4 | weight SSE | 0.11309814 | 0.21925354 | 0.11637878 |

Strict page comparisons, shown as wins/ties/losses for the first method (48 pages each):

| bits | metric | GSQ vs MSE | sphere vs MSE | sphere vs GSQ |
|---|---|---|---|---|
| 2 | fit | 48/0/0 | 48/0/0 | 0/0/48 |
| 2 | later | 38/0/10 | 46/0/2 | 36/0/12 |
| 2 | weight | 0/0/48 | 0/0/48 | 48/0/0 |
| 4 | fit | 48/0/0 | 48/0/0 | 0/0/48 |
| 4 | later | 18/0/30 | 35/0/13 | 43/0/5 |
| 4 | weight | 0/0/48 | 0/11/37 | 48/0/0 |

## Tradeoff

At 2 bits, pure GSQ cuts pooled fit SSE by 92.73% and later SSE by 23.38% versus weight MSE, but increases weight SSE by 41.64%. The mixture sacrifices fit improvement (70.38% below baseline), improves later SSE by 32.35%, and raises weight SSE by only 5.95%. At 4 bits, pure GSQ reduces fit SSE by 66.82% but increases later SSE by 31.01% and weight SSE by 93.86%. The mixture reduces fit SSE by 40.45%, later SSE by 14.26%, and increases weight SSE by 2.90%. These are pooled ratios, not averages of page percentages. The sphere mixture is a useful regularization tradeoff on this fixed sample; it does not guarantee individual-page or future-context wins.

Reproduce offline with `nice -n 10 taskset -c 0,1 python probes/gsq_sphere_gate/run.py` in an environment with the authorized local fixtures. `probes/gsq_sphere_gate/run.py` contains the checks and experiment; `.scratch/T345/aggregates.json` contains only pooled aggregates and split counts. No raw identifiers or arrays are output.
