# T174 — Paired first-appearance replay, CPU only

**Ordering changes the plan, not the synthetic destination mapping.** Of 406,470 nonempty [T165](ista-mixed-replay.md) bucket calls, **253,944** changed serialized bytes and **209,204** changed local starts after synthetic first-appearance reordering. Both orders passed all 812,940 plan checks, including **283,132 ragged calls per order**. Every arm preserved its full scatter tags and holes across orders. These are structural results, not GPU arithmetic or performance evidence.

[Checker](../scripts/ista_replay_checked.py) · [aggregate results](../.scratch/T174/aggregate.json). `umask 077; ulimit -c 0; ulimit -v 2700000; nice -n 10 python3 -IB scripts/ista_replay_checked.py > .scratch/T174/aggregate.json` (~24 s). Reused strict T099/T073 readers, layout hash and T099-first-only assignment ranking. Compared arm counts to T165, inversions, ragged counts, path predicates and scope to [T168](fp4-shape-guard.md). Nested K, not independent visits. No model, runtime, device or network work; no trace rows, identities or plans written.

## Paired comparison

Keep T165 slot-first synthetic destinations across **all** groups. For the alternative order, invert that rectangle and scan token-major then slot-major, taking each group on first encounter as in the [window lookup](../.scratch/T003/basalt/src/models/deepseek41/ops_kernels_routed.cpp#L43). Stably filter each order into the same buckets: Old = observed main IQ; Resident = main plus selected RAM as IQ; Split = unselected main IQ then selected IQ; Mixed = same split with selected 39/39. Skip empty buckets, preserve symbolic pointer identity within each format, and rebuild starts and entries. Sorting groups globally before filtering does **not** require the last destination in one bucket to precede the first in the next.

Counts below are visits with at least one changed plan in that arm, not sums of changed buckets. Split and mixed reorder counts coincide because membership coincides; their selected pointers and format do not.

|History K|Affected|Old|Resident|Split|Mixed|
|---|---:|---:|---:|---:|---:|
|Train 16|6400|5578|5578|5363|5363|
|Train 32|11920|10528|10536|10111|10111|
|T099 16|5227|4736|4736|4605|4605|
|T099 32|9807|8918|8918|8651|8651|
|T073 16|12183|11693|11693|11550|11550|
|T073 32|22218|21328|21328|21054|21054|

**Ragged safety.** Local exact `(ng,ne)` is necessary but insufficient: `[1,3,2,2]` and `[2,2,2,2]` both have `(4,8)`. The checker accepts each against its own reference and rejects the substitution. Serialized starts must begin at zero, end at ne, increase strictly, and match every reference span. Within each group token indices strictly increase and equal `destination // 6`. Reordered buckets additionally require strictly increasing first destinations. Each global destination must match the expected synthetic group and lie below `6 × width`, **not necessarily below local ne**. Check disjoint writes and unique group membership across both buckets, exact unchanged CPU holes and 48-row sentinel tail; compare per-slot `(group ordinal,token,format)` tags, not just counts. Resident must equal Split; Old equals Resident when no selection came from RAM.

Two separate 1,024-byte symbolic plan slots; verify compact extent, aligned exact synthetic blob range by format, and scratch ≥ `3×align256(ne×9216)+align256(ne×2592)`. **24 negative cases rejected**, including average-start reinterpretation, invalid and padded caps, local start errors, repeated tokens, wrong order, pointer alias/offset, global overflow, truncated plan, insufficient buffers, swapped buckets, overlapping plan slots and cross-bucket group or destination collisions. Addresses are symbolic and never dereferenced. These tests exercise the CPU contract, not a guard installed on a live call path.

## Eligible first comparison

Width >1, all selected already main, nonempty remaining main IQ bucket, ordinary MX only. Exclude exact-cap `ng≥2 && ne≥8 && (ng≥4 || ne≥4ng)` cp.async candidates. A = 19/19, B = 19/16 (gate and up IQ1_S, down IQ2_XXS); both versus 39/39. Source and caps are invariant to order. Counts include only eligible visits in the last four columns.

|History K|A|B|A+B (% affected)|Mixed reordered in A+B|
|---|---:|---:|---:|---:|
|Train 16|2198|2786|4984 (77.9%)|4177|
|Train 32|4108|3864|7972 (66.9%)|6765|
|T099 16|1847|2380|4227 (80.9%)|3740|
|T099 32|3537|3171|6708 (68.4%)|5917|
|T073 16|4318|5559|9877 (81.1%)|9391|
|T073 32|8101|7200|15301 (68.9%)|14533|

**Use first appearance for synthetic window comparisons and keep supplied order as a sensitivity.** Neither recovers actual token incidence, scatter, kernel path or locality: the traces record group multiplicities and owners, not the token-by-slot map, activations or launch settings. Width one has different execution semantics. A future test needs verified IQ/MX fixtures (especially IQ2 integer truncation), per-row numerical oracles, witnessed launches, asynchronous stress and cleanup gates. Price paired mixed−resident by visit within each order; do not extrapolate to missing families, CPU displacement, prefill or integrated throughput.
