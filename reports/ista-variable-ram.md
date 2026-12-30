# T290 — Variable per-layer RAM under the T175 padded cut

**Result: variable RAM recovers most, but not all, of the one-card tail's held-out avoided file groups under this heuristic.** Relative to the same selective no-card cut, it avoids 3,658 vs the card's 4,164 groups on T099, and 10,813 vs 10,832 on T073. It avoids fewer file-active visits: 444 vs 1,385 and 1,281 vs 3,369. The remaining gaps, and the different file payloads, matter: equal groups do not imply equal bytes or visits. This is an offline static placement comparison, not a latency, runtime, or optimality claim.

## Method and controls

[Script](../scripts/ista_variable_ram.py), [aggregate](../.scratch/T290/aggregate.json) (SHA-256 `32e18c7d7b8e08fa48198b72b7cb9cf3b0eefe59fead16ec002ebf57b96f4996`). Strict `ista_one_job.py`/T144 reader reconciles both traces to server counters and splits at the two terminal records. Train on request one; freeze caps and seed-75 training frequency ranks before request two. All 40 layers and all groups are counted, with 31 main homes each. No held tuning. Data include rejected verification work, not prefill.

Host budget is exactly T175's padded span, including one spare per layer: `sum(padded((RAM+1)*layer_expert_bytes))`. Original host 222/223 per layer loses 48 on each of 16 IQ layers, a 5,301,600,256 B (4.9375 GiB) cut. Budget is 61,438,164,992 B / 61,767,417,856 B. Original is an intentionally over-budget reference; uniform is the largest constant cap that fits. Selective is the T175 no-card cut. One-card is T285's 48 tail homes per selected layer, 768 BFP8_B homes (28,877,783,040 B), with at most one card job per visit and all others served from file. Script reconciles its selected-scope file, file-active, dispatch and remaining counts to [T285](ista-one-job.md) and checks all-layer card savings against that reference. Card capacity and runtime storage are not free; both cases retain file fallback.

Variable caps are bounded 150 to original host on every layer. Starting at 150, a greedy heuristic adds a cap increment to the end of its padded allocation plateau maximizing training file-payload reduction per incremental padded byte, deterministic ties; stop when no increment fits. It is not an exact knapsack or a guarantee of best placement. Ranks are independently trained per history. Reciprocal transfer uses the other history's absolute learned caps (clamped to recipient original cap), while keeping **recipient's own ranks**: this controls rank rather than transferring expert identities. If above recipient budget, deterministically decrement the largest cap, layer-index tie break, without looking at recipient traffic. T073→T099 needed 32 home decrements; T099→T073 needed none and leaves substantial slack. Thus transfer is a deliberately simple robustness control, not a matched-capacity optimal comparison.

Payload is the number of file expert groups multiplied by the layer's raw expert bytes, not observed I/O, disk blocks, compressed-transfer behavior or timing. File-active is visits with at least one file group remaining. Card job admission removes one group at most per visit. There are no dynamic promotions, cache effects, readiness constraints, contention or measured service costs in this replay.

## Results

All-layer first-request training counts: file groups / payload bytes / file-active visits.

| Plan | T099 train | T073 train |
|---|---:|---:|
| Original (over budget) | 2,857 / 20,496,476,160 / 2,243 | 11,660 / 83,939,328,000 / 9,322 |
| Uniform | 4,692 / 33,889,904,640 / 3,517 | 18,266 / 132,111,083,520 / 13,750 |
| Selective no-card | 6,659 / 46,775,900,160 / 4,292 | 24,541 / 172,972,800,000 / 15,803 |
| Variable | 3,397 / 24,622,295,040 / 2,745 | 14,621 / 106,446,919,680 / 11,878 |
| Transferred caps | 3,643 / 26,359,879,680 / 2,905 | 15,178 / 110,811,801,600 / 12,307 |
| One-card tail | 3,856 / 27,401,564,160 / 2,631 | 15,227 / 108,594,432,000 / 10,752 |

Held request: file groups / payload bytes / file-active visits. Total groups are 399,892 and 992,686, respectively.

| Plan | T099 held | T073 held |
|---|---:|---:|
| Original (over budget) | 14,174 / 104,699,750,400 / 9,861 | 33,261 / 245,248,634,880 / 22,335 |
| Uniform | 18,300 / 135,267,102,720 / 11,824 | 43,786 / 322,729,850,880 / 26,532 |
| Selective no-card | 20,258 / 146,752,358,400 / 11,723 | 50,798 / 366,464,378,880 / 27,126 |
| Variable | 16,600 / 123,603,793,920 / 11,279 | 39,985 / 296,529,500,160 / 25,845 |
| Transferred caps | 17,056 / 126,779,074,560 / 11,424 | 40,550 / 301,752,391,680 / 26,204 |
| One-card tail | 16,094 / 117,970,790,400 / 10,338 | 39,966 / 291,593,594,880 / 23,757 |

Uniform caps are 204/205; budget slack 88,080,384/111,149,056 B. Variable cap ranges are 153–222/150–223, slack 4,194,304/2,097,152 B. Transferred cap ranges are 150–220/153–222, slack 0/333,447,168 B. Complete per-layer caps and group conservation counts are in the aggregate. Compared with uniform, variable saves 1,700/3,801 held file groups and 11,663,308,800/26,200,350,720 payload bytes, but still exceeds original by 2,426/6,724 file groups. Transfer remains better than uniform on both histories, with the capacity-repair and slack caveats above.

## Reproduction and limits

`umask 077; ulimit -c 0; ulimit -v 3145728; nice -n 10 taskset -c "$(python3 -c 'import os;print(min(os.sched_getaffinity(0)))')" python3 -IB scripts/ista_variable_ram.py > .scratch/T290/aggregate.json`

CPU-only, one affinity CPU, 3 GiB virtual-memory cap; no model, network, device, engine or payload export. Assertions cover padded T175 cut, cap bounds, budget, group conservation and T285 reconciliation. This compares different static placements, not deployable allocator behavior, quality, actual reads, or timing; variable's greedy training optimum may overfit and could be improved or worsened by a different constrained optimizer.
