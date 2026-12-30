# T141 · B15 — planner versus intercepted allocations on the actual v5 layout

**At 222 stock RAM homes, six 888 layers × 200 save 2.660 GiB of planned spans; sixteen compact-factor layers × 180/200 save 5.031/7.094 GiB.** The second comparison needs the compact reader. The 4.5 bpw expanded layout cannot fit even 180 across the original 9/7 split. Do not budget compact storage for an expanded executor. Filtering assignments alone still saves zero. These are allocation differentials, not measured release, service or quality results.

## Reproduction and boundary

`taskset -c 0 bash probes/ista_plan_caps/run.sh` — C++17 with UBSan and library assertions; **48 placement × cover cases, 18 overlapping [T103](ista-exclusive.md)/[T110](iq-factor-budget.md) aggregate comparisons passed**. [Driver](../probes/ista_plan_caps/run.sh) · [slices](../probes/ista_plan_caps/extract.py) · [native test](../probes/ista_plan_caps/plan.cpp) · [reconciliation](../probes/ista_plan_caps/reconcile.py) · [byte results](../.scratch/T141/results.txt) · [GiB](../.scratch/T141/comparison.txt). Placement rows: label, baseline, card A/B bytes, capped raw/padded bytes, padded relief, pin-tracking estimate on padded, affordable uniform regrowth rejected elsewhere. One CPU; T003, T049 metadata, previous probe code and aggregate files only. No events, model contents, discovery, engine, device runtime or large slab allocation.

T003 Basalt `b9761d8d944888a0b8de5b568f7e4b24e1f1580d`: reuse [T135](ista-caps.md)'s hash-checked ordinary `load_ram` extract, stock/filter-only/patched allocator recording and synthetic ranks. Add actual [planner](../.scratch/T003/basalt/src/core/expert_tier.cpp#L313) source slices and [RAM policy](../.scratch/T003/basalt/include/basalt/core/ram_load.hpp#L103), not a second implementation of the slot chooser. Only discrete, single-main, 31 primary, no peer/split, v5 ordinary layout. Inject usable readings and reserve, omit discovery and ring allocation; take the same reading on both sides of ring setup. No top-up, direct staging, compact v8, peer replan or later lifecycle. SHA-checked [T049 layout](../.scratch/T049/experts.layout) gives 40 contiguous layers × 384 experts, 114,874,122,240 B total; each layer has its own blob size (6,912,000–9,861,120 B). One place across all layers **299,151,360 B**, not 40 × 6,912,000 B. Only the sixteen `19/19` layers use that smaller blob throughout.

## Why cover varies

`cover_` here is the ordinary loaded count per layer, not the [machine `ram_cap`](../.scratch/T003/basalt/src/core/expert_tier.cpp#L345), GPU attached copies or TT capacity. Historical solo baselines: [T050](ista-placement.md) 213, [T055](ista-tt-integration.md) 217, [T099/T073](ista-exclusive.md) 222/223; all use 31 main in this comparison. No substitution of T055's peer arm. A 130-home tail eliminates spill at 223 but **requires growth** at 222, and 140 is needed at 213. The observed count is an input for the displacement comparison, not guaranteed at another launch.

|RAM / file homes|Illustrative usable interval GiB, lower inclusive|Stock raw GiB incl. spare|Stock padded GiB|
|---|---:|---:|---:|
|213 / 140|67.278–67.564|59.622|59.664|
|217 / 136|68.423–68.710|60.736|60.785|
|222 / 131|69.855–70.141|62.129|62.156|
|223 / 130|70.141–70.428|62.408|62.463|

Intervals invert the compiled chooser, **not recovered machine readings**. Usable is after [reserve and prior plans](../.scratch/T003/basalt/src/core/expert_tier.cpp#L244); assume 8 GiB effective reserve, equal physical and commit room, no unpinnable excess, no diagnostic or resident cap, 100 GiB injected machine room (`ram_cap=357`; setting it to 0 also yields these homes). [Spill replan](../.scratch/T003/basalt/src/core/expert_tier.cpp#L360) computes 4 GiB cache keep here, plus 2 GiB post-plan allowance. `ram_tier_room` uses `floor(36/37 × above)`; subtract one uniform place for spares. Checked boundaries ±1 byte, explicit resident budget division and 1 GiB unpinnable sensitivity (keep falls to 3 GiB, increasing slots). Actual ring/host readings, overrides or memory pressure can change these results.

## Card-constrained comparisons

[T052 allowance](ista-placement.md): 34,178,731,008 B post-init minus 256+1024+600 MiB = **32,207,408,128 B per card**. No pooling across cards. T103 anchors `0,4,14 | 21,31,36`; subsets first one/two per side. T110 all 16 IQ layers split 9/7 at layer 20; 8/8 explicitly reassigns layer 19. `k` per selected layer, `353−k` RAM homes and one extra place even at zero; untouched layers frozen. Card entries are GiB used, not free. Relief columns are **gross host padded GiB**. C = T106 compact 11,888,640 B/expert, E = expanded 19,906,560 B; not interchangeable. BF16/888/844 use 70,778,880 / 37,601,280 / 25,804,800 B.

|Layers × k, representation|A / B GiB|213|217|222|223|
|---|---:|---:|---:|---:|---:|
|6 × 151 BF16|29.861 each|0.422|0.574|0.762|0.809|
|4 × 227 BF16|29.927 each|2.242|2.344|2.469|2.500|
|2 × 353 BF16|23.269 each|2.742|2.793|2.855|2.871|
|6 × 200 888|21.011 each|2.320|2.473|2.660|2.707|
|6 × 285 888|29.941 each|5.602|5.754|5.941|5.988|
|6 × 353 844|25.451 each|8.227|8.379|8.566|8.613|
|16 × 180 C|17.937 / 13.951|4.125|4.531|5.031|5.156|
|16 × 200 C|19.930 / 15.501|6.188|6.594|7.094|7.219|
|16 × 301 C|29.994 / 23.329|16.594|17.000|17.500|17.625|
|16 × 338 C, 8/8|29.939 each|20.406|20.812|21.312|21.438|
|16 × 179 E|29.867 / 23.230|4.031|4.438|4.938|5.062|
|16 × 200 E, 8/8|29.663 each|6.188|6.594|7.094|7.219|

**Planning priority:** use six × 200 888 as a capacity control and 180–200 C as conditional targets, not the capacity maxima. [T105](expert-bfp8-device.md) is a kernel reference, not a live scheduler. [T106](iq-factor-pack.md) proved storage, not a compact execution path; [expanded coefficients](iq-factor-llk.md) permit only 179 uniform on 9/7 or 202 on 8/8. Even 888 on 8/8 holds only 107 per layer, below every file-only threshold here. C at 301 leaves just 1,082,368 B on A before any additional overhead. [T110](iq-factor-budget.md)'s illustrative 350 µs/group fits only 24.6/18.6% of frozen active visits there versus 80.9/68.1% at 200. Do not infer speed, fidelity, workspace fit or executable support from the table.

## Native ledger versus proposed freeze

1. [Stock estimate and charge](../.scratch/T003/basalt/src/core/expert_tier.cpp#L440) use **raw** `(homes.ram+1) × one_each_ram`, with `floor(raw/36)` tracking added to `ram_floor`, not to `reads.planned_ram_bytes`. [Allocation](../.scratch/T003/basalt/src/core/expert_tier_ram.cpp#L212) sums separately rounded spans and requests raw bytes per layer. At 222: native estimate **66,710,753,280**, ordinary padded **66,739,765,248**, gap **29,011,968 B**. At each interval's exact lower bound stock arithmetic fits raw but not the padded envelope. T135's homogeneous 61,656,268,800 B padded baseline understates absolute cost here; selected deltas agree because only smaller IQ layers change.
2. [Probe hook](../probes/ista_plan_caps/plan.cpp#L55) between native lines 443–444 validates the frozen plan, rejects if **old padded** cost cannot fit, then substitutes the new padded sum before native pin and plan charging. This conservative policy requires the whole original padded envelope to protect relief. Each case rejects the lower endpoint and changed cover at the next threshold, accepts one byte below that next threshold. For 16 × 200 at 222: new padded **59,122,909,184**, tracking **1,642,303,032** if all pinned; protect **7,616,856,064** separately. Tests reject even one extra byte charged against that reserve and every uniform increment elsewhere, although the slack could fund +40 places on each other layer. A real cross-tier reservation ledger is still required; pin overhead changes are not counted as span relief.
3. [VMM deduction](../.scratch/T003/basalt/src/core/expert_tier.cpp#L673) subtracts `min(estimate, committed capacity)` because the OS already charges those pages. Native code tested with no, alternating and all simulated VMM commits; previous planned bytes survive. For the proposed padded estimate, remaining plan + already committed + protected relief equals previous plan + old padded. This assumes ordinary capacity: [host VMM](../.scratch/T003/basalt/src/core/ram_load.cpp#L536) can choose different capacity, and registration may fail. Recheck actual capacities, floor and free readings or unwind. No measured RSS or pin savings.
4. T135's dedicated fallback index is outside the swap list; the extra blob is included, never assumed reclaimable. Still need [T128](ista-scheduler.md)'s pre-read exclusion, promotion and prompt guards, worker, join, file recovery and invalidation. Do not enable from this probe.
