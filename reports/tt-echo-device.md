# T040 — isolated locked host ↔ P150a DRAM, 2026-12-25

**PASS 12:55:24 JST**, reserved 0000:19:00.0, one physical workload. [Sequence](../.scratch/tt-echo/rev2/authorized-echo/sequence.log), [raw ns](../.scratch/tt-echo/rev2/authorized-echo/sweep/device.log), [parsed](../.scratch/tt-echo/rev2/authorized-echo/sweep/parsed-metrics.json). No CUDA context, second TT card, or expert computation. Read-only holder inspection showed the RTX 5090 minor 0 in use by desktop processes including Niri and Xwayland. No interruption or relaxation of CUDA checks. Root AER counters remain unavailable.

The [probe](../probes/tt_echo/echo.cpp) uses separate 1,310,720-byte anonymous `mlock` buffers (not CUDA registration), 2,048-byte interleaved TT DRAM pages and blocking mesh queue write then read. Per trial: generate a changing deterministic pattern, poison receive buffer, measure both calls with host steady clock, check every returned byte. 10 warmups + 200 samples per size, all 1,470 correct. No app-level CPU copies inside clock interval; TT runtime overhead and internal staging are included. No kernel work or routing metadata. Rows denote 10,240-byte payloads per direction. Nearest ranks 100/190/198 from paired write+read durations; individual medians need not sum to total median.

|Rows|Write p50 µs|Read p50 µs|RT p50 µs|RT p95 µs|RT p99 µs|
|---:|---:|---:|---:|---:|---:|
|1|15.830|16.660|32.730|39.381|55.191|
|2|18.060|18.330|36.530|40.741|70.421|
|4|24.840|25.220|50.511|55.421|90.372|
|6|31.521|31.030|62.691|75.971|111.682|
|8|38.811|38.021|77.012|80.991|92.271|
|32|126.052|112.712|238.465|255.805|275.365|
|128|424.668|403.597|829.115|853.335|874.855|

One compact row is 6.32% of [T039](expert-bench-device.md) r1 compute p50; the current resident expert instead has 32-row physical input and output buffers, whose byte volume corresponds to the 238.465 µs case (46.05%). A compact path must handle padding/layout and output selection without transferring full tiles. Neither comparison is a measured end-to-end latency. At 128 rows the aggregate sequential payload rate is ~3.16 GB/s, not a simultaneous duplex or dual-card result.

## Reproduction and guards

`probes/tt_echo/build.py` compiled offline and physical variants in a private-dev, read-only-root Bubblewrap sandbox, with writable `.scratch/tt-echo` and lab-backed `/tmp`. Offline memcopy mock and dropped-transfer negative passed; `probes/tt_echo/seal.py` checked parser/negative cases and pinned T038 dependencies. First launcher refused before device open: 7,256 kernel rows vs 7,257 kernel entries in index. The exact additional cursor matched a UFW firewall event. Preserved original failure. Rev2 `scripts/tt_echo_health.py` brackets the index with kernel captures, checks append-only prefix and exact final index equality and classifies the complete final stream. Archived replay matched the one-record extension and rejected truncated, extra and gapped data. No errors filtered.

Rev2 seal extends the original with the prior manifest, `scripts/run_tt_echo_v2.sh`, `scripts/tt_echo_health.py` and `scripts/tt_echo_launch_v2.py`. Lead ran `exec bash -p scripts/run_tt_echo_v2.sh MODE 2bb5a745a37a97bd18ca149e7e175d0ec3812c1cdc96025dc3c43f832aeca7c0` first with `--mount-check`, then `--authorized-once` plus `--attest-clean-entry` under continued reservation after clean T039. No compute kernel. Exit, immediate holders, metadata, journal and log all passed. Both marker directories consumed.
