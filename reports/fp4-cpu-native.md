# T203 · Native CPU type 39 arithmetic for T190

**PASS for the dense CPU expert on this x86 AVX-512 path, L0 E0 only.** Every actual type-39 dot, clamped SwiGLU hidden value, quantized activation byte and down result matched the independent CPU Q8_0 oracle bit for bit. This is not lossless versus unquantized activations: at RMS 1 the output difference is **1.17729% relative L2**. [T190](fp4-whole-layer.md) still needs whole-layer coordinate, loader, placement and other execution-path evidence.

## What executed

[Reproduction](../probes/fp4_cpu_native/run.sh) from lab root, fresh `.scratch/T203`:

```bash
set -eo pipefail; umask 077; mkdir -p .scratch/T203
bash probes/fp4_cpu_native/run.sh 2>&1 | tee .scratch/T203/full.log
bash probes/fp4_cpu_native/run.sh test > .scratch/T203/repeat.log
tail -10 .scratch/T203/full.log | cmp - .scratch/T203/repeat.log
```

[Full build and run](../.scratch/T203/full.log), [relinked repeat](../.scratch/T203/repeat.log) identical result lines; [link map](../.scratch/T203/check.map#L3679). The final executable SHA-256 was `aa35c73bea7534968e490e3d2576ed5c2930271b1c70ac8a43081c0532820a81`. Earlier setup attempts needed explicit bwrap user namespace and the real STQ link dependencies; neither used a substitute implementation. Clean T003 `b9761d8d944888a0b8de5b568f7e4b24e1f1580d`, [isolated GCC build](../probes/fp4_cpu_native/build.sh) of CPU translation units only, AVX2 and AVX-512 ggml tables, real ISA dispatch, no engine, pool, vendor runtime or accelerator libraries. Private namespaces/network, synthetic `/dev`, no `/sys`, read-only sources and fixture, writable scratch, no core dumps, CPU 0 only, one-thread NumPy piped to one-thread C++. No other weights. No raw tensor, activation or packed output files generated.

- [Fixture](../probes/fp4_cpu_native/fixture.py): only the six [T133](iq-source-fixture.md) files through [T152](fp4-type39.md) private-size/hash checks, pack and inverse verifier, plus T152 packed SHA per role. Gate | up | down, three 6,266,880 B planes. Independent oracle consumes official **adjacent** nibble pairs decoded to FP32 with signed `[0,.5,1,1.5,2,3,4,6] × 2^(e−127)`, never native decoded values. Same T152 pinned 96 synthetic inputs, seed 54001; 32 per RMS, sequential batches **1,3,8,8,8,3,1** each band.
- [Checker](../probes/fp4_cpu_native/check.cpp) requires actual [native_fmt](../.scratch/T003/basalt/src/kernels/cpu/native_expert.cpp#L247) for 39/39, up 39, Q8_0/8 both stages, 5120→2304→5120, row bytes 2720/2720/1224, 5440/2448 activation bytes, exact offsets and no padding, tail, sparse or sector reinterpretation. Calls native_quant_act → native_gu_rows → native_quant_h → native_down_rows, all rows. [Linker wrappers](../probes/fp4_cpu_native/check.sh) forward unchanged to the selected MXFP4 kernels and count both dispatch edges per batch, not just feature bits. **21 GU + 21 down AVX-512 calls**, including singletons; no generic fallback. See [GU dispatch](../.scratch/T003/basalt/src/kernels/cpu/native_expert.cpp#L503), [down](../.scratch/T003/basalt/src/kernels/cpu/native_expert.cpp#L585).
- Separately the actual dispatched [ggml type 39 vec_dot](../.scratch/T003/basalt/src/kernels/cpu/ggml/ggml_cpu_dots.c#L1546) ran on every projection row with the native activation. Scalar Q8_0 oracle: each 32 lanes stores FP16(peak/127) and nearest-even FP32 `x*(127/peak)` codes (zero block → zero), **not** T152 GPU ties-away. Four products of official dyadic weights and integer codes sum exactly within a block subgroup. Apply the rounded half activation scale by FP32 FMA into eight lanes separately for even and odd blocks, fold distances 8,4,2,1. Equivalent to doubled integer lookup with E8M0 half-scale, without reading its table. Gate only capped above 10, up clipped to ±10, `g/(1+exp(−g))*u` in FP32, recompute Q8_0 on this independent hidden. **933,888** dots, **757,248** quantized bytes, **221,184** hidden and **491,520** output floats exact; floating checks reject nonfinite values.

## Against full FP32 activations

NumPy FP32 matrix products and clamped SiLU with the same decoded weights and no activation quantization. Flattened `100 × ||native−F||₂/||F||₂` per band, FP64 metrics; G/U before clamp, H before hidden quantization. Counts are native per 73,728 lanes; gate below −10 is **not** clamped.

|RMS|G %|U %|H %|Output %|Gate >10 / <−10|Up >10 / <−10|
|---:|---:|---:|---:|---:|---:|---:|
|.25|.536817|.534872|.703272|1.120179|0 / 0|0 / 0|
|1|.533456|.532725|.712548|1.177287|0 / 0|0 / 0|
|4|.533955|.535773|.735566|1.017559|3375 / 3207|3301 / 3296|

**Sensitivity:** rejected partial block, valid but wrong down type, Q8_1 and tail mutations. Incrementing every scale exponent of the first gate row exactly doubled the nonzero native dot; swapping nibble halves also failed the exact comparison. ±half ties, both ±127 extrema and zero blocks matched. A legal 32×32 odd-block control really ran generic GU/down with zero MXFP4 dispatch counts, failing the required path predicate despite finite output. This distinguishes execution from numerical equality. No AVX2-only host, GPU parity, resident transformed layout, timing, model quality or remaining 383 experts qualified.
