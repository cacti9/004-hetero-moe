# T070 — 5090 desktop-active T067 live comparison: trace rejected

`scripts/run_basalt_trace.sh`, `scripts/basalt_trace.py`. Approved desktop-active 5090 only, ASR left running on 4060 Ti. No further NVIDIA DRM warning, NVRM Xid, endpoint AER or competing compute detected. T035 transfer function under the desktop benchmark controls (not the T035 exclusive diagnostic) verified deterministic 4,096 and 1,310,720 byte pinned-host transfers, UUID/BDF, and clean context teardown within 30s. This does not diagnose the prior display timeout.

T067 SHA-256 cfa2e59ac2a54d79aa328920033d477e3f9a6b7328ca74e5e662866cac88d714, one slot, same T050 ISTA and two independent sampled coding prompts per process, no cache reuse. All four streams produced 5120 tokens. Both servers exited 0, 73 GiB peak each, no swap, postflight passed. `.scratch/T070/{health,off,on}.log` and arm directories. `passed` files refer to runner checks, **not** trace validity.

|Trace|Request|Decode tok/s|Windows|Draft accepted / proposed|TTFT s|
|---|---|---:|---:|---:|---:|
|Off|1|58.7|1550|3569 / 4480|4.346|
|Off|2|56.7|1816|3304 / 4274|3.332|
|On|1|66.0|1258|3868 / 4617|4.284|
|On|2|63.7|1475|3644 / 4388|3.451|

Different window counts, sampled trajectories and acceptance preclude attributing the timing change to tracing. Strict decoder exited 1: 6,440 rejected events. The 26,337,320 B file implies 102,880 256-byte records plus 40 B framing, vs 2,733 × 40 = 109,320 expected. The 6,440 difference equals 161 windows' worth; not evidence that any particular geometry caused rejection. No tier or stall estimates accepted; T071 investigates offline. Original private file preserved.
