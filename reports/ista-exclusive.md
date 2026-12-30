# T103 — Concentrated exclusive homes (A02 + A03), offline

**Stock Basalt shrinks no allocation from this placement.** With a layer-aware allocation change and no regrowth, replacing all non-main homes in six T090 layers could reclaim about **8.6 GiB** of expert spans. But this requires 844 or 444 and moves **35,090 / 89,844 groups** on the two held-out requests. On 97.7% of active visits more than two groups would need service. A two-job miss-only policy cannot serve this contract without additional waves or fallback. For a BF16 control, concentrating on **two layers at 353** instead of **six at 151** targets about **2.86 instead of 0.8 GiB**; the cost is far more work on each selected layer. Do not infer speed or quality from capacity.

## Allocation and placement

[Replay](../scripts/ista_exclusive.py): `python3 -IBS scripts/ista_exclusive.py` → [private aggregate](../.scratch/T103/aggregate.json). Strict [T099 shadow](../probes/ista_shadow/analyze.py) and [T073 v2](../probes/ista_trace_v2/decode.py) validation and chronological server reconciliation passed separately. Each first request trains its own frequency order over **all** distinct lookup groups (not assignments or just refills), seed 75 shuffled ties as [T075](ista-refill-replay.md). Only second requests scored, 623 / 1,440 windows; six layers therefore have 3,738 / 8,640 visits. No prefill replay. Counts are actual held-out route demand under the static policy, **not measured TT dispatch**.

For each selected layer, fix the hottest 31 as main, next `353−k` in RAM, coldest `k` exclusively on TT. All other layers unchanged. [T099 engine log](../.scratch/T099/on/.cache/basalt/8a03640ef3154ea5/engine.log): 31 main, **222 RAM, 131 file**; [T073 log](../.scratch/T073/on/.cache/basalt/8a03640ef3154ea5/engine.log): 31 main, **223 RAM, 130 file**. Counts, not fixed original identities. No file homes remain in affected layers; moving file capacity does **not** release RAM. At k=130 T099 needs an extra RAM slot per layer to eliminate spill. A03 means one card per layer, three [T090](ista-capture.md) layers per card in their original 20-layer ranges. Four and two use the earliest two or one T090 layers per card, no test-based selection.

[T101](ista-precision-capacity.md) T052 budget 32,207,408,128 B/card, 70,778,880 / 37,601,280 / 25,804,800 / 19,906,560 B per resident expert for BF16 / 888 / 844 / 444 including exponent bytes. 844 uses one BFP8_B and two BFP4_B projections. With fixed 31 main, **maximum uniform k** for these four formats: six layers **151 / 285 / 353 / 353**, four **227 / 353 / 353 / 353**, two **353 for all**. No weight copies retained in RAM for TT. Feasibility excludes extra format workspace, allocator losses and quality constraints ([T098](ista-real-fidelity.md)).

Positive GiB = potential reduction. Pairs in **T099 / T073** order. `Payload` = `(k−original file count) × affected layers × 6,912,000 B` from SHA-checked [T049 layout](../.scratch/T049/experts.layout). `Span` models shrinking each layer's old count + one spare to new count + one spare, each separately rounded to 2 MiB. `Regrown` shows residual if savings instead fund the largest whole uniform increment to every unaffected layer, maintaining those spare/padding rules. Not a prediction of the startup planner.

|Layers × k|RAM/layer|Highest precision fitting (GiB/card)|Payload GiB|Span GiB|Regrown residual GiB|
|---|---:|---|---:|---:|---:|
|6 × 130|223|BF16 25.708|−0.039 / 0|−0.047 / 0|−0.047 / 0|
|6 × 131|222|BF16 25.906|0 / 0.039|0 / 0.047|0 / 0.047|
|6 × 151|202|BF16 29.861|0.772 / 0.811|0.762 / 0.809|0.041 / 0.107|
|6 × 227|126|888 23.848|3.708 / 3.747|3.703 / 3.750|0.090 / 0.176|
|6 × 285|68|888 29.941|5.948 / 5.987|5.941 / 5.988|0.180 / 0.002|
|6 × 353|0|844 25.451 or 444 19.633|8.574 / 8.613|8.566 / 8.613|0.145 / 0.240|
|4 × 227|126|BF16 29.927|2.472 / 2.498|2.469 / 2.500|0.182 / 0.262|
|4 × 353|0|888 24.723|5.716 / 5.742|5.711 / 5.742|0.146 / 0.193|
|2 × 353|0|BF16 23.269|2.858 / 2.871|2.855 / 2.871|0.213 / 0.219|

**888 at 6 × 285 vs 4 × 353** gives slightly more RAM relief while dispatching fewer groups and with smaller tails on both traces. 444 buys no additional host relief over 844 at six full layers; it frees card space only.

## Held-out work and service break-even screens

All tail statistics condition on **active** layer visits (≥1 TT group); nearest rank. Work = one service per distinct TT expert with all its rows, even on would-be main or RAM hits. For `n` groups serialized on that layer's card, no carry-over, launch at original `lookup_end`, per-group all-in budget to finish by the original milestone is `(milestone−lookup_end)/n`. `D` ends at initial CPU `drained`, `F` at `file_done` including file processing and waits. Both require perfect overlap with the old host interval, unchanged activation readiness and a timely join. A fixed handoff cost should be subtracted before division. p05 is the tight end (approximately 95% of active visits have at least this much budget). `W` is an alternative serialized wait-only **pooled** accounting ratio `Σwait_ns / Σn` on active visits, not transferable time across visits. Local wait-only median is **zero in every case**. All budgets µs/group. No measured format speed used.

|Trace, layers × k|Groups / active visits|Groups p50/95/99/max|>2 %|D p05/50|F p05/50|W pooled|
|---|---:|---:|---:|---:|---:|---:|
|T099 6 × 130|2,905 / 1,777|1/4/5/10|15.7|202/651|256/1,035|475|
|T099 6 × 131|2,946 / 1,786|1/4/6/10|16.1|203/647|256/1,017|470|
|T099 6 × 151|3,722 / 2,018|1/4/7/11|20.7|191/573|252/866|407|
|T099 6 × 227|8,928 / 2,997|2/8/11/18|44.7|134/344|155/489|201|
|T099 6 × 285|16,473 / 3,540|4/12/17/24|70.5|99/198|120/261|111|
|T099 6 × 353|35,090 / 3,733|8/19/25/36|97.7|44/91|46/104|52|
|T099 4 × 227|6,968 / 2,095|3/8/11/18|51.0|136/332|161/480|200|
|T099 4 × 353|24,967 / 2,487|9/21/26/36|97.4|46/95|49/111|57|
|T099 2 × 353|13,621 / 1,245|10/23/28/36|99.2|46/99|47/115|54|
|T073 6 × 130|6,482 / 3,842|1/4/5/8|17.2|199/614|242/899|473|
|T073 6 × 131|6,528 / 3,863|1/4/5/8|17.3|199/613|242/897|471|
|T073 6 × 151|8,683 / 4,552|1/4/6/11|23.7|186/534|230/754|385|
|T073 6 × 227|23,284 / 7,148|3/8/11/16|51.4|122/277|128/369|166|
|T073 6 × 285|41,986 / 8,165|4/13/17/24|73.9|81/163|89/207|94|
|T073 6 × 353|89,844 / 8,627|10/20/28/36|97.7|30/77|31/86|44|
|T073 4 × 227|18,356 / 4,977|3/9/12/16|58.3|122/271|130/377|177|
|T073 4 × 353|64,042 / 5,747|10/22/29/36|97.4|34/81|35/94|52|
|T073 2 × 353|35,102 / 2,878|11/25/31/36|98.4|31/82|32/100|61|

At 6 × 353, only 1,508 / 3,196 TT groups were originally refills; 10,740 / 34,066 were main hits. Reassigning the 31 main identities, removing RAM jobs and changing reads can radically change both intervals. W can include unrelated waits; D/F include host scheduling, not necessarily useful overlap. No credit for a canceled read, no assumption that TT results arrive by these deadlines, no prediction of decode latency.

## Why stock cannot release these bytes

Pinned T003 Basalt `b9761d8d944888a0b8de5b568f7e4b24e1f1580d`:

1. [Planner](../.scratch/T003/basalt/src/core/expert_tier.cpp#L313) divides available tier room by one place across **all** layers and reserves a spare. The resident budget and diagnostic slot override are scalar, as is [plan_homes](../.scratch/T003/basalt/include/basalt/core/tier_policy.hpp#L64). With file spill elsewhere the ring/cache floor still matters. [Plan estimate](../.scratch/T003/basalt/src/core/expert_tier.cpp#L440) uses `(homes_.ram+1) × one_each_ram` here. Reducing the global cap also shrinks unaffected layers, creating more spill, not this placement.
2. [load_ram](../.scratch/T003/basalt/src/core/expert_tier_ram.cpp#L54) assigns `held` by the same homes rule per layer and sets `cover_` to at least the planned count and maximum held. [Allocation](../.scratch/T003/basalt/src/core/expert_tier_ram.cpp#L181) does have separate layer spans, but the ordinary v5 case always uses `(cover_+1)×blob_bytes`, spare index `cover_`. Compact exceptions for per-expert or lead-copy layouts with zero global spill do not apply. Filtering `held` alone frees **zero allocated span**; empty places are not returned to the OS. [RAM byte accounting](../.scratch/T003/basalt/src/core/expert_tier_lookup.cpp#L234) includes spare, unlike the [loaded payload log](../.scratch/T003/basalt/src/core/expert_tier_ram.cpp#L578). [2 MiB padding](../.scratch/T003/basalt/src/core/ram_load.cpp#L312) applies to ordinary allocation; [host VMM](../.scratch/T003/basalt/src/core/ram_load.cpp#L536) can return its own capacity. No measured RSS, pin-tracking or page-cache savings implied.
3. **Smallest targeted change** for this no-peer v5 case: add an explicit per-layer static home mask and RAM count, freeze the unaffected counts and cap total planned bytes. Exclude TT ranks from both load sinks, allocate/index each ordinary span and spare by local count (keep one unused place at zero as modeled), update plan/pin totals, `ram_bytes`, resident logs and [VMM deduction](../.scratch/T003/basalt/src/core/expert_tier.cpp#L673). Disable swaps/promotions for fixed layers. A missing RAM entry otherwise looks file-backed: recognize TT before [read_misses](../.scratch/T003/basalt/src/core/expert_tier_lookup.cpp#L471), protect ownership across CPU, CUDA, prompt/prefill and fallback paths, and require a working TT join or explicitly budget a nonresident fallback. This is not an existing TT peer option.
4. **Protect the reduction.** Stock's auto-sizing tries to fill available room at planning, not continuously resize live slabs. A layer-aware replan that still maximizes residency could re-spend nearly all the target: 6 × 353 can fund 35 more RAM places on each other layer in both traces. Explicitly reserve relief before any redistribution or subsequent tiers; the regrowth column is one such unconstrained counterexample, not observed stock behavior. Measure actual committed spans and service memory after load before declaring success.
