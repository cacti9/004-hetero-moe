# T144 A02/A03 — larger v5 blobs buy RAM, not necessarily deadline margin

**Do not replace the balanced control on latency grounds.** At a hypothetical 330 µs/group, optimizing storage under both training caps gives **10.580 / 10.760 GiB** modeled gross relief vs **7.094 / 7.219** for T141 (T099 / T073). Even held-out TT group counts fall 21% / 25%. But summed historical file-deadline excess rises **0.321→0.749 / 1.715→2.479 s**. Fewer groups across the request do not compensate for missing shorter local deadlines. Treat the larger placements as memory/service tradeoffs only.

### Placement contract and method

[Script](../scripts/ista_static_frontier.py) · [aggregate results](../.scratch/T144/aggregate.json). `umask 077; nice -n 10 python3 -IB scripts/ista_static_frontier.py > .scratch/T144/aggregate.json` (local NumPy, single thread). No model or device access. [T103](ista-exclusive.md) strict [shadow](../probes/ista_shadow/analyze.py) and [v2](../probes/ista_trace_v2/decode.py) validations and both chronological timing-counter reconciliations passed, including shadow layout-byte checks. Train/test windows 665/623 and 1,998/1,440 respectively; every verification layer visit, including rejected speculative work. Validation sees both requests; optimization receives only the first through terminal. Each layer ranks all 384 experts by training visit frequency ascending, seed 75 shuffled ties. Fixed coldest k on TT, hottest 31 on main, middle 353−k in RAM. Route **every** TT-home use, not just refills. No test popularity, tier, timing or wait used to assign homes.

- [T141](ista-plan-caps.md) balanced split (boundary before layer 19), independent **32,207,408,128 B/card**. BFP4_B 3 × 11,520 × 576 = **19,906,560 B/expert**, 1,617/card; full leaves **18,500,608 B** per card. Same size as T141 expanded coefficients, **not** the same representation. Control: all sixteen IQ1_S-only layers, eight per card, k=200.
- SHA-checked [v5 layout](ista-placement.md): blobs b=6,912,000–9,861,120 B. Skip preserves h=222/223 RAM and 131/130 file. Otherwise allow every integer k from 353−h through 353: first cover all file homes there. Gross padded relief per selected layer = `ceil2MiB((h+1)b) − ceil2MiB((354−k)b)` including the spare even at zero RAM. No regrowth, secondary copies or pin-tracking credit. Requires new per-layer allocator caps, prompt/recovery and swap guards; filtering alone frees nothing. Not measured memory release.
- Service = serialized per-visit sum. Fit if ≤ stock `lookup_end → file_done` on a TT-active visit; excess = sum of positive overruns, no banking slack. Optimize at 330 µs/group. Independently cap total training groups G and excess X at control totals. Multiple-choice DP maximizes `relief/R₀ − λ(G/G₀ + X/X₀)/2` over layer options under each card budget; R₀,G₀,X₀ are control totals. Twelve bisection trials over λ=0–8, raising penalty on either violation; keep highest reward feasible trial. Exact DP per penalty, **not** guaranteed exact constrained optimum (separate caps need not be monotone). Replayed training costs, reconstructed DP, card limits, spare ledger and T141 control byte deltas checked.

### Results

**Bytes** uses actual per-layer padded relief. **Flat** scores every blob as 6,912,000 B but reports actual relief. **Cap** bounds k≤200 with true bytes. **Split** ranks on the first half of train, prices costs on the remainder against that split's control, then uses full-train ranks and also enforces full-train caps. S50 halves both split caps; S100 leaves them unchanged. Split and cap are exploratory checks added after inspecting initial generalization, not independently confirmed policies. No held-out search over k or selection among trials. Train columns = % control G/X; held-out columns use request two only.

|Trace / objective|Layers|Slots A/B|Padded GiB|Train G/X %|Test groups / active visits|Fit % / excess s, 330 µs|
|---|---:|---:|---:|---:|---:|---:|
|T099 control|16|1600/1600|7.094|100/100|17039 / 7229|82.6 / 0.321|
|Bytes|14|1617/1617|10.580|49/47|13434 / 6516|60.9 / 0.749|
|Flat|14|1617/1617|10.170|38/43|11327 / 6074|62.3 / 0.605|
|Cap|16|1600/1600|8.311|34/18|11497 / 6303|71.8 / 0.460|
|S50|14|1616/1608|10.324|51/73|13186 / 6503|61.9 / 0.700|
|S100|14|1617/1617|10.488|54/76|14051 / 6574|59.2 / 0.816|
|T073 control|16|1600/1600|7.219|100/100|46338 / 17169|71.7 / 1.715|
|Bytes|14|1617/1617|10.760|59/81|34933 / 15076|53.3 / 2.479|
|Flat|14|1617/1617|10.449|51/79|31230 / 14741|49.9 / 2.456|
|Cap|16|1600/1600|8.438|38/28|28852 / 14721|64.2 / 1.484|
|S50 = S100|14|1604/1597|10.361|57/96|31755 / 14458|55.7 / 2.196|

Training baselines: 8,611 / 30,089 groups and 0.0519 / 0.4542 s excess. **Cap isolates the larger-blob opportunity** at exactly the same slots and k: all 16 chosen blobs contain IQ2, adding ~1.22 GiB on both traces. Bytes selects only IQ2-containing blobs too, k=212–249 / 201–267. Compared with Flat, explicit byte pricing adds only 0.410 / 0.311 GiB: much of the gain already comes from concentrating slots on fewer layers and training demand skew. Full k distributions by blob size, raw deltas and timing totals are in the aggregate.

### Service sensitivity and limits

[ T091 staged BFP2_B](expert-staged-device.md) / [T105 staged BFP8_B](expert-bfp8-device.md) isolated p50 charges rounded up by actual group rows to 1/2/4/8; different fixtures, **not** BFP4 timings or bounds. Same placements. Fit % / excess seconds:

|Trace|Control T091|Bytes T091|Cap T091|Control T105|Bytes T105|Cap T105|
|---|---:|---:|---:|---:|---:|---:|
|T099|88.8 / 0.150|72.1 / 0.435|80.6 / 0.266|75.0 / 0.592|54.0 / 1.162|66.8 / 0.721|
|T073|79.4 / 0.866|62.4 / 1.486|72.2 / 0.863|61.3 / 2.907|45.2 / 3.738|55.9 / 2.315|

Bytes diverts **3,978 / 8,753** observed main-tier groups vs **1,807 / 6,207** under control. Observations reveal tier at use, not complete dynamic CUDA homes; 31 frozen primaries are counterfactual. Changing CPU work, promotions, CUDA contention and joins changes the deadlines themselves. Neither excess nor total demand is decode change. No weight access or end-to-end fidelity evidence here: one-expert kernel evidence cannot validate these IQ2 conversions. [T100](ista-precision.md) already found 13.536% p95 weighted routed-sum error replacing one CPU slot with 444 on its sample. Require actual conversion coverage, fidelity and independent matched service testing before advancing.
