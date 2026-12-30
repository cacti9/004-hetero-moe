# T101 — Precision vs pre-read mirror capacity (offline)

**BF16 is a useful control, not broad refill coverage.** Across all 40 layers, uniform BF16 mirrors admit complete visits of up to two groups containing **4.3% / 5.6%** of explicit wait on held-out T099 / T073 respectively. Allocating by first-request refill counts across each card instead raises that to **7.1% / 9.6%**. On the six layers sampled for real-anchor fidelity, BF16 skew reaches **6.4% / 8.0%**; one BFP8_B plus two BFP4_B projections already fits every expert there, reaching the two-group ceiling of **14.4% / 13.6%**. Lower precision cannot buy more coverage on those six layers. These are **wait shares on frozen traces, not savings**.

[T098](ista-real-fidelity.md) found 1.54% p95 weighted routed-sum error replacing one CPU slot with BF16-expanded IQ vs 29.00% for tuned BFP2_B plus gain on that sample. It did not establish deployment quality, text parity, or BFP8/4 accuracy. Start with a BF16 arithmetic control; test mixed-precision fidelity separately before trading for coverage. None of the tables assumes a kernel speed, format-specific execution support or proportional cost per byte.

## Footprint

[T052](ista-placement.md#evidence-and-geometry) per P150a: 34,178,731,008 B post-init minus 256 MiB staging, 1 GiB workspace and 600 MiB floor = **32,207,408,128 B** available. Two independent budgets, contiguous 20 layers/card; no borrowing. One expert has three 5120×2304 projections (down transposed), each 11,520 32×32 tiles. BF16 uses 2,048 B/tile. BFP_B stores 64 exponent bytes per tile in addition to payload, hence 1,088 / 576 / 320 B for 8 / 4 / 2 bits ([format audit](formats.md)). Projection lengths already align to 256 B. `844` charges one 8-bit projection and two 4-bit, identical storage whichever projection gets 8. Mirror weights only, no retained IQ copy on card. Extra allocation granularity, fragmentation or new scratch beyond reserves would reduce these capacities; near-full placements especially need verification.

|Weights|B/expert|Max experts/card (GiB used)|All: uniform/layer (GiB/card)|IQ: uniform/layer A/B (GiB A/B)|Six: uniform/layer (GiB/card)|
|---|---:|---:|---:|---:|---:|
|BF16|70,778,880|455 (29.993)|22 (29.004)|50/65 (29.663/29.993)|151 (29.861)|
|888|37,601,280|856 (29.976)|42 (29.416)|95/122 (29.941/29.906)|285 (29.941)|
|844|25,804,800|1,248 (29.993)|62 (29.800)|138/178 (29.848/29.945)|384 (27.686)|
|444|19,906,560|1,617 (29.978)|80 (29.663)|179/231 (29.867/29.978)|384 (21.357)|
|222|11,059,200|2,912 (29.993)|145 (29.869)|323/384 (29.941/27.686)|384 (11.865)|

**All** is a sensitivity assuming conversion across all source formats. **IQ** includes only the 16 all-IQ1_S layers (9/7 across cards), from SHA-checked [T049 metadata](../.scratch/T049/experts.layout), not mixed down types. [T093](iq-native.md) addresses this source format, not every layer’s fidelity. **Six** further restricts to the [T090 anchor layers](ista-capture.md) (3/3); even there only a sample of slots was evaluated. Subset scenarios redistribute each card's entire budget among eligible layers, capped at 384 experts/layer. Other layers remain in Basalt. These scopes are alternatives, not additive.

## Held-out observations

[Script](../scripts/ista_precision_capacity.py): `python3 -IBS scripts/ista_precision_capacity.py` → [private aggregates](../.scratch/T101/aggregate.json). [T099 strict shadow reader](../probes/ista_shadow/analyze.py) validates preview masks, allocations, promotion flags and T071 records; we additionally check layer bytes against T049. [T073 strict v2 reader](../probes/ista_trace_v2/decode.py) validates the earlier trace. Both reconciled against their own `on/{first,second}.jsonl` counters in chronological order before replay. Use validated pre-read masks for T099, observed ready + pending refill tags as a proxy for T073. Neither has mapped fallback. No per-ID output or weights needed.

|Capture|First / second windows|Test visits|Refill visits / groups|Explicit wait s|Unlimited storage all layers: ≤1 / ≤2 wait s|
|---|---:|---:|---:|---:|---:|
|[T099](ista-shadow-device.md)|665 / 623|24,920|5,365 / 7,015|9.628|5.444 / 8.140|
|[T073](ista-refill-replay.md)|1,998 / 1,440|57,600|11,128 / 14,753|20.446|11.286 / 16.795|

Train separately on each first request, test only its second. **Uniform** uses `floor(max experts/card ÷ eligible layers on card)`, capped at 384, ranked within layer by number of refill groups as in T075 (one per expert/visit, seed 75 shuffled ties). **Skew** pools layer/expert pairs by that same training count within each card, retaining within-layer tie order and randomly interleaving equal-count ties across layers (seed 101). Uses every whole slot up to scope saturation, including residual slots from rounding. No test-time adaptation, wait-based choice or second-request ranking. Not a fitted optimum. The two captures differ in trajectory, duration, cache history and instrumentation; do not pool as replicates.

Admit only nonempty refill sets **fully** mirrored with up to one or two distinct groups total on that layer's card. Two includes singleton visits, not two devices. No partial or over-limit credit. Admission does not know future wait: zero-wait visits still count. Entries below are **admitted visits / summed `wait_one` seconds**. Same all-test wait denominator regardless of scope. The T099 uniform 222 all-layer counts and exact waits reproduce the original shadow report. Aggregate JSON also gives admitted groups, zero-wait counts and exact bytes per card.

### T099 — pre-read shadow

|Scope|Weights|Uniform ≤1|Uniform ≤2|Skew ≤1|Skew ≤2|
|---|---|---:|---:|---:|---:|
|All|BF16|314 / 0.385|324 / 0.415|506 / 0.533|566 / 0.683|
|All|888|594 / 0.750|620 / 0.824|868 / 0.955|986 / 1.234|
|All|844|871 / 1.105|916 / 1.230|1,153 / 1.301|1,313 / 1.688|
|All|444|1,130 / 1.421|1,204 / 1.626|1,405 / 1.613|1,607 / 2.122|
|All|222|1,961 / 2.465|2,200 / 3.127|2,216 / 2.673|2,614 / 3.725|
|IQ|BF16|417 / 0.483|437 / 0.534|483 / 0.497|545 / 0.645|
|IQ|888|756 / 0.863|828 / 1.053|844 / 0.906|990 / 1.252|
|IQ|844|1,043 / 1.173|1,181 / 1.535|1,117 / 1.222|1,331 / 1.749|
|IQ|444|1,292 / 1.474|1,493 / 1.999|1,389 / 1.547|1,683 / 2.285|
|IQ|222|1,947 / 2.273|2,429 / 3.556|1,953 / 2.269|2,447 / 3.576|
|Six|BF16|371 / 0.406|422 / 0.528|406 / 0.418|496 / 0.614|
|Six|888|606 / 0.680|750 / 1.033|611 / 0.669|772 / 1.053|
|Six|844, 444, 222|754 / 0.859|966 / 1.391|754 / 0.859|966 / 1.391|

### T073 — observed refill proxy

|Scope|Weights|Uniform ≤1|Uniform ≤2|Skew ≤1|Skew ≤2|
|---|---|---:|---:|---:|---:|
|All|BF16|818 / 1.094|834 / 1.138|1,287 / 1.413|1,507 / 1.970|
|All|888|1,533 / 2.045|1,580 / 2.173|2,249 / 2.534|2,672 / 3.638|
|All|844|2,223 / 2.946|2,338 / 3.268|3,096 / 3.579|3,718 / 5.254|
|All|444|2,782 / 3.687|2,962 / 4.197|3,727 / 4.373|4,518 / 6.522|
|All|222|4,756 / 6.287|5,304 / 7.881|5,457 / 6.753|6,643 / 10.043|
|IQ|BF16|934 / 1.092|984 / 1.222|1,064 / 1.084|1,274 / 1.599|
|IQ|888|1,651 / 1.905|1,820 / 2.350|1,852 / 1.953|2,252 / 2.956|
|IQ|844|2,380 / 2.749|2,716 / 3.657|2,628 / 2.849|3,285 / 4.556|
|IQ|444|2,890 / 3.319|3,409 / 4.719|3,110 / 3.422|3,923 / 5.555|
|IQ|222|4,009 / 4.572|5,126 / 7.566|4,038 / 4.592|5,210 / 7.726|
|Six|BF16|832 / 0.924|970 / 1.274|939 / 0.946|1,228 / 1.642|
|Six|888|1,282 / 1.407|1,640 / 2.310|1,324 / 1.420|1,736 / 2.441|
|Six|844, 444, 222|1,473 / 1.636|1,929 / 2.787|1,473 / 1.636|1,929 / 2.787|

Pooling often helps, but is not guaranteed: six-layer T099 singleton 888 covers slightly less wait despite more visits. Broader format support does not automatically win under fixed budgets either: concentrating 444 on IQ layers beats all-layer uniform 444 for ≤2 in both traces. Actual bypass changes arrivals, victims and promotions; [T099](ista-shadow-device.md) already saw immediate RAM reuse. The sums measure host wait associated with selected visits, not exposed critical-path time. Neither worker availability, transfer/compute overlap, rerouting nor future refill divergence is simulated.
