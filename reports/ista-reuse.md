# T102 · How long would a skipped refill matter?

**Keep a background-fill control.** In [T099](ista-shadow-device.md), about 71% of the complete-only arrivals in all four scenarios were later used from RAM. For 145 mirrors/layer and up to two refill groups, only 274 of 2,435 arrivals with a successor were RAM hits in the **next** window, but 1,734 of 2,439 were reused before the observed RAM episode ended. Among those reused, the median first RAM hit was **17 windows** later and the median last observed hit **107** later. A skipped fill may need many TT calls, a later file read, or both. Filling on the second demand limits repeat work but often introduces a read where stock had none. These are reasons to compare policies, not evidence that one accelerates decode.

## Evidence and unit of analysis

Offline, private, aggregate-only: `umask 077; python3 -IBS scripts/ista_reuse.py > .scratch/T102/reuse.json` ([script](../scripts/ista_reuse.py), [results](../.scratch/T102/reuse.json)). [T094 strict reader](../probes/ista_shadow/analyze.py#L23), both chronological T099 timing files, equality to [T099 summary](../.scratch/T099/summary.json) and cross-checks of the 145/1 and 145/2 counts and wait sums passed. One stock trace, not an intervention. Request one trains per-layer refill frequency, same seed 75 tie ordering, 80 is a prefix of 145. Request two has 623 verification windows × 40 layers, 7,015 refills in 5,365 visits, no mapped or vacant cases. Both first-scan ready and pending blobs count. No selection on later wait.

`145/2` means 145 mirrored identities per layer, admit a nonempty set only when **all** refills of that layer-window are mirrored and at most two distinct groups are needed (one or two, not exactly two). Assume credits available within the cap. Time distance is in later **same-layer visits**, i.e. windows, not emitted tokens, rows, or intervening layers. Each observed refill starts a new episode; a recurring identity can contribute several disjoint episodes. A RAM hit counts one distinct group irrespective of rows.

## Observed histories, no policy simulation

Follow every stock arrival until its first recorded RAM eviction, subsequent main access, new refill or request end, whichever comes first; count only intervening RAM uses. A main access is a conservative stop, not proof of losing the RAM copy. The eviction bitset is actual stock evidence, not a modeled retention lifetime. Gaps are nearest-rank percentiles conditional on at least one RAM hit. A late-window arrival has less opportunity to recur.

|Mirror/cap|Visits / arrivals|Later RAM reuse|≥5 hits|All RAM hits|First gap p50/p90|Last gap p50/p90|No hit: evicted / request ended|
|---|---:|---:|---:|---:|---:|---:|---:|
|145/1|1,961 / 1,961|1,390 (70.9%)|601|9,237|17 / 107|107 / 347|253 / 318|
|145/2|2,200 / 2,439|1,734 (71.1%)|763|11,661|17 / 107|107 / 337|323 / 382|
|80/1|1,130 / 1,130|802 (71.0%)|334|4,945|18 / 106|99 / 318|141 / 187|
|80/2|1,204 / 1,278|911 (71.3%)|382|5,704|17 / 96|98 / 312|161 / 206|

For 145/2, 1,346 arrivals had ≥2 RAM hits, 1,353 had a RAM hit more than 32 windows later, and the maximum was 55 hits in one episode. Across **all** arrivals, median 2, p95 19 hits. Episodes ended at 968 stock evictions, 81 main accesses, and 1,390 request boundaries. The last group is right-censored, not known cold. Looking beyond evictions, the very next observed demand for each arrival was 1,734 RAM hits, 173 fresh refills, or no further demand in 532 cases. Never charge a second stock refill as another RAM hit of the first episode.

**Victims matter later too.** Compare first subsequent demands for stock arrivals versus the actual victims of the same visits. Each cell is `first demand is a RAM hit for arrival / first demand is a refill for victim / eligible arrivals (= victims)`. Include only starts with at least that many subsequent windows; denominators change, so don't subtract columns. No pairwise arrival↔victim mapping is assumed.

|Mirror/cap|Within 1|Within 8|Within 32|Within 128|
|---|---:|---:|---:|---:|
|145/1|223 / 9 / 1,957|540 / 87 / 1,940|867 / 326 / 1,880|1,090 / 727 / 1,557|
|145/2|274 / 16 / 2,435|668 / 123 / 2,414|1,089 / 434 / 2,344|1,357 / 938 / 1,921|
|80/1|132 / 4 / 1,127|307 / 45 / 1,114|498 / 177 / 1,080|630 / 421 / 885|
|80/2|151 / 6 / 1,275|354 / 52 / 1,260|580 / 217 / 1,224|713 / 486 / 993|

Over the remaining request, 1,566 of the 2,439 victims at 145/2 next needed a refill (11.437 GB nominal payload); five next hit main, 868 weren't requested again. Median first return among observed returns was 75 windows. At 80/2 the split was 801 / 4 / 473. **Do not subtract these refills as savings**: a retained least-recently-used victim may leave at the very next allocation; changing victims changes subsequent evictions. A later refill can itself be another candidate.

**First collision test.** Of the 1,734 first RAM reuses at 145/2, 1,107 occurred with no stock refill, 202 fit alongside stock refills, 373 met at least one uncovered refill, and another 52 exceeded the cap. That's 425 individual conflicts even if each missing arrival is considered alone. The corresponding 80/2 counts are 596 / 66 / 238 / 11. Multiple missing arrivals can recur together; these are group counts, not distinct visits.

## Policy comparison on frozen histories

**Retain background fills.** If the original reads, victims, readiness, use counts and promotion decisions are retained, there is no added recurrence by construction. TT still handles the original 1,961 / 2,439 / 1,130 / 1,278 groups in table order, with **14.387 / 17.866 / 8.280 / 9.348 GB** of corresponding stock payload still issued (decimal GB throughout). This would try to hide latency, not remove I/O. For 145/2, stock time from `file_done` to first RAM reuse had median 1.069 s among the 1,734 reuses; none under 10 ms, 57 under 50 ms, 291 under 100 ms. These are observed gaps after file CPU work, not deadlines promised after changing the schedule.

The much nearer dependency is the **next layer's** file machinery: stock `file_done` → next chronological `lookup_begin` median **158 µs** at 145/2. [T003 read_misses:471–525](../.scratch/T003/basalt/src/core/expert_tier_lookup.cpp#L471) calls `await_reads` before *every* RAM-cache lookup, even a hit-only one, reuses shared blob/index/state storage and installs a RAM mapping before bytes are ready. [FileReads:58–97](../.scratch/T003/basalt/src/core/file_reads.cpp#L58) has one active batch. Simply returning early can move the wait one layer later. A real control needs bounded independent in-flight storage, versioned pending places, safe waits on reuse/eviction/promotion, failure invalidation and drain accounting. No CPU/file batch cancellation is assumed.

**Skip or bound repeats.** The following is a sensitivity calculation, not an alternative cache simulation. Keep stock routes, residencies of other groups and episode boundaries. For each bypassed arrival, mark just that arrival absent. While absent, add its observed RAM hits to that visit's refill set. Enforce complete coverage and cap on the union. If denied, issue the stock set plus those missing repeats and clear the repeated markers; otherwise charge all groups to TT. Clear remaining markers on stock eviction, main access, refill or request end. No retained-victim credit, cascading evictions, asynchronous contention, new promotions or timing changes. A missing group can trigger only one shifted read per episode. **Bypass** has no repeat limit; **fill 2** vetoes the whole visit on second demand (after one bypass); **fill 3** allows one repeated TT service before demanding admission. These are bounded per-episode counters, not a future-reuse oracle or an implemented policy.

|Mirror/cap|Policy|Original + repeat TT groups|Stock candidates lost (visits)|Shifted blobs / GB|Shift delay p50/p90|New / already-reading visits with shifts|
|---|---|---:|---:|---:|---:|---:|
|145/1|Bypass|1,714 + 1,573|247|885 / 6.466|31 / 153|84 / 659|
||Fill 2|1,824 + 0|137|1,288 / 9.432|17 / 108|822 / 408|
||Fill 3|1,758 + 742|203|1,063 / 7.778|29 / 139|423 / 550|
|145/2|Bypass|2,274 + 3,197|111|1,006 / 7.320|35 / 163|30 / 737|
||Fill 2|2,206 + 0|200|1,572 / 11.496|17 / 107|971 / 507|
||Fill 3|2,230 + 1,112|162|1,339 / 9.774|31 / 144|572 / 613|
|80/1|Bypass|1,039 + 963|91|516 / 3.781|34 / 153|44 / 411|
||Fill 2|1,081 + 0|49|765 / 5.601|18 / 106|500 / 240|
||Fill 3|1,061 + 466|69|626 / 4.585|32 / 139|255 / 330|
|80/2|Bypass|1,236 + 1,577|26|534 / 3.889|34 / 148|5 / 458|
||Fill 2|1,203 + 0|65|858 / 6.271|17 / 97|547 / 274|
||Fill 3|1,220 + 605|46|720 / 5.259|32 / 143|304 / 363|

At 145/2, bypass shifts 1,006 of 2,274 skipped blobs: 716 on uncovered visits and 290 because of cap. Of the other 1,268, 510 reach stock eviction, four main and **754 request end**; not permanent savings. Repeat-only TT visits number 2,601. Charging [T091's staged median range](expert-staged-device.md) independently to 5,471 TT groups gives **1.486–1.578 s serialized work** vs **0.662–0.703 s** for the 2,439 originals with retained fills. Neither is a latency bound. A shifted read alongside another read is not free, nor is a newly reading visit necessarily exposed. The 3.127 s of stock `wait_one` in original 145/2 candidates cannot be assigned to alternate visits or netted against these figures.

**What remains unknown.** Stock [victim selection](../.scratch/T003/basalt/include/basalt/core/tier_policy.hpp#L685) protects the whole requested set; [landing](../.scratch/T003/basalt/src/core/expert_tier_lookup.cpp#L33) can swap RAM and main homes. [Lookup heat](../.scratch/T003/basalt/src/core/expert_tier_lookup.cpp#L130) and [pinned-source use/promotion](../.scratch/T003/basalt/src/core/expert_tier_lookup.cpp#L957) are different. T099 observed no immediate threshold crossings on the full 145 candidates, but it cannot tell which later hits caused promotion or whether they would remain hits. The ledger is neither an upper nor lower bound on real I/O. Prioritize measuring skipped arrivals through subsequent windows, replacement victims, newly reading visits, pending-fill stalls and TT repeats through final drain under matched routes. One captured request cannot establish a repeat threshold, speedup, quality or tail behavior.
