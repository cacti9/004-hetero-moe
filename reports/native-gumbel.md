# T170/A001 · Joint Gumbel-Softmax on native KN pages

**Correlation helps only when it transfers.** On each of three T133 tiles at both widths, hard training selection beat weight MSE under the matching population but lost under white and reversed correlations. No evidence about real activations, model quality, hardware or superiority to sequential updates. This is [GSQ-inspired](../research/gsq-rco.md), not a GSQ reproduction or RCO allocation.

Squared relative output error **in percent**, MSE → joint. [Protocol](../probes/native_math/protocol.py): one hash-checked 32×32 tile per role, 128 synthetic training rows, no ridge; population moments along K have AR(1) coefficients +.85, 0, −.85. No evaluation-based selection.

|Bits / role|Seed|Train|+.85|White|−.85|
|---|---:|---:|---:|---:|---:|
|2 gate|172|19.096 → 5.842|19.438 → 6.609|20.374 → 23.528|22.051 → 29.920|
|2 up|170|18.641 → 5.814|18.784 → 7.128|20.030 → 24.062|17.111 → 27.338|
|2 down|171|19.262 → 5.878|19.443 → 7.103|20.082 → 23.245|19.548 → 26.401|
|4 gate|170|.439 → .231|.438 → .256|.479 → .538|.430 → .614|
|4 up|171|.487 → .251|.506 → .275|.455 → .472|.377 → .380|
|4 down|170|.582 → .273|.613 → .293|.498 → .532|.433 → .469|

**Failures.** 4-bit up seed 172 ended worse than MSE even on train (.529%) and matching population (.557%). Its best training checkpoint scored .276% train. Even hard training selection can misrank seeds: 2-bit down seed 171 scored 7.103% matching vs 6.966% for 170. `.scratch/T170/results.json` records fractions (not percentages) for every `best{170,171,172}` and `end{170,171,172}`, plus `mse` and `joint`.

## Reproduce

```sh
nice -n 10 env OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 OMP_NUM_THREADS=1 python -IB probes/native_gumbel/run.py
```

[NumPy implementation](../probes/native_gumbel/run.py), CPU float64. Enumerate E=−120…120 ascending per KN group, first minimum with RNE clipped to ±1 or ±7, step 2^E or 2^(E−2). Learn group logits for E−1,E,E+1 (bounded; initial 0,1,0), conditional lane logits for clipped floor/ceil (−3 times code distance, RNE first). Adam .08, 220 steps, independent Gumbels scaled 1→0 linearly, temperature 1.2→.24 geometrically. Each update scored by noiseless argmax after [face-order](fp4-opt.md) pack and independent scatter decode with exact equality checks, low-first sign magnitude, no negative zero, 320/576 bytes. Keep first lowest hard training loss including baseline, no runtime gains.

**Checks.** With exponent probabilities a, code probabilities r, lane values v, conditional means m and mixture Q, let t=2H(Q−W)/temperature. Gradients of relaxed output SSE are a·sum_lanes[t(m−Q)] and a·r·t(v−m). Frozen-noise centered directional differences (step 1e−5, temperature .73) differed by <6e−9 absolute across both families and widths. Synthetic exhaustive check: two rows with sole active lane cap+.45, unit variances. Enumerating all pairs of reachable lane values suffices since other columns contribute nonnegative SSE and admit zero. Both widths, seed 170: at correlation .85 reached optimum .08425 vs MSE .74925. Frozen page under white gave .505 vs optimal .405; at −.85 gave .92575 vs optimal .06075.
