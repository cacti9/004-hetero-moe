# T044/T045 — single-stream 5090 Basalt decode, Dec 25 2026

All eight fresh servers ran one greedy Python cache implementation request apiece. 800 completion tokens each, no reasoning, no prompt reuse, no continuation pass; 6,400 total. See [T042](basalt-control.md) for stock pack/build. Same desktop-active GPU only, no P150a/4060 Ti. One slot, 8192 context, direct PLE, FP8 KV, prompt cache at stock setting, suffix drafts off, DSpark 32 experts/stage when enabled; default **window** 6. Fresh service per arm, not guaranteed cold OS or SSD caches. All exited 0, no cgroup swap. Output files were saved, not executed or scored. All response hashes differ, so routing, token distribution and draft acceptance can vary even at temperature zero. These are single observations, not statistically ranked optima.

`bash scripts/run_basalt_decode.sh plain spec3 default` (T044; RAM reserve 12288 MiB, VRAM 4096 MiB, auto 15 CPU workers), then `default-15 default-8 plain-15 spec3-15 spec3-15-long` (T045; reserves 6144/2304 MiB, explicit worker count in suffix). Only the last adds 160 synthetic cache operations as context, increasing the prompt from 105 to 3015 tokens. Reproduction needs new output names, same-device preflight and appropriate boot/health review. Artifacts under [.scratch/T044](../.scratch/T044): `<arm>.log` telemetry, `<arm>/{server.log,decode.jsonl,response.txt,.cache/basalt/*/engine.log}`. Scripts: [runner](../scripts/basalt_decode.py), [prompt](../probes/basalt_client/long_code.py).

|Arm|Decode tok/s|TTFT s|Total s|Accepted/drafted|GPU slots/layer incl copies|RAM/layer|File lookup %|Unbuffered expert reads|
|---|---:|---:|---:|---:|---:|---:|---:|---:|
|plain|21.0|9.11|47.21|0/0|45|142|5.1|9698|
|spec3|22.3|9.61|45.43|460/521|37|143|6.9|11360|
|default|22.5|10.05|45.53|545/647|37|140|7.8|12124|
|default-15|24.9|8.36|40.45|461/526|43|158|5.9|9418|
|default-8|23.4|8.69|42.93|506/568|43|162|5.9|9144|
|plain-15|23.6|7.88|41.79|0/0|51|164|3.9|7509|
|spec3-15|26.0|7.98|38.74|474/538|43|166|5.5|9013|
|spec3-15-long|28.4|17.36|45.49|506/567|43|166|5.3|8276|

Decode = server SSE predicted_per_second, consistent with client 800/(end-to-end minus TTFT) to rounding; engine log including first-token overhead gives 25.9 vs 26.0 for spec3-15. TTFT includes prefill, not model startup. Best short run was 20.65 completion tok/s including prefill. Long prompt improved measured generation but not total latency. No test at 262K. Sampled minimum available RAM/VRAM across tuned request phases: 12681/2916 MiB. Default window with 8 workers was slower in this sample but used less CPU. The 2.40 GiB DSpark allocation cost eight GPU slots/layer in both reserve settings. More residency coincided with fewer file reads and faster decode; no isolated attribution to I/O or CPU. The short spec3-15 run had 9013 file reads over 800 completion tokens; measure a warmed steady-state interval before extrapolating the effect of offload.
