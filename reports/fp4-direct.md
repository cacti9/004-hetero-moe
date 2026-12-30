# T138 — Official FP4 directly to BFP_B versus the IQ1_S cascade

**Direct BFP8_B preserved every numeric weight of this official expert.** It did not preserve the negative-zero sign. BFP4_B did not preserve FP4, despite equal payload bit width. At RMS 1, full expert relative error against official FP4 was **0% direct vs 77.66% via decoded ISTA** for BFP8_B; **16.74% vs 79.72%** for BFP4_B; **73.95% vs 90.62%** for BFP2_B. Much of the cascaded difference is already present **before** target conversion. These are one-expert synthetic arithmetic results, not quality comparisons, native runtime parity, or losses against training weights.

## Paired design

Use [T126's four arms](iq-source.md#equivalence-gates-before-attributing-loss) after [T137 fixed-coordinate checks](iq-source-alignment.md) passed. **F** = [official 1214 L0 E0 FP4](iq-source-fixture.md), already quantized, not BF16 originals. **I** = decoded IQ1_S from the verified T106 local factor fixture. **F2/F4/F8** and **I2/I4/I8** = `Q(F)` and `Q(I)` using the same unoptimized pinned Metalium BFP2_B/4_B/8_B encoder. All three matrices converted independently. No transforms, gain, retraining, hidden alignment or tuning. Matching coordinates do not establish that F was the exact upstream conversion input to I. Incremental `Q(I)` vs I is a different denominator from `Q(I)` vs F; errors are not additive.

- [Study](../probes/fp4_direct/study.py) calls [T137 `matrices`](../probes/iq_source/alignment.py) for each projection with pinned receipt, raw tensor, manifest and reconstructed FP32 digest checks. Independent all-lane signed integer half-unit FP4 decode matched the table decode including zero signs. `w1/w3/w2` → gate/up/down. Low nibble first along K. One unsigned scale `e = E8M0 − 127` per output and 32 input lanes. All matrices in logical `B[K,N]` order for packing. No intermediate BF16 rounding of weights.
- [T054 input construction and computation](../probes/ista_qb2/run.py#L167): NumPy PCG64 54001 FP32 standard normals `[96,5120]`, normalize each row to assigned RMS; consecutive 32-row sets .25, 1, 4, identical between all arms, SHA-256 `0d3d18ba16a10c3f92cc8e17a2ad147cb683b7d9a1bd0b0849859a63eae127ba` checked. FP32 GEMMs and `h = SiLU(min(gate,10)) × clip(up,−10,10)`, stable software sigmoid. Unit routing, no shared branch. Down is four contiguous K=576 FP32 partials, ordered FP32 sum. `down_F_hidden` applies **every** down matrix to the same F hidden, while `expert` uses each arm's own hidden. Also fixed I hidden for incremental comparisons.
- Primary mode FP32 throughout. Secondary BF16-boundary mode rounds input, hidden and each down partial to nearest-even BF16 on **both sides**, using FP32 intermediate computation and final summation, not separate gate/up or final-output rounding. No modeled native FP8 activation path, CUDA or device accumulation. FP64 reductions flattened across all rows and dimensions per RMS; `error = ||candidate−reference||₂/||reference||₂`, norm ratio = `||candidate||₂/||reference||₂`.

## Own-hidden full expert

Cells are **relative L2 / cosine / norm ratio** (fractions, not percentages). The reference follows `vs`. F vs F is exactly 0/1/1.

|Candidate vs reference|RMS .25|RMS 1|RMS 4|
|---|---|---|---|
|I vs F|.76570/.68134/.90613|.77669/.67389/.91341|.80221/.65232/.91512|
|F2 vs F|.73152/.68206/.66387|.73948/.67347/.65362|.75364/.66156/.73666|
|I2 vs F|.89724/.58919/.97930|.90624/.58479/.98884|.92159/.57687/1.00361|
|I2 vs I|.53604/.87008/1.08075|.53161/.87263/1.08259|.53648/.87305/1.09671|
|F4 vs F|.16574/.98740/1.03668|.16740/.98730/1.03997|.17167/.98606/1.02841|
|I4 vs F|.78533/.66802/.91900|.79725/.65923/.92417|.82129/.63886/.92635|
|I4 vs I|.20505/.97937/1.01420|.20712/.97887/1.01179|.21762/.97668/1.01228|
|F8 vs F|0/1/1|0/1/1|0/1/1|
|I8 vs F|.76568/.68131/.90593|.77660/.67385/.91297|.80219/.65232/.91503|
|I8 vs I|.01048/.99995/.99978|.01054/.99994/.99952|.01125/.99994/.99991|

I8 has small but measurable incremental error against I; the slightly smaller RMS-1 error of I8 than I against F is not recovery of original information. Direct F2 has much lower output norm, even where its cosine is close to I's.

## Projection isolation

Weights column = relative L2 gate/up/down. Remaining arithmetic columns relative L2 at RMS 1. Down uses the **F hidden** on both sides even in `vs I` rows. In those rows, alternatively fixing the **I hidden** gives .34202/.12565/.00664 for I2/I4/I8. Clamp column = candidate gate/up fractions (%) at RMS 4; all arms had zero clamps at RMS .25 and 1 (73,728 lanes per role per RMS). Last column = own-hidden full expert relative L2 at RMS 1 in secondary BF16-boundary mode.

|Candidate vs reference|Weights G/U/D|Gate|Up|Hidden|Down fixed F|Clamped % G/U|BF16 proxy|
|---|---|---:|---:|---:|---:|---|---:|
|F vs F|0/0/0|0|0|0|0|4.583/8.938|0|
|I vs F|.57478/.57385/.56351|.57570|.57346|.67528|.49331|4.823/9.220|.77669|
|F2 vs F|.52160/.52072/.51794|.52017|.51966|.62000|.52030|2.984/5.832|.73947|
|I2 vs F|.64150/.64094/.63636|.64233|.63944|.76696|.58109|5.363/10.535|.90623|
|I2 vs I|.29657/.29437/.34604|.29628|.29268|.40489|.34126|5.363/10.535|.53159|
|F4 vs F|.10636/.10578/.10400|.10618|.10555|.12730|.10638|4.772/9.367|.16746|
|I4 vs F|.58917/.58823/.57583|.58950|.58710|.69281|.50777|4.949/9.420|.79724|
|I4 vs I|.13100/.13142/.12914|.13014|.13043|.16680|.12594|4.949/9.420|.20713|
|F8 vs F|0/0/0|0|0|0|0|4.583/8.938|0|
|I8 vs F|.57481/.57387/.56354|.57574|.57347|.67520|.49335|4.831/9.216|.77659|
|I8 vs I|.00661/.00661/.00677|.00656|.00657|.00828|.00662|4.831/9.216|.01103|

[Aggregate JSON](../.scratch/T138/aggregate.json) includes all projection and weight cosines, norm ratios, errors, both hidden controls, both boundary conventions, all RMS levels and clipping counts. No saved weights, packed pages or activations.

## What is bitwise representable?

[Native CPU row encoder wrapper](../probes/fp4_direct/host.cpp) uses [T100 conventions](ista-precision.md#packing-and-independent-checks) at clean Metalium pin `cbd2992f8c73d2f440aa67626cb841eb1510b814`, `tt_metal/impl/data_format/{blockfloat_common.cpp:347–400,bfp_tile_encode.hpp:63–102,bfp_simd.hpp:14–168}`. Actual `select_row_packer<b−1,float>` for width `b`. Each 32×32 K×N tile has 64 exponent bytes and 128·b payload bytes. Four 16×16 faces TL/TR/BL/BR, exponents shared across **16 adjacent N outputs at fixed K**. Lower bits first. Before RNE, significands align by truncating at 23 binary fractional places relative to the shared exponent, then saturate magnitude, suppress signed zero. BFP2_B/4_B/8_B use 320/576/1088 B per tile, or 11,059,200 / 19,906,560 / 37,601,280 B per expert vs 18,800,640 B official FP4 including scales and 6,912,000 B source IQ1_S. This is storage, not a throughput claim.

For a nonzero group let `E=floor(log2(max |w|))`, and source magnitude `|w|=m·2^(e−1)` with `m∈{0,1,2,3,4,6,8,12}`. Target step `2^(E−b+2)`. Exact magnitude iff **`m·2^(e−E+b−3)` is integral and ≤ `2^(b−1)−1`**. Checked this prediction against every converted F lane. BFP4_B's shared exponent cannot in general preserve FP4's per-code exponent, even for equal source scales. For BFP8_B, `E≤max(e)+2` because maximum E2M1 magnitude is 6; a local scale spread `max(e)−min(e)≤3` ensures `E−e≤5`, hence exact. The fixture spans four exponent steps **globally** but no local group exceeds three. Within the wider global range, exceptions require `E−e=6` and odd `m` (=1 or 3), halfway between BFP8 levels. A synthetic group with peak .25 and small-scale magnitudes .5/256 and 1.5/256 rounded to 0 and 2/256 by ties-to-even, while 1/256 survived. This is not a general FP4→BFP8 losslessness guarantee.

|Local scale spread|16-lane groups|F2 changed lanes|F4 changed lanes|F8 changed lanes|
|---:|---:|---:|---:|---:|
|0|26,144|317,005|69,246|0|
|1|2,118,176|25,627,036|5,826,442|0|
|2|67,296|819,167|194,097|0|
|3|224|2,648|626|0|
|Total|2,211,840|26,765,856|6,090,411|0|

F2/F4 newly zeroed 20,002,432 / 3,321,814 nonzero lanes. **Signed-zero caveat:** preserving both E2M1 zero signs as [T137](../probes/iq_source/alignment.py) does, 2,042,364 lanes are `−0` in F. BFP encoders canonicalize to `+0`; literal FP32 bit changes including those zeros are 28,808,220 / 8,132,775 / 2,042,364 out of 35,389,440 for F2/F4/F8. With both zero codes mapped to `+0` as in [official conversion table](../.scratch/T133/convert.py.txt#L13), F8 matches every decoded FP32 bit. No inference about recovering source bytes.

## Reproduction and validation

`bash probes/fp4_direct/offline.sh test` and `bash probes/fp4_direct/offline.sh real` from repo root. [Wrapper](../probes/fp4_direct/offline.sh) uses at most two CPUs, nice +10, disabled cores and existing local compiler/NumPy. Private T133 and T106 only, no original model/shard read, upstream Python execution, devices/runtime linkage, network or installs. Real run ~37 s. All 207,360 pages across two sources, three projections and three widths matched an independent `frexp`/fixed-point/RNE NumPy face oracle byte-for-byte and decoded FP32 bits exactly. All BFP2 pages also passed [T030 unpack and re-pack](../probes/full_expert/oracle.py) **after** native quantization (T030 packing alone is not an arbitrary-weight encoder). Non-square synthetic transpose negatives and BFP8 halfway cases passed. No alternate axis, format or gain selected by results.
