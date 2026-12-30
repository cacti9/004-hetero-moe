# T107 — IQ1_S ternary dot plus signed activation-sum correction

**Keep the correction.** On all 432 T097 expert slots the immediate FP32 factorization differed from decoded IQ with matching BF16 boundaries by **0.01130% median / 0.05019% p95** relative L2. Deferring the correction to a separate FP32 accumulator gave **0.01289% / 0.05026%**. Omitting it gave **24.91% / 31.92%**. The identity is exact over the reals but does **not** give bitwise FP32 or native-owner parity. No parameters fitted.

## Computation

For group `g` of 32 K-adjacent inputs and output lane `n`, `s = fp32(d)·(2u+1)` where `d` is the block's stored binary16 scale shared across eight groups, `u=(header>>12)&7`, `σ=−1` if bit 15 is set else `+1`. With the [pinned ternary table](../.scratch/T003/basalt/include/basalt/ggml/ggml_common.h#L1055) and [IQ1_S layout](iq-native.md), `wᵢ=s·(vᵢ+σ/8)` for `vᵢ ∈ {−1,0,1}`. Thus

```
A_g = Σᵢ xᵢ                # once per activation row/group, reusable across outputs
z_gn = Σᵢ xᵢ vᵢ            # ternary dot
c_gn = σ_gn A_g / 8
y_n = Σ_g s_gn (z_gn + c_gn)
```

[Projection kernel](../probes/iq_factor_fidelity/factor.cpp): FP32 pair 16 apart then AVX512 reduction for each sum of 32, separate multiply and add (`-ffp-contract=off`), ascending-group FP32 running sums. `s` and `σ` vary by **output and group**. Deferral means accumulating `s·z` and `s·c` separately and adding once per output or down shard, **not** applying one scale or sign to a global input sum. `d` widens exactly; odd scale and shifted weights fit FP32 for finite IQ data. A stored zero grid lane still contributes the shift.

[Replay](../probes/iq_factor_fidelity/screen_factor.py) follows [T098](ista-real-fidelity.md): input rounded BF16, 160 groups per gate/up output, FP32 `g=min(gate,10)`, `u=clip(up,−10,10)`, stable software `g·sigmoid(g)·u`, BF16 hidden. Down runs four 576-wide K shards, 18 groups each; the shard starts are group-aligned but need not be 256-aligned. BF16-round each completed down partial, then ordered FP32 sum. No extra gate/up boundary rounding. All BF16 conversions are nearest-even. This is a host precision model; neither hardware reduction order nor SFPU/pack behavior is asserted.

## Identical-boundary decoded IQ reference

Per-slot `100 × ||candidate−reference||₂ / ||reference||₂`; median, p95 and maximum over 432 occurrences. Pooled = same formula concatenated, not the mean of ratios. FP64 metrics. Reference is decoded FP32 weights, FP32 matrix products with the same BF16 boundaries. Sensitivities apply on **all three projections** unless specified. FP32 running sums always retained. `B(·)` denotes one BF16 round and widen, `H(·)` binary16 round and widen.

|Variant / term accumulated|Median %|p95 %|Pooled %|Max %|Median cosine|
|---|---:|---:|---:|---:|---:|
|Immediate `s·(z+c)`|.01130|.05019|.02166|.12854|.9999999936|
|Deferred `s·z`, `s·c`|.01289|.05026|.02223|.12597|.9999999917|
|`H(s)·(z+c)`|.17141|.22180|.17931|.29618|.9999985314|
|`B(s)·(z+c)`|.37212|.42880|.38419|.48601|.9999931190|
|`s·(B(z)+c)`|.37603|.43028|.39168|.60173|.9999929977|
|`s·(B(z)+B(c))`|.37784|.43545|.39476|.60766|.9999929006|
|`B(s·(z+c))`|.36878|.43283|.38399|.47698|.9999932188|
|Combined `B(B(s)·(B(z)+B(c)))`|.51448|.59756|.53091|.67384|.9999869523|
|No correction: `s·z`|24.9084|31.9209|26.3950|35.6165|.9686899242|
|Immediate down only, decoded hidden|.00225|.00882|.00420|.01529|.9999999997|
|T100 BBB (expanded BF16 weights)|.37145|.42860|.38187|.47608|.9999931338|
|T100 888 (BFP8_B weights)|.98102|1.20115|1.03227|1.32353|.9999519393|

Scale rounding concerns the **product** `s`, not `d`, which is already half. FP16 product storage was less damaging here than BF16 but may overflow for other weight sets. A single BF16 conversion of scale, ternary partial or whole group costs roughly as much as expanding all weights to BF16 in this test. These are not additive errors. Directly against T100 BBB and 888 outputs as respective denominators, immediate gave **.37139/.42904%** and **.98160/1.20102%**. Combined gave **.56210/.65705%** and **1.05955/1.29604%**.

### Why exact algebra still differs

- Synthetic group checks on bounded dyadic inputs confirmed the decoded and factored group dot are equal in FP64. In FP32 the direct BLAS product and factored projection round different intermediate quantities and sum in a different order. Immediate gate/up pooled relative errors were `1.219e−6` / `1.253e−6` **as ratios**, and hidden before BF16 `1.813e−6`. Small changes cross rounding thresholds: 1,406 of 995,328 hidden BF16 values changed. Deferred changed 1,417.
- The immediate path changed 81,312 of 8,847,360 BF16 down partial values vs decoded IQ. Feeding **identical decoded-reference hidden BF16** to the factored down instead reduced that to 2,711; pooled pre-round down-partial relative error fell from `6.176e−5` to `4.368e−7`. The nonlinear hidden rounding and propagation materially affect the final error. These counts compare numeric values, not signed-zero bits.
- No full immediate or deferred output vector equaled the decoded reference exactly. Comparing deferred to immediate directly, 34/432 outputs were numerically identical; median/p95 relative difference **.00128% / .03064%**. Close aggregate errors do not imply substitutable bit patterns.

## Native owner references

All 72 anchors and 214 distinct layer/expert pairs, no selection by score. Captured unweighted native rows were independently matched in [T096/T097](ista-capture-device.md); CPU uses Q8_K, GPU Q8_1, not BF16. Consequently even the decoded reference differs from native. Small reversals vs native are not gains in algebraic fidelity. Median/p95 relative error **percent**. `All`, `CPU`, `One` reference the full six-term routed sum, respectively replacing all slots, only CPU slots, or one CPU slot at a time. Untouched rows remain captured native; original FP32 weights in router order, no normalization, shared expert or measured device sum.

|Variant|Slot (432)|CPU slot (307)|GPU slot (125)|All (72)|CPU (72)|One (307)|Median slot cos|
|---|---:|---:|---:|---:|---:|---:|---:|
|Immediate|1.7841/2.3645|1.9200/2.3878|1.0784/1.1815|1.6201/2.0583|1.5191/2.0312|.4556/1.5356|.99984146|
|Deferred|1.7841/2.3643|1.9200/2.3878|1.0775/1.1814|1.6201/2.0583|1.5190/2.0311|.4556/1.5356|.99984148|
|FP16 scale|1.7825/2.3641|1.9199/2.3890|1.0781/1.1779|1.6219/2.0645|1.5183/2.0346|.4567/1.5373|.99984143|
|BF16 scale|1.7970/2.3730|1.9323/2.4016|1.1028/1.2223|1.6330/2.0715|1.5322/2.0453|.4599/1.5369|.99983873|
|BF16 dot|1.8029/2.3687|1.9365/2.4042|1.1017/1.2193|1.6322/2.0746|1.5335/2.0488|.4607/1.5448|.99983764|
|BF16 both partials|1.8020/2.3677|1.9389/2.4072|1.1049/1.2193|1.6330/2.0800|1.5322/2.0550|.4614/1.5440|.99983804|
|BF16 group|1.7993/2.3713|1.9351/2.3988|1.1024/1.2166|1.6309/2.0843|1.5265/2.0500|.4597/1.5467|.99983853|
|Combined|1.8373/2.3890|1.9594/2.4224|1.1510/1.2790|1.6581/2.1093|1.5498/2.0769|.4681/1.5598|.99983175|
|Omit|24.9497/31.8605|24.9460/32.1282|25.0593/30.3619|22.6922/27.2474|17.8170/25.9325|6.0025/18.5713|.96861923|
|Decoded|1.7842/2.3644|1.9202/2.3878|1.0784/1.1821|1.6199/2.0582|1.5191/2.0310|.4557/1.5357|.99984148|
|BBB|1.8022/2.3752|1.9384/2.3966|1.1025/1.2062|1.6302/2.0747|1.5324/2.0528|.4628/1.5398|.99983799|
|888|2.0352/2.5128|2.1435/2.5784|1.4044/1.6290|1.7821/2.2831|1.6764/2.2457|.5132/1.6340|.99979371|

## Validation and reproduction

- From repo root `bash probes/iq_factor_fidelity/offline.sh test` and, with the private local T097 capture, `bash probes/iq_factor_fidelity/offline.sh real`. [Wrapper](../probes/iq_factor_fidelity/offline.sh) builds only under `.scratch/T107`; requires existing T100 `convert.so` and dependencies. Nice +10, affinity/BLAS ≤3 CPUs, cores off, no devices, network or installation. Full run ~52 s. Strict [T090 reader](../probes/ista_capture/decode.py), [T096 pinned metadata and bounded reads](../probes/ista_alignment/check.py): 214 read-only slices, 1,479,168,000 B plus metadata. No persisted arrays, identifiers or raw samples.
- Synthetic gate/up and non-block-aligned down shards: C++ expanded weights equal [T054 decoder](../probes/ista_qb2/formats.py#L39); all ten paths match independent NumPy ordered FP32 sums exactly for these dyadic examples including zero and half subnormal scales. Real controls recomputed with [T100 converter](../probes/ista_precision/screen.py) and [T098 reductions](../probes/ista_real_fidelity/run.py). All 36 native aggregate fields **per control** reproduced T098 decoded-boundary and T100 BBB/888 exactly. [Aggregate results](../.scratch/T107/aggregate.json) include pairwise and stage diagnostics, all native cohorts and cosine percentiles.
- One correlated trajectory, fixed activation and routing inputs. [T097](ista-capture-device.md) failed greedy off/on text parity. No logits, later-layer feedback, hardware feasibility, timing or model-quality inference.
