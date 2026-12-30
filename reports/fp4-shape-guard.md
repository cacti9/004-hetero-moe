# T168 · Which T165 shapes could a guarded grouped control exercise?

**Static fit for all six IQ pairs and MX 39/39; no fit for wholesale reuse of T154/T160/T161.** Start with ragged 19/19, then 19/16, both against non-cp.async MX. This is a synthetic path comparison, not a reconstruction of historical launches. No GPU qualification or pricing.

[CPU checker](../probes/fp4_shape_guard/check.py) · [aggregate results](../.scratch/T168/aggregate.json). `umask 077; ulimit -c 0; ulimit -v 2700000; nice -n 10 python3 -IB probes/fp4_shape_guard/check.py > .scratch/T168/aggregate.json`. Reused [T165](ista-mixed-replay.md) readers, rank, symbolic pack and scatter in memory; checked source constants from T003 commit `b9761d8d944888a0b8de5b568f7e4b24e1f1580d`. Python dispatch model, **not** compiled kernels. All 406,470 nonempty plans reconcile by arm and cell, including path-envelope totals. [Boundary tests](../probes/fp4_shape_guard/check.py#L83) cover all 48×1 plans, ragged threshold crossings, T165 corruptions and eight additional rejections (including undersized scratch, padded caps and repeated token). No raw events, expert IDs or plans written. No vendor execution, device discovery or weights.

## Source path audit

T003 [support and layout](../.scratch/T003/basalt/src/kernels/cuda/iq_kernels.cu#L295), [formats](../.scratch/T003/basalt/src/kernels/cuda/iq_kernels_formats.cuh#L29), [scale tails](../.scratch/T003/basalt/include/basalt/kernels/cpu/native_expert.hpp#L79): `up_type=-1` resolves to gate type. **19/16 means both gate and up 19, down 16**, not a mixed gate/up pair. No appended scales. H=5120 and F=2304 satisfy IQ 256 and MX 32 divisibility. GU and down row bytes, total payload:

|GU/D|GU row|D row|bytes|
|---|---:|---:|---:|
|19/19|1000|450|6,912,000|
|19/16|1000|594|7,649,280|
|16/16|1320|594|9,123,840|
|19/22|1000|738|8,386,560|
|19/17|1000|666|8,017,920|
|19/29|1000|504|7,188,480|
|39/39|2720|1224|18,800,640|

`up_off=2304×GUrow`, `down_off=2×up_off`; **do not** assume three equal planes. Match each source byte count to hashed layout metadata. Use disjoint 256-aligned synthetic allocations with a compact per-format ordinal mapping fixed across arms; symbolic ordinal addresses in T165 are not pool indices.

- Under [default SM120 chain](../.scratch/T003/basalt/src/kernels/cuda/iq_kernels.cu#L521), exact local caps `(ng,ne)`, grid override 0: `gy=min(ng,24)` is a stride, not a maximum. IQ [GU2](../.scratch/T003/basalt/src/kernels/cuda/gu2.cuh#L385) KC160 accepts both GU rows (4-byte aligned), 16 output rows/block, up to **3** entries per pass. All five IQ down formats use [dependent sub8](../.scratch/T003/basalt/src/kernels/cuda/iq_kernels_launch.cuh#L267), `9×8=72` calls/row, 32 rows/block, chunks of **6** ([loop](../.scratch/T003/basalt/src/kernels/cuda/iq_kernels_down.cuh#L337)). Positive group-local spans 1–8 need not agree. Include tail lengths 3/5/7 and >24-group grid reuse.
- MX has `72×2=144` down calls, **not** sub8. For `ng≥2 && ne≥8 && (ng≥4 || ne≥4ng)` both [cp.async geometry tests](../.scratch/T003/basalt/src/kernels/cuda/mxfp4_cpasync.cuh#L507) pass: GU row divisible by 16; 1224 B down rows need not individually be 16-aligned since [copies start on 16-row boundaries](../.scratch/T003/basalt/src/kernels/cuda/mxfp4_cpasync.cuh#L310). Preserve weight and activation alignment. [Launch](../.scratch/T003/basalt/src/kernels/cuda/iq_kernels_launch.cuh#L225) GU cp.async and [down `<72,true>`](../.scratch/T003/basalt/src/kernels/cuda/iq_kernels_launch.cuh#L295), GU/D chunks 6/4. `[1,7]` qualifies but `[8]` and `[5,4,2]` do not; predicate tests **capacity**, not minimum length. Nonqualifying buckets use ordinary multi GU and dependent multi down, chunks 6/6. This is expected selection, not a failed probe. Both paths submit dependent clamp/down, but [ordinary GU KC=0](../.scratch/T003/basalt/src/kernels/cuda/iq_kernels_multi.cuh#L265) lacks the early dependent trigger used by [cp.async GU](../.scratch/T003/basalt/src/kernels/cuda/mxfp4_cpasync.cuh#L220). No inference of actual overlap. Reject silent plain launch fallback, padded plans and unexpected path changes.

## What does not transfer

- [T161 shape check](../probes/fp4_dispatch_guard/guard.hpp#L24) accepts the type/cap arithmetic of only **52,499** bucket calls; **214 of those are ragged** despite an allowed average. The guard cannot see starts. Extend a separate guard rather than relaxing that witness: validate all local offsets, strictly increasing unique token indices per group, global destinations and cross-bucket disjointness, expected arm membership and pointer extent before upload. Check exact stage identities by `(GU,D,MX family,chain)` at launch sites, including both new cp.async branches, and reconcile per-arm counts outside timing. Retain checked probe/launch returns and fail-closed cleanup.
- Across all six cells (nested K, not independent), 283,132 calls have unequal group lengths, 264 stride past 24 groups, 5,180 exceed 512 B, 9,128 exceed 32 entries, **399,056** have a destination ≥local ne. Use two guarded 1,024 B slots (`3ng+2+2ne ≤242` words, below [256-word threshold](../.scratch/T003/basalt/src/models/deepseek41/ops.hpp#L22)), 48-row global output 983,040 B per stress slice, immutable input Q8 46,080 B, and [scratch](../.scratch/T003/basalt/src/kernels/cuda/iq_kernels.cu#L354) `3×align256(ne×9216)+align256(ne×2592)` ≤1,451,520 B. Pass actual ne, not allocation size. Check untouched CPU holes and tails as sentinels. Serial reuse only.
- **Capture mismatch:** stock [discovers groups in token-major first-appearance order](../.scratch/T003/basalt/src/models/deepseek41/ops_kernels_routed.cpp#L43) and [filters that order](../.scratch/T003/basalt/src/models/deepseek41/ops_kernels_routed.cpp#L263). T165's slot-first synthetic destinations are legal for the kernel but often cannot yield the supplied order: `Old inversion` below counts visits where even main-only first destinations decrease. For sensitivity, compare original synthetic ordering with stable reordering by first synthetic destination across all arms, keeping per-group pointer identity. Neither recovers original token incidence. [Trace flags](../probes/ista_trace_v2/decode.py#L67) establish width one actually used the [single-token copy/possible graph](../.scratch/T003/basalt/src/models/deepseek41/ops_kernels_routed.cpp#L548), not compact upload. Separate these. T099 checks blob sizes, T073 depends on common layout metadata; [reader](../scripts/ista_static_frontier.py#L21) excludes peer/bus tiers. Neither capture supplies per-launch image, clamp, Q8 values or cache state.

## Proposed first comparison

Require width >1, all selected already main, at least one other main, MX ordinary multi. A = 19/19. B adds 19/16. Columns count **visits**; MX cp and inversions are diagnostics on all affected visits, not further exclusions from B.

|History K|Affected|Width 1|Old inversion|MX cp|A|A+B (%)|
|---|---:|---:|---:|---:|---:|---:|
|Train 16|6400|1|5578|255|2198|4984 (77.9)|
|Train 32|11920|3|10528|288|4108|7972 (66.9)|
|T099 16|5227|1|4736|111|1847|4227 (80.9)|
|T099 32|9807|3|8918|136|3537|6708 (68.4)|
|T073 16|12183|34|11693|257|4318|9877 (81.1)|
|T073 32|22218|53|21328|305|8101|15301 (68.9)|

Train-only qualification first. B requires a new IQ2_XXS legal generator and oracle: [integer sum × odd multiplier divided by 8](../.scratch/T003/basalt/src/kernels/cuda/iq_kernels_formats.cuh#L173) truncates toward zero **before** FP scaling, not generic FP dequantization. Likewise validate 17/22 half sums and [29 embedded half-scale](../.scratch/T003/basalt/src/kernels/cuda/iq_kernels_formats.cuh#L317) separately. Gate each new family on per-row oracle, byte-stable same-path scatter, guarded asynchronous stress and verified teardown. Test cp thresholds separately before counting them. Keep empty arms and RAM additions separate; pair mixed−resident within visit, locality and trial, decompose via split, price resident−old only for added GPU membership. No scaling to unsupported visits, net CPU savings, quality, throughput or authorization.