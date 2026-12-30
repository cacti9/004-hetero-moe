# T331 — price of a profile-edge card under frozen GPU residency

**Result:** In the exhaustive 175–204 uniform-cap sweep, duplicate-first with a 16 × 48 profile-edge bank and one group credit first matches or beats **LRU 204 no-card at cap 192**, and **duplicate-first 204 no-card at cap 198**. A match requires file bytes and file-active visits for *both first and held requests on both T099 and T073* to each be no higher than that history/phase's reference. Held-only gives the same two thresholds. Every cap from the threshold through 204 passes; every lower cap in the sweep fails. These are enumerated comparisons, not an assumption of monotonicity. T073 is retrospective transfer.

**Does a card buy ≥4 GiB against LRU 204? No, under this model and sweep.** Cap 189 is the largest cap with ≥4 GiB padded equivalent reduction (4.141 GiB); it fails T073 held bytes and active visits, and every cap 175–189 fails at least one required inequality. The passing 192 saves **3.330 GiB** padded equivalent. It is not measured RAM freed and excludes card memory and all implementation overhead. The no-card duplicate-first threshold against LRU 204 is 198, **1.676 GiB**; adding the bank improves the matched padded price by **1.654 GiB**, not the full 3.330 GiB. Against duplicate-first 204 the bank's own matched price is **1.676 GiB**.

[Replay](../scripts/ista_bank_price.py) · [complete per-arm aggregate receipt](../.scratch/T331/aggregate.json) · [T309](ista-frozen-ram.md) · [T314](ista-duplicate-price.md). Reproduce from repository root, with an allowed CPU substituted for 6 if needed:

```sh
mkdir -p .scratch/T331
umask 077; ulimit -c 0
OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 nice -n 10 taskset -c 6 python3 -B scripts/ista_bank_price.py > .scratch/T331/aggregate.json
```

## Prices and boundary evidence

Each cell is nominal file GB (decimal) / file-active layer visits. All exact bytes, all 30 capacities, and full failure sets are in the receipt. A first and held comparison contains eight separate inequalities; held-only contains four.

| History | Arm | First GB / visits | Held GB / visits |
|---|---|---:|---:|
| T099 | LRU 204, no card | 65.564 / 6,769 | 64.875 / 6,591 |
| T099 | duplicate 204, no card | 49.976 / 5,350 | 54.231 / 5,660 |
| T099 | duplicate 198, no card | 55.205 / 5,799 | 60.803 / 6,186 |
| T099 | bank 192 | 53.421 / 5,635 | 60.587 / 6,186 |
| T099 | bank 198 | 48.196 / 5,171 | 54.050 / 5,635 |
| T073 | LRU 204, no card | 156.959 / 16,561 | 140.218 / 14,150 |
| T073 | duplicate 204, no card | 124.342 / 13,494 | 121.670 / 12,457 |
| T073 | duplicate 198, no card | 139.567 / 14,834 | 139.623 / 13,928 |
| T073 | bank 192 | 135.200 / 14,477 | 137.761 / 13,841 |
| T073 | bank 198 | 119.702 / 13,055 | 120.124 / 12,378 |

Bank 191 fails LRU 204 on T073 held bytes (140.459 vs 140.218 GB), although held visits pass. Bank 197 fails duplicate 204 on held bytes and active visits in both histories. At bank 189 T073 held is 147.148 GB / 14,560 visits. The full no-card sweep independently matches T314's first and held aggregates at every cap, including its 198 no-card held threshold; checking its first metrics confirms 198 also passes the both-phase criterion. Each bank 204 held aggregate matches T309's uniform redundant/profile arm exactly, and independent LRU 204 and duplicate 204 no-card held aggregates match their T309 counterparts on both histories. This reconciles the card against the correct fixed-GPU baseline rather than mixing T309's card and no-card histories.

Allocation is `(cap + 1) × layer blob` rounded up independently to 2 MiB per layer, including one spare per layer. Padded totals: 204 **61,350,084,608 B**, 198 **59,550,728,192 B**, 192 **57,774,440,448 B**, 189 **56,904,122,368 B**. These are modeled RAM-equivalent prices, not RSS, pinned allocation, physical memory, or a net system budget.

## Reads and service qualification

File groups are modeled individual expert reads/jobs, not measured I/O operations. Comparing independent bank vs no-card forks at the **same cap**, the avoided file groups per request and the bank's credited groups are:

| Cap | History | First avoided / credited | Held avoided / credited |
|---:|---|---:|---:|
| 192 | T099 | 1,073 / 3,079 | 1,054 / 2,609 |
| 192 | T073 | 3,031 / 7,250 | 2,971 / 5,873 |
| 198 | T099 | 1,014 / 2,888 | 977 / 2,409 |
| 198 | T073 | 2,874 / 6,784 | 2,821 / 5,401 |
| 204 | T099 | 938 / 3,020 | 915 / 2,311 |
| 204 | T073 | 2,634 / 7,043 | 2,513 / 5,517 |

Avoided groups need not equal credited groups: bypass changes future RAM residency. Credited work exceeds net avoided reads in every listed case. The bank's one-credit rule is an ideal eligibility/serialization constraint, **not service qualification**. [T105](expert-bfp8-device.md) is a separately obtained staged BFP8 reference (r1 p50 390.623 µs, r1 p95 408.673 µs; rows and formats differ), not an execution measurement for this bank. The replay does not retain row-level service windows, charge T105 per dispatched group, account for queueing or overlap, or establish any latency, deadline, accuracy, or net-benefit result. Qualification requires a separately authorized matched service and fidelity evaluation; neither aggregate read avoidance nor the price establishes it.

## Replay boundaries and checks

Profile ranks 0–32 are fixed GPU primaries, 33–56 are GPU copies, and the `cap`-sized initial RAM prefix starts at rank 33. Per-cap bank entries are the next 48 profile-ranked experts outside that initial RAM prefix in each of 16 IQ layers, fixed across histories. The hottest eligible missing bank group receives the one credit per visit; all other misses refill RAM. Every arm starts from its own initial state, replays its entire first request, and carries only its own state into held. GPU hits do not refill RAM; visit groups are protected; duplicate-first evicts eligible GPU copies before ordinary LRU. File bytes are nominal blob payload, not observed traffic.

The strict historical reader authenticates the inputs/layout, the profile is hash-pinned, group conservation and held visit totals are checked, and the imported independent small-state checks cover 6,400 cases. The receipt contains aggregate data only. No device, model, network, or engine is used. Fixed routing/GPU identity, successful copies, approximate stamp semantics, no service cost, and no concurrency are assumptions; the counterfactual does not establish real placement, physical RAM relief, speed, or output quality.
