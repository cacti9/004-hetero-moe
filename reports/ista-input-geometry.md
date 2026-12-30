# T176 — Does positive AR(1) describe adjacent activation channels?

**Not on these inputs.** The uncentered, pooled lag-1 coefficient inside K32 blocks is **−0.0046**, versus **+0.8507** under the matched-size synthetic AR(+.85) control. Across the six layers individually it ranges from −0.0135 to +0.0027. No block's pooled coefficient reached +0.5; every positive AR block did. But the real data are not independent white noise: individual channel pairs show both signs at short **and** long distances, and adjacent windows have mean cosine **0.435**. Keep AR(+.85) as a deliberate stress case for [correlation-aware updates](../research/gsq-rco.md), not an empirical prior for these channels.

## Scope and controls

[Script](../scripts/ista_input_geometry.py) validates the complete [T097](ista-capture-device.md) file with the [strict reader](../probes/ista_capture/decode.py). Only the input `x` is analyzed: 12 chronological row-zero anchors per layer, six layers, 5,120 K coordinates per vector. No router selection or ownership filtering, no outputs or weights analyzed. This is gate/up input geometry, **not** the 2,304-channel down hidden. K32 is the input span of a tile; a physical KN exponent group runs across 16 **outputs**, not these 32 inputs.

Use the [T169/T170 population moment](../probes/native_math/protocol.py) `H[i,j]=ρ^|i−j|` for three matched-size controls. One shared PCG64 seed 169170 standard-normal bank, shape 6 × 12 × 160 × 32, multiplied by the transposed Cholesky factor separately for ρ = +.85, 0, −.85. Independent blocks, layers and windows in each control. This matches the protocol's within-block law, **not** its 128-row calibration size. One draw each, not confidence intervals. No estimation of ρ, training, evaluation split or held-out claim.

## Pooled second moments

For lag `h<32`, compare left and right values `a=x[k]`, `b=x[k+h]` **within each aligned 32-wide block** only, no wrap or crossing. At lag one there are 160 × 31 pairs per vector. For `h≥32`, use all `5120−h` valid channel pairs per vector as long-distance diagnostics. Pool products, never pair values from different layers or windows. Raw moment = `mean(a b)`; coefficient = `Σab / sqrt(Σa² Σb²)`. Neither subtracts the mean. The coefficient energy-weights observations; the overall mean square is 0.12834 for the anchors vs 1.00762 / 1.00350 / 1.00391 for positive / white / negative controls. At lag one, averaging each anchor's coefficient equally instead gives −0.0043.

|K lag|Anchor raw moment|Anchor coefficient|AR +.85|White|AR −.85|
|---:|---:|---:|---:|---:|---:|
|1|−.000595|−.00464|.85069|−.00028|−.85007|
|2|−.000459|−.00358|.72411|.00232|.72260|
|4|.000954|.00744|.52501|−.00165|.52050|
|8|−.000545|−.00423|.27987|.00050|.27146|
|16|−.000212|−.00165|.08294|−.00319|.07069|
|31|.001290|.00982|−.00126|−.00643|−.01460|
|32|.000209|.00163|.00607|.00250|.00685|
|64|.000063|.00049|.00629|−.00008|−.00770|
|256|.001135|.00883|.00582|.00297|.00412|
|1024|−.000320|−.00249|−.00224|.00398|−.00390|
|2048|.000361|.00280|.00257|−.00097|−.00687|

Across the 960 layer/block combinations, pooling only that block's 12 × 31 lag-one products gives p05/median/p95 **−.118/−.007/.120** (white −.084/−.001/.087; positive AR .799/.848/.887). Near-zero pooled moments are not just cancellation between strongly positive and negative layers.

## Individual coordinates are different from a pooled lag

For each **fixed layer and coordinate pair**, compute `r = H[i,j]/sqrt(H[i,i] H[j,j])` across its **12** windows. Summarize those coefficients equally, not as if the six layers supplied 72 observations of the same coordinates. At lag one this yields 29,760 overlapping pair estimates, not independent replicates.

|Data / lag|Mean r|Mean abs(r)|p05 / median / p95 of r|p95 abs(r)|r ≥ .8 / r ≤ −.8 (%)|
|---|---:|---:|---|---:|---|
|Anchors 1|−.0048|.3133|−.622 / −.004 / .615|.695|.662 / .585|
|Anchors 16|.0007|.3162|−.622 / −.001 / .619|.699|.684 / .586|
|Anchors 256|.0053|.3145|−.615 / .005 / .623|.700|.689 / .620|
|Anchors 2048|.0034|.3177|−.626 / .011 / .628|.702|.727 / .629|
|White 1|−.0009|.2329|−.472 / −.003 / .472|.547|.047 / .040|
|AR +.85 1|.8399|.8399|.662 / .861 / .947|.947|74.469 / 0|
|AR −.85 1|−.8393|.8393|−.947 / −.860 / −.662|.947|0 / 74.089|

Two checks help interpret the broad tails:

- A fixed random K permutation per layer, identical across its 12 windows (seed 176), preserves all temporal inner products. Mean absolute lag-one coefficient barely changes on anchors (.3133 → .3131); positive AR falls from .8399 to .2337. The observed heterogeneity does not appear concentrated at adjacent coordinates. This is a control, not a proposed model permutation.
- Subtracting each coordinate's own 12-window mean as a **diagnostic only** gives mean absolute lag-one / lag-256 coefficients .2704/.2700 (white .2446/.2475). Shared mean directions matter. The [linear reconstruction objective](../research/gsq-rco.md) uses **uncentered** moments; centering changes that objective. Broad absolute coefficients do not imply stable exploitable pairwise correlations: even independent white rows give .233 in this small sample.

## Dependence across windows

Normalize each complete K vector to unit length. Compare only windows from the same layer. `Near` = consecutive windows, `far` = separation ≥6; 66 near, 126 far and 396 total unordered pairs across layers. Separations count verification windows, not token distances. The participation ratio `tr(C)²/tr(C²)` of each layer's 12×12 row cosine Gram `C` is averaged across layers. Its ceiling is 12; it is not an estimate of intrinsic model rank or independent sample count.

|Data|Mean pair cosine|Near|Far|Mean participation ratio|
|---|---:|---:|---:|---:|
|Anchors|.3359|.4345|.2636|5.00|
|White|−.0003|.0011|−.0016|11.98|
|AR +.85|.0037|−.0014|.0044|11.87|
|AR −.85|−.0014|−.0005|−.0063|11.87|

Layer mean near cosine ranged .409–.448. One short correlated trajectory, previously inspected and with failed greedy off/on text parity, cannot separate persistent channel structure from request-specific means or temporal dependence. A per-layer K32 empirical moment has rank at most 12. **Do not infer that diagonal calibration suffices, choose a coordinate order, or transfer these diagnostics to down inputs.** Independent requests would be needed to establish useful repeatable structure.

Reproduce from root: `nice -n 10 taskset -c 2 python3 -IB scripts/ista_input_geometry.py`. Single CPU, cores and bytecode off; checked Cholesky moments, local pair counts and permutation invariance. Aggregate stdout only; no saved arrays, raw identifiers or logs. No model reads, traffic, installs or device work.
