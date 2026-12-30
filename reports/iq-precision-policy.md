# T123 / B03 — Is calibration sensitivity more useful than frequency?

**Not established.** At the primary matched capacity, sensitivity-based reallocation lowered mean held-out routed error vs uniform (10.495% vs 11.104%) but worsened p95 (17.341% vs 15.535%) and lost on mean to the fixed frequency control (10.133%). At a slightly higher budget it beat frequency on mean by 0.230 percentage points, with 23/36 tied anchors and equal p95. No policy selection or deployment claim. [T097](ista-capture-device.md) is one trajectory with failed off/on greedy output parity.

## Support audit before policy scoring

Split by **complete windows**: 1–6 calibration; 7–12 evaluation. Six layers/window, all six slots/anchor together. Each side has 36 anchors / 216 slots. Keys mean distinct (layer, expert) pairs. [Strict T090 reader](../probes/ista_capture/decode.py) validates the whole private file first. Only support counts, not held-out errors, were examined before fixing the [design](../.scratch/T123/design.md). This is a retrospective split: [T100](ista-precision.md) whole-trajectory aggregates were already known. No use of held-out outputs or frequencies to choose layouts, budgets, eligibility or tie breaks.

|Minimum calibration occurrences (pooled owners)|Calibration keys|Also in evaluation|Evaluation slots / 216|Anchors / 36|CPU evaluation slots / 151|
|---:|---:|---:|---:|---:|---:|
|1|125|46|99|35|63|
|2|50|26|65|33|32|
|3|22|15|38|25|18|
|4|13|11|22|17|9|

75/125 training keys are singletons. Of 135 evaluation keys, 89 are unseen. Require two calibration uses for personalization, so only **30.1% of all evaluation slots**, **21.2% of CPU slots**, and just 26 keys (14 for CPU) can exercise personalized layouts. The other 151 slots use a common fixed fallback. Coverage is not independent replication: most anchors include both personalized and unchanged slots, and two occurrences are not a stable sensitivity estimate.

## Frozen allocations and bytes

- [Policy code](../probes/iq_precision_policy/policy.py), [T100 converter and forward pass](../probes/ista_precision/screen.py), [T098 reductions](../probes/ista_real_fidelity/run.py). All eight combinations of 4 = BFP4_B and 8 = BFP8_B in **gate/up/down** order, same BF16 input, hidden and four down-partial boundaries. No scaling or fitting of weights. Only layout assignment uses calibration.
- For every observed key and layout, sum `weight² × ||candidate slot − native slot||² / ||native routed sum||²` over its calibration occurrences. Native means the captured owner-specific unweighted output. This additive approximation omits cross terms between slots. A global one-upgrade fallback minimizing aggregate calibration loss is **448**. Every unseen or singleton expert gets this same resident layout for every policy. No evaluation-time miss selection, backups or borrowing. Frequency-only refers to how eligible upgrades are allocated; all arms share the same calibration-derived fallback.
- [T101](ista-precision-capacity.md) six-layer scope: two independent card budgets of 32,207,408,128 B. Each pays 3 × 384 full layouts, including unused keys. Of 2,304 keys, **2,179 unseen during calibration**, 75 singletons, 25 eligible per card. Baseline 444 costs 3 × 11,520 × 576 = **19,906,560 B**; each projection upgraded adds 11,520 × (1,088−576) = **5,898,240 B**. Includes exponent bytes; all projection lengths are 256 B aligned. Charge 16 B per key for a hypothetical offset/format directory (18,432 B/card); allocations checked explicitly. No fragmentation, retained on-card IQ copy, or unmodeled scratch included. Other layers excluded, not free residency across the model.
- **Budget 1:** exactly 1,152 upgrades/card, one per fallback and 25 across eligible experts; **29,727,148,032 B/card**. **Budget 2:** 1,177 upgrades/card, one per fallback and 50 across eligible experts; **29,874,604,032 B/card**. Two per *all* experts would exceed the cap. Each budget is identical across compared policies, not a post-test fit to exhaust the available card.
- **Uniform:** same number of upgrades per eligible expert, same projection assignment chosen by pooled calibration loss (448 for budget 1, 488 for budget 2). Budget 1 is uniform over the full population; budget 2 is uniform only within the eligible tier because fallback stays fixed. **Frequency:** rank eligible keys per card by calibration count alone, assign whole 888s first and randomly ordered residual upgrades then 444; fixed seed 123/124, plus 63 predetermined alternate tie seeds, not best-of-64. **Projection:** retain uniform per-key upgrade count, choose individual lowest calibration loss layout. **Adaptive:** exact dynamic program over eligible experts on each card, minimizing additive calibration loss at exact upgrade count. Eligible aggregate mixes at budget 1: 25×444, 11×448, 2×848, 1×488, 11×888; budget 2: 9×444, 11×448, 1×488, 29×888. All plans and tie variants frozen in immutable maps before computing any held-out predictions; no online updates.

## Paired held-out results

Each observation is `100 × ||substituted sum − native sum||₂ / ||native sum||₂`. All six original FP32 weights in router order; CPU-only substitutes CPU slots, leaving GPU outputs native under the **same** allocations. Full routed-only sum, not the shared term or device output. FP64 metrics, linear percentiles. Every row below compares the same 36 held-out anchors, including fallback-only cases. `Δ` is mean of within-anchor error differences in percentage points (negative better); W/T/L counts lower/equal/higher anchor error. Primary endpoint is all-slot, budget 1.

|Budget|Policy|Mean %|Median %|p95 %|Max %|Δ vs uniform; W/T/L|Δ vs frequency; W/T/L|
|---|---|---:|---:|---:|---:|---|---|
|1|Uniform|11.104|11.693|15.535|17.000|—|—|
|1|Frequency|10.133|10.158|15.458|17.067|—|—|
|1|Projection|11.104|11.693|15.535|17.000|−0.00017; 1/35/0|+0.971; 16/3/17|
|1|Adaptive|10.495|10.265|17.341|19.098|−0.609; 18/7/11|+0.362; 18/10/8|
|2|Uniform|9.831|10.429|13.527|15.359|—|—|
|2|Frequency|8.676|8.233|13.420|15.359|—|—|
|2|Projection|9.847|10.453|13.576|15.359|+0.016; 13/9/14|+1.170; 10/3/23|
|2|Adaptive|8.447|8.428|13.420|15.359|−1.384; 24/3/9|−0.230; 7/23/6|

Budget 1 projection-only changed **one** evaluated slot vs uniform. Adaptive changed 53, with paired p95 penalties of +3.151 points vs uniform and +10.777 vs frequency; the worst paired loss vs frequency was +12.328. It beat frequency on average in only 3/6 windows. Budget 2 adaptive changed 65 slots vs uniform, beat frequency in 4/6 windows and had a +0.562-point paired p95 penalty vs frequency. These percentiles of differences are not differences of percentiles. Frequency tie ordering matters: adaptive beat 46/64 tie seeds on mean error at budget 1, 62/64 at budget 2; tie seeds are not new samples.

|Budget|CPU only|Mean %|Median %|p95 %|Max %|Δ vs uniform; W/T/L|Δ vs frequency; W/T/L|
|---|---|---:|---:|---:|---:|---|---|
|1|Uniform|8.408|7.687|13.566|15.359|—|—|
|1|Frequency|8.362|7.598|13.837|15.359|—|—|
|1|Projection|8.408|7.687|13.566|15.359|≈0; 1/35/0|+0.046; 12/17/7|
|1|Adaptive|7.875|6.902|13.417|15.359|−0.533; 13/17/6|−0.487; 15/21/0|
|2|Uniform|7.797|6.922|13.417|15.359|—|—|
|2|Frequency|7.312|6.506|13.417|15.359|—|—|
|2|Projection|7.819|7.257|13.417|15.359|+0.023; 8/20/8|+0.507; 6/12/18|
|2|Adaptive|7.037|6.185|13.417|15.359|−0.760; 20/12/4|−0.276; 7/25/4|

The CPU-only result is encouraging but secondary: only 32 eligible slots on 24 anchors, and T097 is not a refill trace. Neither error reduction nor this notional byte budget estimates latency, transfer coverage, quality, or dispatch feasibility.

## Next sampling and checks

Six held-out windows cannot establish cross-request transfer. At 36 anchors the upper 5% corresponds to about two anchors. Before any B17 claim, authorize separate synthetic-request cohorts with calibration-only assignments, untouched evaluation requests and a predeclared tail criterion. As planning floors, target ≥400 held-out anchors (≈20 observations in the upper 5% before clustering), ≥100 distinct recurring keys and ≥200 eligible CPU slots across multiple independent requests; at the present 32/36 eligible CPU slots per anchor, that last count alone takes ~225 anchors. Require more training where needed: four observations per all 384 experts need at least 256 windows per layer even under perfectly balanced top-six routing. Report support by request and resample whole requests, not slots. Do not pick the better budget from this single suffix.

`bash probes/iq_precision_policy/offline.sh coverage` (no pack reads), `bash probes/iq_precision_policy/offline.sh test`, `bash probes/iq_precision_policy/offline.sh real` with existing private inputs and T100 dependencies. [Wrapper](../probes/iq_precision_policy/offline.sh) nice +10, ≤2 CPUs, no core or bytecode dumps. Synthetic checks before every run: brute-force agreement for all 13 feasible four-key budgets, all eight layouts vs T054, paired scoring and exact billing. Real run ~58 s; [T096 pack checks](../probes/ista_alignment/check.py), 214 read-only expert slices once (1,479,168,000 B plus metadata), training bytes cached only in RAM. Counts and paired means reconciled. [Aggregate only](../.scratch/T123/aggregate.json); no persisted private inputs, assignments or prediction arrays. No devices, network, installs or campaign changes.
