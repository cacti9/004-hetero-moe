# M10 · What would change our design?

[Portfolio and status](portfolio.md) · [Experiments](experiments.md) · [M08 system alternatives](../architecture-search.md)

Each hypothesis challenges a different constraint. The first comparison is whether a candidate offers something the existing controls cannot: higher fidelity per byte, lower measured service time, genuine RAM relief, or a different useful workload. Select a small next test only when its result could change the design. An idea here is not an authorization to download weights, alter firmware, change topology or run hardware.

## Representation and training

### B01 · Quantize for the target hardware

Quantizing directly from a higher-precision source may avoid the second loss imposed by IQ → BFP conversion. Confirm checkpoint identity and projection layout before any acquisition. Compare direct and requantized versions of the same expert against the same source and held-out activations at equal bytes. [T066](../reports/ista-encoder.md) only improves the latter path. Stop if source equivalence cannot be established.

### B02 · Add a cheap residual

If the error of native ternary weights concentrates in a few directions, add two BF16 low-rank factors, or investigate a separately charged sparse correction. Fit on weights only initially. Compare residual energy **and** complete expert outputs, counting padding, intermediate traffic, extra contractions and reduction. A poor low-rank result does not reject sparse residuals. Compare with [F01](../reports/iq-factor-budget.md), not just uncorrected BFP2_B.

### B03 · Spend precision where it matters

Allocate formats per projection or expert from calibration-only sensitivity estimates. [T100](../reports/ista-precision.md) found down particularly sensitive on one trajectory; [T101](../reports/ista-precision-capacity.md) shows that coverage also matters. Hold total bytes and fallback policy fixed. Require an advantage over uniform and frequency-only controls on **different** routed data, then B17.

### B04 · Adapt the model to the quantizer

Test a small learned correction against simple scalar calibration and B02 before training any wider model. Separate calibration, model selection and evaluation. Discard if the gain disappears outside the fitting distribution or additional stored parameters and operations overwhelm savings.

## Execution and runtime

### B05 · Separate QB2's implementation from its reported results

Trace one job across host, dispatch, on-chip staging, computation and reduction in the [pinned QB2 release](../reports/qb2-audit.md). Classify mechanisms by required privilege and hardware assumptions. Reject performance attribution based on publisher summaries alone. A useful outcome is a specific mechanism to reproduce without executing the released firmware.

### B06 · Keep workers resident

A bounded queue may replace repeated host launches with small descriptors. First prove single-card publication order, ownership, bounded backpressure, completion and clean exit under stock runtime constraints. Compare identical resident work against a normal fused enqueue. Reject a design requiring uncontrolled spinning, unsafe cancellation or an unbounded job lifetime.

### B07 · Replace dispatch or firmware only where necessary

Name a measured limitation that B06 cannot resolve. Audit which components require changes, compatibility, rollback, isolation and observability. A reversible host runtime change is a different proposal from device firmware. No custom firmware execution is authorized by this portfolio.

### B08 · Evaluate IQ codes without expanding every weight

Small activation tables could replace eight-lane codebook products. Test all codebook entries, offsets and scale selectors against the decoded reference. Evaluate distinct table builds per input, amortization across columns and experts, gather cost, alignment, replication and scratch. Compare against [T093](../reports/iq-native.md) and [T108](../reports/iq-factor-llk.md). Small tables alone are not a speed result.

### B09 · Fuse experts around a shared input

Use [T095](../reports/expert-pair.md) as a starting schedule. For two experts sharing a row compare sequential complete service, shared input only, then local weighted reduction. Vary overlap of routed rows. Verify intermediate and merged results, rounding and ordering; require lower wall time including transferred bytes and tail behavior. Do not assume all speculative rows select both experts.

### B10 · Move work off the blocking path

Separate three changes: queueing known work earlier, predicting expert IDs to prepare data, and speculating on activations. Only the last changes model arithmetic without verification. Charge incorrect predictions, device capacity held by speculative work, late fallback and queue tails. Compare against B06 without prediction on held-out visits; this supplies A06 rather than duplicating it.

### B11 · Change the connection

Separate [host round trip](../reports/tt-echo-device.md) from [staged execution](../reports/expert-staged-device.md) and synchronized dual-card latency. Estimate the optimistic gain from removing only exposed transfer time, not all staging time. Consider direct PCIe only when a realistic lane allocation, platform constraints and that bound justify it. Do not infer a topology speedup from link width alone.

## Workload and engine

### B12 · Serve Engram rather than routed experts

Determine current resident copies, lookup granularity and measured I/O exposure from stock Basalt. Estimate partial-card coverage without assuming uniform access or mistaking mapped file length for RAM. Compare the exposed lookup cost with host staging, gather and contention. Reject a RAM claim when the displaced bytes are disk-only.

### B13 · Move predictable shared experts

Identify the earliest legal input and latest merge point from the engine. Compare exposed service for shared experts vs the GPU path, accounting for GPU and TT work displaced. A predictable expert can still be a poor offload if its GPU implementation already finishes under another dependency.

### B14 · Split workloads instead of layers

Treat drafting, verification and prefill separately. For drafting measure acceptance and time per accepted token; for verification use actual width and expert groups from [T073](../reports/ista-trace-v2-device.md); for A07 prefill measure TTFT and prompt throughput with matched cache states. Charge any duplicated model or KV state and changed decode throughput.

### B15 · Own the MoE scheduler

Compare a minimal pre-read selector, a fork with per-layer allocation, and a separate expert executor behind a stable boundary. [T099](../reports/ista-shadow-device.md) verifies decisions, not bypass; [T103](../reports/ista-exclusive.md) explains why ownership alone does not release host spans. Prove exactly-once merge, bounded fallback, no regrowth and measured RAM before replacing a larger portion of Basalt.

### B16 · Alter routing or model structure

Adaptive top-k, merging and replacements are modified-model experiments. Compare identical prompts and token budgets with original routing and report quality and latency jointly. Reject if gains rely on unreported skipped work, calibration leakage or quality regressions outside the agreed budget. B17 is prerequisite.

### B17 · Measure quality beyond individual experts

Establish a repeated unmodified reference first. [T097](../reports/ista-capture-device.md) found divergent greedy text; [T096](../reports/ista-alignment.md) matched all captured expert outputs but did not establish router or whole-model parity. Use matched token prefixes and token-level diagnostics where available, separate held-out coding and reasoning outcomes, variance, length and termination. Freeze evaluation criteria before comparing approximations. Neither expert relative L2 nor seven short publisher prompts establish model equivalence.
