# T344 — averaging over unknown input directions in routed GSQ

**The fix that worked on [gate/up](gsq-sphere-gate.md) did not consistently help down projections.** Across eight additional page positions, integrating over directions brought four-bit later error close to weight MSE but did not beat it. At two bits, pure joint fitting reduced pooled later SSE 5.48%, yet won only 3/8 page positions; the integrated method won 5/8 but increased pooled SSE 5.66%. These observations cannot rank the methods across requests.

## Why the objective changes

[T339](gsq-joint.md) exposed near-perfect cancellation on the calibration rows. Suppose we trust the magnitude of each weighted hidden block `z_e` but are unsure how much of its direction will recur. With probability 1/2 retain the observed direction; otherwise replace it by an independent uniformly random direction of the same norm, separately for each active expert and row. The 1/2 is a fixed modeling choice, not a measured probability. Write `D_e = Q_e−W_e`, `v_e=z_e D_e`, `J=||Σ_e v_e||²`, `D=Σ_e||v_e||²` and `S=Σ_e ||z_e||² ||D_e||²_F / 32` per row. By rotational symmetry the redraw has mean zero and second moment `||z_e||² I / 32`. A cross term survives only when both directions are retained, probability 1/4. The exact expected routed SSE is therefore

```
L = ¼ J + ¼ D + ½ S .
```

This supplies a nonzero penalty for every weight-error direction for experts with nonzero calibration energy. It cannot infer how much energy a novel expert will receive or repair missing training data. For a single linear projection the same prior is exactly trace-scaled ridge, `H_mix = ½ H + ½ tr(H) I/32`; this is a covariance shrinkage model, not a new proof of generalization. In the routed problem, the relative penalty on inter-expert interactions is also determined by the uncertainty model. The blend control uses `½ J + ½ D` to distinguish the two effects.

## Results

Frozen before measurement: down page indices `(K,N)=(4+9j,9+20j)` for `j=0..7`, first 8 L0 windows fit only, last 4 scored on all six actually selected routes. Same fixed seed 170, 220-step GSQ-inspired hard checkpoints, matched step selection across experts, official FP4 teachers and strict source checks as T339. Each page gets its own corresponding 32 full-length gate/up dot products. All experts unseen in fit fall back to MSE. Only the sum of these **tile contributions** is evaluated, not the full down output. No selection across pages, splits or widths. Pooled relative error (%) is the square root of the ratio of summed residual SSE to summed routed teacher energy; wins compare later SSE of each page to weight MSE. Same small trajectory and known off/on drift, not independent validation.

| Bits | Fit criterion | Fit % | Later % | Later SSE vs MSE | Page wins |
|---|---|---:|---:|---:|---:|
| 4 | Weight MSE | 5.798 | 7.037 | — | — |
| 4 | Independent | 4.632 | 8.006 | +29.41% | 2/8 |
| 4 | Joint | 2.292 | 7.454 | +12.18% | 1/8 |
| 4 | Blend | 3.707 | 8.386 | +42.01% | 0/8 |
| 4 | Sphere | 4.621 | 7.042 | +0.13% | 2/8 |
| 2 | Weight MSE | 43.222 | 46.124 | — | — |
| 2 | Independent | 28.837 | 50.269 | +18.78% | 1/8 |
| 2 | Joint | 11.315 | 44.842 | −5.48% | 3/8 |
| 2 | Blend | 20.307 | 50.515 | +19.95% | 0/8 |
| 2 | Sphere | 27.720 | 47.411 | +5.66% | 5/8 |

The pure joint method's cross/individual error ratio was −82.77% then −8.82% at four bits, −91.11% then −7.70% at two bits. The large fit advantage mostly vanished on later rows again. Blend loses to MSE on every later page at both widths. Do not choose a hidden-block quantizer by extrapolating the gate/up result.

[CPU probe](../probes/gsq_joint/sphere.py) checks the integral against exact two-expert signed-axis quadrature, both gradient families by finite differences at both widths, and hard pages as in T339. T339 rerun after adding the optional prior reproduced its JSON byte-for-byte. [T344 aggregates](../.scratch/T344/results.json) SHA-256 `8d134b95c6ad6699b7a7202f25d8dd44bfd7b0a8f5910be0ea67c319fe060b1b`. From root: `ulimit -c 0 -v 2097152; timeout 340 nice -n 12 taskset -c 8-11 env OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 python3 -IB probes/gsq_joint/sphere.py`. CPU only, no raw records emitted.
