# T284 · What does the CPU pool save when one expert leaves?

**106 µs median for 6→5 rotating singleton jobs; 87 µs with fixed weights.** This is not a single-thread dot cost. A P150a cannot justify a serialized add-on at [T105](expert-bfp8-device.md)'s 391 µs price, but **one** such job could finish under the remaining ~540 µs of rotating CPU work if dispatched independently. The upper opportunity in that example is about 106 µs, not 540 µs. Neither overlap nor model speedup was measured.

## Stock CPU measurements

[T278 smoke](ista-pool-smoke.md) and [T281 timer](ista-pool-timer.md). Same synthetic activation, 15 workers plus caller, unmodified CPU pool, blocking full SwiGLU IQ1_S NT1 experts, no engine. 5120→2304→5120; each reads a logical 6,912,000 B of weights. Each table cell is **p50 / p95 µs per batch**, 4 rounds × 256 visits per cell after 32 warmups per round and arm. 16,384 measured calls plus 2,048 warmups. 6→5 column instead gives **median of paired differences**. Pair by logical visit and round; in blocked order matched identities are not adjacent in time. Use blocked rotating as primary; the other cells diagnose sensitivity, not interchangeable samples.

|Order / reuse|6 jobs|5 jobs|4 jobs|3 jobs|6→5 Δ|
|---|---:|---:|---:|---:|---:|
|Blocked rotating|646.5 / 698.4|539.8 / 584.8|425.4 / 466.7|318.5 / 346.1|106.0|
|Blocked fixed|535.8 / 575.1|448.4 / 476.3|350.6 / 390.5|267.7 / 288.0|86.8|
|Matched rotating|574.2 / 671.7|463.4 / 558.8|370.5 / 448.7|275.8 / 332.7|110.8|
|Matched fixed|547.7 / 591.1|458.4 / 497.8|369.1 / 403.7|273.8 / 296.2|88.0|

Blocked rotating savings, **p5 / median / p95 µs**; negative or zero results retained. Round medians for 6→5 were 105.94, 108.23, 103.96, 107.15. All four rounds share one process and pool, not independent hosts.

|Removal|p5|Median|p95|Nonpositive / 1,024|
|---|---:|---:|---:|---:|
|6→5|62.86|105.96|157.93|0|
|6→4|179.56|220.59|271.60|0|
|6→3|301.01|327.44|376.50|2|
|5→4|74.63|113.56|157.30|1|
|4→3|78.47|106.86|148.58|2|

**Order matters.** Matched rotating deliberately reuses surviving weights in adjacent arms. Median 6→5 savings when the six-job arm ran earlier vs later were 166.2 vs 54.8 µs, with 61/1,024 nonpositive differences overall. In blocked rotating these were 106.27 vs 105.58 µs. The sweep across 670,464,000 separate bytes and per-arm warmup reduce immediate reuse, not proof of cold DRAM. The 96-blob rotating set is 632.8 MiB vs two 32 MiB L3s. Six fixed blobs total 39.55 MiB; they need not fit on one CCD.

## Decision boundary

For an isolated baseline CPU duration `C(n)`, remaining work `C(n−k)`, card time `D(k)` and nonoverlapped overhead `H`, ideal concurrent saving is `min(C(n)−C(n−k), C(n)−D(k)) − H`. Serialized saving is `C(n)−C(n−k)−D(k)−H`. Full overlap is not established: the CPU caller helps drain and cannot simultaneously block driving TT. A separate thread can steal CPU capacity. GPU overlap, release time, contention, read avoidance, merge and routing could change either side; a bottleneck elsewhere may erase all savings.

Plugging in separate blocked rotating medians as a **screen only**, one T105 singleton at 390.623 µs finishes before the other five CPU jobs; **two serial** at 781.246 µs exceed the original six. A two-job group needs all-in service below 646 µs just to break even before overhead, and ~425 µs to avoid delaying the reduced CPU batch. These are not paired device observations. T105 used BFP8_B and different inputs; there is no exact-format or quality equivalence. A different regime (repeated weights, fewer jobs, multirow groups, active reads) needs its own comparison. Next measure representative concurrent CPU removals and check whether one bounded choice is available before dispatch. This does not justify exclusive ownership that forces multiple jobs onto the card or a mirror that frees no RAM.

## Recheck and limits

`bash -p probes/ista_pool_time/measure.sh` ran once with prebuilt T281 CPU binaries, fresh private `.scratch/T284/data`. Build manifest SHA-256 `d2b6819be42ecf61970deadf7b31a2cf8819a2a508665ee7f8c174e128a54452`. Ryzen 9 9950X, one NUMA node, affinity 0–15 (16 different physical cores), snapshots show caller 0–15 and workers split across 0–7 and 8–15. No exclusive core reservation; desktop active, pre-run load 0.62, no concurrent campaign benchmark. No `cpu.max` encountered on the cgroup chain; no throttling field available. Frequency/task snapshots and start/end temperature only, no guarantee of fixed clocks. Nice 10, 2 GiB maximum, no swap or core, 180 s limit. Service exit 0, ~12.1 s including setup and checks, 1,457,614,848 B sampled peak, zero memory events or swap. Empty-clock p5/p50/p95 20/20/20 ns, not subtracted. No input activation preparation, hidden capture, external transfers, or model data in timed regions. The CPU path includes hidden quantization.

`python3 -IBS probes/ista_pool_time/analyze.py` verifies pinned raw manifest, workload, nesting, chronological order, position balance, output hashes, sweep and coverage; reports [full summaries](../.scratch/T284/summary.txt). Raw data manifest SHA-256 `dbf3adb7e30151793802af12cc5f659671f82940d4769e6c0c4c858138558ad2`. The wrapper is deliberately one-shot. [Source](../probes/ista_pool_time/timer.cpp) checks unchanged activations/blobs and repeat output consistency, not an independent reference for every varying-scale blob. No TT, CUDA or model launch.