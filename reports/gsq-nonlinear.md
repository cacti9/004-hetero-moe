# T346 — does the projection gain survive the nonlinearity?

**At two bits yes on this single block; at four bits no.** [T345](gsq-sphere-gate.md) tested isolated pages. Here all 160 K tiles of gate and up for one new hidden group are learned with its exact same half-isotropic GSQ-inspired rule and compared against native weight-MSE at equal bytes. The outputs are summed over the full 5120-input dot product before applying the clamp and nonlinearity. Use the corresponding 32 rows of the unchanged decoded FP4 down projection to produce a 5120-dimensional contribution. This is 32/2304 hidden channels, not a quantized full expert.

| Later sum of squared errors, change vs MSE | BFP2_B | BFP4_B |
|---|---:|---:|
| Weight (not row-dependent) | +6.11% | +3.61% |
| Gate/up tiles before summation | −23.60% | −14.43% |
| Summed gate preactivation | −35.07% | −19.92% |
| Summed up preactivation | −34.65% | −38.13% |
| After clamp, SiLU and product | −24.24% | +6.86% |
| **Down-projected contribution** | **−25.07%** | **+4.05%** |

Primary later unweighted pooled relative error (square root of pooled output SSE divided by reference energy) 47.614→41.215% at two bits and 6.917→7.056% at four. Per-expert later projected SSE changes: −21.24/−45.91/−13.11% and −15.60/+16.42/+2.04%, respectively. Training projected SSE fell 65.84% and 58.89%. Two-bit accuracy remains poor in absolute terms. The four-bit reversal occurs before the down projection. Better linear approximations are not guaranteed to preserve a product: with gate function f and up u, the exact product error is `Δf u + f Δu + Δf Δu`, and none of these terms is weighted like a uniform preactivation loss.

## Scope and verification

Frozen T346/A001 N tile 35, three T155 matched experts, T097 on-route rows, last three per expert scored (9 total), 7/5/4 earlier rows for fitting. Fixed T170 seed 170 with normalized train moment, no step tuning and MSE allowed as step zero, 960 hard pages per width and method with T170 checks. Decoded official FP4 and FP64 arithmetic, gate capped above at 10, up clipped ±10. Not a task score, routed sum, independent requests, or hardware. Same retrospective split and failed T097 greedy on/off parity limitations. Check reconstructed projection residuals from individual tiles; verify output SSE independently via hidden error and down Gram. Larger disjoint block test needed before generalizing.

[Code](../probes/gsq_sphere_gate/nonlinear.py) · [aggregates](../.scratch/T346/results.json) SHA-256 `7946653f35e0b33fab6bb6548925b4dc6d9b90a05a77496cd4093f611e88dc27`. Reproduce from root with private fixtures: `ulimit -c 0 -v 3145728; timeout 360 nice -n 12 taskset -c 8-13 env OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 python3 -IB probes/gsq_sphere_gate/nonlinear.py`.
