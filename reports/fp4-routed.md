# T156 — Official FP4 substitutions on 25 matched routed anchors

**The modeled Q8 path stayed within 0.902% p95 of the F-substituted six-slot sum, but changed that sum by 50.900% p95 relative to original stock.** These are different questions: approximating the official FP4 arithmetic versus changing a live model's expert. Neither measures whether substituting improves quality. [T157's independent coordinate check](fp4-matched-check.md) passed all nine projections without fitted transforms; that supports the correspondence but does not establish exact source provenance.

## Observations

[T151's frozen T099-first 32](ista-frozen-exposure.md) intersect [T097](ista-capture-device.md) at [25 slots in 25 distinct anchors](ista-anchor-exposure.md). Three distinct layer/expert pairs, all 25 slots GPU-owned on these visits; selected weight sum 6.5904, about 6.10% of all 72 anchors' routed mass. These are actual selected calls, not forced inputs. Metrics condition on the 25 affected rows only; no dilution by the 47 untouched anchors or extrapolation to all 32 pairs.

For each matched slot, compare the unweighted expert output and recompute its anchor's **complete six-term routed-only sum** in original router order. Change only that slot, keep the other five captured FP32 results and all six captured weights fixed. `F` in the sum tables means one official replacement, **not six official experts**. `Stock` in the sum tables means the reconstructed original sum, not a captured device sum. FP32 products and ordered additions, no shared expert, weight normalization or device FMA claim. Each recomputation matched the independent `stock_sum + weight × (candidate − stock_slot)` check within 1e−6 pooled relative L2.

Metrics: `100 × ||candidate−reference||₂/||reference||₂` in FP64. Pooled concatenates all 25 vectors, p50 and p95 are linear percentiles across the 25 individual ratios. Cosine and candidate/reference norm ratio are pooled. Each reference's self-error is zero by definition. Reversing F and stock changes the denominator.

### Unweighted expert outputs

|Reference|Candidate|Pooled %|p50 %|p95 %|Cosine|Norm ratio|
|---|---|---:|---:|---:|---:|---:|
|F|Direct BFP8_B|0|0|0|1|1|
|F|Modeled Q8|1.137|1.136|1.179|.999935|.99998|
|F|KN MSE BFP4_B|10.386|10.679|11.940|.995068|.96428|
|F|Stock|52.019|56.535|65.664|.854683|.82186|
|Stock|F or direct BFP8_B|63.294|66.659|83.020|.854683|1.21676|
|Stock|Modeled Q8|63.297|66.721|83.006|.854661|1.21673|
|Stock|KN MSE BFP4_B|60.782|65.490|80.664|.855360|1.17330|

### Weighted routed sums

|Reference|Candidate|Pooled %|p50 %|p95 %|Cosine|Norm ratio|
|---|---|---:|---:|---:|---:|---:|
|F|Direct BFP8_B|0|0|0|1|1|
|F|Modeled Q8|.601|.477|.902|.999982|1.00002|
|F|KN MSE BFP4_B|5.367|4.695|8.112|.998604|.98914|
|F|Stock|26.549|23.447|44.454|.964202|.95112|
|Stock|F or direct BFP8_B|27.913|24.460|50.876|.964202|1.05139|
|Stock|Modeled Q8|27.919|24.456|50.900|.964191|1.05142|
|Stock|KN MSE BFP4_B|26.800|23.568|49.155|.966238|1.03997|

MSE's slightly smaller change from stock does **not** make it the better approximation to F. The F replacement moves the expert's pooled norm up by about 22% vs stock; MSE reduces that change. The 25 correlated inputs come from a single capture with failed greedy off/on text parity. No independent requests, router feedback, logits, acceptance or quality evidence. A hardware implementation and an end-to-end quality test would be needed separately.

## Checks and arithmetic

- [Host probe](../probes/fp4_routed/routed.py) uses [T155 `matched.keys()`](../probes/iq_source/matched.py) and [strict capture reader](../probes/ista_capture/decode.py). Revalidated all three [ledger SHA-256 pins](fp4-matched-source.md), directory/file ownership, mode and link checks, header and length hashes, fixed-coordinate names, shapes, dtypes, range offsets and sizes, and all 18 tensor hashes. [Type 39 witness](../probes/fp4_type39/witness.py) rebound in memory only to T155, with exact byte recovery, corruption checks and bit agreement between decoded E2M1 and doubled-integer/half-scale reconstruction. These checks do not prove that stock retained the same coordinate semantics.
- F = official FP4 decoded to FP32, not earlier BF16 training weights. Same [T152](fp4-type39.md) FP32 full down product, upper gate clamp 10, up clamp ±10, FP32 SiLU and hidden. Modeled Q8 = type 39 arithmetic on **both input and recomputed hidden**: 32-lane blocks, round-to-nearest ties away, half-rounded scales, 16-product integer sums and lane-ordered FP32 noncontracted accumulation. All modeled projections passed T152's dense dequantized-input cross-check. Not the official GPU activation implementation.
- Direct BFP8_B = [T138 pinned host packer](fp4-direct.md), checked all page bytes and decoded values against independent NumPy face arithmetic. **Zero numerical changes across 106,168,320 weights**, all outputs equal F. Zero signs can canonicalize and wider future scale spreads need separate validation. KN MSE = [T142](fp4-opt.md) no-gain fixed BFP4_B rule for all three projections, nearest-even signed magnitudes and four candidate steps per group of 16 adjacent N, smaller step on ties. Decoded nibble errors checked against SSE and full exponent search on 64 fixed groups per matrix. Both BFP arms use F's FP32 activation boundaries, not modeled Q8 or BF16. No fitting on captured rows.
- `bash probes/fp4_routed/offline.sh` from repository root with existing T138 CPU library and private verified fixtures. One BLAS thread, ≤2 CPUs, nice +10, cores/bytecode off. Aggregate stdout only; no raw IDs, payloads, activations or weights persisted. No weight reads beyond T155; no devices, network, installs or campaign changes.
