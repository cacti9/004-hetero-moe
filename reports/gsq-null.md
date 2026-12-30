# T341 — when co-routed residual cancellation transfers

**Result.** Cancellation on a calibration set is not, by itself, evidence of cancellation on another input. On strict T097, every sampled layer's last four weighted route rows add four dimensions beyond its first eight; the constant-error training nullspace therefore contains directions that fail on holdout. This is an identifiability/worst-case statement, **not a measurement of actual quantization residuals**. The capture is one correlated trajectory with failed greedy capture parity ([T097](ista-capture-device.md)); it cannot establish population transfer or model quality.

## Exact conditions and falsifiable consequences

For one layer and one output coordinate, let `A[t,e]` be the actual router weight, zero for unrouted experts; `c[e]` is an input-independent expert error. Training cancellation is `A c = 0`; test cancellation is `B c = 0`. Every training-cancelling constant vector transfers **iff** `ker(A) ⊆ ker(B)`, equivalently `row(B) ⊆ row(A)`, equivalently `rank([A;B]) = rank(A)`. For a particular vector, transfer only requires `B c = 0`; failure of the rank criterion does not prove that particular vector fails. For vector-valued errors apply the condition coordinatewise. A binary incidence matrix is only appropriate for equal weights; actual varying router weights require the weighted matrix.

A quantitative version: let `P` project onto `row(A)`. The worst absolute test error from any unit-norm training-null constant error at test row `b` is exactly `||(I-P)b||₂`; the maximizing error is its normalized projection. Dividing by `||b||₂` gives the reported relative span residual. This is not a predicted output error or a bound on unnormalized real residuals. If train cancellation is approximate, `b c = (P b)c + ((I-P)b)c`; the first term can be bounded using training errors and the coefficients expressing `P b` in training rows, while the second remains unconstrained without a norm bound on `c`.

Feature dependence changes the problem. If `r_e(x) = Σ_j θ[e,j] φ_j(x)` with fixed known features, construct `D[t,(e,j)] = A[t,e] φ_j(x_t)`; replace `A,B,c` above by training and test design matrices and `θ`. Route-row span alone is neither necessary nor sufficient for a particular feature-dependent model. For unrestricted functions, finite calibration constrains only observed evaluations; a new input can have arbitrary residual even with exactly the same route and weights. Consistent shared function parameterization or an explicit smoothness/distributional assumption is necessary for extrapolation guarantees, and remains testable on held-out examples.

## Checked counterexamples

The executable [probe](../probes/gsq_null/run.py) asserts both constructions. For constant errors, training routes `[[1,1,0],[2,2,0]]` and `c=(1,-1,0)` give zero training sums; test route `[1,0,1]` gives **1**. This deliberately changes a co-route. Separately, identical route `[1,1]` at every input with residuals `(1+x,-1)` gives **0** at training `x=0` and **1** at test `x=1`; the route matrix is unchanged, but the input-dependent cancellation fails. These are abstract positive weights, not claims that these exact rows satisfy T097's 1.5 mass convention. The probe also tests that rearranged pairs among previously seen experts are counted without being called unseen experts.

## Strict chronological T097 diagnostics

[Strict reader](../probes/ista_capture/decode.py) validates the entire private capture before analysis. Per layer, windows 1–8 train and 9–12 test; no filtering by slot owner. Each row has six distinct experts. A test pair is one of the 15 unordered within-row pairs, counted as an occurrence, not a unique pair. An unseen slot's expert never appeared in that layer's eight training rows. A novel old–old pair has both experts seen individually but the pair never co-routed in training. These measures overlap at the row level and neither implies residual cancellation failure.

| layer | unseen slots / 24 | test rows with unseen / 4 | old–old pair occurrences / 60 | novel old–old / old–old | rows with novel old–old / 4 | weighted span residual mean (min–max) |
|---:|---:|---:|---:|---:|---:|---:|
|0|14|4|10|1/10|1|0.824 (0.478–0.984)|
|4|9|4|21|2/21|1|0.682 (0.632–0.796)|
|14|12|4|15|5/15|1|0.854 (0.597–0.952)|
|21|3|3|45|12/45|4|0.544 (0.245–0.733)|
|31|13|4|14|4/14|2|0.670 (0.390–0.876)|
|36|7|4|29|10/29|3|0.605 (0.290–0.776)|

All six layers: binary and weighted training rank **8**, stacked rank **12** (float64 SVD, standard dimension-scaled machine-epsilon threshold). Weighted test row span residuals are all positive. Across layers, 58/144 test slots involve unseen experts; 34/134 old–old pair occurrences are novel. Layer 21 illustrates why the distinction matters: only three unseen slots, but 12 novel pair occurrences between already seen experts and all four test rows include one. Pair novelty is descriptive, not equivalent to row-span novelty; weight changes alone can change span. The [aggregate JSON](../.scratch/T341/aggregate.json) includes binary and weighted min/mean/max diagnostics. Counts are small, correlated, and not confidence intervals.

## Concrete remedy

Do not optimize only the mixed routed sum on the eight calibration rows. In a separately authorized calibration, retain per-expert reference outputs and penalize individual residual energy `Σ_t,e A[t,e] ||r_e(x_t)||²` alongside routed-sum loss, with a frozen chronological holdout stratified by unseen experts and novel old–old co-routes. For nonnegative weights summing to `s_t`, Jensen/Cauchy gives `||Σ_e A[t,e]r_e||² ≤ s_t Σ_e A[t,e]||r_e||²`, preventing large hidden compensating residuals on the examples where this penalty is small. This is an in-sample bound, not a guarantee on unobserved inputs or experts; require independent coverage and measure the same penalty and routed error on held-out strata before deployment. If future validation shows failures in either stratum, collect more representative calibration coverage or preserve higher precision for affected experts; do not claim support from route ranks alone.

## Reproduction and limits

From repository root: `umask 077; nice -n 10 taskset -c 0 python3 -IB probes/gsq_null/run.py > .scratch/T341/aggregate.json`. One CPU core; script limits address space to 1 GiB, disables core dumps and BLAS threading, uses no model weights, network, device or engine, and emits aggregates only. Synthetic assertions execute before real analysis. T097's reader necessarily validates captured inputs and outputs but this probe does not use them in its calculations. The data supply only 12 row-zero anchors per layer, not independent draws or comprehensive expert coverage; no actual residual, logits, throughput, or quality inference is made.
