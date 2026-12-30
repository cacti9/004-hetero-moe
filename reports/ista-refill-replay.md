# T075/A001 — Can a resident P150a intercept ISTA refills?

**For a mirror, rank by prior refill frequency, not ordinary popularity.** At 145 experts/layer, the first request’s most-refilled experts cover 54.6% of second-request refill groups. They cover **every** refill at 48.6% of refill visits, accounting for **8.381 of 20.446 s** of measured host read wait (41.0%). Random placement reaches 5.153 s on average, least-used 6.871 s and most-used just 2.354 s. This is eligibility on one held-out request, **not seconds saved**. A different design, exclusive static homes, could remove spill by capacity but would send much more work to TT.

## Evidence and split

Offline `python3 -IBS scripts/ista_refill_replay.py` → private aggregate `.scratch/T075/replay.json`. [Script](../scripts/ista_refill_replay.py) runs [v2 load, full validation and strict reconcile](../probes/ista_trace_v2/decode.py) on `.scratch/T073/on/trace/ista-v2.bin` and `on/{first,second}.jsonl` in order before replay. Both generated 5,120 tokens. Train until first terminal only: 1,998 windows, 16,154 refill groups, 8,383 distinct layer/expert pairs. Test only after that boundary: 1,440 windows (3,682/4,423 drafts accepted), 57,600 layer visits, including speculative work even if rejected. Same process; cache state, samples and prompts are not independent replications. No prefill replay.

Test: 992,686 distinct-within-visit groups = 654,706 main + 323,227 RAM + **14,753 refill** (14,505 pending, 248 ready); no other tiers. 11,128 visits have refills, 8,520 exactly one. 10,921 have positive `wait_ns`. As in the [T073 host aggregation](../scripts/trace_opportunity.py), the measured `wait_one` total is 20.446 s inside 22.312 s of file-region time, vs 78.786 s server decode. These are nested, not additive. [Probe](../probes/ista_trace_v2/trace.patch#L85) marks pending/ready on first scan after initial CPU drain, not at lookup. Wait is a visit sum, not service time per group, and omits other syncs and CPU work.

## Two placement contracts

- [T073 engine log](../.scratch/T073/on/.cache/basalt/8a03640ef3154ea5/engine.log): **31 main, 223 RAM, 130 file**, no peers/main copies, 7,005 promotions and 30,992 unbuffered reads process-wide (not a test denominator). These are counts, not permanent identity sets. Pinned Basalt `b9761d8d` [lands swaps then calls read_misses inside lookup](../.scratch/T003/basalt/src/core/expert_tier_lookup.cpp#L147); [a miss takes a vacant or victim RAM slot and starts reads](../.scratch/T003/basalt/src/core/expert_tier_lookup.cpp#L471). Test refills touch **6,984 distinct pairs**, with **26/40 layers exceeding 145**. Simply mirroring 130 presumed file identities cannot cover dynamic misses.
- **Mirror replay:** keep backing storage and prefer existing main/RAM hits. In a modified miss path after residency checks but **before** eviction and read submission, route resident would-be misses to TT. Both ready and pending count; no knowledge of later waits used for dispatch. Replay freezes actual misses and all future routing, eviction and promotion outcomes. Real skips change cache contents and CPU jobs, so even later miss identities could change. A sidecar that still issues reads cannot assume the same opportunity: [run_reading_cpu](../.scratch/T003/basalt/src/core/expert_tier_lookup.cpp#L527) ends with a read fence.
- **Static exclusive example:** freeze top 31 by first-request group frequency on main, next 223 in RAM, coldest 130 on TT instead of file. With `k≥130` TT homes, RAM becomes `353−k` and routed file homes zero by construction. No promotion/replacement modeled. Requires all uses (including prompt/fallback) served without fetching original file blobs; mirrors do not release backing RAM. Not stock peer planning. Counts below use cold order reversed for hot end of this partition.

[T052 capacity basis](ista-placement.md#evidence-and-geometry): two cards with 20 contiguous layers each, 32,207,408,128 B/card after reserves. BFP2_B at 11,059,200 B/expert fits **145/layer** (29.869 GiB/card). [Packed TQ1_75](qb2-metalium.md) at 7,741,440 B fits at most **208/layer** (29.993 GiB/card, just 2.88 MiB left); treat as storage sensitivity only, not an executable 208-slot claim. Expansion, allocation overhead and [ISTA fidelity](ista-qb2-fidelity.md) are unresolved. No TT execution assumed for quality.

## Mirror coverage on test

Count each expert once per layer visit regardless of rows. Rank independently in each layer: descending refill counts, descending all-group counts (hot), ascending all-group counts (cold, including zeros), or shuffled. Seed 75 for shuffled ties; random is mean of 32 fixed placements, seeds 75–106, rounded. Nested capacities. `Any` and `all` concern the 11,128 refill visits; wait columns sum whole-visit waits on those subsets. Partial hits need not remove **any** wait, so use all as the stricter screen. Even all is not guaranteed recoverable.

|Slots|Rank|Groups covered / 14,753|Any visits|All visits|All with wait|Any wait s|All wait s|
|---:|---|---:|---:|---:|---:|---:|---:|
|130|Refill|7,318|6,317|4,826|4,736|12.967|7.350|
|130|Cold|5,707|5,122|3,812|3,732|10.619|5.695|
|130|Hot|2,332|2,085|1,245|1,209|5.020|1.765|
|130|Random|4,972|4,460|3,106|3,039|9.642|4.517|
|145|Refill|8,059|6,865|5,404|5,302|13.887|8.381|
|145|Cold|6,685|5,905|4,527|4,430|12.037|6.871|
|145|Hot|2,941|2,594|1,615|1,573|6.106|2.354|
|145|Random|5,545|4,920|3,500|3,427|10.520|5.153|
|208|Refill|10,826|8,760|7,586|7,441|16.985|12.598|
|208|Cold|10,413|8,605|7,403|7,259|16.632|12.088|
|208|Hot|6,101|5,119|3,774|3,698|10.964|5.854|
|208|Random|7,986|6,762|5,257|5,150|13.844|8.156|

Random 145 all-wait range 4.937–5.347 s (placement variation, not confidence limits). Requiring only all first-scan **pending** groups instead of all refills gives 8.383 s for refill-145. That distinction is not available at dispatch.

## Timing screens, not speed predictions

Use [T039](expert-bench-device.md) 517.872 µs warm resident single-expert median (nearly flat at 1–8 rows) plus [T040](tt-echo-device.md) isolated paired host transfer medians. One layer belongs to one card; serialize its `n` selected groups; no inter-layer or dual-card speed multiplier. Padded = `n × (517.872 + 238.465)` µs for current 32-row volumes. Optimistic compact = `n × 517.872` plus one whole-window BF16 echo (32.730–77.012 µs, odd intermediate widths linearly interpolated), requiring on-card layout, gather and weighted combination. These separate benchmarks exclude integrated routing, CUDA staging, metadata, contention, joins and tails; compact work is not implemented. No packed-format timing extrapolation.

For each visit charge `max(0, proxy − f × (drained − lookup_end))` for `f = 0, 0.5, 1`: serialized, half or entire measured post-lookup through initial CPU drain available in parallel. Overlap requires independent launch/worker, timely activations and unchanged other work; even full overlap does not borrow time from later waits. Sum across **all** dispatched visits including partial hits and zero waits. Separately count fully covered positive-wait visits where charge fits their own measured wait, never pooling slack across visits.

|Refill-145 mirror|Serialized s|Half overlap s|Full overlap s|Fits serialized / 5,302|Fits full / 5,302|
|---|---:|---:|---:|---:|---:|
|Padded|6.095|2.695|1.066|4,607|5,302|
|Compact|4.533|1.414|0.442|4,884|5,302|

**Static cold is not a miss-only mirror.** At 130 TT homes the same test routing dispatches 33,261 groups on 22,335 visits, vs just 5,707 groups for cold-130 mirror. At 145 it dispatches 41,782 on 25,862 visits (208 RAM); at 208, 103,177 on 41,908 (145 RAM). Padded serial work at 130/145 is 25.157/31.601 s; mechanically reusing full old overlap gives 8.090/11.281 s, particularly speculative because CPU and main work would be repartitioned. Zero file homes does not imply zero stalls. Do not subtract these proxies from decode time or attribute waits to particular experts. A follow-up would need miss-path state simulation, repeated workloads and integrated end-to-end timing before making a performance claim.
