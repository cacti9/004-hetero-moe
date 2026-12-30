# T283 — Future-aware refill-set oracle

**Independent-visit ceiling, not a dispatch policy or measured savings.** With ideal knowledge at the previous layer's lookup and an uncontended dedicated 3 GB/s SSD payload link for *each* visit, only 1,002/4,994 T099 and 1,776/10,221 T073 leadable refill visits can receive their complete sets before lookup. Raising the rate to 8 GB/s gives 2,973 and 5,479. These are optimistic independent feasibility counts: simultaneous/overlapping reads are each given the entire link. Real shared-link scheduling can only remove opportunities under the same assumptions.

## Contract and calibration

[Reproducible script](../scripts/ista_forecast_oracle.py); [aggregate output](../.scratch/T283/aggregate.json). `umask 077; nice -n 10 python3 -IBS scripts/ista_forecast_oracle.py > .scratch/T283/aggregate.json`. Strict T099 shadow preview masks are reconciled to final refill tiers and layer byte metadata; T073 uses both pending and ready refill tiers as the pre-read proxy. Both decoders validate full chronological records and reconcile both request timing files. Only the **second** request is scored, including rejected verification work. T099 has 24,920 visits, 5,365 nonempty refill visits and 7,015 groups; T073 has 57,600, 11,128 and 14,753. No mapped/peer/other tier is accepted. The two traces have different instrumentation and trajectories, not independent replications.

For layer l>0, lead is `lookup_begin(l) − lookup_begin(l−1)` in the **same** validated window; the record stream proves the immediate predecessor and chronology. Layer 0 is explicitly excluded, not bridged across windows. Future knowledge includes exact full refill IDs and their eventual stock state, at no cost, with zero wrong work; neither prediction nor this state is actually available at the earlier lookup. The bytes are group count times the layer-specific T049 source expert bytes (verified by the metadata hash and T099 preview), not the compressed mirror sizes in [T129](ista-adaptive.md). A set qualifies only if **all** its source payload fits: `groups × bytes_per_expert ≤ rate × (lead + slack)`. No partial credit, zero-refill visits, downstream transfer/compute, storage IOPS, setup, contention, cache displacement, cancellation, capacity, or quality cost. Rates 1/3/8 are decimal GB/s hypothetical sustained payload, not calibrated SSD measurements. Added slack of 0.1 or 1 ms is hypothetical extra advance notice *before* the preceding lookup, not observed timing or a delay of the deadline. It may cross a window/request boundary; no feasible acquisition mechanism is asserted. T129's 3 GB/s is a hypothetical migration-link scenario, not evidence of SSD performance.

## Required payload rate for complete cover

Nearest-rank p50 / p95 / maximum GB/s across leadable, nonempty visits. Maximum is the **per-visit** rate necessary to cover every visit in the row if each independently gets that full rate, not sufficient shared-link bandwidth. Caps count the full stock set before filtering; ≤1 means exactly one. Layer-zero exclusions prevent any claim of covering *all* request refills.

|Trace|Full-set cap|All refill visits|l>0 denominator (l=0 excluded)|Lead p50/p95 ms|0 slack p50/p95/max GB/s|+0.1 ms max|+1 ms max|
|---|---|---:|---:|---:|---:|---:|---:|
|T099|all|5,365|4,994 (371)|1.255/4.495|6.70/22.94/112.84|80.13|23.85|
|T099|≤1|4,126|3,918 (208)|1.188/4.405|6.26/18.22/42.30|27.24|6.94|
|T099|≤2|5,061|4,757 (304)|1.231/4.472|6.49/20.53/74.49|53.35|15.53|
|T073|all|11,128|10,221 (907)|1.115/4.545|7.45/24.86/146.45|102.86|27.96|
|T073|≤1|8,520|8,080 (440)|1.062/4.354|7.01/19.54/42.63|27.37|7.60|
|T073|≤2|10,416|9,704 (712)|1.089/4.448|7.30/23.58/80.61|54.02|15.59|

No eligible observed lead is zero; the code treats zero lead as infinite required rate. Percentiles are per visit, not weighted by bytes or waits.

## Oracle eligibility and historical wait association

Each cell is **complete eligible visits / sum of their stock explicit wait seconds**; denominator is the corresponding l>0 count above. Explicit wait is a historical opportunity label, including zero-wait visits, and **not** predicted or measured savings. The total stock explicit waits across all visits are 9.628 s T099 and 20.446 s T073. Among leadable all-refill visits they are 9.019 s and 18.574 s respectively; ≤1: 5.294/10.974 s; ≤2: 7.800/15.860 s. Other waits and all layer-zero opportunities are excluded from the oracle sums.

|Trace / cap|Slack|1 GB/s|3 GB/s|8 GB/s|
|---|---:|---:|---:|---:|
|T099 all|0|19 / 0.017|1,002 / 1.231|2,973 / 4.370|
|T099 ≤1|0|19 / 0.017|947 / 1.078|2,556 / 3.101|
|T099 ≤2|0|19 / 0.017|998 / 1.213|2,919 / 4.114|
|T073 all|0|57 / 0.040|1,776 / 2.110|5,479 / 8.117|
|T073 ≤1|0|57 / 0.040|1,658 / 1.770|4,690 / 5.584|
|T073 ≤2|0|57 / 0.040|1,760 / 2.037|5,324 / 7.332|
|T099 all|+0.1 ms|19 / 0.017|1,093 / 1.359|3,238 / 4.817|
|T099 all|+1 ms|60 / 0.048|1,691 / 2.130|4,715 / 7.809|
|T073 all|+0.1 ms|59 / 0.042|1,973 / 2.370|6,119 / 9.144|
|T073 all|+1 ms|146 / 0.116|3,067 / 3.862|9,545 / 15.733|

The aggregate output includes every cap/slack/rate combination. This oracle is an upper bound only for the stated independent full-source-read model, not for approaches with persistent prior residency, smaller payloads or different deadlines. Existing ready refills may already be in flight, and stock wait attribution cannot prove that pre-reading would remove wait; replayed changes would alter future state and routing. Synthetic tests exercise whole-set caps, exact boundaries, zero lead and slack; decoder/timing and T101 count reconciliations run on every invocation. No device, engine, model, network, or raw export was used.
