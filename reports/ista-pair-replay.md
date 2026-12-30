# T132/A001 — held-out weighted pair screen (A03/B09)

**A pair trial needs a multi-pair path to address the busy visits.** At 180 cold homes, pairing only visits with exactly two TT groups cuts the historical file-deadline excess by just 8.6% / 7.3% at a hypothetical 700 µs per pair (T099 / T073). Pairing adjacent groups repeatedly reaches 25.5% / 25.4% at that charge. These are sensitivities, not expected latency changes. No merged pair has been timed. The stock join cannot consume this result.

## Replay contract

[Script](../scripts/ista_pair_replay.py) → [private aggregates](../.scratch/T132/aggregate.json). From root:

```bash
nice -n 10 taskset -c 2 bash -c 'umask 077; ulimit -v 3000000 -c 0; mkdir -p .scratch/T132; python3 -IBS scripts/ista_pair_replay.py > .scratch/T132/aggregate.json'
```

Reused [T103 observations](../scripts/ista_exclusive.py): strict [T099 shadow](../probes/ista_shadow/analyze.py) and [T073 v2](../probes/ista_trace_v2/decode.py) validation and server reconciliation, separately. Rank within layer by first-request distinct group frequency, seed 75 shuffled ties. Fixed six anchor layers, three per card; coldest k TT-exclusive regardless of old tier, hottest 31 main, remainder RAM. k=180/227 requires 20,304,691,200 / 25,606,471,680 B BFP8_B weights **per card** under 32,207,408,128 B [budget](ista-precision-capacity.md). Held-out second request only: 3,738 / 8,640 scope visits, respectively by capture. No reranking, waiting for more groups, model reads or export of per-visit data. [T105](expert-bfp8-device.md) serial p50 and p95 counts, service, fits and overruns reproduced exactly from its stored row-bucket charges. Stock allocations unchanged.

## Structural opportunity, not certified dispatch

Within one layer visit retain lookup order among TT groups. Pair consecutive selected groups, leave an odd final group serial. With n selected, `n(n−1)/2` possible unordered choices share experts; **only floor(n/2)** non-reusing pairs. Same generation, resident compatibility, weights, row masks, downstream support and readiness still need runtime checks. No cross-visit reuse.

|Trace/k|Active visits / groups|Exactly 2 / >2 visits|Choices → scheduled pairs|Serial leftovers|Waves serial → paired|Stage MB serial → paired|
|---|---:|---:|---:|---:|---:|---:|
|T099/180|2,411 / 5,171|613 / 680|5,831 → 1,805|1,561|25,855 → 24,050|847 → 699|
|T073/180|5,464 / 12,633|1,344 / 1,831|15,441 → 4,585|3,463|63,165 → 58,580|2,070 → 1,694|
|T099/227|2,997 / 8,928|744 / 1,339|16,627 → 3,605|1,718|44,640 → 41,035|1,463 → 1,167|
|T073/227|7,148 / 23,284|1,581 / 3,673|46,888 → 9,586|4,112|116,420 → 106,834|3,815 → 3,030|

Charge [T122](pair-merge.md): **nine** waves per pair, not eight, one 81,920 B BF16 write plus one **163,840 B FP32** partial read; five waves and 163,840 B total per singleton. Thus one fewer wave and one fewer padded input per pair, **no return-byte reduction**. Shared host input is not multicast. Merge adds 327,680 B logical device DRAM traffic per pair plus 7,040 B logical argument words outside staged payload. No timing scaling from waves or bytes.

## What survives the trace

[Record](../probes/ista_trace_v2/ista_trace.hpp#L128) retains lookup order and counts, not CSR token indices, slot vectors or weights. T099 adds [cache metadata](../probes/ista_shadow/ista_shadow.hpp), not router detail. [Basalt construction](../.scratch/T003/basalt/src/models/deepseek41/ops_kernels_routed.cpp#L43) scans token then slot in order of first appearance; [lookup](../.scratch/T003/basalt/src/core/expert_tier_lookup.cpp#L148) preserves that order. Conditional on six distinct picks per token (not independently verifiable from marginals), the first six groups are token zero in slot order; later first appearances are nondecreasing in token index. Full-width groups cover every row.

Count-only overlap of a,b rows lies in `[max(0,a+b−T), min(a,b)]`. Tighten conservatively: zero-based group i starts no earlier than `floor(i/6)`. The first s tokens must introduce a prefix long enough that `Σ min(count,s) ≥ 6s` and containing every group with count > T−s. Enumerate masks of the given size consistent with those first-row limits; retain ordered pair starts and bound intersections. Other groups' simultaneous capacity constraints are relaxed, so endpoints can be loose or not jointly attainable. Verified containment on 640 synthetic windows. Identity and partial ranges are separate outer bounds, not a partition at their respective endpoints.

|Trace/k|Forced shared / forced disjoint / unresolved pairs|Identical possible range|Partial possible range|Both masks fixed by individual domains|Repeated rows / paired assignments|
|---|---:|---:|---:|---:|---:|
|T099/180|609 / 617 / 579|390–808|206–798|843|649–1,249 / 4,395|
|T073/180|1,246 / 1,621 / 1,718|858–2,080|367–2,106|1,899|1,309–3,079 / 10,995|
|T099/227|1,388 / 934 / 1,283|917–1,891|447–1,754|1,663|1,487–2,823 / 8,794|
|T073/227|3,107 / 2,587 / 3,892|2,043–4,917|1,003–4,956|3,832|3,233–7,291 / 23,407|

Repeated rows sum intersections **within scheduled pairs**, not distinct tokens across pairs. Each saves 20,480 useful FP32 gather bytes; disjoint pairs save none. Any two masks fit M8 by original token position. Neither mask certainty nor overlap establishes correct reduction order: [window join](../.scratch/T003/basalt/src/models/deepseek41/ops.cu#L40) accumulates weighted terms in slot order then adds shared output once. Later slots, adjacency, exact FP32 weights and numeric admissibility generally cannot be reconstructed. Multiple partials may include the same token. Even a disjoint pair changes where multiplication rounds; contraction and regrouping require separate checks. No bitwise six-way eligibility certified. Preserve unweighted slots if exact semantics required.

## Trial threshold

Serialize from historical lookup end. F is original file_done minus lookup end; excess `Σ max(0,service−F)` over active visits, no carry-over. Leftovers use T105 staged median rounded up by group rows to 1/2/4/8. Pair charge is an independent **all-in** constant including gather, dispatch, nine waves, weighted merge, sync, transfers, validation and unpack; not extrapolated from serial. D (drain) and sensitivities in JSON.

|Trace/k|F fits serial → 700 µs paired|Excess seconds serial / exact-two-only at 700 / repeated at 700 / repeated at 800|Max µs/pair for ≥25% less excess, repeated|
|---|---:|---:|---:|
|T099/180|1,896 → 1,956|0.149 / 0.136 / 0.111 / 0.158|701.801|
|T073/180|3,933 → 4,099|0.494 / 0.458 / 0.368 / 0.523|701.574|
|T099/227|1,822 → 1,961|0.557 / 0.534 / 0.419 / 0.589|699.368|
|T073/227|3,352 → 3,660|2.066 / 1.996 / 1.603 / 2.168|689.697|

Proposed future trial gate: require a safe partial join and repeat support first. Target **≤700 µs staged median at 180**, **≤689 µs for both placements**, across identical, partial and disjoint fixtures, with matched serial controls, tail checks and full-join fidelity. This rounds down the tighter binary-searched 25% screen per scope, a chosen hurdle not a measured percentile. At 800 µs all four excess sums worsen. Original intervals can change when moving work; queue contention, CUDA integration, cache feedback, fallback and prefill are not modeled. No hardware authorization or prediction.
