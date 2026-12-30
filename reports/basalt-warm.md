# T046 — resident STQ decode, desktop-active RTX 5090 only

Dec 25 2026, `bash scripts/run_basalt_warm.sh warm1`. Same pinned T042 stock pack and binary. One server, two independent Python implementation tasks (LRU, priority queue); 8192 context, one slot, 8192 MiB RAM reserve, 2304 MiB VRAM reserve, direct PLE, FP8 KV, default drafter (6, 32 experts), temperature/top-p 1/1, no reasoning or vision. Matches some but not all [reported conditions](https://www.reddit.com/r/LocalLLaMA/comments/1yrn3u7/deepseek_v41_1214_is_actually_useful_at_iq1_m/): different pack, prompts, context and host. Two light independent audits ran concurrently. No model operations by other workers. Peak service memory 74.9 GiB, cgroup swap 0, clean exit and postflight. No generated code executed or quality assessed.

|Request|Input|Cached|Completion|TTFT s|Generation s|Decode tok/s|Draft accepted|GPU expert hit|
|---|---:|---:|---:|---:|---:|---:|---:|---:|
|First|114|0|5120|9.52|185.24|27.6|3585/4336|57.5%|
|Second|112|0|5120|8.39|172.50|29.7|3786/4634|58.4%|

Both official finish rates agree with client completion tokens / (elapsed minus TTFT). The second is faster but differs in sampling, task and tokens per verification window (3.34 vs 3.84); not an isolated cache effect. The tier reports 43 GPU slots/layer including copies, 154 RAM slots, 8360 SSD homes, 1,985,570 lookups (file 5.9%) and 116,982 unbuffered expert refills. Neither is a physical SSD miss counter. The 79.2 GiB SSD warning is capacity accounting, not unique bytes read; see [slot audit](basalt-slot-audit.md).

## Within-request behavior

`python3 -IBS scripts/summarize_basalt_warm.py .scratch/T046/warm1.log` uses successive nearest server `/status` generated counts to 256-token targets (roughly 1 s samples) and the engine PID's process-wide read_bytes. Not SSE chunk counts. Aggregate consecutive groups of four intervals by total tokens and time:

|Approx output range|First tok/s|Second tok/s|First read MiB/token|Second read MiB/token|
|---|---:|---:|---:|---:|
|0–1k|25.32|27.41|91.71|88.11|
|1–2k|28.14|37.34|83.42|59.22|
|2–3k|29.09|26.11|87.64|90.33|
|3–4k|27.50|28.44|86.61|84.99|
|4–5k|28.66|31.59|86.60|83.43|

Fastest sampled interval: second 1266–1539, 43.64 tok/s, 51.61 MiB read/token. Not sustained. Process reads include all sources; observed inverse association does not identify a single cause. Neither a large persistent late speedup nor collapse of storage demand emerged. Avoid attributing the gap to OS cache depletion: successful direct reads bypass page cache.

[Telemetry](../.scratch/T046/warm1.log), [intervals](../.scratch/T046/warm1.csv), [engine](../.scratch/T046/warm1/.cache/basalt/74ccb124f701d5a7/engine.log), [client artifacts](../.scratch/T046/warm1/).
