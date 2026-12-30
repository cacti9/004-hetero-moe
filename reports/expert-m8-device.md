# T086 — resident full expert, 19:00.0, 800 MHz

[Protocol and offline validation](expert-m8-launch.md). First T074 mount passed but workload supervisor stopped before launching any device process: parent bash had post-command logging and was correctly flagged by name (PID 3152921 in `.scratch/T074/authorized-expert-m8/r1/overlap-preflight.log`). Preserved consumed directory. T086 v2 uses distinct output/marker roots, also matches the new supervisor name, unchanged workload and health checks. Extended original manifest with both v2 scripts. Ran verify, then standalone `exec bash -p scripts/run_expert_m8_v2.sh --mount-check a9eb8d4c7a87a5ac0263423aa2554c935e0e40e665503534958c9ddc4444897d` and separately `--authorized-once` with same digest and `--attest-clean-entry` after T072 clean exit and checked idle state. Do not rerun. All four cases passed device, immediate holder and metadata, journal, log and artifact checks. [Sequence](../.scratch/T086/authorized-expert-m8/sequence.log); see sibling `r*/{paired-ns.csv,device.log,parsed-metrics.json}`.

Host µs, nearest rank over 200 alternating pairs per row count, after first use and 10 warmups; execution order 1,8,2,4. Each arm times five enqueues through one Finish, including M8 activation bridge, excluding host transfers.

|Active rows|M32 serial p50 / p95 / p99|M8 group8 p50 / p95 / p99|
|---:|---:|---:|
|1|517.495 / 522.655 / 529.255|191.331 / 195.372 / 227.622|
|2|517.436 / 523.765 / 538.805|191.241 / 195.592 / 224.853|
|4|516.895 / 522.015 / 557.586|190.832 / 195.572 / 226.442|
|8|516.805 / 526.035 / 544.806|190.982 / 213.452 / 247.563|

M8 faster in 800/800 paired trials, ~63% lower p50. Gate/up/hidden/output pre/post checks passed including exact BF16 parity on retained compact rows, padding and packed reference checks. Not reading discarded hidden rows 8–31 or validating every timed intermediate. Same T039 STQ-derived packed expert in both arms; not evidence of IQ1_M quality, routing overhead, end-to-end throughput or multiple simultaneous experts. M08 A01–A03 should use these resident numbers only as one component of service time.
