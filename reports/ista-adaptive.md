# T129/A001 A10 — Does updating the mirror earn its traffic?

**Defer online replacement.** On T099 even the largest warm mirror adds only 14 ms of eligible wait for 9.79 GB of additional page writes; starting empty reverses that result. At all other precisions adaptation loses eligibility there. T073 improves, but by at most 353 ms at the reference rate for at least 14.9 GB. Keep the trained static mirror as the control. This is one policy on two frozen histories, not a bound on other policies or a speed measurement.

### Contract

[Script](../scripts/ista_adaptive.py) → [private aggregates](../.scratch/T129/aggregate.json), `umask 077; nice -n 10 python3 -IBS scripts/ista_adaptive.py > .scratch/T129/aggregate.json`. [T099 strict shadow](../probes/ista_shadow/analyze.py) including T049 layer-byte check and [T073 strict v2](../probes/ista_trace_v2/decode.py), reconciled to each pair of chronological server timing files. Train solely on each first request through terminal. Evaluate every verification visit in the second, including rejected work. T099: 24,920 visits, 5,365 with 7,015 pre-read misses, 9.628 s explicit wait. T073: 57,600 visits, 11,128 with 14,753 ready + pending refills (pre-read proxy), 20.446 s. Neither has mapped cases. Admit only **complete** nonempty sets of ≤2 groups resident at lookup start, including zero waits. Sum whole-visit `wait_ns` on admitted visits only; never rank on timing.

- Both arms start with [T101 all-layer skew](ista-precision-capacity.md): pool first-request refill counts within each 20-layer card, identical seeded ties (75/101), 32,207,408,128 B/card. Each entry is 11,520 tiles per projection × three projection page sizes (2,048/1,088/576/320 B per BF16/8/4/2 tile including BFP exponents). Numbers below denote projection bits, not source file widths. We assume converted pages available, not measured pack/read costs, verified fits or quality.
- Adaptive only: at release increment cumulative counts for **all** observed refills. Nominate the highest-count absent member of this visit; replace the same card's lowest-count resident only on a strict count advantage. Break ties by training order. One shared nonpreemptive link across cards, no backlog; drop opportunities while busy. Invalidate victim immediately, publish only after `ceil(entry bytes / GB/s)` ns. Count full writes including any post-request tail. Clocks follow measured lookup/release sites; no overlap credit or slowdown calculation. Rates are decimal payload scenarios, not measured migration bandwidth ([T040](tt-echo-device.md) echo ≠ page DMA).
- Warm prepays the same ~64.4 GB seed outside both clocks. Cold begins empty at first test lookup, serially streams that seed in global rank order with incremental visibility and no replacements until complete. At 3 GB/s this consumes 21.46–21.47 s of the 36.56 / 78.78 s observed spans. Source conversion, dispatch traffic and synchronization could further constrain the link.

### Warm, shared 3 GB/s

Static → adaptive admitted visits and associated wait seconds. Used = replacement instances participating in ≥1 subsequent admission before eviction/end; reload = loading a seed or previously migrated identity again. GB and busy seconds are **incremental link work**, not elapsed decode penalties.

|Trace|Format|B/entry|Slots/card|Visits|Wait s|Moves / used / reload|GB / busy s|
|---|---|---:|---:|---:|---:|---:|---:|
|T099|BF16|70,778,880|455|566→509|0.683→0.607|578 / 81 / 87|40.91 / 13.64|
||888|37,601,280|856|986→950|1.234→1.166|823 / 92 / 112|30.95 / 10.32|
||844|25,804,800|1,248|1313→1254|1.688→1.601|1158 / 161 / 171|29.88 / 9.96|
||444|19,906,560|1,617|1607→1566|2.122→2.060|1199 / 201 / 201|23.87 / 7.96|
||222|11,059,200|2,912|2614→2640|3.725→3.739|885 / 149 / 90|9.79 / 3.26|
|T073|BF16|70,778,880|455|1507→1552|1.970→2.061|683 / 237 / 229|48.34 / 16.11|
||888|37,601,280|856|2672→2776|3.638→3.836|842 / 348 / 262|31.66 / 10.55|
||844|25,804,800|1,248|3718→3828|5.254→5.490|1021 / 348 / 296|26.35 / 8.78|
||444|19,906,560|1,617|4518→4703|6.522→6.851|1175 / 351 / 272|23.39 / 7.80|
||222|11,059,200|2,912|6643→6849|10.043→10.395|1348 / 356 / 259|14.91 / 4.97|

The T099 warm 222 net +26 visits hides 146 gained and 120 lost. Cold 222 only 13 of 620 updates participate there, versus 233 of 1,135 on T073. Short remaining horizons matter.

### Sensitivity

Warm adaptive minus static eligible milliseconds at **1 / 8** GB/s; cold static → adaptive seconds at **3**. Same rule throughout, no second-request policy selection.

|Format|T099 warm ms|T073 warm ms|T099 cold s|T073 cold s|
|---|---:|---:|---:|---:|
|BF16|−52 / −72|+85 / +90|0.477→0.438|1.726→1.831|
|888|−29 / −66|+173 / +179|0.881→0.849|3.172→3.364|
|844|−27 / −92|+234 / +234|1.253→1.200|4.586→4.862|
|444|−52 / −73|+299 / +333|1.567→1.508|5.712→5.997|
|222|+4 / +24|+346 / +336|2.668→2.632|8.830→9.076|

Checks passed: warm static exact T101 score counters; zero replacement budget reproduces static decisions and accounting in every case; halfway truncation preserves reference-rate warm prefix decisions; synthetic changed future, altered wait labels, tie, invalidation, delayed publication and seed immutability tests. The captures differ in instrumentation and trajectory, not independent replicates. These eligibility sums are **not savings**: freezing stock history ignores changed RAM fills, later hits and promotions ([T102](ista-reuse.md)), TT service, contention and routing divergence. Reconsider only with a fidelity-qualified format, measured spare link and matched background-fill versus bypass replay.
