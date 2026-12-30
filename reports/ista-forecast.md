# T282 — prior-layer refill forecasts

**Do not treat these forecasts as an effective prefetch policy.** The best two-entry association arm recalls only 2.61% / 2.58% of actual refill groups, with 362.8 / 838.8 GB of incorrect source-format predictions on T099 / T073. These are offline wrong-work charges, not measured transfers or speedups.

## Frozen contract

[Script](../scripts/ista_forecast.py); [aggregate only](../.scratch/T282/aggregate.json). For each trace separately, train on its first request through terminal; score every second-request visit, including rejected verification work. Strict T099 shadow and T073 v2 readers validate checksums, complete ordering, request boundaries and timing-file reconciliation; T099 also checks layer source bytes and preview mask against refill tiers. T073 ready plus pending refills are a pre-read proxy. Layer 0 always predicts nothing; its actual refills remain misses. No model payload, device, engine, network, timing-driven training or held-out tuning.

For layer l>0, association scores each candidate by training co-occurrences of its refill with each routed expert at l−1, divided by total training occurrences of those prior experts. Frequency is per-layer refill visits divided by training visits. Rank positive counts descending, expert ID for ties; predict at most one or two. The predeclared gated two-entry variants require score ≥0.25; this is a training proxy, not calibrated precision. Previous-window baseline predicts the first one/two prior-window same-layer refills in ID order; state resets at request boundary. No-action predicts none. Predictions use frozen first-request statistics, observed prior-layer routing, and only already-completed same-layer history; current target and waits are not predictor inputs. The prior window's layer 0 is deliberately not forecast either.

Precision = correct/predicted; recall = correct/all actual refill groups, including layer 0. Each prediction is charged the T049 source expert bytes for its layer, including incorrect predictions; no caching or deduplication credit. Eligible means the **entire nonempty** actual refill set is predicted, even at zero wait. The sum of observed whole-visit waits is a historical ceiling label, not an attainable saving or timing benefit. No arrivals, bandwidth, capacity, interference or changed future are modeled.

|Trace / policy|Correct / incorrect / missed|Precision %|Recall %|Correct / wrong GB|Eligible visits / historical wait s|
|---|---:|---:|---:|---:|---:|
|T099 none|0 / 0 / 7015|—|0|0 / 0|0 / 0|
|T099 frequency 1|16 / 24281 / 6999|0.066|0.228|0.116 / 181.949|12 / 0.013|
|T099 frequency 2|30 / 48564 / 6985|0.062|0.428|0.219 / 363.911|21 / 0.023|
|T099 association 1|90 / 24207 / 6925|0.370|1.283|0.665 / 181.401|54 / 0.079|
|T099 association 2|183 / 48411 / 6832|0.377|2.609|1.347 / 362.783|116 / 0.174|
|T099 previous 1 / 2|0 / 4988 / 7015; 0 / 6064 / 7015|0|0|0 / 36.734; 0 / 44.586|0 / 0|
|T073 none|0 / 0 / 14753|—|0|0 / 0|0 / 0|
|T073 frequency 1|54 / 56106 / 14699|0.096|0.366|0.404 / 420.421|29 / 0.042|
|T073 frequency 2|116 / 112204 / 14637|0.103|0.786|0.866 / 840.783|72 / 0.097|
|T073 association 1|222 / 55938 / 14531|0.395|1.505|1.641 / 419.183|125 / 0.165|
|T073 association 2|381 / 111939 / 14372|0.339|2.583|2.814 / 838.835|224 / 0.310|
|T073 previous 1 / 2|0 / 10212 / 14753; 0 / 12353 / 14753|0|0|0 / 75.331; 0 / 90.919|0 / 0|

Both gated variants predicted nothing on both traces: same counts and eligibility as no-action, undefined precision. Bytes are decimal GB; exact values and missed-byte charges are in the aggregate. Test reconciliation: T099 24,920 visits, 5,365 nonempty, 7,015 refills, 9.627805002 s wait; T073 57,600, 11,128, 14,753, 20.445780429 s. Captures are different trajectories/instrumentation, not independent replicates.

Verification: `umask 077; ulimit -v 3145728; nice -n 10 python3 -IBS scripts/ista_forecast.py > .scratch/T282/aggregate.json`. Single CPU process; decoder reconciliation, fixed total/wait checks, prediction and byte conservation, and synthetic layer-zero, gating, tie and ranking assertions passed. This does not validate real-time availability or causally estimate savings.
