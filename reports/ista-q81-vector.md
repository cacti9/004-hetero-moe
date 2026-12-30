# T247 — injected Q8_1 AVX512 witness

`sh probes/ista_q81_vector/run.sh` builds a CPU-only executable, using the pinned T003 header solely for the IQ1_S grid table. Requires AVX512F/BW and a compiler supporting `_Float16`. No engine, model, quantizer, or device is used. Build output is confined to `.scratch/T247`.

On this host: **PASS**, 512 deterministic rows, lengths 256, 512, 2304 and 5120; all 2048 grid IDs, all eight odd scales, both bias signs, mixed activation codes and alternating ±127 cancellation. Injected scales are half-representable. The integer AVX512 byte-dot uses unsigned grid plus a separately computed integer code sum; it reconstructs signed-grid eighths before explicit scalar `std::fma` and the T096 32-lane FP32 reduction tree. The independent scalar byte walk matches bit-for-bit for every case with FP contraction disabled. Changing the synthetic raw-sum field leaves results unchanged; it is not the code sum.

This is a correctness witness, not an optimized kernel or GPU-equivalence claim. It does not test Q8_1 quantization, native GPU arithmetic/FTZ, arbitrary IEEE edge cases, or performance; no matched stock Q8_K timing was attempted.
