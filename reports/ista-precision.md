# T100 — BFP4_B / BFP8_B precision on T097 anchors

**BFP8_B is the closest smaller alternative tested to BF16 across the three uniform formats.** Changing one CPU slot at a time, the weighted routed sum's relative error was **0.513% median / 1.634% p95** for BFP8_B versus **0.463% / 1.540%** for BF16 and **4.378% / 13.536%** for BFP4_B. BFP8_B uses 35.86 MiB per expert versus 67.50 MiB BF16, both much larger than the 6.59 MiB IQ1_S source. This is a host arithmetic screen, not device parity, placement feasibility or model quality. [T097](ista-capture-device.md) **failed** greedy off/on output parity. One trajectory, frozen inputs and routing, no feedback.

## Interpretation

- Starting at 444, upgrading **down** alone to 8 did the most for all-replaced sum median error: 16.713% → 11.983%, versus 14.310% for up and 14.386% for gate at the same byte cost. With only one 4 left, down was also the most damaging position by median (884 vs 488/848). With single CPU substitutions, 488 beat 848 at p95 but not median. No claim of a universal projection ordering.
- Starting from BF16, changing just down to BFP4_B gave 12.468% median slot error **relative to BF16**, vs 9.140% for gate and 9.347% for up. For one BFP8_B projection the corresponding figures were 0.717%, 0.580%, 0.592%. All three together vs BF16: 444 **18.034% / 22.673%** median/p95, 888 **1.027% / 1.266%**. Nearness to native is not purely a weight effect: native CPU and GPU paths differ in Q8 activation arithmetic ([T096](ista-alignment.md)).
- The BF16 control exactly reproduced all 36 [T098](ista-real-fidelity.md) native-reference aggregate fields (maximum absolute difference 0). T098's optimized BFP2_B with synthetic gains gave 38.269% median slot and 9.362% median single-CPU replacement errors; without gains 53.958% and 13.046%. Neither fitted nor reran BFP2 here. **No fitting or scaling** in T100.

## All combinations

Gate/up/down order: `4` BFP4_B, `8` BFP8_B, `B` BF16. Full 72 anchors, 432 unweighted expert occurrences, 214 unique layer/expert pairs. For each observation, `100 × ||prediction − reference||₂ / ||reference||₂`, then linear median/p95 across observations. **Slots** reference captured native unweighted rows. **All**, **CPU**, **One CPU** reference the six-term routed-only sum of captured outputs with original FP32 weights in router order, replacing all, only CPU, or exactly one CPU slot respectively; unchanged rows kept native. All anchors had CPU slots. These are FP32 ordered products/additions, not necessarily device FMA order, no shared term or measured final sum. FP64 metrics. Last columns: median slot cosine vs native and median slot error vs BBB. MiB includes tile exponents, excludes external padding and runtime costs.

|GUD|MiB|Slots % (432)|All % (72)|CPU % (72)|One CPU % (307)|Slot cos|vs BBB %|
|---|---:|---:|---:|---:|---:|---:|---:|
|444|18.98|18.153/22.712|16.713/19.887|12.798/19.370|4.378/13.536|.9835889|18.034|
|448|24.61|13.213/18.713|11.983/15.857|8.798/15.262|3.121/9.640|.9912615|13.138|
|44B|35.16|13.211/18.683|11.970/15.849|8.782/15.249|3.116/9.621|.9912782|13.107|
|484|24.61|15.617/18.857|14.310/16.909|11.351/16.412|3.800/11.293|.9878362|15.521|
|488|30.23|9.341/13.705|8.182/11.589|6.370/10.816|2.265/6.679|.9956504|9.180|
|48B|40.78|9.325/13.688|8.173/11.578|6.360/10.800|2.261/6.659|.9956661|9.143|
|4B4|35.16|15.602/18.830|14.300/16.897|11.330/16.398|3.800/11.306|.9878551|15.499|
|4B8|40.78|9.306/13.705|8.174/11.546|6.342/10.784|2.261/6.657|.9956746|9.176|
|4BB|51.33|9.284/13.689|8.160/11.540|6.328/10.769|2.256/6.635|.9956941|9.140|
|844|24.61|15.726/18.463|14.386/16.533|11.454/16.283|3.791/11.759|.9877005|15.634|
|848|30.23|9.521/13.081|8.564/11.125|6.161/10.719|2.230/7.082|.9954924|9.375|
|84B|40.78|9.506/13.068|8.548/11.108|6.146/10.699|2.224/7.059|.9955051|9.357|
|884|30.23|12.588/13.517|11.752/12.834|9.415/12.824|3.042/9.586|.9920997|12.491|
|888|35.86|2.035/2.513|1.782/2.283|1.676/2.246|.513/1.634|.9997937|1.027|
|88B|46.41|1.934/2.428|1.712/2.204|1.597/2.170|.494/1.571|.9998135|.773|
|8B4|40.78|12.576/13.505|11.742/12.823|9.410/12.815|3.043/9.584|.9921214|12.481|
|8B8|46.41|1.981/2.471|1.758/2.224|1.645/2.188|.506/1.620|.9998038|.897|
|8BB|56.95|1.883/2.392|1.677/2.139|1.562/2.111|.482/1.557|.9998230|.580|
|B44|35.16|15.713/18.462|14.383/16.530|11.453/16.267|3.790/11.756|.9877106|15.617|
|B48|40.78|9.521/13.070|8.572/11.089|6.144/10.686|2.226/7.073|.9955097|9.367|
|B4B|51.33|9.508/13.044|8.553/11.079|6.129/10.671|2.220/7.055|.9955264|9.347|
|B84|40.78|12.576/13.512|11.742/12.823|9.413/12.820|3.039/9.582|.9921115|12.477|
|B88|46.41|1.963/2.479|1.757/2.238|1.645/2.190|.499/1.605|.9998077|.902|
|BB4|51.33|12.572/13.501|11.731/12.810|9.411/12.807|3.038/9.580|.9921311|12.468|
|BB8|56.95|1.909/2.442|1.729/2.162|1.612/2.136|.488/1.600|.9998182|.717|
|BBB|67.50|1.802/2.375|1.630/2.075|1.532/2.053|.463/1.540|.9998380|0|

|Uniform|CPU slot % med/p95 (307)|GPU slot % med/p95 (125)|All cos med/p95|CPU cos med/p95|One CPU cos med/p95|
|---|---:|---:|---:|---:|---:|
|444|18.150/22.751|18.157/22.182|.9859743/.9951304|.9917975/.9972823|.9990417/.9999098|
|888|2.144/2.578|1.404/1.629|.9998416/.9998991|.9998595/.9999617|.9999868/.9999988|
|BBB|1.938/2.397|1.102/1.206|.9998672/.9999251|.9998827/.9999690|.9999893/.9999990|

[Aggregate JSON](../.scratch/T100/aggregate.json) contains counts, both error percentiles and cosine p05/median/p95 for all mixes and cohorts, including the lower cosine tail.

## Packing and independent checks

- [Host converter](../probes/ista_precision/convert.cpp) checks via [wrapper](../probes/ista_precision/offline.sh) the same TT pin `cbd2992f8c73d2f440aa67626cb841eb1510b814` as [T007](bfp2-host.md) and clean data-format sources. Under `tt_metal/impl/data_format/`, `bfloat4.cpp:23–25`, `bfloat8.cpp:22–24` route to `blockfloat_common.cpp:347–400`; FP32, little-endian, `is_exp_a=false`, 16-wide faces select `bfp_tile_encode.hpp:63–102`. **Directly compiled the actual `bfp_simd.hpp:14–168` host row packers**, selected via `select_row_packer<3,float>` and `<7,float>`, for all 7,395,840 tiles per format. Own standard-tile addressing and unpack, not linked to TT runtime or whole tensor API. No claim of device pack/unpack or hardware path validation.
- Raw IQ1_S `[N,K]` is decoded in FP32 with signed 1/8 offset before applying any precision conversion. B operand is **K×N**, no col-tilization: each 32×32 tile at `(k//32)*(N//32)+n//32`, faces TL/TR/BL/BR, shared exponent per 16 adjacent **outputs** at fixed K. Exponent bytes first (64), then row-major face payload, low nibble first for 4. 576/1088 bytes per tile, 11,520 tiles per projection. `E` is maximum biased FP32 exponent. Align significands by truncating to 23 fractional places at shared scale, RNE magnitude to 3 or 7 bits, saturate, sign only for nonzero. Decode as signed magnitude times `2^(E−127−(width−2))` or zero. IQ-derived nonzero magnitudes are normal; no general exceptional-value behavior asserted. No intermediate BF16 before BFP packing. BF16 control weights rounded once RNE.
- [Independent checker](../probes/ista_precision/screen.py): [T054 decoder](../probes/ista_qb2/formats.py#L39) → explicit transpose → NumPy face reshape, `frexp`, scaled floor and tie-even `rint`. Checked exact page bytes **and** reconstructed FP32 values for both formats, BF16 values separately, all 48 tiles of a synthetic rectangular projection (including zeros), plus first/interior/last tiles on every real matrix (**1,926 tiles per format**); no mismatch. Wrong-axis controls differed for both. All 27 mixed synthetic forward outputs matched direct [T054 expert](../probes/ista_qb2/run.py#L172) calls. Same T098 BF16 input, hidden and four down partial boundaries, software clamp 10 and FP32 GEMMs; no further gate/up pack, SFPU or TT accumulation simulation.

## Reproduce locally

`bash probes/ista_precision/offline.sh test` for synthetic checks; `bash probes/ista_precision/offline.sh real` for aggregate output with the trusted T097 private file and T098 dependencies. [Strict loader](../probes/ista_capture/decode.py), [T096 pack validation](../probes/ista_alignment/check.py) and [T098 reductions](../probes/ista_real_fidelity/run.py) reused. 214 read-only slices (1,479,168,000 B plus metadata), no stored arrays, IDs, packed pages or per-record metrics. Nice +10, affinity and BLAS ≤3 CPUs, cores off; full run ~100 s. No server, network, accelerator, installs or campaign changes.
