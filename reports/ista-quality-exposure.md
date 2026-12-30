# T148 — What could a small official FP4 subset touch?

**Benchmark a native GPU or reference implementation before treating these as TT offloads.** The hottest 64 training pairs reach **7.73% / 6.62%** of held-out routed assignments (T099 / T073), touching **57.10% / 52.25%** of layer visits. Almost all already ran on main GPU. With unchanged token counts, keeping the modeled speed loss at 3% for that fixed set permits **53.0 / 51.4 µs incremental per group**. At a hypothetical 330 µs fully additional TT service the same subset costs **16.16% / 16.57%**, or **7.37% / 8.87%** with a speculative overlap allowance. This is exposure, not evidence that substitutions improve answers.

## Experiment

[Script](../scripts/ista_quality_exposure.py) · [aggregate results](../.scratch/T148/aggregate.json). `umask 077; nice -n 10 python3 -IB scripts/ista_quality_exposure.py > .scratch/T148/aggregate.json`. Offline only. [T144 reader](../scripts/ista_static_frontier.py) validates [shadow](../probes/ista_shadow/analyze.py) and [v2](../probes/ista_trace_v2/decode.py), chronological server counters and terminal splits. No weight inputs. T099 665→623 verification windows; T073 1,998→1,440. Same-process histories, not independent replicates.

Rank layer/expert pairs globally by **first-request routed row assignments** descending (lexicographic ties); cap at 64 for a small source footprint. Count all owners equally. No admission by current tier, wait, routing outcome or request-two timing. Each scenario picks the longest prefix within its first-request budget and freezes it before replay. This maximizes training assignments at fixed K, not an optimal cost-aware knapsack. Mappings are separately trained per capture; a real comparison must freeze one mapping for all arms, prompts, decode and fallback. No RAM release required or assumed.

- One group = distinct expert in a layer visit; rows = sum of group multiplicities, **six assignments per verified row per layer**. Visit coverage counts a visit once even with several replacements. Includes rejected speculative work, not prefill. No router coefficients or row identities: these are not mixture-weight shares, distinct token coverage or accepted-token coverage.
- D = server `predicted_ms` (train→test 36.7367→36.5574 s, 89.4126→78.7860 s). Fixed generated length, modeled throughput loss = `A/(D+A)` for added time A. At fraction b, training allowance = `D × b/(1−b)`. Training limits are not enforced retrospectively on test. Checks cover monotone costs, longest feasible prefixes, tier counts and distinct active visits.
- **Serial** charges 330 µs/group staged TT as in [T144](ista-static-frontier.md), no credit for displaced work. **Half** charges `max(0,330 µs × groups − 0.5 × (drained−lookup_end))` once per visit, no pooling slack, file waits or dual-card multiplier. Requires timely inputs, launch parallelism and unchanged host work; not guaranteed independent slack, especially for GPU jobs. **GPU25/50** charge hypothetical **net incremental** 25/50 µs per selected group including any staging, dispatch and displaced baseline work. Not total kernel latency or measured CUDA costs; same delta even on rare non-main routes.

## Train-selected speed bands → held-out exposure

Each cell = **K · assignments % · visits % · modeled loss %**. The same cap of 64 binds several GPU cases. Not selecting on held-out results.

|Trace / price|1%|3%|5%|10%|
|---|---|---|---|---|
|T099 Serial|1 · 0.23 · 1.79 · 0.40|5 · 1.05 · 9.19 · 2.03|10 · 1.91 · 15.00 · 3.84|23 · 3.43 · 28.82 · 7.28|
|Half|7 · 1.33 · 11.85 · 0.63|15 · 2.51 · 20.33 · 1.81|29 · 4.30 · 36.04 · 3.21|60 · 7.28 · 56.52 · 6.56|
|GPU25|29 · 4.30 · 36.04 · 0.75|64 · 7.73 · 57.10 · 1.44|same|same|
|GPU50|13 · 2.15 · 17.81 · 0.70|48 · 6.30 · 50.00 · 2.30|64 · 7.73 · 57.10 · 2.84|same|
|T073 Serial|1 · 0.18 · 1.92 · 0.46|4 · 0.55 · 5.57 · 1.50|8 · 1.19 · 12.88 · 3.18|18 · 2.86 · 24.04 · 7.06|
|Half|2 · 0.27 · 3.07 · 0.32|9 · 1.42 · 13.45 · 1.36|16 · 2.64 · 22.08 · 2.73|37 · 4.60 · 40.89 · 5.20|
|GPU25|22 · 3.12 · 27.78 · 0.64|64 · 6.62 · 52.25 · 1.48|same|same|
|GPU50|10 · 1.66 · 14.03 · 0.64|38 · 4.66 · 40.97 · 1.98|64 · 6.62 · 52.25 · 2.92|same|

## Fixed 64 audit

Counts **groups / assignments / distinct visits**; owner visit counts may overlap. All smaller prefixes are subsets. Every T099 selection and every T073 serial selection served only historical GPU groups.

|Historical owner|T099 all|T099 selected|T073 all|T073 selected|
|---|---:|---:|---:|---:|
|Main|250995 / 393665 / 24903|21348 / 44105 / 14230|654706 / 1013398 / 57590|47277 / 93031 / 30014|
|RAM|141882 / 169272 / 24498|0 / 0 / 0|323227 / 378088 / 56541|138 / 184 / 137|
|Refill ready + pending|7015 / 7543 / 5365|0 / 0 / 0|14753 / 15634 / 11128|0 / 0 / 0|
|Union|399892 / 570480 / 24920|21348 / 44105 / 14230|992686 / 1407120 / 57600|47415 / 93215 / 30098|

[Official FP4](fp4-direct.md) requires **18,800,640 B × K** including E8M0 scales (4.25 bpw): 17.93 MiB for one, 71.72 for four, 286.88 for 16, **1,147.5 MiB for 64**. At 64, alternative BFP4_B / BFP8_B resident weights need 1,215 / 2,295 MiB respectively, excluding scratch, containers and allocator overhead. Source bytes are payload required, not authorization or evidence of availability. The [single fixture](fp4-expert.md) cannot validate precision across this set.

At 64 the 1/3/5/10% per-group incremental limits are **17.3/53.0/90.1/190.3 µs** (T099) and **16.8/51.4/87.5/184.6 µs** (T073). Even allowing the entire historical `lookup_end→file_done` interval, 330 µs serial work exceeds it on 4,418 / 11,124 active visits, 1.234 / 4.065 s summed positive excess. Not an added-time estimate. [T105 staged BFP8_B](expert-bfp8-device.md) medians by rows rounded up to 1/2/4/8 imply 18.69% / 19.14% no-overlap loss on this set, a different fixture, not an FP4 benchmark.

**Next gate:** a fixed four-pair pilot needs 71.72 MiB source and touches 0.85% / 0.55% of assignments at modeled serial losses 1.65% / 1.50%. For wider coverage first measure actual GPU delta and paired task quality against unchanged stock, official FP4 and direct conversion controls per [T147](architecture-decision-t147.md). Re-measure prompt speed, accepted tokens/s, routing drift and tails. No claim of throughput, quality or stable GPU residency from frozen routes.
