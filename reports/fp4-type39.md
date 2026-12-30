# T152 · Official 1214 L0 E0 → Basalt type 39, CPU witness

**The weight change is reversible. The activation change isn't.** All 35,389,440 real E2M1 lanes and 1,105,920 E8M0 scales survived the [T149](fp4-gpu.md) repack. At synthetic RMS 1, the modeled grouped Q8_1 path differs from full-activation decoded FP4 by **1.1772% relative L2** at expert output. Keep the full-activation control. No claim of GPU parity, task quality, exposure or speed.

## Byte and value checks

[Witness](../probes/fp4_type39/witness.py#L13) opens only the six [T133](iq-source-fixture.md) L0 E0 tensor files, checking private regular files, lengths and individual pinned SHA-256 digests. For w1/w3/w2 (gate/up/down), keep logical output-major rows. Each 32-K source block holds 16 adjacent-pair bytes (low nibble first) plus its own scale in a separate plane. [Packing](../probes/fp4_type39/witness.py#L52) interleaves scale first, then byte j = code j low, code j+16 high. No scale rebias or new quantizer. Three × 6,266,880 B = **18,800,640 B** in memory.

|Role|Rows × K blocks|Scale bytes min–max|Positive / negative zero codes|
|---|---:|---:|---:|
|w1|2304 × 160|119–122|683,175 / 682,545|
|w3|2304 × 160|119–122|680,949 / 682,537|
|w2|5120 × 72|119–123|677,943 / 677,282|

Inverse extraction and adjacent reassembly matched both source arrays byte-for-byte and all six pins. Independent all-lane decode: source sign × `[0,.5,1,1.5,2,3,4,6] × 2^(e−127)` versus signed doubled integer lookup × `2^(e−128)` from packed blocks, following [Basalt's half-scale](../.scratch/T003/basalt/include/basalt/kernels/mxfp4_scale.hpp#L8). FP32 bit patterns match including **2,042,364 negative zeros** when the packed decoder preserves code 8's sign. The integer dot itself merges ±0. No subnormal scales here.

[Negative controls](../probes/fp4_type39/witness.py#L75) rejected 28 mutations: per role transpose output/block axes, truncate field width, rotate rows, rotate K blocks, shift just scale columns, inject NaN exponent 255, swap low/high nibbles, flip a payload bit, erase one negative-zero sign; also substitute w1 for w3. Detection uses role-specific pins, not an intrinsic checksum of type 39.

## What Q8 changes

[T138](fp4-direct.md) input reproduced exactly: PCG64 54001 FP32 standard normals `[96,5120]`, 32 consecutive rows each normalized to RMS .25, 1, 4; pinned input SHA-256 `0d3d18ba16a10c3f92cc8e17a2ad147cb683b7d9a1bd0b0849859a63eae127ba`. F uses decoded official weights and unquantized FP32 activations, no shared expert, unit routing. `h = (g/(1+exp(−g))) × clip(up,−10,10)` for `g=min(gate,10)`. All arms use the same underlying weights. Q8 input feeds gate and up; Q8 hidden requantizes **after** clamp and SiLU, before down. Hidden-only uses F hidden, both uses the Q8-input arm's own hidden.

Output errors **%** = 100 × flattened FP64 `||candidate−F||₂/||F||₂` per RMS, except the incremental column compares both against input-only with input-only norm. Not additive.

|RMS|Input only|Hidden only|Both|Incremental hidden after input|Both cosine vs F|Both norm / F|
|---:|---:|---:|---:|---:|---:|---:|
|.25|0.7044|0.8742|1.1198|0.8746|0.999937|1.000259|
|1|0.7116|0.9367|1.1772|0.9404|0.999931|1.000113|
|4|0.7367|0.7037|1.0177|0.7012|0.999948|1.000144|

At RMS 1, input quantization error was 0.5349%, gate/up 0.5334/0.5327%, propagated hidden 0.7125%; direct hidden quantization error on F hidden was 0.9567%. No clamping at .25 or 1. At 4, gate/up clamps were 3379/6590 for F and 3375/6597 for quantized inputs per 73,728 lanes each.

### Arithmetic and limits

* Target [T003 Basalt](engine-paths.md) `b9761d8d944888a0b8de5b568f7e4b24e1f1580d`: [window input](../.scratch/T003/basalt/src/models/deepseek41/ops_kernels_attn.cpp#L341), [clamped hidden](../.scratch/T003/basalt/src/kernels/cuda/iq_kernels.cu#L384), [store](../.scratch/T003/basalt/src/kernels/cuda/iq_kernels_quant.cuh#L27), [quantizer](../.scratch/T003/basalt/include/basalt/kernels/q8_1_finite.hpp#L42). Per row and 32 inputs `d=min(amax/127,65504)` in FP32; zero block → zero codes. Divide by **unrounded** d, nearest ties away from zero, saturate ±127; use FP16-rounded d for dots. Synthetic tie, adjacent-below-tie and zero-block checks passed. Unused FP16 block sum omitted.
* [CPU dot](../probes/fp4_type39/witness.py#L147) models [Split<39>](../.scratch/T003/basalt/src/kernels/cuda/iq_kernels_formats.cuh#L425), [call order](../.scratch/T003/basalt/src/kernels/cuda/iq_kernels_multi.cuh#L33) and [warp reduction](../.scratch/T003/basalt/src/kernels/cuda/iq_kernels_formats.cuh#L99): first call uses lanes 0–7 and 16–23, second the rest. FP32 GEMMs on integer-valued operands are exact for each 16-term subtotal (absolute bound 24,384). Multiply by combined scales and accumulate in FP32, calls stride 32, XOR tree offsets 16,8,4,2,1. FP64 multiply-add then FP32 store sensitivity arm gave zero output difference. Identical quantized hidden through tree vs dense down differed by ≤3.37e−7 relative. Using dense FP32 GEMMs on dequantized operands throughout both-Q8 changed output by **0.00925–0.01697%** vs dense: small upstream differences can cross hidden code thresholds.
* CPU NumPy exp/division, FP32 reduction, contraction and boundary rounding need not match compiled CUDA. Unlike T138's stable sigmoid and four down partials, F uses the grouped formula and a single FP32 down GEMM. Not the prompt MMQ layout, an FP8/FP4 activation arm, a model-level substitution or a device test.

## Reproduce

Two one-thread runs (NumPy 2.5.5) produced byte-identical [private aggregate JSON](../.scratch/T152/aggregate.json), including projection metrics and packed hashes. No raw weights, transformed tensors or activations persisted.

```sh
set -eo pipefail
umask 077; ulimit -c 0; mkdir -p .scratch/T152
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1
python3 -IB probes/fp4_type39/witness.py > .scratch/T152/aggregate.json
python3 -IB probes/fp4_type39/witness.py | cmp - .scratch/T152/aggregate.json
```
