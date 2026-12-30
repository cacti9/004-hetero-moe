# T088 · Which experts should use the M8 lane?

`python3 -IBS scripts/ista_service_budget.py` → `.scratch/T088/budget.json`. Reconciles [T073](ista-trace-v2-device.md) and checks against [T075](ista-refill-replay.md). Rank 384 IDs separately per layer on request 1, freeze, test 57,600 layer visits of request 2. Same seed and tie order as T075. No IDs exported. One card per layer (A03). Unlike sending one combined window with local weighting, this models a simple unweighted return per expert, preserving the existing host-output contract for the 5090 join.

Approximate per-group budget: 191.331 µs (largest [T086](expert-m8-device.md) resident median) + 77.012 µs ([T040](tt-echo-device.md) 8-row BF16 echo for padded M8) = 268.343 µs. Adding component medians does not measure staged latency. Missing gather, conversion, scatter, scheduling and integration costs; neither an upper bound nor a lower bound. Use `--service-us` to substitute staged cost. Work per visit is serialized on one lane, with no carry-over. p95 demand is across dispatched visits at a **constant** per-expert charge, not hardware p95.

|Placement, policy|TT groups / visits|Serial service s|p95 demand µs|Fully covered wait s|
|---|---:|---:|---:|---:|
|A01 refill-130 complete only|5,447 / 4,826|1.462|537|7.350|
|A01 refill-145 any|8,059 / 6,865|2.163|537|8.381|
|A01 refill-145 complete only|6,176 / 5,404|1.657|537|8.381|
|A01 cold-130 complete only|4,182 / 3,812|1.122|537|5.695|
|A02 cold-130 exclusive|33,261 / 22,335|8.925|805|unknown|
|A02 cold-145 exclusive|41,782 / 25,862|11.212|1,073|unknown|
|A02 refill-145 exclusive|207,635 / 54,000|55.717|2,147|unknown|

**A01: test complete coverage first.** Require every observed refill in the visit to be mirrored, including already-ready refills; never select on future wait duration. That drops 1,883 of 8,059 TT groups (23.4%) without surrendering any *fully covered* wait by construction. Partial coverage might still help but isn't credited. Of 5,302 positive fully covered waits, 5,147 accommodated the proxy locally without overlap. Allowing overlap with 0/50/100% of the original lookup-end → CPU-drained interval gives 1.657/0.162/0.037 s remaining service, summed per visit. These are timing sensitivities, not net savings. The selector uses labels available after lookup in T073; T089 must check pre-read visibility. Skipping reads changes future cache state.

**A02: do not copy A01 rankings.** Exclusive execution includes would-have-been GPU and RAM hits. Refill-145 demands ~5× cold-145 work. Cold-130 is the lower-traffic reference for moving all 130 file homes, not a RAM saving. At 145, an ideal static split with 31 GPU homes could drop 15 of 223 RAM slots/layer, ~4.18 GiB at T073's average allocation, before overhead. Static reassignment changes cache admission and overlap; no file wait credited or predicted. Test A02 independently for the campaign's RAM objective even if A01 improves throughput. Neither path validated for quality: resident timings are STQ-derived, while the trace uses ISTA.
