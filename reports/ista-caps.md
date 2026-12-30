# T135 · B15 — native per-layer allocation experiment

**Filtering rank assignments alone changed no allocation request.** Changing both the span-total loop and the allocator arguments reproduced [T128](ista-scheduler.md)'s 9,198,108,672 B (8.566 GiB) gross reduction for six layers at 353 TT homes. This is a difference in *planned padded capacity*, not a measurement of committed RAM. The all-zero case still requires one recovery blob per layer. A scalar `cover_ > 0` cannot tell whether spans exist.

## What ran

`taskset -c 0 bash probes/ista_caps/run.sh` from repo root passed with C++17, libstdc++ assertions and UBSan. [Runner](../probes/ista_caps/run.sh) · [results](../.scratch/T135/results.txt). One CPU, synthetic layouts only. No model, device discovery, engine, network or installation. T003 Basalt `b9761d8d944888a0b8de5b568f7e4b24e1f1580d` read only. [Extraction](../probes/ista_caps/extract.py) checks SHA-256 of five pinned files before using their contents in `.scratch/T135`. [Patch](../probes/ista_caps/caps.patch) targets the **isolated CPU extract**, not the checkout or the whole engine.

* Native: [plan_homes](../.scratch/T003/basalt/include/basalt/core/tier_policy.hpp#L80), [place_of_rank](../.scratch/T003/basalt/include/basalt/core/tier_policy.hpp#L251), selected `load_ram` statements for [rank assignment](../.scratch/T003/basalt/src/core/expert_tier_ram.cpp#L128), [sort/index, spare, sum and allocate](../.scratch/T003/basalt/src/core/expert_tier_ram.cpp#L177), [load sinks](../.scratch/T003/basalt/src/core/expert_tier_ram.cpp#L262), [ram_ptr](../.scratch/T003/basalt/src/core/expert_tier.cpp#L968), [ram_bytes](../.scratch/T003/basalt/src/core/expert_tier_lookup.cpp#L234) and [ram_padded](../.scratch/T003/basalt/src/core/ram_load.cpp#L312). The original loops call test doubles, not a Python estimate.
* [Harness](../probes/ista_caps/native.cpp#L10): synthetic `ExpertTier` fields, shuffled deterministic ranks, fixed base slots, one main, no peer/copies/compact formats. No `open()` budget discovery. A recorder intercepts `allocate` and reports ordinary 2 MiB-rounded capacity; no VMM/pinning. Large configurations stop after allocation requests, before pointer arithmetic or load items. Small configurations allocate real **raw** byte arrays (64 KiB per-span guard limit), record host and dummy main destinations and write test bytes only to host jobs. No real `LoadPlan` I/O or device pointers. Failures discard the new object, not a live reconfiguration.

## Results

[Full-size synthetic tests](../probes/ista_caps/native.cpp#L97): 40 × 384, 31 main, 6,912,000 B/blob from [T103 assumptions](ista-exclusive.md), 6 changed layers except last stress case. Stock and filter-only padded totals are identical: **61,656,268,800 B** at baseline 222, **61,991,813,120 B** at 223. Filter-only has the same RAM index table as capped, but [initializes `most` to the scalar baseline](../.scratch/T003/basalt/src/core/expert_tier_ram.cpp#L98). Tests compare each intercepted raw request, raw accounting, padded total and spare ownership independently.

|Baseline|Layers × TT|RAM cap there|Capped padded B|Saved padded B|
|---:|---:|---:|---:|---:|
|222|6 × 131|222|61,656,268,800|0|
|222|6 × 151|202|60,838,379,520|817,889,280|
|222|6 × 227|126|57,680,068,608|3,976,200,192|
|222|6 × 285|68|55,276,732,416|6,379,536,384|
|222|6 × 353|0|52,458,160,128|9,198,108,672|
|223|6 × 130|223|61,991,813,120|0|
|223|6 × 353|0|52,743,372,800|9,248,440,320|
|222|40 × 353|0|335,544,320|61,320,724,480|

The last row tests control flow, not TT feasibility. Six × 353 at 222 saves **9,206,784,000 raw bytes** before rounding. Eliminating only file homes saves zero. [Mixed sizes and sink checks](../probes/ista_caps/native.cpp#L137) pass around 2 MiB ±1, with different caps and blob sizes. Small mixed case: 616 sink records, 18,704 actual slab bytes; all-zero: 62 main records, 32 bytes. Every RAM index matched sorted ID order, all main tags matched rank order, no TT sink, exactly the trailing spare left untouched per layer.

[Caps](../probes/ista_caps/caps.hpp) freezes baseline and shape; `k=0` leaves stock, otherwise cap = `353−k` and must not exceed baseline. Check multiplication, padding headroom and aggregate overflow. Only TT ranks are skipped. Stock keeps `spare_[l]=cap`; selected layers have `spare_[l]=-1` and a distinct recovery index `cap` (zero is valid). Verify reported capacity per allocation before any load job. [Negative controls](../probes/ista_caps/native.cpp#L196) reject 130 at 222, bad counts, zero/overflow sizes, invalid permutations, planner and layout drift, unsupported peers/lead copies, allocation failure and ±1 capacity drift. The separate replan gate rejects swapped caps, even one slot hidden by padding, +35 slots on each of 34 untouched layers despite fitting the old total, or one extra byte charged to reserved savings. This tests a policy; it does not enforce a system-wide reserve in Basalt.

## Still required in the engine

1. Feed a validated, immutable per-layer plan through [room and scalar resident budget](../.scratch/T003/basalt/src/core/expert_tier.cpp#L313), [estimate, pin tracking and planned bytes](../.scratch/T003/basalt/src/core/expert_tier.cpp#L440), and any [later adjustment](../.scratch/T003/basalt/src/core/expert_tier.cpp#L487). Reserve displaced bytes separately across tier planning and prompt/reset; [deduct committed VMM](../.scratch/T003/basalt/src/core/expert_tier.cpp#L673) once, not from the reserve. [VMM capacity](../.scratch/T003/basalt/src/core/ram_load.cpp#L536) can differ from [ordinary padding](../.scratch/T003/basalt/src/core/ram_load.cpp#L620); preflight or unwind mismatches. Include ancillary buffers, pin/allocator overhead and page cache before measuring net relief.
2. Port fields to [actual tier state](../.scratch/T003/basalt/include/basalt/core/expert_tier.hpp#L740), separate span presence from resident counts in [pipeline](../.scratch/T003/basalt/src/core/expert_tier_ram.cpp#L248), [landing and logs](../.scratch/T003/basalt/src/core/expert_tier_ram.cpp#L546) and [prompt regrowth](../.scratch/T003/basalt/src/core/expert_tier_plan.cpp#L866). Decide explicitly whether CPU-only fallback buffers need registration. Do not apply this patch to compact, peer, direct or split layouts.
3. No runtime safety follows from allocation alone. [Reader open](../.scratch/T003/basalt/src/core/expert_tier.cpp#L680) can be skipped when `cover_==0`; provide an independent fallback reader. Mask before [victim selection](../.scratch/T003/basalt/src/core/expert_tier_lookup.cpp#L471), prevent fixed-layer moves and [promotion](../.scratch/T003/basalt/src/core/expert_tier_lookup.cpp#L957), guard prompt copies; disabling the swap spare alone does not block extra slots. Implement [T128](ista-scheduler.md)'s worker lease, serial recovery, host join and invalidation before any live use. No measured RSS, worker, quality or speed result here.
