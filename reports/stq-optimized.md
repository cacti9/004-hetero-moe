# T021: SSE-optimized BFP2_B (offline CPU)

## Scope and method

One T014 expert, L000/E000, decoded against its float64 hashes then cast to float32, is the reference. The optimizer minimizes reconstruction SSE independently for each contiguous 16-column face-row group of the gate, up and down matrices. For each candidate shared exponent, each weight selects the closest of zero and ±2^e (ties choose zero). The group selects the least-SSE candidate, with the all-zero group also considered. The implementation uses float64 SSE arithmetic; finite float32 source weights and the shared-exponent legal normal range -126 through 127 are assumed. This is weight-only optimization, not activation-aware calibration.

Candidate coverage: for a group, a power smaller than half its smallest nonzero magnitude is strictly dominated by a larger power, because all nonzero weights prefer that larger level and every individual error decreases. A power above twice the largest magnitude selects only zeros, already covered. The probe uses the more conservative global bounds floor(log2(global minimum positive magnitude))-1 through ceil(log2(global maximum magnitude))+1, clipped to the legal normal exponent range, so it includes every potentially optimal candidate for every group. Actual ranges were -62..-1 for gate/up and -61..-1 for down. All-zero groups are covered. Numerical comparisons are finite-precision, not a symbolic exact-arithmetic proof.

The optimized ternary matrices were passed through the actual T016 Metalium mock pack/unpack executable, with network unshared and no physical device nodes, and **every unpacked float was checked equal** to its optimized input. Each group's optimized SSE was also checked no worse than the T016 original BFP2 reconstruction, within 1e-18 absolute SSE. Original 222/224 expert metrics reproduce T018 within 1e-6. Source and metadata hashes, Metalium revision and T016 packer hash are checked by the reused T018 loader; full identities and numerical results are in `.scratch/T021/results.json`.

## Weight reconstruction

Relative L2 / cosine against decoded float32 reference:

| Projection | Original BFP2 | Optimized BFP2 | Original BFP4 |
|---|---:|---:|---:|
| gate | 0.46863 / 0.88907 | 0.43646 / 0.89986 | 0.11387 / 0.99353 |
| up | 0.46700 / 0.89058 | 0.43951 / 0.89839 | 0.11274 / 0.99366 |
| down | 0.46593 / 0.89121 | 0.43983 / 0.89822 | 0.11174 / 0.99377 |

## Full expert output

Formats are gate/up/down; optimized 224 replaces only the two BFP2 projections, keeping original BFP4 down. Cells are relative L2 / cosine against the decoded-reference expert. Input rows are standard-normal float32 seed 42 (16 rows) or held-out seed 20261224 (64 rows); stress scales these same inputs by 16. Gate is upper-clamped at 10 and up clipped to ±10 before SwiGLU, matching T016/T018.

| Rows | Case | 222 original | 222 optimized | 224 original | 224 optimized |
|---|---|---:|---:|---:|---:|
| 42 | nominal | 0.67988 / 0.74983 | 0.64519 / 0.76616 | 0.55490 / 0.83569 | 0.53576 / 0.84722 |
| 42 | stress | 0.85035 / 0.63584 | 0.78358 / 0.66202 | 0.76297 / 0.70836 | 0.72242 / 0.73359 |
| 20261224 | nominal | 0.68997 / 0.74330 | 0.65077 / 0.76113 | 0.56586 / 0.82943 | 0.54395 / 0.84174 |
| 20261224 | stress | 0.85156 / 0.63623 | 0.78355 / 0.66240 | 0.76197 / 0.71017 | 0.72285 / 0.73333 |

All eight measured optimized cases improve both metrics, but errors remain substantial, particularly stress. This empirical expert-level improvement is not guaranteed by independent weight SSE minimization.

## Storage and limits

The actual packed size is unchanged at 320 bytes per BFP2 tile (and 576 per BFP4 tile). Each of the three matrices has 11,520 tiles: 3,686,400 BFP2 bytes or 6,635,520 BFP4 bytes per projection. Thus 222 remains 11,059,200 bytes/expert and 224 remains 14,008,320 bytes/expert. Byte **counts**, not byte contents, are unchanged. Pack/unpack checks establish host representation, not device-kernel behavior.

This is one expert, two synthetic input batches and two scales, not a model-quality or production workload evaluation; held-out refers to inputs, not a different expert. It excludes device execution, throughput, load/conversion cost, real routing distributions and end-to-end quality. No downloads, installation or device access were used. Results depend on the pinned existing local T014/T016/T018 artifacts and libraries.

Reproduce offline from repository root: `OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 PYTHONDONTWRITEBYTECODE=1 python -B probes/stq_optimized/run.py`. Output: `.scratch/T021/results.json` and temporary packer files under `.scratch/T021` (removed on success); the recorded run is `.scratch/T021/run.log`.
