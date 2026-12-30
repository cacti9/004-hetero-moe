# T162 — Does the four-group GPU control price the frozen FP4 overlay?

**No.** For the [T151](ista-frozen-exposure.md) 32-pair subset, only **14 of 9,807** T099 and **13 of 22,218** T073 affected visits match [T154](fp4-gpu-control.md)'s IQ type and four equal group lengths, even ignoring token identity and window width. A deliberately loose nearby match reaches 4.90% / 2.01%. Keep T154 for arithmetic and paired split diagnostics; do not multiply its mixed-minus-all-IQ cost by selected groups.

## Trace boundary and shape counts

[Script](../scripts/ista_mixed_shapes.py) · [aggregate histograms, templates and weights](../.scratch/T162/aggregate.json). `umask 077; nice -n 10 python3 -IB scripts/ista_mixed_shapes.py > .scratch/T162/aggregate.json`. Offline only. Reused T148/T144 strict readers, T049 layout hash and chronological server reconciliation. T099 request one ranks by total routed assignments with lexicographic ties; freeze K=16/32 for both second requests. All four T151 selected visit, group and assignment totals reproduced. No weights, runtime or device work.

Visit = one affected layer in one verification window, including rejected work. Columns below count visits. Source type = gate/up and down v5 type codes; 19 IQ1_S, 29 IQ1_M, 16/17/22 IQ2_XXS/XS/S. Other main = **all unselected observed main** groups in that visit. Selected includes all owners; T073 has 24 / 62 selected RAM groups, one per such visit; neither trace has selected refills. Exclude these visits from matching but keep in denominators.

|Trace K|Visits|1 / 2 / 3 selected groups|19/19|19/16|16/16|19/22|19/17|19/29|Other main avg (nonuniform visits)|
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
|T099 16|5227|3866 / 1361 / 0|1881|2450|581|315|0|0|9.75 (4869)|
|T099 32|9807|7425 / 2266 / 116|3605|3227|581|965|444|985|9.71 (9049)|
|T073 16|12183|9097 / 3086 / 0|4400|5744|1194|845|0|0|10.59 (11773)|
|T073 32|22218|16865 / 4924 / 429|8232|7428|1194|2135|1105|2124|10.63 (21373)|

Full multiplicity histogram: **groups** with exactly M assignments, not window width. At K32, selected main lengths themselves differ within 1,640 / 3,671 visits. Other-main counts range 0–28 at K32, versus T154's three.

|Trace K / bucket|M1|2|3|4|5|6|7|8|
|---|---:|---:|---:|---:|---:|---:|---:|---:|
|T099 16 selected|2055|2129|1198|701|307|180|12|6|
|other main|31719|12240|4361|1817|580|236|19|4|
|T099 32 selected|4329|4075|2111|1113|416|239|15|7|
|other main|60237|22151|7995|3260|1066|434|43|11|
|T073 16 selected|4994|4368|3439|1590|539|246|67|26|
|other main|81959|29393|11837|4070|1218|358|106|28|
|T073 32 selected|10503|8297|5617|2421|736|317|78|31|
|other main|152368|53401|20500|7013|2106|640|178|39|

### Match definitions

T154 mixed = one selected main group plus three others, all M=1,2,4 or 8, source 19/19. **Exact** compares these multiplicities, **width** additionally requires window rows=M. Counts cannot prove identical token prefixes, order or scatter. **Near** ignores width like exact, allows selected length error ≤1 and other-main sorted zero-padded L1 distance ≤3 to `[M,M,M]`, other count difference ≤2. Same source, bucket presence, selected count and exact-cap MX path predicate. Near includes exact. Type-blind columns relax source only. Isolated column checks one selected 19/19 group of supported M ignoring other-main lengths, not a match for whole-visit cost.

|Trace K|Isolated|Exact / width|Near|Type-blind exact / near|
|---|---:|---:|---:|---:|
|T099 16|1125|6 / 4|226|10 / 523|
|T099 32|2063|14 / 6|481|40 / 1149|
|T073 16|2545|8 / 7|193|17 / 425|
|T073 32|4729|13 / 10|446|24 / 966|

## Proposed 32 + 8 synthetic suite

Aggregate signature `(source types, window width, sorted selected-main lengths, sorted other-main lengths, nonmain selected lengths)`. Train core candidates require ≥5 identical signatures in at least one T099-first prefix, with no selected nonmain. Pool both K histograms for design only (nested, not independent). Greedily take 32 maximizing additional **visit** mass; ties by exact pool count then ascending signature. Use near rule above with width difference ≤1 and sorted selected L1 ≤1 for multi-group templates. First matching template receives that visit's weight; no double counting. JSON `templates[i]` and each block's `weights[i]` are aligned counts. Training weights define the planned comparison; holdout weights only diagnose transfer. No trace identifiers or token sequences.

Example: template 1 is 19/19, width 2, selected `[2]`, other `[2,2,1,1,1,1]`, training weights 572 / 929. Template 3 is 19/16, width 2, selected `[2,1]`, other `[2,2,1,1,1]`, weights 269 / 325. Synthesize token positions by walking a cyclic width-sized ring in group order; validated unique positions per group and ≤6 assignments/token. Preserve identical token destinations in all-IQ, split-IQ and mixed runs. Fill unused positions with guarded sentinels. Recompute plan, scratch and output sizes rather than inheriting T154's four groups / 32 entries.

Eight additional **stress** cases cross 19/19 and 19/16 with width/selected = `6:[5]`, `6:[4,3]`, `6:[4,4]`, `8:[5,4,3]`, each with other `[4,3,3,2,2,2,1×8]`. Include even zero-weight cases as path checks. At exact MX caps, [cp.async envelope](../.scratch/T003/basalt/src/kernels/cuda/iq_kernels.cu#L525) requires ≥2 groups, ≥8 entries and either ≥4 groups or ≥4 entries/group on average. K32 observed main counts satisfy this in 136 / 305 visits. Actual caps, chain settings and launch path must be verified, not inferred.

|History K|Exact 40 visits|Near visits %, first 16 / 32 / 40|Near 40 selected groups %|Near 40 assignments %|
|---|---:|---:|---:|---:|
|Train 16|183 / 6400|45.30 / 54.11 / 55.16|50.53|40.73|
|Train 32|308 / 11920|41.69 / 50.22 / 50.91|46.09|37.97|
|T099 16|102 / 5227|35.13 / 44.77 / 46.57|44.00|36.45|
|T099 32|160 / 9807|34.24 / 43.13 / 44.10|41.09|34.66|
|T073 16|120 / 12183|28.38 / 39.48 / 40.52|36.37|33.44|
|T073 32|221 / 22218|26.77 / 37.40 / 38.01|33.99|31.43|

## Price only what is supported

For each template, locality and block, pair **mixed − all-IQ per visit**; split-IQ − all-IQ plus mixed − split-IQ diagnoses the same total. Same stream, actual IQ type pairs, same input quantization, validated bucket capacities and counterbalanced orders. Keep host and device clocks separate. Sum visit counts × paired deltas for covered strata only. Near is **not timing equivalence**: require independent within-stratum variation tests before interpolation. Keep unsupported visits, CPU-to-GPU movement, routing, joins and displacement separate; never normalize covered work up to a whole request or silently zero the rest. More than half of held-out visits lack even a near match. A direct claim needs a larger independently validated sample or actual paired visit replay.

For scale only, given T151 gross-overlay victims V and hypothetical 50 µs incremental cost each, remaining **mean µs per affected visit** for all other changes at 3% / 5% loss = `(D_us × b/(1−b) − 50V)/visits`. T099 K16 **157 / 309**, K32 **65 / 146**; T073 K16 **130 / 270**, K32 **50 / 127**. These are thresholds, not measured deltas. Resolve [T159](fp4-gpu-review.md) launch attribution, stress validation, teardown and independent admission blockers first. No pricing, quality, prefill or deployment conclusion follows from this suite alone.
