# T202 — Two whole IQ1_S layers on one P150a

**Fits by payload, defer serial execution.** Two complete BFP8_B layers occupy **26.895 GiB**. Even serving just historical non-GPU groups, no pair fits more than **19.4%** of active visits through the old file finish at [T105](expert-bfp8-device.md) staged median charges. And even removing both original RAM slabs entirely would displace under 2.9 GiB, below [T195](ista-budget-device.md)'s observed 4.068 GiB mean stock PSS reduction. These are different memory measures, not a measured TT comparison.

## Independent screen

[Script](../scripts/ista_layer_homes.py) · [aggregate ranges and reference](../.scratch/T202/aggregate.json). `umask 077; ulimit -c 0; ulimit -v 2300000; nice -n 10 python3 -IBS scripts/ista_layer_homes.py > .scratch/T202/aggregate.json`. Single CPU, no weight or device access. Strict [T099](../probes/ista_shadow/analyze.py) shadow checks, including preview vs observed refill tags and layer bytes, and [T073](../probes/ista_trace_v2/decode.py) v2 checks, both reconciled to chronological request counters. Score every verification visit on request two, including rejected speculation. No prompt replay or selection by duration, wait, frequency or validation outcomes. This is not an enlargement of the failed [T196](ista-bank-coverage.md) singleton bank.

Use all 120 unordered pairs of the 16 pure 19/19 layers in the hash-checked [T049 layout](ista-placement.md). Fixed example **0 + 4**, the first two T090 anchor layers. All = send every distinct routed group there, even stock GPU hits. Non-GPU = keep observed main calls, send RAM + pending/ready refills. Both store all 384 experts/layer. Main identity changes are unmodeled: a useful non-GPU implementation would need fixed homes or an independently valid replacement policy. No assumed savings from releasing main slots.

## Example 0 + 4

T099: 623 windows × 2 layers = 1,246 visits. Historical groups **10,473 main + 11,695 RAM + 1,040 refill**. Positive `wait_one` on 603 visits, **1.109 of 9.628 s** across the whole request (11.52%). T073: 1,440 × 2 = 2,880 visits, **27,916 main + 27,916 RAM + 2,485 refill**; 1,427 positive, **2.832 of 20.446 s** (13.85%). Wait is the same in both modes. It is a nested host interval, not an additive budget or recoverable time.

|Trace / mode|Groups|Row assignments|Groups per visit mean / p50 / p95 / max|>2 groups|
|---|---:|---:|---:|---:|
|T099 all|23,208|28,524|18.63 / 17 / 33 / 44|100%|
|T099 non-GPU|12,735|14,550|10.22 / 10 / 19 / 29|98.72%|
|T073 all|58,317|70,356|20.25 / 19 / 33 / 44|100%|
|T073 non-GPU|30,401|34,308|10.56 / 10 / 19 / 31|98.54%|

Every example visit is active. From recorded `lookup_end`, D = through initial CPU drain, F = through `file_done`, inclusive of D. Sum T105 isolated staged p50 per group rounded up by rows to 1/2/4/8: **390.623 / 392.784 / 397.563 / 407.903 µs**. One serial card, no queue backlog, no credit for parallel experts. Service = no overlap. Fit = fraction of active visits where service fits that visit's historical interval. Excess = sum of positive per-visit overruns assuming full overlap to D or F, never banking slack. The p95 sensitivity charges 408.673 / 398.764 / 406.444 / 418.314 µs on every group, not a decode percentile.

|Trace / mode|Service s|Old D / F s|Fit D / F %|Excess D / F s|p95 service / F excess s|
|---|---:|---:|---:|---:|---:|
|T099 all|9.080|1.703 / 2.953|0 / 3.21|7.377 / 6.175|9.454 / 6.541|
|T099 non-GPU|4.979|1.703 / 2.953|0.32 / 15.17|3.279 / 2.287|5.193 / 2.474|
|T073 all|22.811|3.703 / 6.838|0 / 1.74|19.108 / 16.048|23.758 / 16.983|
|T073 non-GPU|11.885|3.703 / 6.838|0.17 / 13.92|8.185 / 5.614|12.397 / 6.063|

## All pairs, marginal min–max

Ranges need not describe the same pair. Historical explicit wait spans 0.237–1.331 s T099 and 0.460–3.855 s T073. Non-GPU dispatch is active on 97.67–100% / 97.50–100% of visits; means below include zeros.

|Trace / mode|Groups per visit mean|p50 service s|Fit D %|Fit F %|F excess s|
|---|---:|---:|---:|---:|---:|
|T099 all|14.93–19.51|7.29–9.51|0|0.24–4.25|5.70–6.74|
|T099 non-GPU|4.82–11.14|2.35–5.43|0–0.40|5.58–19.28|1.32–2.41|
|T073 all|15.88–20.98|17.94–23.63|0|0–3.19|14.88–17.22|
|T073 non-GPU|4.40–11.62|4.95–13.08|0–0.21|4.77–19.38|3.04–5.83|

## Memory comparison and limits

`768 × 37,601,280 = 28,877,783,040 B`, leaving 3,329,625,088 B under [T101](ista-precision-capacity.md)'s 32,207,408,128 B/card allowance, slightly stricter than 30 GiB. No allocator, workspace or multi-expert binding proof. At h original RAM homes/layer, occupied IQ payload = `2 × h × 6,912,000 B`. [T141](ista-plan-caps.md) gross padded span ceiling = `2 × roundUp2MiB((h+1) × 6,912,000)` if even the spare goes; subtract 16 MiB to retain one padded spare per layer. No regrowth, fallback copy or retained weight cache assumed.

|Stock h|Occupied GiB|Keep spare GiB|Entire slabs GiB|
|---|---:|---:|---:|
|222 / 223 (T099 / T073)|2.858 / 2.871|2.855 / 2.871|2.871 / 2.887|
|217 / 220 (T195 larger)|2.794 / 2.832|2.793 / 2.832|2.809 / 2.848|
|204 (T195 smaller)|2.626|2.625|2.641|

Filtering without allocator changes frees **zero**. Even T195's smaller paired PSS difference was 3.649 GiB; compare new service PSS, pinned host resources and speed at matched pressure, not slot math. The old overlap includes the CPU and file work a new policy would change. T105 measured one resident expert with synthetic activations, not alternating among 768 weights, real CUDA handoff, contention, prefill, accuracy or route feedback. Revisit only with measured grouped service and host-memory accounting. Neither historical excess nor wait estimates decode slowdown or acceleration.
