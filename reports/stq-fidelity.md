# T016 — offline STQ → Metalium BFP fidelity

## Result

For this one routed expert, **BFP4_B is substantially closer than BFP2_B** to the decoded STQ weights and expert output. For 16 seeded standard-normal input rows, all-three-projection substitution gives relative L2/cosine **0.67988 / 0.74983** for BFP2_B and **0.17081 / 0.98538** for BFP4_B. This is weight-only CPU emulation, not an accelerator or model-quality result. The 16× input stress test produces clipping and increases those errors to **0.85035 / 0.63584** and **0.25881 / 0.96664**, respectively.

## Method and integrity

The sample is [T014's one layer-0/expert-0 blob](stq-fetch.md), SHA-256 `91ac7ef7dd4686ffe9af2efe393f16db8a9d4ea0b5d9f1877162fdbb3fb60c`. The probe verifies this and uses `scripts/stq_fetch.py`'s pinned Basalt loader and the local T014 sample metadata; no network fetch. Its pinned codebook digest is `c089b4eb`. Before conversion, decoded float64 little-endian hashes were checked against T014:

| projection | TT matmul K×N | SHA-256 of STQ float64 decode |
|---|---|---|
| gate | 5120×2304 | `69a0293f7e213723afa03dd59adc7d5a5f89bd9c0fa51c8ac6f1da0702081f15` |
| up | 5120×2304 | `7d4a6def76003c79cf89ec9a9db6d52f04413337e298d7a682d4bf6da21c3420` |
| down | 2304×5120 | `4868af59ed44cc2e056c9174f7a02fa024cfe497fe8908640702045d0b3897d3` |

STQ decode is rounded to FP32, tiled in row-major 32×32 **K×N** order, and passed to the actual host Metalium `pack_as_bfp2_tiles` / `pack_as_bfp4_tiles` and corresponding unpack functions with row-major input and B-format exponent (`is_exp_a=false`). Each tile contains four 16×16 faces; shared exponent groups are face rows of 16 N-adjacent elements. Packed length is checked. The pinned Metalium checkout is `cbd2992f8c73d2f440aa67626cb841eb1510b814`, and its relevant sources must be clean. Execution of the host packer is sandboxed with network unshared, a synthetic `/dev`, read-only filesystem outside `.scratch/T016`, and a mock cluster descriptor. No accelerator was used. The unpacked FP32 matrices are multiplied on CPU using NumPy/OpenBLAS; no device accumulation or activation quantization is simulated.

Seed 42 uses NumPy `default_rng.standard_normal(..., dtype=float32)`, 16 rows of width 5120. For each x scale 1 and 16, baseline is `silu(min(x@W_gate, 10)) * clip(x@W_up, -10, 10)`, followed by `@ W_down`; the one-sided gate clamp and symmetric up clamp follow pinned Basalt [`dspark_moe.cu`](../.scratch/T003/basalt/src/models/deepseek41/dspark_moe.cu), and 10 is layer 0's `swiglu_clamp_exp` in T014 metadata. Sigmoid evaluation caps the negative exponential argument at 80 for numerical safety; this changes only negligible extreme-negative values. Reference clipping is measured before clamping. Metrics flatten all rows and columns: `||test-reference||₂ / ||reference||₂` and cosine. The same inputs and baseline are used for both formats; single-substitution cases change only the named matrix, retaining the other two STQ matrices.

## Weight fidelity and sparsity

| matrix | format | relative L2 | cosine | exact zero fraction |
|---|---|---:|---:|---:|
| gate | STQ | — | — | 0.0000 |
| gate | BFP2_B | 0.46863 | 0.88907 | 0.53120 |
| gate | BFP4_B | 0.11387 | 0.99353 | 0.14686 |
| up | STQ | — | — | 0.0000 |
| up | BFP2_B | 0.46700 | 0.89058 | 0.53168 |
| up | BFP4_B | 0.11274 | 0.99366 | 0.14647 |
| down | STQ | — | — | 0.0000 |
| down | BFP2_B | 0.46593 | 0.89121 | 0.52938 |
| down | BFP4_B | 0.11174 | 0.99377 | 0.14515 |

Zero fractions describe decoded weights, not compressed sparsity, and do not imply sparse acceleration.

## Projection and full-expert output fidelity

Each cell is relative L2 / cosine. Down projection is evaluated on the baseline clamped gated hidden activation and therefore equals the down-only full-expert substitution.

| input scale | format | gate projection | up projection | down projection | expert gate-only | expert up-only | expert down-only | expert all three |
|---:|---|---|---|---|---|---|---|---|
| 1 | BFP2_B | .46584 / .89061 | .46781 / .89005 | .46170 / .89235 | .40354 / .91551 | .38160 / .92484 | .46170 / .89235 | .67988 / .74983 |
| 1 | BFP4_B | .11491 / .99342 | .11254 / .99368 | .10995 / .99397 | .09875 / .99512 | .08883 / .99605 | .10995 / .99397 | .17081 / .98538 |
| 16 | BFP2_B | .46584 / .89061 | .46781 / .89005 | .46615 / .89087 | .51047 / .86980 | .60980 / .81336 | .46615 / .89087 | .85035 / .63584 |
| 16 | BFP4_B | .11491 / .99342 | .11254 / .99368 | .11138 / .99382 | .16517 / .98636 | .16532 / .98634 | .11138 / .99382 | .25881 / .96664 |

At scale 1 no gate or up values clip in either baseline or format. At scale 16, fractions exceeding the relevant thresholds are:

| weights | gate > 10 | abs(up) > 10 |
|---|---:|---:|
| STQ | 0.34638 | 0.66333 |
| BFP2_B | 0.34361 | 0.65771 |
| BFP4_B | 0.34654 | 0.66279 |

The 16× case is a deliberate synthetic stressor, not a measurement of real activation distributions. Linear gate/up relative errors are unchanged by scaling; clipping changes the nonlinear expert comparison.

## Storage

All three matrices contain 35,389,440 weights. The complete STQ blob is **8,523,264 bytes** including its six scale vectors (1.9267 bpw). Metalium BFP tiles use 64 exponent bytes plus 256 payload bytes for BFP2_B or 512 payload bytes for BFP4_B per 1024 values: **11,059,200 bytes (2.5 bpw)** and **19,906,560 bytes (4.5 bpw)**, respectively, about **1.30×** and **2.34×** this STQ blob. Dimensions are tile-aligned. This excludes additional tensors, alignment outside the tile stream, runtime buffers and any sparse-format overhead; neither BFP representation stores STQ scale vectors.

## Reproduction and limits

Source: [`probes/stq_fidelity/run.py`](../probes/stq_fidelity/run.py), [`metal.cpp`](../probes/stq_fidelity/metal.cpp). Results: [`.scratch/T016/results.json`](../.scratch/T016/results.json), [run log](../.scratch/T016/run.log). From the lab root, with the pinned local dependencies described in T014 and the pinned prebuilt Metalium host library/compile database:

```sh
mkdir -p .scratch/T016
OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 PYTHONDONTWRITEBYTECODE=1 \
TMPDIR="$PWD/.scratch/T016" HOME="$PWD/.scratch/T016" \
XDG_CACHE_HOME="$PWD/.scratch/T016" python probes/stq_fidelity/run.py \
  > .scratch/T016/run.log 2>&1
```

One expert, one seed and synthetic inputs cannot establish quality or typical error across layers, experts or real tokens. No router weighting, aggregation, residual, BF16 master reference, TT matmul accumulation, device rounding, runtime scheduling, or performance was measured. Baseline uses FP32 CPU arithmetic after the verified float64 STQ decode; CPU sigmoid and GEMM are not bitwise Basalt GPU kernel emulation. T014's blob hash is a local identity check rather than an upstream expert digest. Numeric results may vary with NumPy/BLAS version and hardware.
