# T334 — measured memory relief with duplicate-first eviction

**189 RAM homes per layer passed the 4 GiB screen on the fixed 415-token stream.** With GPU identities frozen, the smaller RAM cache saved 4.141 / 4.143 GiB of engine-process PSS in the two mirrored halves and requested 8.35% fewer logical expert file bytes than stock eviction at 204. The full logits digest was identical across all 14 starts. This is a host-side cache result on a solo 5090, **not a P150a result or deployment recommendation**. The more conservative 198-home setting is the better next candidate for longer requests.

## What changed

Each layer keeps 33 primary GPU homes and 24 extension copies initially duplicated in RAM. On a file miss, prefer evicting an eligible RAM duplicate of a fixed GPU copy, protecting the entire current group, then use stock recency. No weight conversion. The **smaller allocation** buys the PSS reduction; the **eviction policy** offsets the extra reads. Reducing RAM alone to 189 raised logical file bytes 15.67% and active visits 13.67%. At that same cap, switching to duplicate-first reduced them by 20.77% and 19.47% compared to the reduced stock policy. At fixed cap the policies differ in matched PSS by <0.003 GiB per half.

Per fresh start, counts identical across repeats. Decimal GB; logical bytes count submitted expert blobs reconciled ready, not physical disk traffic or startup weights. Active = layer visits requiring any file read, out of 16,600 (99,600 routed IDs). Times are diagnostic prompt readings only, not controlled throughput.

| Cell | Homes | Eviction | GB | Blobs | Active | Prompt ms, in run order |
|---|---:|---|---:|---:|---:|---:|
| A | 204 | stock | 27.3554 | 3,691 | 3,000 | 18,566 / 18,618 |
| B | 204 | duplicate | 21.0926 | 2,850 | 2,350 | 16,936 / 16,901 |
| C | 198 | stock | 29.0372 | 3,918 | 3,162 | 18,974 / 19,054 |
| D | 198 | duplicate | 22.7060 | 3,067 | 2,515 | 17,318 / 17,274 |
| E | 189 | stock | 31.6428 | 4,269 | 3,410 | 19,437 / 19,451 |
| F | 189 | duplicate | 25.0720 | 3,385 | 2,746 | 17,779 / 17,829 |

## Prospective decisions

[Plan](ista-cache-price-plan.md), freshly registered C007 T334/A001. A→D: **1.67548 / 1.67565 GiB** relief, 17.00% lower bytes, 16.17% fewer active visits. Pass (≥1.50 GiB in each half and no read regression). A→F: **4.14051 / 4.14252 GiB**, 8.35% lower bytes, 8.47% fewer active visits. Pass (≥4.00 GiB each, same read criteria). F was the smallest tested, **not** an estimated optimum. Versus B, which already has duplicate eviction and full RAM, F *increased* bytes 18.87% and active visits 16.85%. One cannot claim both the full read benefit of B and the memory benefit of F.

The `--resident-budget-gib 57` ceiling is unchanged. The [T322 private overlay](ista-cache-price-overlay.md) shrinks actual spans; reported aggregate padded/registered bytes were 61,350,084,608 / 59,550,728,192 / 56,904,122,368 at 204/198/189, all 40 layers non-VMM, including a spare per layer. PSS is Linux `smaps_rollup` for the fresh engine child only. It is neither the service high-water mark nor the change in system free memory. It includes shared mapping effects. File-progress windows are not synchronous token timestamps.

Each cell below is early / late bin median PSS in GiB, with eligible observations in parentheses. Early and late require the entire rollup read bracket inside 40–200 and 210–375 emitted row-equivalents respectively. Half relief = median of the two paired bin differences, calculated before rounding. Samples are correlated; these are two descriptive halves on one stream, not independent prompt trials.

| Arm | First half | Reverse half |
|---|---|---|
| A | 60.5643 / 60.5663 (5/4) | 60.5642 / 60.5662 (5/4) |
| B | 60.5639 / 60.5660 (4/3) | 60.5638 / 60.5657 (4/4) |
| C | 58.8884 / 58.8904 (5/4) | 58.8882 / 58.8902 (5/4) |
| D | 58.8889 / 58.8908 (4/4) | 58.8885 / 58.8905 (4/3) |
| E | 56.4237 / 56.4255 (5/4) | 56.4239 / 56.4257 (5/4) |
| F | 56.4237 / 56.4259 (5/4) | 56.4216 / 56.4237 (5/4) |

S and O also had 5/4 observations each. Observations across all starts began 25.14–26.95 s after process start and ended at 37.51–40.79 s, maximum individual read bracket 210.48 ms. See [aggregate display](../probes/ista_cache_price/summary.py) for per-run timing and exact bin deltas. A→D relief bytes early/late: 1,798,937,600 / 1,799,136,256 then 1,799,199,744 / 1,799,238,656. A→F: 4,445,880,320 / 4,445,800,448 then 4,448,023,552 / 4,447,966,208.

## Acceptance and limitations

- Fresh `S O A B D C E F F E C D B A`, no results from [failed T326](ista-cache-price-stop.md). S original T041 and O disabled [T325](ista-cache-price-build.md) each matched A's 3,691 reads; S/O/A/B ledgers matched [T318](ista-cache-device.md). Instrumented cells shared route fingerprint `b484a286c2369d39`. All 14 checked 415 × 129,280 FP32 arrays had SHA-256 `2205a3a60a5588bb9a3c6b6485129a1195b0c170b5b630d8e8313d66697ecafe`. No retained raw logits, no other prompts or claims of better quality.
- One `bash scripts/run_ista_cache.sh --cache334 c60e42bf01e09140abc4edb30c8e84e075ab139c9c4e9420966d5c8c0bddcd90`. The [initial review veto](ista-cache-drain-review.md) was [resolved before launch](ista-cache-drain-final.md). All 14 full-inode observations recorded `unreaped`, not a proof of liveness. Maximum observed full-size to collection end 175.44 ms, last completed ordinary watch to end 1,450.61 ms. Terminal and immediate post-wait health checks, actual zero exit and EOF required. Samples are not a continuous watchdog. [Sealed sources](../.scratch/T334/sealed) and [launch manifest](../.scratch/T334/launch.sha256) preserve the tested versions.
- Launcher and service exited 0. [Postflight](../.scratch/T334/postflight.json): 588.805 s, 433 pressure samples, peak slice 83,468,681,216 B, zero cgroup swap or limit events, service empty, ASR active. [Complete receipt](../.scratch/T334/serial/complete.json) SHA-256 `d7f30afec72157ada04310f2c6098924f17357b2882bb88ee158970385cebd76`. Valid measurement and per-candidate decisions are separate. [T338](ista-cache-price-verify.md) independently recomputed both passes and checked receipts, registration and postflight.
- **Why start longer tests at 198:** [T314](ista-duplicate-price.md) found 198 was the lowest cap meeting both histories' held comparisons. Under that fixed-GPU model, 189 increased held bytes by 10.33% / 20.08% versus LRU204 on T099/T073. Even [one modeled card](ista-bank-price.md) only reached 192 across both histories. [Moving copies](ista-cache-dynamic.md) can lose GPU residency after RAM eviction; [toy counterexamples](ista-cache-witness.md) show harm as well as benefit. Validate on independent longer inputs and dynamic occupancy before changing normal serving. Stock remains the deployed recommendation.
