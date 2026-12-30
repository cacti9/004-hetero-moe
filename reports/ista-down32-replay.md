# T258 · Native K32 down replay

**All 72 six-expert sums moved closer to decoded-IQ FP32.** For the 307 CPU-owned slots, stock T003 native IQ1_S gate/up and down reproduced every captured output numerically (max relative L2 0). Replacing only the CPU down operation with [T254](ista-down32.md) matched independent decoded-weight K32 down on the same native hidden inputs within **6.321×10⁻⁷** max relative L2. Both passed the frozen 10⁻⁵ per-slot limits.

|Relative L2 vs all-FP32 activation reference|Stock median / p95 (%)|K32 median / p95 (%)|
|---|---:|---:|
|307 CPU-owned slots|1.8993 / 2.3732|1.1439 / 1.3675|
|72 mixed sums|1.5980 / 2.0408|1.0207 / 1.2395|

[Native wrapper](../probes/ista_down32_replay/native.cpp) calls pinned T003 CPU code for one row. [Reader](../probes/ista_down32_replay/replay.py) uses the T096 metadata gates and all 214 required expert slices. It holds 125 GPU-owned outputs at their **actual** [T097](ista-capture-device.md) captured values, unlike [T253](ista-down-scale.md)'s host GPU approximations. Same six-term ordered FP32 sum, same routing weights, no shared expert. Reference uses the same IQ1_S weights decoded to FP32 and unquantized activations. Treatment vs stock sum perturbation is 1.4128% median. This validates packed arithmetic on one correlated trajectory with failed greedy capture parity. It does not establish CPU pool integration, speed, global error reduction or model quality.

`bash probes/ista_down32_replay/offline.sh down32.hpp` passed; CPU only, no engine launch. [Sources manifest](../.scratch/T258/sources.sha256) SHA-256 `44690fe26c8a03d979b7387d2c55d2e6d55aa1dbec100578d9a466b3107e5e16`; [aggregate](../.scratch/T258/aggregate.json) `77eb2d1c5332db9a93045981a6003e157d55bae85ce89f97df564f825d71fa66`.
