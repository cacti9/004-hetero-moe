# T019 — BFP2_B output scaling

On the single T014 L0/E0 STQ sample, output scaling alone did little to recover direction. CPU only, not a P150 measurement or inference-quality estimate. No new downloads.

Run `bash probes/stq_scale/offline.sh` from the lab after T016. The launcher uses the same read-only TT runtime and mock descriptor as T016, no accelerator nodes or network. The lead completed the interrupted worker's probe by fixing the runtime root and replacing an invalid synthetic board descriptor. Two runs gave identical `.scratch/T019/results.json` (see `repro.sha256`). All 45 baseline comparisons with T016 agreed within 3.51e-13. Packed hashes remained unchanged.

For each decoded STQ matrix W and actual Metalium BFP2_B reconstruction Q, fit (W·Q)/(Q·Q) over the matrix or separately per output column in FP64, then round to BF16. Multiply projection outputs by these scales before clipping/activation, and after the down projection. No activation fitting. Arithmetic otherwise FP32 as in T016. Each seed uses 16 independent synthetic Gaussian rows; 16× reuses those rows for clipping stress. Values below are flattened full expert relative L2 / cosine.

| Seed | Scale | Unscaled | Matrix | Column | Output norm/reference, unscaled → column |
|---|---:|---|---|---|---|
|42|1|.67988 / .74983|.67077 / .74948|.66351 / .75524|.90629 → .65207|
|137|1|.68803 / .74376|.67656 / .74334|.67080 / .74760|.90677 → .65341|
|2027|1|.68933 / .74419|.67531 / .74379|.66989 / .74777|.91447 → .65880|
|42|16|.85035 / .63584|.79958 / .63983|.79891 / .64016|.99276 → .85938|
|137|16|.83947 / .64477|.78981 / .64882|.78898 / .64924|.99182 → .85901|
|2027|16|.84464 / .64024|.79452 / .64406|.79371 / .64452|.99142 → .85755|

The packed stream remains 11,059,200 bytes; projection scalars add 6 bytes or per-column vectors 19,456 bytes before padding. Device integration requires loading and broadcasting scales and multiplying in the projection epilogue; no runtime cost was measured. Positive scaling cannot change individual weight-column angles. Even the best single final gain for the column-scaled nominal held-out outputs would leave relative error sqrt(1−cos²) ≈ .664. The nominal norm loss is substantial. Do not treat this as a solution; next test changing the actual ternary assignments rather than just output gain.
