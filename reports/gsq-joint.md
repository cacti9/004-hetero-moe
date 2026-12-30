# T339 — does GSQ learn a routed function, or a cancellation?

**On real routed inputs, it learned a cancellation which did not carry over.** In BFP4_B, joint fitting achieved 0.716% relative error on calibration versus 7.614% for weight MSE. On four later windows, the ordering reversed: 7.705% versus 6.726%. Even the error contributed by just the experts seen in training doubled in squared norm versus MSE on later rows. BFP2_B showed a small later advantage over MSE, but separate fitting did better. This is a local test of an objective, not model quality or a refutation of ISTA GSQ-RCO.

## Experimental contract

C007 T339/A001: first down page (first 32 hidden channels × first 32 output coordinates), BFP4_B primary, BFP2_B stress. T097 L0, first 8 rows train, next 4 frozen evaluation. The same single previously studied trajectory, with failed greedy capture parity; this is retrospective. **All six** captured experts per window now use official FP4 weights from the verified T197 L0 shard; x, route and weights come from the ISTA path, not the official model. T206-pinned plane hashes and header checked on the selected fields. Only 10/24 later expert slots had appeared in training. 29 training experts; 43 overall. Unseen experts use weight MSE in every arm.

Use FP32 products over the full 5120 inputs for the corresponding gate and up channels, gate upper cap 10 then SiLU, up clamp ±10. No quantization of this hidden input. Call its 32-dimensional subvector times the captured router weight `z_te`. Down pages `W_e` and the native candidates `Q_e` are represented in FP64; `v_te = z_te (Q_e − W_e)`. For this experiment the output *is the tile contribution*, no other K tiles in the numerator or denominator. Sums, not CUDA ordering, evaluated in FP64.

- Joint `J = Σ_t ||Σ_e v_te||²`. Independent `D = Σ_te ||v_te||²`. The difference `C = J − D` is exactly twice the sum of cross-expert inner products. Negative C reduces routed error; C/D near −1 means individual errors largely cancel.
- Reuse [T170](native-gumbel.md) exponent and conditional adjacent-code choices, seed 170, 220 Adam steps, same random draws for both objectives. One set of parameters per expert, shared across all its rows. For the relaxed joint problem, each expert receives the gradient of the **same mixed residual**, `2 Σ_t z_teᵀ Σ_f v_tf`, rather than its own. No coordinate sweeps. Select the lowest training loss hard checkpoint, including the starting MSE pages. Matched independent uses a common step selected by D; also report separate D-optimal checkpoints along that same run. Verify selected hard pages after sign-magnitude face packing, 576/320 bytes per 4/2-bit page. No per-route parameters, gains, scale metadata or evaluation selection.

## Results

Relative error = 100 √(J / summed squared teacher tile contributions after routing). C/D as percent, last column counts strict routed wins against weight MSE. These are equal-byte comparisons within a bit width.

| Bits | Fit objective | Train error % | Later error % | Train C/D % | Later C/D % | Later wins / 4 |
|---|---|---:|---:|---:|---:|---:|
|4|Weight MSE|7.614|6.726|+6.93|−1.21|–|
|4|Independent|5.277|7.796|+0.06|+21.69|0|
|4|Independent, own step|5.164|7.730|+0.28|+22.00|0|
|4|Joint|0.716|7.705|−99.17|+4.99|1|
|2|Weight MSE|45.997|48.392|+4.89|−2.76|–|
|2|Independent|17.805|44.451|−10.24|−10.88|2|
|2|Independent, own step|17.968|44.714|−5.45|−9.63|2|
|2|Joint|2.755|46.734|−99.60|−4.50|1|

In BFP4_B the joint optimizer **increased** the normalized root of individual error energy from 7.363% to 7.863% on training rows, while the routed residual almost vanished. This is not a paradox. Changing the observable changes which directions the optimizer is free to ignore. [T341](gsq-null.md) gives the corresponding span criterion. The calibration-only equivalence classes are too large to call equivalent model functions. A useful next test is to average over unknown directions instead of trusting the eight measured rows as the complete geometry.

## Reproduce

[Input verification](../probes/gsq_joint/inputs.py) · [control, derivative tests and estimator](../probes/gsq_joint/joint.py) · [aggregates](../.scratch/T339/results.json), SHA-256 `48c62a17d2f09c7f6058d950b47b4cc18a744d32f8274bbf1130dbf24f43e61a`. From repo root with private fixtures: `ulimit -c 0 -v 3145728; timeout 240 nice -n 10 taskset -c 8 env OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 python3 -IB probes/gsq_joint/joint.py`. Checks include finite differences on both logit families, single-expert joint/independent identity, synthetic cancellation, direct stacked vs explicit mixed products, and exact cross-term accounting to numerical tolerance. No inference engine, accelerator, new data, or payload output.
