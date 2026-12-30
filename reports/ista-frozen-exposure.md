# T151 — One frozen GPU FP4 overlay across two histories

**Price 16 and 32 before scaling to 64.** Training once on T099 gives 32 pairs **4.72% / 4.26%** of held-out routed assignments and **39.35% / 38.57%** of visits (T099 / T073). At hypothetical net premiums of 25 µs per selected group and 50 µs per displaced group, gross overlay funding costs 2.13% / 2.50% throughput at 32, versus 3.54% / 4.16% at 64. This is a sensitivity, not measured headroom or a quality result.

### Fixed ranking and transfer

[Script](../scripts/ista_frozen_exposure.py) · [aggregate output](../.scratch/T151/aggregate.json). `umask 077; nice -n 10 python3 -IB scripts/ista_frozen_exposure.py > .scratch/T151/aggregate.json`. Reuse [T148](ista-quality-exposure.md) strict validation and chronological counter reconciliation for both captures. Rank all layer/expert pairs by **T099 first request only**, descending row assignment count, ascending lexicographic pair ties. Freeze one order and the placement simulations below before scoring either second request. No weights or per-ID output. T073 is a retrospective transfer check on an earlier capture, not a prospective trial. Each layer visit includes speculative work even if rejected; six assignments per verified row. No router weights or accepted-token exposure.

Top-K intersection counts with T073 first and both second requests are diagnostics only. Last column gives held-out assignments as % of hindsight top-K assignment maximum, not a deployment policy.

|K|T073 first overlap|T099 / T073 second overlap|% of hindsight rows T099 / T073|
|---:|---:|---:|---:|
|8|4|5 / 4|91.6 / 85.2|
|16|12|11 / 8|88.1 / 82.2|
|32|22|20 / 17|84.4 / 79.8|
|64|35|32 / 33|79.6 / 77.2|

Exposure transfers better than membership. Compared with training locally on T073 first, the frozen 64 reaches 100,285 vs 93,215 assignments there; at 16 it reaches 35,255 vs 37,092. No claim that T099 is generally a better training sample.

|Trace / K|Groups (main)|Assignments (%)|Layer visits (%)|Main assignments / main group|
|---|---:|---:|---:|---:|
|T099 8|3439 (3439)|8728 (1.53)|3109 (12.48)|2.54|
|16|6588 (6588)|15458 (2.71)|5227 (20.98)|2.35|
|32|12305 (12305)|26939 (4.72)|9807 (39.35)|2.19|
|64|21348 (21348)|44105 (7.73)|14230 (57.10)|2.07|
|T073 8|8019 (8019)|20195 (1.44)|7199 (12.50)|2.52|
|16|15269 (15245)|35255 (2.51)|12183 (21.15)|2.31|
|32|28000 (27938)|60008 (4.26)|22218 (38.57)|2.15|
|64|49542 (49377)|100285 (7.13)|33155 (57.56)|2.03|

T099 denominators 399,892 groups, 570,480 assignments, 24,920 visits; T073 992,686 / 1,407,120 / 57,600. Every selected non-main group was RAM, none refill. Group = one distinct expert in a visit, not one kernel launch. Main is actual GPU tier at use, not a persistent home guarantee.

### What pays for the overlay?

[Real v5 geometry](ista-placement.md) from SHA-checked T049 metadata: 6,912,000–9,861,120 B per source slot, **S = 299,151,360 B** for one slot across 40 layers. [T149](fp4-gpu.md) and this calculation agree on **18,800,640 B** per MXFP4 pair with scales. Unlike its uniform 56-slot illustration, use [T103](ista-exclusive.md) 31 primary homes, no copy funding, nonuniform K total. Assume separately compact allocations with a pooled payload budget; no extra metadata, scratch, transient, alignment or allocator charge. Not proof of fit.

|K|Gross FP4 B|Selected v5 equivalent B|Conditional replacement growth B|Extra IQ slots dropped per layer: gross / replace|
|---:|---:|---:|---:|---:|
|8|150,405,120|60,456,960|89,948,160|1 / 1|
|16|300,810,240|123,125,760|177,684,480|2 / 1|
|32|601,620,480|241,551,360|360,069,120|3 / 2|
|64|1,203,240,960|480,890,880|722,350,080|5 / 3|

Synthetic baseline: freeze the 31 highest training-row pairs within each layer (same ties). Gross overlay retains IQ backing even for selected pairs. Replacement first retires each selected IQ primary individually (all K fall in synthetic top 31), **only** if those slots can actually be compacted. Then in both cases drop `d = ceil(growth/S)` additional coldest remaining primaries per layer. Gross therefore keeps 31−d IQ slots/layer; replacement keeps 31−d minus local retirements. No released slack reused. Both pass byte neutrality; no selected pair counted as a victim. Not a stock planner or a claim that v5 can reclaim individual slots. Historical swaps and promotions are unobserved between uses.

Held-out uses of displaced identities, **groups / assignments**. Price every such group relative to the synthetic baseline, not just observed GPU uses; stock may already have served some on CPU. For example, at d=5 only 14,114 / 38,469 groups were observed main. No induced replacement-chain or file-IO simulation.

|d (victims)|T099|T073|
|---|---:|---:|
|1 (40)|3105 / 4192|8333 / 11248|
|2 (80)|6166 / 8371|17160 / 23534|
|3 (120)|9789 / 13190|26398 / 35919|
|5 (200)|16181 / 21866|43586 / 60015|

### Remaining speed budget

Fixed output length. For baseline decode D=36.5574 / 78.7860 s, speed-loss allowance b, selected premium p, G selected groups and V victim groups, remaining **µs per victim group** = `(10⁶ D b/(1−b) − p G)/V`. Delta includes net movement, service and synchronization after displaced baseline work, not raw kernel time. Both prices are hypothetical, additive with no overlap. Negative means the selected groups alone break the allowance. Each cell **3% / 5%**.

|Trace / K|Gross p=25|Replace p=25|Gross p=50|Replace p=50|
|---|---:|---:|---:|---:|
|T099 8|336 / 592|336 / 592|309 / 564|309 / 564|
|16|157 / 285|311 / 567|130 / 259|258 / 514|
|32|84 / 165|133 / 262|53 / 134|84 / 212|
|64|37 / 86|61 / 142|3.9 / 53|6.5 / 88|
|T073 8|268 / 474|268 / 474|244 / 449|244 / 449|
|16|120 / 219|247 / 452|98 / 197|201 / 406|
|32|66 / 131|101 / 201|39 / 104|60 / 160|
|64|27 / 67|45 / 110|−0.9 / 38|−1.5 / 63|

Test a fixed reference mapping through prefill, decode and fallback before assigning quality value. Require real allocator accounting, paired throughput and eviction tails under the same pressure. Do not infer RAM savings, quality or live speed from rank stability.
