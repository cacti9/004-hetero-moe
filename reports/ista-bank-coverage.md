# T196 — Frozen singleton bank fails the T192 transfer gate

**Stop at the mock.** The first qualifying prefix is **64** layer/expert pairs. It covers **145** singleton refill visits in calibration, but **45** on T099 second and **113** on T073 second. [T192](ista-shadow-bridge.md) requires ≥64 **on each**. T099 falls short by 19. Do not pool the requests, promote to 128 on this evidence, or proceed to live bank qualification under this protocol.

## Selection

[Script](../scripts/ista_bank_coverage.py) · [aggregate counters](../.scratch/T196/aggregate.json). `umask 077; ulimit -c 0; ulimit -v 2300000; nice -n 10 python3 -IBS scripts/ista_bank_coverage.py > .scratch/T196/aggregate.json`. One CPU. Private captures read-only; no model weights, runtime or device work. No IDs, activations, per-visit rows or mappings exported.

[T099 strict reader](../probes/ista_shadow/analyze.py) checked both chronological requests, T049 layer bytes and exact preview agreement with observed refill tags. [T073 strict v2](../probes/ista_trace_v2/decode.py) reconciled both server counters; ready + pending is the observed proxy there. Require exactly one refill **before** bank filtering. Include zero waits, all multiplicities and rejected speculative work; no prefill. Rank pairs across the six T090 IQ1_S layers by descending T099-first singleton visit count, ascending layer then expert for ties. Freeze the shortest prefix covering ≥128 visits. All four sizes below are calibration diagnostics; **only the chosen prefix** was scored on either validation request.

|Prefix|Train visits / rows|Zero wait|Historical explicit wait ms|T097 overlap: pairs / occurrences|
|---:|---:|---:|---:|---:|
|16|49 / 49|3|47.322|1 / 1|
|32|81 / 81|9|67.549|3 / 3|
|**64**|**145 / 150**|14|139.149|3 / 3|
|128|216 / 224|20|208.348|7 / 14|

Training support was sparse: 674 distinct pairs in 762 six-layer singleton visits. [T097 strict anchor validation](../probes/ista_capture/decode.py) reproduced 72 anchors, 307 CPU and 125 GPU slots, 214 distinct pairs. The chosen three intersections satisfy the numerical cross-check **availability** requirement without another validation-only identity. No numerical comparison or actual weight bank here. Planned payload: 442,368,000 B native IQ → 2,406,481,920 B BFP8_B.

## Transfer and wait ceilings

|Second request|Six-layer singleton visits|Eligible / missed|Distinct selected seen|1-row / 2-row groups|Eligible rows|Ready / zero wait|Eligible / six-layer / all wait ms|
|---|---:|---:|---:|---:|---:|---:|---:|
|T099|754|45 / 709|33|44 / 1|46|5 / 5|39.944 / 859.458 / 9627.805|
|T073|1473|113 / 1360|53|112 / 1|114|11 / 11|83.537 / 1635.967 / 20445.780|

No selected group exceeded two rows, including calibration (140 singles, five doubles). These are rows **per expert**, not verification-window widths. The six-layer ceilings match [T101](ista-precision-capacity.md). The frozen bank touches 5.97% / 7.67% of those visits and only **0.415% / 0.409% of total explicit read wait**. These are historical `wait_one` sums on eligible visits, not predicted savings, worker availability, or a measurement of meeting initial-drain or file-finish deadlines. Any alternative bank or workload needs a new design and independent validation.
