# T042 — stock Basalt control, desktop-active RTX 5090

2026-12-25 14:12–14:25 UTC+9. Downloaded 300,093,740,257 bytes and validated SHA-256 `62ba6501ffaea903b00b5cd0ff85d67a793856a969cc2423c51b8d9518f57e75` at [download exit](../.scratch/T042/download.log). `scripts/wait_basalt_download.py` used a pidfd to resume at download exit without taking the benchmark lock. [Stock build](basalt-build.md) and frozen uv dependencies, pinned 1214 STQ 1.750 v2. [Runner](../scripts/basalt_control.py) via the user service `basalt-t042-control` (82 GiB cap, no cgroup swap) after downloader lock release. CPU/RAM/NVMe tiers enabled, no TT/peer or vision. GPU 0 UUID and no competing compute verified, desktop graphics allowed. Endpoint AER totals zero; upstream AER counters unavailable. Not a CUDA transfer diagnostic.

One fixed 8-slot server, 8192 context per slot, FP8 KV, direct PLE, spec and suffix drafts off, prompt cache disabled, RAM/VRAM reserves 12288/4096 MiB. One 16-token warmup, then three groups per width, 64 generated tokens/request. [Client](basalt-client.md) validated all 45 SSE streams, 2,880 completion tokens, 0 cached tokens. Server exit 0, postflight no compute holder. This verifies protocol and lengths, not coding correctness.

|Concurrent requests|Median first text s|Median first answer s|Median end-to-end s|Median server prompt tok/s|Median server generation tok/s|Pooled end-to-end completion tok/s|
|---:|---:|---:|---:|---:|---:|---:|
|1|8.106|17.324|18.567|13.20|21.60|3.135|
|2|11.984|30.305|32.115|14.60|7.60|3.644|
|4|28.088|59.029|60.965|15.20|2.20|3.955|
|8|54.255|112.292|115.389|15.45|1.15|4.272|

Per-stream medians from `ttft_s` (reasoning counts), `(first_content_ns-start_ns)/1e9`, `e2e_s`, and reported `server_timings.prompt_per_second` and `predicted_per_second`. Last column = total completion usage including reasoning / sum of group makespans, not steady-state decode. Requests differ; client concurrency does not prove batch occupancy. Every stream reported `reasoning_wrap_up=budget`. Excluding warmup there were 90 prefill chunks for 45 requests: thinking followed by a continuation with prompt re-read. Server generation rates omit prompt time and can include waits behind other requests. Do not use live status bursts as throughput.

## Placement and bottleneck

Engine reports 141/384 RAM experts per layer (53.4 GiB), 22 primary GPU slots plus 22 copies, 8,840 experts planned on SSD. The 83.7 GiB warning is an allocation estimate, not a byte counter. Final tier report including warmup: 381,639 lookups, 57.5% VRAM, 42.5% CPU, file 3.6%, second card 0%. During measured sweep sampled peak engine RSS 57.38 GiB, minimum host available 18,894 MiB, minimum GPU free 4,656 MiB. Engine process read_bytes delta between first and last control samples ≈2,157 GiB; includes all engine I/O, not specifically experts. Excluding the warmup, prefill logs sum to 656.441 s FFN, 1.973 s attention, 0 ms reported Engram and 0.382 s other. These are engine stage counters, not a pure disk-time attribution. Compare a single-pass no-thinking control before drawing conclusions about decode benefit.

Evidence: [streams and groups](../.scratch/T042/control-01/control.jsonl), [server](../.scratch/T042/control-01/server.log), [engine](../.scratch/T042/control-01/.cache/basalt/74ccb124f701d5a7/engine.log), [telemetry](../.scratch/T042/control.log).
