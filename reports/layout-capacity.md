# T020/A001 — Actual-layout displacement capacity (offline)

**Result:** source selection materially changes the answer. At 224 and one full context, modeled host margin ranges from **−0.422 GiB** (smallest) to **+4.452 GiB** (largest); seed-42 random gives **+1.082 GiB**. At eight contexts the same range is **−2.334 to +2.537 GiB**, with random **−0.838 GiB**. All 222 selections fit these modeled budgets; all 244 and 444 selections miss. These are arithmetic bounds for size-based equal-slot selection, not routing, latency, accuracy or deployment claims. Selecting the largest blobs maximizes bytes displaced per layer but may select the wrong experts for workload or quality; smallest and random are counterexamples, not workload forecasts.

## Accounting and reproducibility

Use the complete [T014 v8 layout](../.scratch/T014/experts.layout): all 40 × 384 unique `e` rows, actual last-field blob lengths including scales, validated against the declared section total. No blob is downloaded or decoded here. Source lengths are **7,417,344–10,182,144 B**, total **119,592,714,240 B**. T005/T018 used **7,741,440 B** per expert, or **118,908,518,400 B** overall. The actual total is **684,195,840 B (0.637 GiB) larger**. Keep T005's estimated non-routed CUDA residual unchanged at **11.3578125 GiB**: actual replacement therefore increases the whole pack by exactly that delta. Do not subtract it again from the residual or treat the nominal 122.1 GiB as an unchanged actual total. The latter alternative is a different trunk assumption, not a free saving.

Reproduce [T005](capacity.md#placement-and-bytes) and [T018](stq-mix.md) with two disjoint 20-layer TT ranges, equal integer slots per layer, 256-byte TT alignment and exclusive source removal; one and eight requests each have a full 262,144-token FP8 context. Host, CUDA and TT fixed charges, post-init availability, KV/index slopes and safety floors are unchanged. The old-size columns reproduce all four T018 tier endpoints to 0.001 GiB. Digits specify gate/up/down BFP2_B or BFP4_B; 224 is representative of any one-4 tier in size only. TT payloads include tile exponents, not extra allocation padding. Margins are above the original safety floors; negative means shortfall. Slack on CUDA is after whole-expert packing and is not a reserve for unmodeled memory.

Largest and smallest use source size within each layer, ties by expert ID. Random uses Python `random.Random(42)`, shuffling expert IDs sequentially layer by layer; selections are nested for different slot counts. After removing TT selections, CUDA-first scans remaining experts in ascending `(layer, expert)` order, fitting each whole blob if it fits and skipping otherwise; all others count against host, even on a miss. This deterministic rule is one feasible byte allocation, not an optimal CUDA/host assignment nor a routing policy. At fixed slots largest/smallest give the exact displacement extrema per layer; host margins can vary slightly with CUDA packing. The model conserves all actual source bytes and counts TT target bytes separately.

Run from repo root: `python -B scripts/layout_capacity.py > .scratch/T020/results.md`. The script checks layout completeness and totals, byte conservation, and T018 baseline endpoints. A repeat was byte-identical (`cmp`). Table and SHA-256 below are generated from the layout; GiB is 2³⁰ bytes.

## Results and sensitivity

Layout SHA256: 8104f13dbdfbaed710bb4e5b9cfe2079c22f56a354bfaea39aad3ccde826c471
Rows: 15360 bytes: 119592714240 min/max: 7417344 10182144
Old routed: 118908518400 delta: 684195840 dense GiB: 11.3578125

| Tier | slots/layer | mean old 1/8 GiB | Selection | Displaced bytes | Host margin 1/8 GiB | CUDA slack 1/8 MiB | TT slack MiB/card |
|---|---:|---:|---|---:|---:|---:|---:|
| 222 | 145 | +10.532 / +8.621 | largest | 48,517,570,560 | +13.262 / +11.349 | 6.269 / 5.692 | 129.440 |
| 222 | 145 | +10.532 / +8.621 | smallest | 43,020,595,200 | +8.145 / +6.232 | 4.257 / 3.187 | 129.440 |
| 222 | 145 | +10.532 / +8.621 | random | 45,135,667,200 | +10.114 / +8.205 | 4.582 / 0.294 | 129.440 |
| 224 | 114 | +1.592 / -0.319 | largest | 39,053,537,280 | +4.452 / +2.537 | 3.014 / 3.801 | 256.003 |
| 224 | 114 | +1.592 / -0.319 | smallest | 33,823,088,640 | -0.422 / -2.334 | 5.910 / 3.605 | 256.003 |
| 224 | 114 | +1.592 / -0.319 | random | 35,432,755,200 | +1.082 / -0.838 | 0.017 / 6.404 | 256.003 |
| 244 | 94 | -4.176 / -6.087 | largest | 32,773,509,120 | -1.399 / -3.308 | 4.942 / 0.019 | 312.253 |
| 244 | 94 | -4.176 / -6.087 | smallest | 27,889,213,440 | -5.947 / -7.859 | 3.546 / 1.459 | 312.253 |
| 244 | 94 | -4.176 / -6.087 | random | 29,242,859,520 | -4.687 / -6.601 | 4.545 / 5.131 | 312.253 |
| 444 | 80 | -8.214 / -10.124 | largest | 28,286,914,560 | -5.578 / -7.491 | 5.288 / 4.583 | 340.378 |
| 444 | 80 | -8.214 / -10.124 | smallest | 23,735,500,800 | -9.818 / -11.732 | 6.892 / 6.514 | 340.378 |
| 444 | 80 | -8.214 / -10.124 | random | 24,882,339,840 | -8.744 / -10.658 | 0.417 / 0.076 | 340.378 |

Sensitivity: +1 GiB CUDA trunk, or +5% TT padding; random seed 42.
| Tier | Contexts | base slots/margin GiB | trunk +1 slots/margin | padding 5% slots/margin |
|---|---:|---:|---:|---:|
| 222 | 1 | 145 / +10.114 | 145 / +9.116 | 138 / +8.074 |
| 222 | 8 | 145 / +8.205 | 145 / +7.200 | 138 / +6.160 |
| 224 | 1 | 114 / +1.082 | 114 / +0.078 | 109 / -0.364 |
| 224 | 8 | 114 / -0.838 | 114 / -1.833 | 109 / -2.274 |
| 244 | 1 | 94 / -4.687 | 94 / -5.686 | 90 / -5.849 |
| 244 | 8 | 94 / -6.601 | 94 / -7.599 | 90 / -7.765 |
| 444 | 1 | 80 / -8.744 | 80 / -9.747 | 77 / -9.609 |
| 444 | 8 | 80 / -10.658 | 80 / -11.660 | 77 / -11.524 |

The +1 GiB trunk test adds CUDA-resident non-routed bytes without changing source totals; 5% padding increases each TT allocation before 256 B rounding and reselects at the reduced slot count. The tests are separate, not combined. They illustrate uncertainty, not measured allocation overhead. Source copies retained elsewhere, initialization/prefill peaks, fragmentation, layer/shard alignment, staging and runtime overhead could further erode margins. Neither largest-first capacity nor a positive margin establishes executable BFP2/mixed kernels, sufficient bandwidth, or model quality. Actual routing may force a selection with lower displacement; no routing or quality assumptions were made. See [T014 integrity](stq-fetch.md#source-addressing-and-integrity), [T018 limitations](stq-mix.md), and [T005 limits](capacity.md#checks-sensitivities-and-limits).
