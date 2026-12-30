# Calibration-aware native block floating point · M08/M10 research note

**Question:** Can we recover more useful signal at the same native page size and the same number of contractions? The near-term comparator is [T142](../reports/fp4-opt.md) no-gain KN MSE, not a decoded arbitrary-scale quantizer. For the quality-first branch keep stock GSQ-RCO IQ1_M, official FP4 and decoded-I controls separate per [T147](../reports/architecture-decision-t147.md).

## Real calibration follow-through · T339–T347

**Read [T347](../reports/gsq-replicate.md) first.** In T097’s real on-route gate/up inputs the useful unit of comparison was sometimes a *pair of quantizers*, not an isolated tensor. With four-bit native pages, switching only up to a regularized GSQ-inspired fit increased later error SSE 10.42%. Switching gate and up together reduced it 8.35%. An additive estimate would predict a 10.13% increase. This is on six selected hidden blocks combined, not measured language-model quality. Test pairwise decisions rather than assigning precision greedily.

- [T340](../reports/gsq-real.md) transferred T170 to observed inputs. [T345](../reports/gsq-sphere-gate.md) integrated unknown input direction at fixed norm: half empirical second moment and half isotropic. On 48 new matched pages the resulting gate/up fit reduced later projected SSE 32.35% at two bits and 14.26% at four versus weight MSE. [T346](../reports/gsq-nonlinear.md) and [T347](../reports/gsq-replicate.md) then evaluated the clamped nonlinear product and FP4 down projection. BFP2_B benefited on both; BFP4_B reversed on the first group and improved on the six-group screen. The two-bit partial contribution retains 42.47% relative error even after improvement.
- [T339](../reports/gsq-joint.md) found a different interaction: allowing the six experts to compensate for one another nearly eliminated calibration residuals, without preserving cancellation on later rows. [T341](../reports/gsq-null.md) derives the row-space test for this ambiguity. [T344](../reports/gsq-sphere.md) extends the directional prior to the full joint reconstruction objective and finds no consistent win on down pages.
- [T342](../reports/gsq-alloc.md) enumerated all 3,654 feasible three-expert upgrades in an RCO-inspired L0 arithmetic control. Joint and diagonal reconstruction selected the same three. Both beat frequency on the four later windows but each policy covered just one later slot. Not a teacher KL optimization.

All use one retrospective trajectory. **Next:** [T343](../reports/gsq-capture-plan.md) describes the missing independent context capture and behavioral parity requirements. Fit on separate contexts, validate paired vs separable choices at equal native bytes, and compare to intact ISTA on held-out loss before claiming an improvement. No GSQ-RCO reproduction or on-device quality claim.

## What ISTA optimizes

- [GSQ §§3.1–3.5](https://arxiv.org/html/2604.18556v1) poses constrained output reconstruction, uses Gumbel-Softmax for discrete choices, and can start from GPTQ. The paper describes ternary mask/sign logits, local grid shifts for larger codebooks and staged objectives. This does not mean the published 1214 model is just GPTQ.
- [RCO §§2–3](https://arxiv.org/html/2605.00649v1) separates the continuous expected-cost manifold from hard budget-feasible selection. The paper's compression objective uses calibration KL to a teacher. This is not fresh evidence of the exact search settings used for 1214.
- [1214 release](https://huggingface.co/ISTA-DASLab/DeepSeek-V4.1-Flash-1214-GSQ-RCO-GGUF) (pinned local T126 README, lines 49–54, 175–190): GSQ builds tensor variants; RCO selects among them. The teacher is the released checkpoint including native FP4 experts. The 120 routed decisions are three tensors per layer, not a separate allocation for every expert. Ranking by frequency in T151 selects *exposure*, not loss sensitivity.

## A deterministic baseline before fitting logits

For one linear projection, let `X` be calibration rows, `W` decoded teacher weights `[K,N]`, `Q` candidate native weights, `D = Q − W`, `H = Xᵀ X / n`. Minimize

```
L(Q) = ||X D||²_F / n + λ ||D||²_F = tr(Dᵀ G D),  G = H + λI, λ ≥ 0.
```

For fixed inputs the objective is exact. It is **not** a full nonlinear expert, a router, or model loss. A rough prior toward isotropic inputs can be implemented by increasing λ; it cannot replace independent validation. For the native KN format each physical group is one input row `k` and 16 adjacent output columns `J`, not 16 consecutive input positions. For a diagonal G every lane in this group gets the same scalar weight, so activation RMS weighting alone cannot improve the weight-MSE optimizer. With correlations, hold every other row fixed and complete the square:

```
T[k,J] = W[k,J] − Σ(i≠k) G[k,i] D[i,J] / G[k,k]
L as a function of the group = constant + G[k,k] ||Q[k,J] − T[k,J]||².
```

If `G[k,k]=0` the PSD row is zero; keep the incumbent. Otherwise enumerate legal shared exponents, independently round and clip each target to the allowed signed grid at that exponent, and pick minimum summed squared error. BFP4_B uses `q in −7…7` and step `2^(E−2)`; BFP2_B uses `−1,0,1` and step `2^E` for unbiased E. Respect actual packable exponent bounds, canonical zeros, page order and decode. Do **not** carry over a short candidate range proved only for E2M1 input: the shifted target is no longer E2M1. Keep the incumbent on ties. Sequential exact block updates never increase the calibration objective; this is not global optimality. Concurrently replacing all correlated rows does not have that guarantee. Maintain the output residual to avoid forming a full Hessian. For down projection with candidate input `Z` differing from teacher input, use `||ZQ − Y_teacher||²` instead; the target for one group comes from regressing on the residual excluding that group.

**Exact toy check (CPU rational arithmetic, not real weights).** Two input channels with unit second moments and correlation ρ. Both weight rows contain eight 6s and eight 0.5s (legal E2M1, unit scale). Enumerating unbiased BFP4 exponents −124…127 with ties-to-even yields step 1 and the last eight codes 0 on both rows. At ρ=0.9 the first updated target for each small weight is 0.95; coding one row to 1 and the other to 0 preserves weight SSE but changes expected output SSE from `4(1+ρ)` to `4(1−ρ)`, **7.6 → 0.4**. At ρ=0 the same codes tie (4 vs 4); testing the frozen solution at ρ=−0.9 reverses the result, **0.4 → 7.6**. This constructed tie example illustrates the role of calibration, not expected improvement. It also distinguishes choice of code from choice of exponent.

## First controlled screen · T169/T170

[Shared offline protocol](../probes/native_math/protocol.py) takes the first logical 32×32 tile of each T133 projection. The 128 calibration rows are synthetic AR(1), correlation +0.85, PCG64 seed 169170. Score hard pages with exact population second moments for matched +0.85, white 0 and reversed −0.85. Matched population is the primary generalization check; white and reversed are stress tests, not alternate selection objectives. No real calibration claim. [Comparison](../probes/native_math/compare.py) checks both independent weight-MSE implementations agree on every tile before comparing methods. Aggregate is the square root of the mean of the three squared relative errors, not an expert output.

### Paired result

`python3 -IBS probes/native_math/compare.py --test` passed; the real comparison (omit `--test`) confirmed agreement on all 24 independently scored MSE cells before summarizing. [T169](../reports/native-sequential.md) uses eight forward sweeps. [T170](../reports/native-gumbel.md) selects a hard page from seeds 170–172 using training loss only. Below: equal-tile relative RMS **percent**, not the squared fractions used in the JSON. No per-test selection.

| Native grid | Method | Matched +.85 | White | Reversed −.85 |
|---|---|---:|---:|---:|
|BFP2_B|Weight MSE|43.84|44.90|44.24|
|BFP2_B|Sequential|27.19|56.39|59.96|
|BFP2_B|Sequential + .25I|26.29|50.69|54.15|
|BFP2_B|Joint Gumbel|26.36|48.59|52.81|
|BFP4_B|Weight MSE|7.20|6.91|6.43|
|BFP4_B|Sequential|4.95|9.84|10.47|
|BFP4_B|Sequential + .25I|4.66|8.37|8.66|
|BFP4_B|Joint Gumbel|5.24|7.17|6.98|

The regularized sequential baseline is competitive on matched data; Gumbel reduces the penalty vs sequential under both stresses, but **neither beats weight MSE there**. No architecture ranking: three tiles from one expert and a constructed input family. The down tile uses the same synthetic input law, not observed hidden states. [T176](../reports/ista-input-geometry.md) found a pooled adjacent-K coefficient −0.00464 vs +0.85069 in the synthetic control: do not use this AR law as a real prior. The small sample does not imply white inputs or rule out stable, nonlocal structure. For placement, [T171](../reports/native-allocation.md) shows why a feasible expected cost cannot justify deploying independent per-expert modes; it is a constructed example, not a test of ISTA's actual hard selection algorithm.

### Restrict the degrees of freedom before scaling up

A useful lower-risk experiment is to keep each MSE-optimal exponent fixed and choose only between legal equidistant codes. If each squared lane residual is unchanged, every diagonal input second moment gives the same linear reconstruction error. Off-diagonal terms can change in either direction. This condition neither preserves the nonlinear expert output nor guarantees improvement under a new input distribution. [T179](../reports/native-ties.md) tested nine other FP4 tiles with one shared mixed-sign synthetic factor draw. Fixed exponents, legal half-step flips, eight sequential sweeps on synthetic train only. Exact per-lane squared errors survived native page roundtrip. Equal-tile relative RMS percentages vs round-to-nearest-even (RNE):

| Native grid | Eligible lanes | Matched factors | Independent redraw | White |
|---|---:|---:|---:|---:|
|BFP2_B|1,628 / 9,216|46.02 → 37.66|45.16 → 45.34|44.70 → 44.70|
|BFP4_B|875 / 9,216|7.59 → 6.51|7.54 → 7.51|7.52 → 7.52|

Both widths improved 9/9 matched tiles, only 3/9 and 5/9 under redraw. These are not nine independent covariance draws; they do not establish generalization or a quality gain.

### A weight-only alternative for a complete expert · T180

For a hidden channel let `g,u` be gate/up columns and `d` the matching down row. Even for white input, when the hidden is a product, changing the **direction** of the gate error can affect the useful output. Approximate SiLU by its linear term and ignore clamps and interactions between hidden channels. Omitting the common factor 1/4, Wick's formula for standard Gaussian `x` gives the inner product of two channel outputs:

```
C(a,b) = (d_a·d_b) [(g_a·u_a)(g_b·u_b)
                      + (g_a·g_b)(u_a·u_b) + (g_a·u_b)(u_a·g_b)]
L_i = C(candidate,candidate) − 2C(candidate,teacher) + C(teacher,teacher).
```

T180 chooses among the eight combinations of independently rounding each vector's exact ties inward or outward, plus the original RNE triple. Compare to RNE and a neutral variant reducing the component of each vector's error along itself. These are offline encoders; no scales or runtime gains. The per-channel objective alone cannot establish a reduction in full expert loss; use actual clamped SiLU outputs and unseen synthetic inputs to check that separately.

#### Why a smaller output error need not mean a better direction

[T180](../reports/native-expert-ties.md) preserved every squared weight error across 103,680 decoded pages (three variants). For pooled teacher `y` and candidate `z`, let `c=cos(y,z)` and `r=‖z‖/‖y‖`. Then `‖z−y‖²/‖y‖² = (1−c²) + (r−c)²`. The first term is the minimum relative squared error reachable by **any one scalar rescaling** of `z`; the second is how far the current scale is from that optimum in output-norm units. No gain was applied. [Reproduce](../probes/native_math/decompose.py) with `python3 -IBS probes/native_math/decompose.py` from the aggregate `rel` and `cos` values in `.scratch/T180/results.json` (fresh seed 180, RMS 1, 128 synthetic rows):

| Policy | Relative L2 % | Cosine | √(1−c²) % | Absolute r−c % |
|---|---:|---:|---:|---:|
|RNE|11.803|.993598|11.297|3.419|
|Neutral|11.660|.993433|11.441|2.249|
|Joint|11.657|.993479|11.401|2.429|

The gain is entirely in the scale term; **angular error increased**. At RMS 4 the joint advantage is only 0.034 percentage points. The Wick objective got the relative-L2 ordering right on this one expert, but that is not enough to displace RNE. Test changing which weights share an exponent instead of attributing a model-quality win to tie choices.

### Which weights share an exponent?

In KN, a hidden permutation `P` sends `(G,U,D)` to `(G P, U P, Pᵀ D)`. Clamps, SiLU and products commute with the permutation, so this is an exact symmetry in real arithmetic. It changes which gate and up channels share each exponent, without a runtime gather. It only reorders whole down rows; floating-point accumulation order may change.

[T182](../reports/native-regroup.md) sorted gate/up channels by combined sum of squared K32 scales before unchanged KN packing. L2, cosine and norm ratio all improved slightly on three synthetic RMS levels: at RMS 1, 11.768→11.646%, .993603→.993683, .960479→.962578. Unlike T180's tie adjustments, the directional change is favorable. T182 used a different seed: compare changes against each experiment's own control, not absolute endpoint differences. Reordering the teacher alone changed FP32 outputs by at most 1.05×10⁻⁶ relative.

NK instead stores the transpose **within** each physical tile, grouping 16 inputs at fixed output. [T142](../reports/fp4-opt.md)'s no-gain NK MSE reached 11.046% vs KN 11.935% on the same 32 RMS-1 synthetic rows. [T183](../reports/fp4-transpose-audit.md) finds a source path through Blackhole M8 matmul init. [T184](../reports/fp4-transpose.md) reproduced that proposed schedule on CPU. For the same asymmetric packed bytes all 1,536 nonzero panel pairs changed with the flag; for separately encoded equivalent pages none changed. The proposed hardware test must still verify physical exponent association: both CPU paths assume the exponent belongs to the original physical row. Do not add the optional projection gain or conflate orientation with a different model source.

## What would count as evidence

1. Compare weight MSE, sequential discrete updates, and GSQ-inspired learned code/exponent choices on identical hardware pages, no side scales or runtime gain. First test a small synthetic known-covariance problem against exhaustive hard solutions, including diagonal and shifted-distribution negatives. Only charge hard-decoded metrics. Add a native-constrained GSQ branch only if tested against the deterministic baseline.
2. Freeze policy on disjoint calibration requests before testing new requests, with enough repeated keys. [T156](../reports/fp4-routed.md) contains only 25 matched rows from three experts on one trajectory, previously inspected; it is not an independent holdout. Do not train on those and claim improvement from replaying them. Evaluate nonlinear expert outputs, routed sums and finally paired task outcomes. Stock repeat noise and trusted completion still matter.
3. Allocate formats separately. Per-card resident bytes are additive; group dispatch, prefill, displacement and overlap costs generally are not. [T162](../reports/ista-mixed-shapes.md) rules out using a constant marginal group price from T154. Use exact small discrete controls before a continuous budget relaxation, and verify actual discrete card limits and paired workload cost afterwards. Without full teacher distributions, report local reconstruction or task scores as such, not RCO teacher KL.
