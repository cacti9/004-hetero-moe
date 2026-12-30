# T278 — standalone stock CPU ExpertPool synthetic smoke

**Result: PASS**, synthetic correctness smoke only, not a benchmark or production/inference claim. The driver links the unmodified T041 CPU archives against the T003 headers, without an engine or vendor build. The dynamic dependency list contains only the standard C/C++ runtime, libm and libgcc (no GPU library). The archive retains its existing per-file ISA implementations and dispatch; the driver is compiled without global ISA flags. This run's host reports AVX2, AVX-512 and OS xsave support. This is not a portability certification of the prebuilt archives for other hosts.

## Reproduce

From the repository root, with the existing `.scratch/T003/basalt` and `.scratch/T041/build` available and a working user systemd instance:

```sh
probes/ista_pool/run.sh
```

The script compiles only `probes/ista_pool/smoke.cpp`, links `libkernels_cpu.a`, `libggml_quants.a`, and `libplatform.a` in a linker group, and writes the executable under `.scratch/T278`. It executes only that synthetic fixture in a transient user service with `MemoryMax=2G`, `MemorySwapMax=0`, `LimitCORE=0`, `RuntimeMaxSec=120`, and `Nice=10`. The verified invocation exited 0, printed `PASS: 15 workers + caller; six and three jobs; scalar samples, guards, negatives, lifecycle`, and reported zero swap. No payload, model, network, accelerator, engine build, or timing loop is used.

## Fixture and checks

- Type 19 IQ1_S for gate, up and down, dimensions 5120 → 2304 → 5120, SwiGLU limit 10; checks the 2,304,000-byte offsets, 6,912,000-byte blob and Q8_K activation size. Six separately seeded blobs contain 50-byte native blocks: finite positive half scale `0x0c00`, varied index bytes and header bits (including the index high bits, scale codes and signs). Inputs are bounded, nonzero-distribution deterministic synthetic values; these are not model statistics.
- One unmodified `ExpertPool(15, All)` checks 15 active workers, plus the caller, and synchronously runs six single-token jobs. It retains all storage through return and pool destruction. The callback saves hidden outputs; a second run on the first three jobs checks bitwise repeatability and that the other three output buffers remain untouched.
- Every output is finite; output boundary canaries remain intact. Hashes verify the blobs and quantized input are unchanged after pool destruction. The negative controls reject an unsupported type, deliberately altered output expectation, and deliberately corrupted output canary.
- For every job, five gate/up rows and six down rows are checked against a separate scalar serialized-IQ1_S/Q8_K dot implementation with absolute tolerance 0.0002 plus relative tolerance 0.0003. The gate/up reference independently applies bounded SwiGLU; the down reference uses the callback's hidden state, quantized with stock `native_quant_h`. The scalar decoder shares the stock immutable IQ1_S codebook, and both references use stock activation quantization; therefore these are sampled arithmetic/layout checks, not an independent end-to-end quantizer or codebook validation. See `probes/ista_pool/smoke.cpp` for exact rows and checks.

## Limits / handoff

This is deliberately not T274's matched removal experiment: there are no timers, warmups, distributions, placement verification, quota/throttling study, cache-regime comparison or quality assertions. For future timing, retain stock linkage, synthetic layout, allocation/lifetime and correctness checks, but separately implement the entire matched protocol and its environment controls in `reports/ista-pool-plan.md`. Do not infer throughput or offload savings from this smoke. `All` is not a promise of fixed core placement, and this smoke does not establish sufficient suitable cores for a timing study.
