# T243 — CPU-only activation-backend counterfactual

On the frozen T097 trajectory, switching a single slot from Q8_K-like to Q8_1-like activations at both boundaries perturbed the fixed all-CPU-emulation routed sum by **0.486% median / 1.602% p95** relative L2. This is a host approximation, not an exact cross-backend execution or a quality conclusion. T097 greedy off/on output parity failed ([capture](ista-capture-device.md)).

## Method and results

[Probe](../probes/ista_backend_delta/run.py) validates the strict T097 capture and T096 pinned pack metadata, reads each of 214 necessary IQ1_S expert slices once (1,479,168,000 bytes total), decodes weights in memory, and evaluates all 432 actual slots in 72 anchors. The same captured input and weights are used in all arms. Q8_K uses the pinned T096 native AVX512 quantizer; Q8_1 uses T096's host quantizer, including its FP16 scale and rounding. Both are dequantized to FP32 before decoded-IQ matrix multiplication. Front means gate/up input; down means post-SwiGLU input. CPU/CPU is the fixed baseline; GPU/CPU changes front only; CPU/GPU down only; GPU/GPU both. FP32 uses unquantized inputs at both boundaries. Clamp and stable SwiGLU follow T098; down uses four ordered FP32 partials.

Each routed observation replaces exactly one of six slots in an otherwise fixed baseline, preserving capture weights and ordered FP32 products/additions, without renormalization or shared expert. All 432 slot substitutions count, including CPU- and GPU-owned slots; rows are correlated. Percent relative L2, median / p95:

| Arm | One-slot difference vs all-CPU emulation | One-slot error vs fixed all-FP32 control | Slot error vs FP32 |
|---|---:|---:|---:|
| CPU/CPU | — | 0.450 / 1.549 | 1.881 / 2.389 |
| GPU/CPU (front only) | 0.426 / 1.291 | 0.435 / 1.506 | 1.798 / 2.363 |
| CPU/GPU (down only) | 0.416 / 1.455 | 0.286 / 0.904 | 1.145 / 1.365 |
| GPU/GPU (both) | 0.486 / 1.602 | 0.257 / 0.820 | 1.041 / 1.175 |

The fixed-FP32 column substitutes the indicated arm into the all-FP32 six-slot sum; it is not the error of an entirely switched six-slot model. Percentiles are across individual slot substitutions; they are not additive. Remaining metrics and native comparisons are in [aggregate JSON](../.scratch/T243/aggregate.json).

## Capture anchoring and limits

Against actual unweighted native slot captures, CPU/CPU emulation on the 307 CPU-owned slots has **0.00016% / 0.00029%** median/p95 relative L2; GPU/GPU on the 125 GPU-owned slots has **0.00004% / 0.02986%**. Wrong-owner comparisons are about 2% median. These are measured comparisons, not exact reproduction: dequantized FP32 BLAS and four down partials differ from native integer-dot and GPU reduction/SwiGLU rounding. T096's separately implemented owner-specific native replay matched all slots at its reported precision ([T097](ista-capture-device.md)); it is not the mixed-boundary emulator here. The unquantized FP32 arm reproduces T098's native-slot aggregate **1.7633% / 2.3441%**, independently anchoring the decoded control ([T098](ista-real-fidelity.md)). No stage-level hidden capture is available to attribute residuals. Inputs, routes, and other slots stay fixed; no autoregressive feedback, logits, performance, population, or deployment inference is supported.

## Reproduction and checks

`bash probes/ista_backend_delta/offline.sh` runs synthetic zero/mixed-sign quantizer and ordered routing checks, then the full aggregate-only replay. It sets one BLAS thread, nice +10, affinity CPUs 0–1, 3 GiB virtual-memory limit, disabled cores and bytecode, and private mode 0700 on `.scratch/T243`. Completed successfully. Uses existing local T096 `.so`, T097 capture, T050 pack and T098 decoder; no device, model launch, network, vendor edits, per-token output, or dumped weights. Only aggregate JSON is persisted.
