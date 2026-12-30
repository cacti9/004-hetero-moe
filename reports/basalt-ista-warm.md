# T049–T050 — stock Basalt ISTA IQ1_M vs STQ, 5090 only

2026-12-25. `python3 -IB scripts/check_ista.py` verified metadata and layout section digests, mixed IQ1_M geometry across 40 layers, IQ4_NL Engram and names/sizes of all eight declared sources against [T048](ista-plan.md). Embedded BF16 projector and Q8_0 DSpark section hashes match published upstream digests. The downloaded [Biomanticus pack](https://huggingface.co/Biomanticus/DeepSeek-V4.1-Flash-1214-GSQ-RCO-IQ1_M-Basalt/tree/ed00b24c5d3ceae144c645eabb262fb964266a49) passed full SHA-256 `8b7aef957db85df14a46eda3703c6d3d996c48ecf016897adbf22715f6a7afae` (241049124689 B, `scripts/fetch_ista.py`). Header, meta and layout matched the range samples at launch. No independent reconstruction of the original GGUFs.

`bash scripts/run_basalt_warm.sh ista1` reused [T046](basalt-warm.md) server and client settings: Basalt b9761d8 on desktop-active RTX 5090, one resident server, one slot, 8192 context, FP8 KV, 8192/2304 MiB RAM/VRAM reserves, direct PLE, DSpark window 6 and 32 experts per stage, vision/thinking off, temperature and top-p 1. No second GPU or TT. Both request JSON payloads verified equal to their STQ counterparts. Two independent tasks, 5120 tokens each, zero prompt cache reuse. No claim that sampled outputs were identical or equally correct. Peak cgroup memory 70.4 GiB, no swap, clean exit and postflight.

|Coding request|STQ decode tok/s|ISTA decode tok/s|STQ TTFT s|ISTA TTFT s|ISTA total s|
|---|---:|---:|---:|---:|---:|
|Weighted LRU|27.6|57.9|9.52|4.66|93.04|
|Priority queue|29.7|62.2|8.39|3.75|86.12|

Pooled ISTA 10240/(88.3849+82.3688) = 59.97 decode tok/s, or 57.15 including prompts and excluding server startup. STQ 28.62 decode tok/s. This reproduces the scale of the Reddit 5090-only code result, not an exact replication of that user's workload, context, or hardware.

|Tier metric|STQ|ISTA|
|---|---:|---:|
|RAM experts/layer|154|213|
|GPU primary + copy slots/layer|21 + 22|31 + 25|
|SSD homes|8360|5600|
|VRAM lookup share|57.9%|65.6%|
|File-classified lookups|5.9%|1.9%|
|Queued expert refills|116982|37303|
|Process read MiB/token, sampled first / second|87.2 / 81.0|26.6 / 24.1|

`python3 -IBS scripts/summarize_basalt_warm.py .scratch/T050/ista1.log` samples `/status` counts with process I/O between earliest and latest observed positive generation counts. Reads include all sources, not just expert payloads. See [counter definitions](basalt-slot-audit.md). Residency and read demand changed substantially; decoder kernels, pack components and generated sequences also changed. This does not isolate causal contributions. Prefer ISTA as the performance control; retain STQ for earlier fidelity comparisons.

[Download](../.scratch/T050/download.log) · [Telemetry](../.scratch/T050/ista1.log) · [Intervals](../.scratch/T050/ista1.csv) · [Server, raw requests, outputs and engine logs](../.scratch/T050/ista1/)
