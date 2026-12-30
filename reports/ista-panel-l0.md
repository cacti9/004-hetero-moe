# T231 — Does a higher-precision first routed layer help on harder contexts?

**No positive signal for expanding this hybrid yet.** Mean answer loss was **1.945911 stock vs 1.972016 hybrid**; the hybrid was worse on six of eight contexts. Neither followed a complete canonical answer. Case 8 accounts for 81% of the signed sum. These are teacher-forced observations, not generated answers, a statistically established regression, or a verdict on other layers. Placement, activation quantization and weights change together.

[T218 protocol](ista-loss-followup.md), [T227 freeze](ista-panel-freeze.md), [T228 baseline](ista-panel-device.md), [T236 review](ista-panel-l0-review.md). Balanced order registered as campaign T231 before observing T228: 4AB 6BA 2BA 5AB 7BA 3AB 1BA 8AB. Sixteen **new** starts of the same 5090 T041 CLI, one for each model and case. A=T050 ISTA, B=[T212](fp4-layer-device-free.md) with every L0 routed expert replaced. Target at i scored on row i−1. Lower is better. No changes to keys, exclusions, feedback, batching, drafting, or peer. No P150a here.

|Case|Answer/alnum tokens|A|B|B−A|Alnum Δ|EOS Δ|First miss A/B|GPU slots A/B|RAM homes A/B|Reads A/B|
|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
|1|8/6|3.010196|2.987891|−.022305|−.029936|+.001741|0/0|57/53|209/183|1831/2436|
|2|5/3|2.949562|2.960518|+.010955|+.018266|−.000188|0/0|58/53|208/183|1480/1989|
|3|16/14|1.046093|1.049093|+.002999|−.000543|−.006151|0/0|57/53|209/183|1546/2121|
|4|7/4|1.465083|1.494443|+.029360|+.051350|−.000045|0/0|58/53|205/181|1754/2275|
|5|5/5|3.103817|3.059137|−.044681|−.044681|+.001895|0/0|58/53|208/183|1557/2123|
|6|5/3|1.748546|1.765347|+.016801|+.027966|−.000028|2/2|58/53|208/182|1622/2230|
|7|5/4|1.116139|1.162813|+.046674|+.058332|+.016594|3/2|58/53|208/183|1757/2439|
|8|9/5|1.127853|1.296890|+.169037|+.252210|+.007065|0/0|57/53|209/183|1692/2255|

|Metric (nats)|A|B|Mean Δ|Mean absolute Δ|Sample SD|Max absolute Δ|A-first Δ|B-first Δ|
|---|---:|---:|---:|---:|---:|---:|---:|---:|
|Answer (primary)|1.945911|1.972016|+.026105|.042852|.064440|.169037|+.039179|+.013031|
|Alnum|2.719301|2.760921|+.041621|.060411|.092428|.252210|+.064584|+.018657|
|EOS|.219928|.222538|+.002610|.004213|.006711|.016594|+.000691|+.004530|

Equal weight per context. Both exact 0, A only 0, B only 0, neither 8. First miss is zero-based. All paired full-logit digests differed. Primary GPU homes 33/24 throughout; file homes = 384 − primary − RAM. 13,239/17,868 file reads (not physical bytes), 164,400 lookups each, no drops. Proportional change in geometric mean reference-token probability = `exp(−0.026105)−1 ≈ −2.58%`, with tokens first weighted equally within each context. Not a task accuracy percentage.

**Post-hoc placement clue.** Compared with the earlier T228 stock controls (all 57 slots), T231 stock logits matched byte-for-byte on cases 1/3/8 (still 57) despite RAM changes. All five with 58 slots differed. Mean absolute stock shift 0.030178 nats; signed mean +0.004907, max absolute 0.072015. That is not a correction to the primary estimate. Intervening starts and system state are confounded. Next: hold the model fixed and explicitly vary GPU placements, preferably without changing primary homes, testing repeatability and the CPU/GPU arithmetic boundary. More VRAM does not guarantee the same arithmetic.

## Receipt

`bash -p scripts/run_ista_panel.sh --panel-l0 cf61345b709cfb101bc9388e227eee3b5126a28dd54600998e5d404293b086ff` exited 0. Before launch: same exact T228 per-case caps/EOF, both T214 pack leases and identity checks, singleton-specific T236 conditions, analytic schedule mock and wrong-arm rejection. After: atomic marker matches candidate, postflight digest and all child score/pack bindings. External elapsed 478.91 s including loading and validation (not performance). 338 pressure samples, retained slice peak 81,923,952,640 bytes, no max/OOM/swap, teardown clean, ASR active. Private `.scratch/T231/` contains sealed sources, `postflight.json` SHA256 `9aae8e390176aa7e5256109d50970a831e711f9a9fe96e48bfa69b2019099606`, `panel/complete.json` `6017395bc381fc4d36967fc8a294bcf2acebd7be347138201d0030f43ce11ce2`. Hashes and receipts retained, not raw logits.
