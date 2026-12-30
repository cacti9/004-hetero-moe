# T153 / B17 — Frozen T151 hot sets on T097 anchors

**The 32-pair prefix intersects 25 of 432 slots, but just three distinct experts.** Those slots carry 6.10% of captured routed weight. Doubling the prefix adds two slots, two singleton experts and one newly affected anchor. This supports a small matched-row arithmetic check, not an estimate of policy quality or a reason to choose a prefix from T097.

## Selection and denominators

[Aggregate script](../scripts/ista_anchor_exposure.py) calls the [T151 implementation](../scripts/ista_frozen_exposure.py) unchanged: validate the T099 trace and reconcile both requests, rank all layer/expert pairs by first-request row assignments descending with ascending pair ties, and freeze the global prefixes **before loading T097**. Reconciled T151's T099 second-request assignment totals for all four prefixes. No filtering by capture layer before ranking, no backfilling, no ranking on T097, no selection by owner or route weight.

[Strict reader](../probes/ista_capture/decode.py) accepted the private [T097](ista-capture-device.md) file. Twelve windows × six sampled layers × row zero only = **72 anchors**, each with six distinct slots and unmodified FP32 router weights totaling approximately 1.5. **432 slots** (307 CPU, 125 GPU), **214 distinct layer/expert pairs**, total mass **108.0000004**. `Mass %` = sum of weights for prefix matches divided by the sum across all 432 slots, not an output-energy share. `Active mean` averages the selected fraction of each anchor's own six weights over affected anchors only. A window is counted once if any of its six anchors was affected.

|Frozen K|Slots / 432|Slot %|CPU / GPU|Selected mass|Mass %|Active mean %|Active anchors / 72|Windows / 12|
|---:|---:|---:|---:|---:|---:|---:|---:|---:|
|8|10|2.315|0 / 10|2.58445|2.393|17.23|10|10|
|16|18|4.167|0 / 18|4.60030|4.260|17.04|18|11|
|32|25|5.787|0 / 25|6.59040|6.102|17.57|25|11|
|64|27|6.250|1 / 26|7.10633|6.580|18.22|26|11|

### Distribution over all 72 anchors

|K|0 hits|1 hit|2 hits|3–6 hits|Selected mass (0,25%]|(25%,50%]|>50%|
|---:|---:|---:|---:|---:|---:|---:|---:|
|8|62|10|0|0|9|1|0|
|16|54|18|0|0|16|2|0|
|32|47|25|0|0|21|4|0|
|64|46|25|1|0|22|4|0|

Zero-hit anchors have zero selected mass. Prefixes are nested; the counts must not be added across K. Almost all matches were GPU-owned **on these anchors**; this says nothing about whether they were resident, fetched, on the critical path or the same owner elsewhere.

## Distinct coverage and official shard metadata

Verified the [T126](iq-source.md) local official index SHA-256 `defec104573adef334cdd62afa003f4b939dbfdd5b027c1b429b040a6972e05e`. Each of 15,360 target routed pairs has all six weight/scale tensor names in one indexed shard. They span 40 of 48 shards. The 214 observed pairs map to six shards. `In scope` counts prefix pairs on the six sampled layers, irrespective of whether their expert was routed. `Matched` requires an actual T097 intersection; `repeated` means ≥2 slots. Shard counts are distinct within each column and are **metadata only**.

|K|All prefix shards|In-scope pairs / shards|Matched pairs / shards|Matched % of K|Repeated pairs|Matched indexed tensors|
|---:|---:|---:|---:|---:|---:|---:|
|8|7|1 / 1|1 / 1|12.50|1|6|
|16|11|2 / 2|2 / 2|12.50|2|12|
|32|22|3 / 3|3 / 3|9.38|3|18|
|64|32|6 / 4|5 / 4|7.81|3|30|

A matching index name does not verify dtype, coordinate agreement, available local payload, or byte range; do not generalize one expert's alignment check. No model tensors were read or requested. These are **not** all-layer or accepted-token coverage estimates: T097 is a short, correlated trajectory with failed greedy off/on parity. The denominator differs from [T151](ista-frozen-exposure.md)'s all-row visits. Do not infer logits, quality or throughput from mass. For broader evidence, retain the frozen sets and collect independently authorized, wider layer and request coverage rather than promoting sampled hits.

## Reproduce

From repo root: `nice -n 10 taskset -c 2,3 python3 -IB scripts/ista_anchor_exposure.py`. Aggregate stdout only, one numerical thread, core dumps off. Rechecked prefix nesting counts, owner/anchor reconciliation, histograms and synthetic multi-hit, empty and nonuniform-weight cases. Inputs: strict T099/T097 readers, cached T049 layout metadata and T126 index only. No raw IDs, payloads, files or logs exported, no network, installs or device work.
