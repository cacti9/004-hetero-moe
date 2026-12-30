# T256 — CPU IQ1_S-down exposure in verification traces

**Singletons dominate inferred CPU groups:** 60,151/69,570 (86.46%) in T099 and 138,908/158,082 (87.87%) in T073. These are **group-count ceilings** for an NT1-only intervention, not measured calls, time savings, or model-quality impact. They represent 60,151/81,504 and 138,908/181,713 CPU-owned routed assignments respectively. The traces do not record actual dot dispatch or numerical router weights, so exact NT1 kernel coverage and weight-weighted impact are not identifiable.

## Scope and validation

[Script](../scripts/ista_down_exposure.py) → [private aggregate](../.scratch/T256/aggregate.json). Reuses [T202 reader](../scripts/ista_layer_homes.py): T099 shadow payload validation, chronological server-counter reconciliation, per-layer byte and preview/refill-mask agreement; T073 v2 validation and server reconciliation. Both validate complete windows, unique experts and 6 assignments per token; unsupported owners are rejected. The SHA-checked T049 layout contains exactly 16 down type 19 (IQ1_S) layers, all also gate/up type 19. Only request two, verification windows, all accepted and rejected speculative work; no prefill. T099 and T073 are separate histories, not independent controlled replications.

A CPU-owned group here means a trace tagged RAM or first-scan ready/pending refill after fetch; GPU main groups are excluded. No peer, bus, mapped or dropped tier occurs in the accepted reader. [Trace finish](../probes/ista_trace_v2/ista_trace.hpp#L128) labels the final lookup ownership and refill state, not CPU kernel executions. In the [source](../.scratch/T003/basalt/src/core/expert_tier_lookup.cpp#L357), host groups are split at MAXT=8, and [refills](../.scratch/T003/basalt/src/core/expert_tier_lookup.cpp#L527) are dispatched as ready. Since validated groups have 1–8 rows, one job per group is the **source-consistent inference**, conditional on the recorded path and successful dispatch, not a job trace. Actual CPU format, fallback, AVX512 eligibility, finite activations, execution counts and per-job timings are not recorded. An NT1 group is not necessarily an NT1 native IQ1_S dot actually executed. T253 changes down activation quantization only; don't count GPU-main work or other down types.

## Counts and ceilings

All-owners group denominator is every observed routed group on type-19-down layers. Assignment denominator counts routed token/expert rows, including GPU. Window width is not job width. CPU groups include both RAM and refill; widths are group row multiplicity. All are second-request counts.

|Run|all layer visits|type-19 visits|CPU-active type-19 visits|all-owner type-19 groups / assignments|CPU groups / assignments|
|---|---:|---:|---:|---:|---:|
|T099|24,920|9,968|9,893|166,424 / 228,192|69,570 / 81,504|
|T073|57,600|23,040|22,832|413,423 / 562,848|158,082 / 181,713|

|Inferred job width (rows)|T099 CPU groups (RAM / refill)|T073 CPU groups (RAM / refill)|
|---:|---:|---:|
|1|60,151 (56,418 / 3,733)|138,908 (130,754 / 8,154)|
|2|7,643 (7,415 / 228)|15,694 (15,318 / 376)|
|3|1,277 (1,252 / 25)|2,714 (2,676 / 38)|
|4|330 (326 / 4)|604 (601 / 3)|
|5|98 (97 / 1)|113 (112 / 1)|
|6|71 (71 / 0)|49 (49 / 0)|
|7–8|0|0|

These counts bound *observed eligible groups* only under the stated inferred ownership/path; they do not bound future runs, prefill or elapsed-time gain. No route weights are captured: the trace group structure stores expert, row count and tier, but neither token-to-expert mapping nor the router's floating-point weights ([format](../probes/ista_trace_v2/decode.py#L13)). Multiplicity is not a proxy for weight magnitude. CPU-active type-19 visits have summed historical `lookup_end → drained` regions of 8.909 s / 18.764 s, and `lookup_end → file_done` regions of 14.458 s / 30.655 s for T099 / T073. These are whole-visit overlapping-path intervals, not down-only timings, idle slack, attributable CPU time, or valid speedup ceilings. No per-job time assumption was made.

For context, width-1 verification windows account for only 16/9,968 and 112/23,040 type-19 visits; most singleton expert groups occur inside wider windows. Full window-width and owner breakdowns are in the aggregate. [T196](ista-bank-coverage.md)'s singleton-refill visit criterion is a different, narrower unit; do not equate it with singleton CPU groups here. [T251](ista-down-path.md) and [T253](ista-down-scale.md) describe the proposed switch and numerical replay, not proof of trace dispatch or speed.

## Reproduction

From the repository root, existing local traces and metadata only:

```sh
mkdir -p .scratch/T256; chmod 700 .scratch/T256
( umask 077; ulimit -c 0; ulimit -v 1000000
  export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 MKL_NUM_THREADS=1
  nice -n 10 python3 -IBS scripts/ista_down_exposure.py > .scratch/T256/aggregate.json )
```

No new capture, model, engine, network or device access. Output contains aggregate counts only, no identifiers or individual routes.
