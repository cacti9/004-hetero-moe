# T098 — real-anchor IQ1_S fidelity, offline only

On this capture, replacing **one CPU slot at a time** with BF16-expanded IQ gave **0.463% median / 1.540% p95** relative error in the weighted routed sum. Tuned BFP2_B with an independently fitted synthetic gain gave **9.362% / 29.004%**. Prefer BF16-expanded IQ for an arithmetic control; even the single-slot BFP2_B substitution has a substantial tail. This is **not** a quality or deployment verdict: [T097](ista-capture-device.md) failed greedy off/on text parity. The comparison conditions on a single captured trajectory and holds routing, activations and all other slots fixed.

## Measured against captured unweighted native outputs

All 72 anchors across the six T090 layers, 432 slot occurrences, 214 distinct layer/expert pairs. Slots are scored individually, not averaged by unique expert. `All`, `CPU`, `One CPU` denote **full routed-only sums** after replacing all six slots, all CPU slots only, or exactly one CPU slot respectively. All 72 anchors had a CPU slot; the last case counts every possible single CPU substitution once. Other slots retain their exact captured outputs. Each reference sum uses all six original FP32 weights and native outputs in router order; no normalization, shared term, or captured device sum. CPU FP32 products and sequential additions, not guaranteed CUDA FMA parity ([stock reduction](../.scratch/T003/basalt/src/models/deepseek41/ops.cu#L27)).

Each observation is one 5120-vector. Error = `100 × ||prediction-reference||₂ / ||reference||₂`; cosine is not a percent. FP64 metrics, unweighted linear percentiles across observations. Lower cosine tail shown as well as p95. Repeated slots and anchors are correlated, not independent samples.

|Candidate|Observation|n|Error % median|Error % p95|Cos median|Cos p05|Cos p95|
|---|---|---:|---:|---:|---:|---:|---:|
|IQ BF16|Slot|432|1.8022|2.3752|.9998380|.9997195|.9999462|
|IQ BF16|CPU slot|307|1.9384|2.3966|.9998121|.9997135|.9998738|
|IQ BF16|GPU slot|125|1.1025|1.2062|.9999397|.9999273|.9999530|
|IQ BF16|All|72|1.6302|2.0747|.9998672|.9997851|.9999251|
|IQ BF16|CPU|72|1.5324|2.0528|.9998827|.9997896|.9999690|
|IQ BF16|One CPU|307|.4628|1.5398|.9999893|.9998815|.9999990|
|Tuned|Slot|432|53.9580|67.9967|.9268127|.8949230|.9488414|
|Tuned|CPU slot|307|53.6596|68.0819|.9268003|.8953028|.9483659|
|Tuned|GPU slot|125|54.9664|67.5857|.9271949|.8945733|.9502251|
|Tuned|All|72|50.7832|59.1459|.9408641|.9199511|.9609087|
|Tuned|CPU|72|37.1657|58.0979|.9539626|.9231995|.9795865|
|Tuned|One CPU|307|13.0457|39.0806|.9919350|.9527186|.9992498|
|Tuned + gain|Slot|432|38.2691|45.5770|.9268127|.8949230|.9488414|
|Tuned + gain|CPU slot|307|38.4269|45.7212|.9268003|.8953028|.9483659|
|Tuned + gain|GPU slot|125|38.0700|45.2006|.9271949|.8945733|.9502251|
|Tuned + gain|All|72|35.1062|40.3689|.9408996|.9200783|.9606019|
|Tuned + gain|CPU|72|28.9122|39.4750|.9606298|.9254209|.9886386|
|Tuned + gain|One CPU|307|9.3624|29.0042|.9956158|.9607219|.9995825|

## Separating activation arithmetic from weight changes

[T096](ista-alignment.md) matched all captured slots exactly in the lead's native replay. Native uses CPU Q8_K or GPU Q8_1 at both activation boundaries. Even decoded IQ weights with straight FP32 activations differ from native by **1.7633% / 2.3441%** median/p95 per slot; decoded IQ with BF16 boundaries differs by **1.7842% / 2.3644%**. The 1.8022% above is **not** pure BF16 weight loss. Against decoded FP32 IQ weights **with identical BF16 boundaries**:

|Candidate|Slots|Error % median|Error % p95|Cos median|Cos p05|Cos p95|
|---|---:|---:|---:|---:|---:|---:|
|IQ BF16|432|.3714|.4286|.9999931|.9999910|.9999956|
|Tuned|432|53.9858|68.0728|.9270289|.8949222|.9490788|
|Tuned + gain|432|38.2226|45.5870|.9270289|.8949222|.9490788|

## Protocol and reproduction

- [Probe](../probes/ista_real_fidelity/run.py) calls [strict T090 reader](../probes/ista_capture/decode.py), then [T096 pack checks](../probes/ista_alignment/check.py) and one read-only 6,912,000 B T050 slice per distinct pair. No fitting or selection on captured rows. No per-ID output, serialized predictions, gains, activations or weights.
- [T093](iq-native.md) numerical equivalent: [T054 decode](../probes/ista_qb2/formats.py#L39) then RNE BF16 weight conversion, not a timing test of the tiled expander. [T066](ista-encoder.md) frozen **tuned**, not balanced: [search16](../probes/ista_encoder/search.cpp), gate/up unchanged targets, down ×2^0.4 before search. Optional per-expert positive BF16 scalar `dot(y,p)/dot(p,p)` fit to decoded IQ vs tuned **FP32** expert outputs on 32 independent unit-RMS PCG64 seed 57001 Gaussian vectors shared across experts, exactly the T066 protocol. Apply after expert, before route weighting. A positive scalar cannot correct slot direction.
- [T054 proxy](../probes/ista_qb2/run.py#L167): round input, clamped SwiGLU hidden and four separate down partials to BF16; FP32 projections, clamp gate above 10 and up to ±10, FP32 ordered reduction. Not TT accumulation, SFPU, communication or actual output packing. No rerouting, later-layer feedback, logits, quality or speed inference.
- [Offline wrapper](../probes/ista_real_fidelity/offline.sh) from repo root with existing T066 search library and trusted private local inputs: `bash probes/ista_real_fidelity/offline.sh`. Nice +10, affinity and BLAS limited to three CPUs, cores off. Full run ~394 s. [Aggregate JSON](../.scratch/T098/aggregate.json) includes both decoded controls. Separate synthetic two-anchor hand check passed for all/CPU/single-slot substitution denominators and counts. No accelerator, service, network or install.
