# T175 — One P150a while retaining file homes

**Try the smaller RAM cache without TT first.** It releases exactly the same planned bytes. If the resulting spill is costly, test moving the displaced RAM tail to TT: at 48 slots × 16 IQ layers this preserves the original static spill set for **4.9375 GiB** gross planned relief. The coldest placement instead leaves 11,902 / 32,092 file groups vs 7,196 / 17,206 for tail. The price of tail is 6,084 / 17,537 TT groups; there is no evidence here that servicing them beats spill. File-first cannot fit this cut on one card.

## Static experiment

`nice -n 10 taskset -c 6 python3 -IB scripts/ista_keep_spill.py > .scratch/T175/aggregate.json` ([script](../scripts/ista_keep_spill.py), [aggregate](../.scratch/T175/aggregate.json)). Reused [T144 strict readers](../scripts/ista_static_frontier.py) and [T101 pinned layout](../scripts/ista_precision_capacity.py); T099 shadow and T073 v2 both reconciled against their server counters. Separately rank each layer by first-request distinct expert-group occurrences, shuffled ties seed 75 as [T103](ista-exclusive.md); freeze before scoring request two (623 / 1,440 windows). Preset scopes: T103 four-anchor subset or all 16 IQ1_S layers. No routing IDs saved. Counts below cover only affected layers; other layers unchanged.

Of 384 homes/layer keep hottest 31 main, next `H−d` RAM (H=222 / 223). Original static file set F = coldest 131 / 130; D = d lowest-ranked original RAM homes. Smaller-cache **none** sends F+D to file; **full** sends both to TT (file-first); **cold** sends coldest d of F to TT and leaves all D on file; **tail** sends D to TT and leaves F on file. Thus file+TT groups are invariant at fixed cut, and tail preserves original static file demand by construction, not prediction. No duplicates. Gross host cut uses `ceil₂MiB((H+1)×6,912,000) − ceil₂MiB((H−d+1)×6,912,000)` per selected layer including spare, no regrowth. Requires a changed allocator, not measured RSS. Single pooled P150a budget 32,207,408,128 B / 37,601,280 B per BFP8_B expert = 856 slots; no second card, extra workspace or fragmentation allowance.

## Held demand

Each cell is **file / TT distinct groups**, not assignments or measured reads. Uncut file groups: four layers 2,287 / 4,890; sixteen 7,196 / 17,206 (T099 / T073). Slots = partial (either cold or tail) vs full.

|Trace|Layers × d|GiB|Slots partial vs full|None|Full|Cold|Tail|
|---|---:|---:|---:|---:|---:|---:|---:|
|T099|4 × 16|0.406|64 vs 588|2773 / 0|0 / 2773|2658 / 115|2287 / 486|
|T073|4 × 16|0.414|64 vs 584|6276 / 0|0 / 6276|6109 / 167|4890 / 1386|
|T099|4 × 48|1.234|192 vs 716|4021 / 0|0 / 4021|3618 / 403|2287 / 1734|
|T073|4 × 48|1.234|192 vs 712|9491 / 0|0 / 9491|8700 / 791|4890 / 4601|
|T099|4 × 80|2.055|320 vs 844|5670 / 0|0 / 5670|4725 / 945|2287 / 3383|
|T073|4 × 80|2.063|320 vs 840|15202 / 0|0 / 15202|13290 / 1912|4890 / 10312|
|T099|16 × 48|4.938|768 vs 2864|13280 / 0|infeasible|11902 / 1378|7196 / 6084|
|T073|16 × 48|4.938|768 vs 2848|34743 / 0|infeasible|32092 / 2651|17206 / 17537|

## Service sensitivity, d=48

Serialize selected groups within each visit, no queue carry. Sum positive overruns past **historical** lookup_end→file_done, no slack banking. Charges: hypothetical 200 or 600 µs/group, or [T105](expert-bfp8-device.md) isolated IQ1_S-derived staged BFP8_B p50 or p95 at rows rounded up to 1/2/4/8. Repeated p95 is a stress input, not an estimated percentile. Active = TT visits; both = also static spill. All times seconds, rounded; 0.000 can hide small overruns. None has zero TT service.

|Trace / layers / policy|Active / both|p50 total|Excess 200 / p50 / p95 / 600|
|---|---:|---:|---:|
|T099 4 full|1721 / 0|1.572|0.008 / 0.104 / 0.120 / 0.394|
|T099 4 cold|346 / 279|0.158|0.000 / 0.000 / 0.000 / 0.003|
|T099 4 tail|1101 / 686|0.678|0.001 / 0.015 / 0.018 / 0.076|
|T073 4 full|3743 / 0|3.710|0.007 / 0.255 / 0.299 / 1.011|
|T073 4 cold|691 / 601|0.309|0.000 / 0.001 / 0.001 / 0.005|
|T073 4 tail|2737 / 1709|1.798|0.001 / 0.041 / 0.050 / 0.225|
|T099 16 cold|1217 / 880|0.539|0.001 / 0.010 / 0.011 / 0.038|
|T099 16 tail|4164 / 2302|2.378|0.003 / 0.053 / 0.063 / 0.263|
|T073 16 cold|2381 / 1873|1.039|0.005 / 0.041 / 0.045 / 0.133|
|T073 16 tail|10832 / 6041|6.858|0.020 / 0.310 / 0.362 / 1.325|

Not a decode estimate: new file and CPU schedules alter these deadlines. Need dynamic promotion/eviction and refill replay against the equal-cut no-TT control, actual reads/waits and integrated dispatch/join measurements. Prove prefill access and bounded fallback without restoring host copies (16-layer tail exceeds two jobs on 405 / 1,578 visits), verify net memory incl. staging/page cache, and check conversion quality before deployment.
