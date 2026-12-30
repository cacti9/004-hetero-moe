# T022 real gate fixture, CPU offline

## Identity and reproducibility

Run from the repository root:

```sh
OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 PYTHONDONTWRITEBYTECODE=1 python probes/gate_fixture/run.py > .scratch/T022/run.log 2>&1
```

Requires the existing local T014 expert sample and pinned Basalt tools under `.scratch/T003`, NumPy, and the existing T021 optimizer and T007 software reference. No downloads, accelerator access, installs, or sibling-repository access. The decoder checks the pinned Basalt tool contents, codebook digest, T014 source and decoded gate hashes. The source is `.scratch/T014/expert-L000-E000.bin` (SHA-256 `91ac7ef7dd4686ffe9af2efe393f16db8a9d4ea0b0b5d9f1877162fdbb3fb60c`); its L0 E0 gate decodes to `[K,N]=[5120,2304]`, float64 LE SHA-256 `69a0293f7e213723afa03dd59adc7d5a5f89bd9c0fa51c8ac6f1da0702081f15`. Conversion to FP32 precedes the unchanged T021 group-SSE optimization, whose exponent search was -62 through -1. This regenerates T021's optimized weights; T021 did not retain them as a file.

## Files and layouts

The authoritative complete byte counts and SHA-256s for every produced binary are in `.scratch/T022/manifest.json`; execution output is `.scratch/T022/run.log`. Files are little-endian, headerless:

* `gate.bfp2` is 3,686,400 bytes, SHA-256 `2529ce4b5000a6494103162df452090653bd68927d77fb1eecfcf103eb472811`. It has 160×72 pages of 320 bytes, K tile major then N tile minor: page index `kt*72+nt`. Each 32×32 page has 64 exponent bytes followed by 256 packed code bytes. The group order is top-left, top-right, bottom-left, bottom-right 16×16 faces, each in row order; each group covers 16 columns. Four 2-bit codes are packed low bits first; codes 0,1,3 represent zero, positive and negative. Exponents are biased by 127.
* `input-r{1,2,4,8,32}.bf16` is 327,680 bytes each. Seed is 20261224 plus the active row count, using NumPy `default_rng(...).standard_normal(..., dtype=float32)` and round-to-nearest-even BF16. Inactive rows are positive zero. Shape is logically `[32,5120]`; physical order is K tile major, then row, then K-within-tile, i.e. 160 consecutive row-major 32×32 BF16 pages. These are row-major pages, **not** pre-converted Metalium face-order BF16 pages; a consumer requiring face order must tilize them.
* `oracle-packed-r*.f32` and `oracle-stq-r*.f32` are each 294,912 bytes, logical `[32,2304]` contiguous row-major FP32. The first is BF16-decoded input times the decoded BFP2 payload, the second the same input times the FP32-cast decoded STQ gate. Both use NumPy FP32 matmul; padded output rows were checked zero. BLAS implementations and versions may produce small numerical differences and different oracle hashes; neither file is a bit-exact device-accumulation specification.

## Validation and interpretation

The full 11,520-page payload was independently decoded by the T007 scalar software mock and checked elementwise against the regenerated optimized weights; six boundary/interior pages were also checked byte-for-byte against the T007 scalar encoder. The vector decoder additionally matches all optimized weights. T007's reference was previously validated against the pinned Metalium host packer (see `reports/bfp2-host.md`). **No live Metalium mock pack/unpack was invoked here:** the existing T016 binary dynamically links a sibling repository, which this task prohibits accessing. Thus this is a software-mock roundtrip, not a fresh Metalium-library or hardware verification. No kernel was run.

Weight-only BFP2 versus STQ relative L2 is 0.436461 and cosine 0.899864. Output discrepancies below are **requantization** effects, comparing the two CPU oracles on active rows; they are not kernel errors:

| Active rows | Relative L2 | Cosine | Max absolute error |
|---:|---:|---:|---:|
| 1 | 0.451266 | 0.892518 | 2.419368 |
| 2 | 0.431209 | 0.902306 | 2.518314 |
| 4 | 0.429528 | 0.903086 | 2.762996 |
| 8 | 0.435451 | 0.900328 | 2.702024 |
| 32 | 0.434470 | 0.900826 | 2.976336 |

For a future device test, compare the kernel output to `oracle-packed` to measure kernel/precision/layout error; compare `oracle-packed` to `oracle-stq` separately for weight requantization. Compare only active rows for fidelity and separately check zero padded rows. Set explicit numerical tolerances appropriate to the actual kernel accumulation and output dtype; the fixture does not establish them.
