# T347 — does native GSQ preserve a nonlinear expert contribution?

**For six new hidden blocks scored together, the two-bit gain persisted. The four-bit effect is more fragile.** At equal bytes per bit width, the half-isotropic GSQ-inspired rule reduced later output SSE 35.73% (2-bit) and 8.35% (4-bit) versus native weight-MSE. Both cleared the prospective directional screen on these inputs: lower pooled SSE, at least two of three experts improved, and more than 9 of 18 individual blocks improved. This is a replication on new **weight coordinates**, not new contexts. Four-bit went the other way in [T346](gsq-nonlinear.md). These results do not compare to stock IQ1_M, measure tokens/s or establish model quality.

## What is compared

For each of the three T155 matched experts take zero-based N tiles 6, 17, 28, 39, 50, 61, disjoint from T340, T345 and T346. Use all 160 K tiles per block in gate and up: 1,920 native pages per expert per width, or 614,400 bytes BFP2_B / 1,105,920 bytes BFP4_B per expert for these two projections' selected columns. The down projection is unchanged decoded official FP4. Reference and candidates use FP64 arithmetic, clamped SiLU gate times clamped up, then the **sum** of the contributions of these 192/2304 hidden channels to all 5120 output coordinates. No router weighting, no other channels. This is a partial output. It is not the relative error of the entire expert. Absolute 2-bit error is still high.

T345 per-page regularized GSQ-inspired fit: `½ H + ½ tr(H) I/32` with H the empirical uncentered input second moment; see [exact expectation](gsq-sphere-gate.md). Same seed 170, 220 steps, step-zero weight MSE eligible, choose by fit objective only. Unchanged native page size, no runtime gains or scales beyond the regular format. Strict T155/T097 inputs. Same 7/5/4 earlier fit rows by expert and last three per expert for scoring. These nine rows come from **one** previously studied trajectory with failed capture on/off text parity, not a test of population generalization.

## Measured contributions

Root relative error = `100 sqrt(Σ||y−y_teacher||²/Σ||y_teacher||²)` on combined block outputs; changes compare pooled **squared** errors to baseline. In the single-projection ablations the other projection remains weight-MSE quantized, not full precision. Wins count separate later SSE comparisons versus baseline.

| Bits | Learned projections | Fit relative % | Later relative % | Later SSE change | Experts won | Blocks won |
|---|---|---:|---:|---:|---:|---:|
| 2 | Neither | 57.5675 | 52.9770 | — | — | — |
| 2 | Gate | 38.6003 | 46.3416 | −23.48% | 3/3 | 14/18 |
| 2 | Up | 47.8296 | 47.8777 | −18.32% | 3/3 | 16/18 |
| 2 | Both | 24.8246 | 42.4711 | −35.73% | 3/3 | 15/18 |
| 4 | Neither | 7.0180 | 6.4512 | — | — | — |
| 4 | Gate | 5.6212 | 6.4418 | −0.29% | 2/3 | 12/18 |
| 4 | Up | 6.9475 | 6.7791 | +10.42% | 1/3 | 6/18 |
| 4 | Both | 5.1825 | 6.1761 | −8.35% | 2/3 | 11/18 |

Later reference energy 1079.11673. At two bits SSE 302.86047 → 194.65053, per-expert changes −38.03/−34.26/−35.98%. Four bits 4.49113 → 4.11624, per-expert +8.98/−19.29/−4.24%. Measured separately before adding the six output contributions, the sum of individual block SSEs changed −35.61% and −8.83%. So the pooled gains here are not explained by large cancellations across the six blocks. No claim that residuals within a block are independent.

## Why this matters to RCO

Let `L00` denote baseline SSE, `L10` gate learned, `L01` up learned, `L11` both learned. A separable cost model predicts `L11=L10+L01−L00`. Instead, `(L11−L10−L01+L00)/L00` is **+6.08%** at two bits and **−18.48%** at four. Four-bit up learning alone hurts, yet adding it to a learned gate helps. A rule rejecting an option when it loses individually would discard the best four-bit pair among those tested. This is an interaction of these specific discrete candidates and the nonlinear loss, not a proof of how broadly such interactions occur, or that the pairing transfers. Common seed across fits is also a possible source of dependence. In contrast, [T342](gsq-alloc.md) found no change of optimum from modeling **different experts** jointly. Treat within-expert and between-expert interactions as separate questions.

Next discriminating comparison: score intact gate/up **pairs** as options for budgeted allocation, include the unchanged down path, precommit decisions on calibration contexts only and check on new contexts per [T343](gsq-capture-plan.md). Do not choose by the nine retrospective rows or extrapolate to down encoding.

## Reproduction

[CPU probe](../probes/gsq_sphere_gate/replicate.py) · [aggregates](../.scratch/T347/results.json), SHA-256 `e8d6ca8fbe1ede3a5f2d6e4bc7206f76d8f380ec60bcbfb49692539cae64f375`. From root with private fixtures: `ulimit -c 0 -v 3145728; timeout 450 nice -n 12 taskset -c 6-15 env OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 python3 -IB probes/gsq_sphere_gate/replicate.py`. Native pages round-tripped via T170. All 11,520 learned page placements checked after assembly. Verify block sum by direct dense projection, and output SSE via the down Gram on hidden differences. Summary recomputed from per-expert aggregates. No model engine, accelerator, network or exported raw rows.
