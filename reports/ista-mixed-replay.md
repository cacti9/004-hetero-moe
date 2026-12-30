# T165 — Direct CPU plan replay for paired GPU visits

**All 406,470 nonempty compact plans passed CPU round-trip and scatter checks.** No clustering or missing-shape extrapolation: generate plans for every affected T162 visit at both K values. This preserves group sizes and format pairs, **not original token assignments, numerical outputs, CUDA behavior or timing**. T154's four-group buffers are insufficient: up to 29 groups, 48 entries, destination index 47 and 700 active plan bytes were observed.

[Generator](../scripts/ista_mixed_replay.py) · [aggregate counters](../.scratch/T165/aggregate.json). `umask 077; ulimit -v 2700000; nice -n 10 python3 -IB scripts/ista_mixed_replay.py > .scratch/T165/aggregate.json` (~19 s single process). No raw plans, IDs or events written; no model, engine, runtime or device work. [T148 readers](../scripts/ista_quality_exposure.py) revalidate both traces, chronological server counters and layout metadata. [T151](ista-frozen-exposure.md) global T099-first assignment ranking, lexicographic ties, prefixes 16 and 32 frozen before both second requests. Selected visits, groups and row counts match [T162](ista-mixed-shapes.md) on all six cells. K values overlap; do not pool as independent observations.

## What is paired

Use every verification visit containing a selected pair, including rejected speculative work. Preserve width, observed group sequence, every multiplicity and tier, and v5 gate+up/down types (19/19, 19/16, 16/16, 19/22, 19/17, 19/29 across these plans). Allocate **synthetic** token/slot positions for all groups, including CPU: walk a width × 6 rectangle slot-first, tokenize position j as `j % width`, slot `j // width`, flatten `6*token+slot`. Sort within each group by destination. Validate full bijection, no repeated token inside a group, length ≤width. This is one feasible incidence pattern, not recovered route co-occurrence or first-appearance order.

|Arm|Nonempty GPU buckets in order|Purpose|
|---|---|---|
|Old|Observed main, one IQ bucket|Historical main share; CPU outputs untouched|
|Resident|Observed main plus selected RAM, one IQ bucket|Hold GPU membership constant for format comparison|
|Split|Unselected main IQ, then selected IQ|Same resident IQ data, split dispatch|
|Mixed|Unselected main IQ, then selected 39/39|Same split, MXFP4 substitution|

Old equals resident except where selected RAM enters the GPU set. No selected refill cases. The additional resident arm prevents confusing GPU work added with precision cost. On a future authorized run, pair `split−resident` and `mixed−split` within the **same visit, locality and trial**; add `resident−old` separately to account for added GPU work. Old may legitimately have no launch (two training K32 cases). None of these deltas measures CPU savings, synchronization or net throughput. Omit empty buckets; never assume two calls or one split per substitution.

**CPU checks.** Mirror the [compact window layout](../.scratch/T003/basalt/src/models/deepseek41/ops_kernels_routed.cpp#L100) in little-endian bytes: ng synthetic 64-bit addresses, ng+1 local starts, ng, ne global destinations and ne tokens. Length `4*(3ng+2+2ne)`. Use nonzero high pointer halves, disjoint IQ/MX symbolic banks and 32 MiB ordinal strides; never dereference. A separate uint32 reader verifies types, address halves, active extent, count, start monotonicity, local multiplicities and global destinations. Scatter identity/token/format tags; unchanged rows must agree, replacements differ only in format, uncovered rows remain sentinel. Reject double writes. Negative tests corrupt pointer high word, start, count, destination, token and prefilled output. No floating-point arithmetic or kernel ABI invocation tested.

## Workload and capacity

RAM = selected groups / assignments added versus Old; entries = resident assignment count including all unselected main; calls are per arm (split and mixed equal). Last column counts **Old** uploads larger than T154's 512 B slot.

|History K|Visits|RAM|Entries|Old / split calls|Old >512 B|
|---|---:|---:|---:|---:|---:|
|Train 16|6400|0 / 0|102961|6400 / 12795|56|
|Train 32|11920|48 / 79|190193|11918 / 23824|123|
|T099 16|5227|0 / 0|96489|5227 / 10452|127|
|T099 32|9807|0 / 0|176826|9807 / 19610|245|
|T073 16|12183|24 / 31|236995|12183 / 24366|435|
|T073 32|22218|62 / 81|424658|22218 / 44434|837|

**Provisional future fixture budget**, not allocation admission. For a single-stream, window-only runner with exact per-call ng/ne, reserve two 1,024 B slots (48 groups/48 entries theoretical 968 B each), FP32 8×5120 input 163,840 B, Q8_1 input 46,080 B, FP32 output 48×5120 = 983,040 B and [scratch](../.scratch/T003/basalt/src/kernels/cuda/iq_kernels.cu#L354) 1,451,520 B at cap 48. Do not cap scatter by local ne. Need distinct legal synthetic blobs, not pointer tags. Compact reusable weights sized by maximum simultaneous groups per format across replay: 29 × 19/19, 29 × 19/16, 25 × 16/16, 29 × 19/22, 27 × 19/29, 24 × 19/17, 3 × 39/39. This is **1,336,504,320 B** per replica; one replica plus listed buffers **1,339,150,848 B**, four plus buffers **5,348,663,808 B**. Bind same synthetic IQ ordinal to same compact pointer across arms per visit. Counts are observed maxima, not generic bounds. Add guard regions, distinct stress outputs, oracle storage, context, temporary allocations and headroom separately. No claim of actual residency or cache history.

Held-out four-arm pass: **296,594 bucket submissions** across both K, before repeats; two localities ×20 trials would already be 11,863,760, excluding warmup. Start with training-only qualification; batch counterbalanced paired blocks, stream plans in memory and time plan preparation separately from prebuilt dispatch. Aggregate per complete pass as well as by path. Check numerical equivalence and fail-closed teardown per [T159](fp4-gpu-review.md). Width-one records use window plans, not the distinct single-token path. Real clamps, routing, input quantization, token locality, weight reuse and activation data are absent. Synthetic weight rotation cannot reconstruct real eviction or cross-visit dependence. No authorization or evidence here for mixed engine integration, prefill consistency, fallback, quality or speed.
