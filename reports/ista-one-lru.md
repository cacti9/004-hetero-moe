# T291 — Synthetic dynamic LRU sensitivity, not a stock replay

With this explicitly defined surrogate, bypassing a bank-served miss changes later cache contents substantially. It reduces lower-cache file reads relative to the no-card cut, but still reads **2,289 / 7,086 more groups** than the separately warmed original-budget LRU (T099 / T073). Read-through charges the file read even for the selected card group and therefore produces exactly the no-card LRU state and read count. These are routing-count experiments, **not timing or performance claims**.

## Model and reconciliation

[Script](../scripts/ista_one_lru.py); [aggregate](../.scratch/T291/aggregate.json), SHA-256 `bfbf91df006cb7435bdb259740fc6713af2d93483fd3e30ea55b2746cfed11d5`. Reproduce with `umask 077; ulimit -c 0; ulimit -v 3145728; OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 nice -n 10 taskset -c 4 python3 -IB scripts/ista_one_lru.py > .scratch/T291/aggregate.json`. Strict T144 readers reconcile server counters and split exactly two requests; request-two includes every recorded visit including rejected verification work. No payload, device, engine or network access. Affected 16 IQ layers only.

Use T175 seed-75 first-request ranks, pinned 31 primary per layer and T285's 48 trained tail ranks per layer, fixed throughout. The lower cache starts with the remaining trained ranks, coldest to hottest. Warm it explicitly on all recorded request-one visits using no-card read-allocating LRU, then clone the exact ordered state for all three reduced-budget request-two policies. Independently initialize and warm original-budget LRU. Neither is claimed to match observed stock state. Both budgets pin primary; lower LRU capacities are 174 / 175 and original 222 / 223. The bank has 768 homes and 28,877,783,040 B BFP8_B; padded host cut is 4.9375 GiB versus original, not additional to the no-card cut.

Each visit classifies all groups against its pre-visit state. Touch hits in ascending trained rank; for missed bank groups choose at most one, highest rank, matching T285's tie rule. Bypass serves that group from bank without a file read, insertion or touch; all other misses read and allocate. Read-through serves the chosen group on bank but also charges a file read and inserts it. Control reads and inserts every miss. Insert in ascending rank, evicting the oldest group **not in the entire current visit**, including hits and misses; if no victim exists, bypass insertion and count it. No insertion blocked in these traces. Ordering and atomic protection are synthetic assumptions, not inferred stock scheduling. File backing remains available for every fallback.

Strict conservation holds per visit and aggregate: groups = primary + LRU hits + misses; bypass misses = reads + card admissions, while through misses = reads (card service overlaps the charged read). Capacity and unique groups checked. Static T285 scoring independently reconciles its held file, admissions, remaining reads and excess bank hits exactly against its saved aggregate.

## Held results (T099 / T073)

| Policy | LRU misses | File group reads | File-active visits | Bank jobs | Eligible bank misses beyond one-job cap |
|---|---:|---:|---:|---:|---:|
| Original budget, no card | 4,044 / 8,753 | 4,044 / 8,753 | 2,869 / 6,006 | 0 | — |
| Lower budget, no card | 8,071 / 20,445 | 8,071 / 20,445 | 4,627 / 10,809 | 0 | — |
| Lower, bypass | 9,039 / 22,339 | 6,333 / 15,839 | 3,869 / 8,973 | 2,706 / 6,500 | 593 / 1,536 |
| Lower, read-through | 8,071 / 20,445 | 8,071 / 20,445 | 4,627 / 10,809 | 1,233 / 3,133 | 171 / 445 |

The excess eligible misses are included in file reads, not extra work to add again. Read-through's selected jobs overlap reads; this is a deliberately conservative read-allocation assumption, not a claim that a real bank must perform both services. The bypass avoids 1,738 / 4,606 reads versus the lower no-card control, less than its card jobs because later cache misses change.

Bypass versus lower no-card has different miss sets on **2,475 / 6,215 visits**: bypass-only misses 1,960 / 4,683 and control-only misses 992 / 2,789. Of changed visits, 2,459 / 6,199 follow an earlier differing miss set in the same layer; this is an ordering statistic, not a causal attribution for each individual difference. Read-through versus control differs on zero visits because it makes identical cache updates. Bypass versus original differs on 3,636 / 9,160 visits. Visits total 9,968 / 23,040 and groups total 166,424 / 413,423.

For comparison, [T285](ista-one-job.md)'s **static**, independently reconciled cut has 13,280 / 34,743 file candidates, 4,164 / 10,832 admissions, 9,116 / 23,911 remaining file groups, including 1,920 / 6,705 excess bank candidates. Its static numbers do not predict these dynamic trajectories; changed membership and fallback counts are consequences of this surrogate's modeled history, not measured improvements over T285.

## Limits

This is not stock dynamic replay: no promotions, regrowth, concurrent events, prompt/first-token coverage or actual stock replacement state are modeled. [T177](ista-spill-dynamic.md) found insufficient whole-engine event coverage for such replay. Recorded routing is held fixed despite hypothetical residency changes, and the first-request warm only covers available recorded visits. No latency, overlap, throughput, hardware capacity beyond the arithmetic ledger, or real deployment benefit is established.
