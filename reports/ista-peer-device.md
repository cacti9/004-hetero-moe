# T055 — matched desktop-active Basalt ISTA controls

Dec 25, T053 stock binary for both arms, T050 IQ1_M, one slot, 8192 context, FP8 KV, direct PLE, 8192/2304 MiB RAM/main reserves. Default DSpark (six-token window). Same two warm_code.py coding prompts per fresh server, zero cached prompt tokens. `bash scripts/run_basalt_warm.sh solo1` then `peer1`, with managed qwen-asr.service paused during both; desktop active. Peer mode auto shares 0.88/0.12, 600 MiB peer reserve, no vision. Evidence `.scratch/T055/{solo1,peer1}.log` and respective first/second.jsonl, .cache/basalt/*/engine.log.

|Arm|Prompt tokens|Output tokens|Decode tok/s|TTFT s|Wall s|
|---|---:|---:|---:|---:|---:|
|5090|114|5120|59.7|4.42|90.21|
|5090|112|5120|60.4|4.06|88.85|
|+4060 Ti 8 GiB|114|5120|77.2|3.50|69.85|
|+4060 Ti 8 GiB|112|5120|76.2|2.11|69.32|

10,240 tokens divided by summed server decode seconds (170.5817 vs 133.5607) gives 60.03 vs 76.67 tok/s, +27.7%. CPU-classified lookups fell 34.9→28.2%, file subset 1.8→1.0% of total; peer handled 18.6% with 23 homes/layer (920). RAM slots changed 217→220. Peak service memory 74.5/76.5 GiB, swap zero. Both servers exited 0. After restoration ASR active, socket present, PID 2910411 on 4060 Ti using 4604 MiB. No concurrent ASR performance claim.

Two sampled responses each, fixed arm order, changing expert heat, draft acceptance and placement. Not a controlled attribution to one kernel, a long-prompt or concurrency result, or a quality test.
