# T314 — RAM-equivalent price of redundant-first eviction

Under the T309 fixed-GPU, **no-card** surrogate, the smallest uniform redundant-first RAM cap in the complete **175–222 inclusive** sweep that is no worse in *both held file bytes and file-active visits on both histories* is **198** against LRU 204, and **214** against LRU 222. These are separate comparisons, not interchangeable thresholds. A match means each of the four held metrics is ≤ its own same-history LRU baseline. All caps from each threshold through 222 pass; every smaller cap in the declared range fails at least one metric. T073 held bytes are the binding failure immediately below both thresholds.

[Script](../scripts/ista_duplicate_price.py) · [complete aggregate receipt](../.scratch/T314/aggregate.json). Reproduce from repository root: `umask 077; ulimit -c 0; OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 nice -n 10 taskset -c 6 python3 -B scripts/ista_duplicate_price.py > .scratch/T314/aggregate.json`. CPU 6 was allowed on this host; choose one allowed CPU elsewhere. This uses only existing authenticated metadata and strict historical traces, no devices, model, or network. T073 is retrospective transfer, not a prospective trial. No timing or production claim is made.

## Results

Each cell is nominal file bytes in decimal GB / file-active visits; exact byte counts and all caps are in the receipt. Each arm independently replays its own first request and carries its own state into held. First-request values are also shown, **not** used to select the thresholds.

|History|Policy / cap|First GB / visits|Held GB / visits|
|---|---|---:|---:|
|T099|LRU 204|65.564 / 6,769|64.875 / 6,591|
|T099|redundant 198|55.205 / 5,799|60.803 / 6,186|
|T099|redundant 197|56.115 / 5,876|61.893 / 6,283|
|T073|LRU 204|156.959 / 16,561|140.218 / 14,150|
|T073|redundant 198|139.567 / 14,834|139.623 / 13,928|
|T073|redundant 197|142.092 / 15,066|142.850 / 14,172|
|T099|LRU 222|50.328 / 5,471|47.911 / 5,170|
|T099|redundant 214|41.746 / 4,625|44.221 / 4,805|
|T099|redundant 213|42.459 / 4,686|45.211 / 4,893|
|T073|LRU 222|116.011 / 12,875|97.213 / 10,532|
|T073|redundant 214|100.945 / 11,356|95.922 / 10,225|
|T073|redundant 213|103.086 / 11,554|98.227 / 10,452|

At both selected thresholds the first request also improves both metrics on both traces relative to the corresponding LRU baseline; this is an additional observed check, not a general cold-start guarantee. Although cache policy comparisons need not be monotone in capacity, in this particular full sweep **none** of the four first/held bytes/visits series on either trace increases between adjacent caps. The threshold was nevertheless found by enumerating all caps, not binary search or a monotonicity assumption.

## Accounting and reconciliation

T298's allocation envelope charges **one spare per layer** and independently rounds each layer's `(cap + 1) × blob bytes` to 2 MiB. Under that accounting, 204 → 198 changes padded allocation from 61,350,084,608 to 59,550,728,192 bytes, an equivalent **1.676 GiB**; 222 → 214 changes 66,739,765,248 to 64,355,303,424 bytes, **2.221 GiB**. Before padding the differences are 1.672 and 2.229 GiB respectively. These are **capacity-price equivalents**, not actual RSS, allocator, pinned-memory or physical relief: a different engine allocation and implementation would need measurement. Uniform one-cap changes across the sweep cost 0.246–0.316 GiB padded, depending on 2 MiB layer rounding; near the thresholds, adding 198→199 costs 0.309 GiB and 214→215 costs 0.258 GiB. Thresholds are sensitive to workload, baseline, metrics, initial state and rounding; no extrapolation beyond this range is justified.

At equal cap 204, the new replay exactly reproduces every held aggregate field in [T309](ista-frozen-ram.md) for both redundant-first and LRU on each history, including duplicate counts. The redundant-first 204 held results are T099 **54.231 GB / 5,660** and T073 **121.670 GB / 12,457**, consistent with its same-cap policy advantage; 198 asks a different question, exchanging some of that advantage for modeled capacity. The 222 LRU baseline is independently replayed here rather than inferred from 204.

## Method and checks

As in T309, profile ranks 0–32 are fixed GPU primaries, ranks 33–56 are fixed GPU copies, and the next `cap` RAM slots include those copies at startup. LRU stamps all RAM hits including GPU copies; a GPU hit never refills RAM. The whole visit is protected, no card exists, and redundant-first selects an eligible resident copy before LRU among remaining candidates. Nominal file bytes are modeled file groups times the layer blob size; active is visits with at least one modeled file group. The strict reader checks the existing history/layout and the profile is hash-pinned. Every run checks group conservation and held visit totals. In addition to T309 synthetic tests, 6,400 small states compare the actual step with a separately written literal victim-selection reference; the script independently tests all four inequalities for every cap below each reported threshold. Exact held 204 comparisons against T309's saved aggregate cover both policies. Full per-cap first and held aggregates and allocation spans are preserved, without expert IDs.

This remains an offline replay of historical routing, with fixed GPU identities, modeled stamps and successful copy assumptions; it does not model dynamic placement, restored speculative stamps, real I/O, concurrency, physical allocation, performance or quality. See T309 for the full caveats. Next step is implementation-level lifecycle/stamp audit and matched guarded runtime measurements, not a deployment recommendation.
