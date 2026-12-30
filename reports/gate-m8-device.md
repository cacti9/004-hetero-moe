# T062 — P150a M8 vs M32 physical gate

T061 seal `91bba5a66414267487f1671c9619ee774264a7051fa6cc4a5b87568f851df8f4`, single 0000:19:00.0 at 800 MHz, same T022 gate weights, T059 paired timing (10 warmups and 200 samples per arm, counterbalanced enqueue through Finish, resident buffers). User granted standing use of 19 and 49 until revoked. No 49 workload. Mount passed. **Supervisor exited 1**: 7 cases passed every gate, the last had a journal coverage timeout. No retry.

All four K32 one-core checks preceded the four K5120 72-core checks. All eight returned device exit 0 with successful log, raw artifacts/JIT, immediate holder and metadata gates. Before/after paired active outputs agree exactly numerically, padding zero. Long-gate p50/p95/p99 µs:

|Rows|M32|M8|p50 reduction|
|---|---|---|---:|
|1|187.972 / 192.122 / 209.572|162.961 / 166.642 / 178.081|13.3%|
|2|187.402 / 192.512 / 196.672|162.841 / 168.172 / 182.591|13.1%|
|4|188.182 / 206.372 / 228.832|163.662 / 170.782 / 193.802|13.0%|
|8*|188.471 / 192.362 / 204.902|163.631 / 168.812 / 186.091|13.2%|

*Final K5120/r8 postflight: no natural journal coverage within 30 s of exit marker 104828111573 µs. Separate read-only T061 `sample` against that case's preflight and exit marker passed later with 0 blockers and 0 nonzero exposed AER counters (33 optional unavailable). Not an on-time pass. Evidence `.scratch/T061/authorized-gate-m8/{sequence.log,*/device.log,*/jit-audit.json}` and `.scratch/T061/retrospective-r8/summary.json`.

This is one projection, not full expert or model decode. The 65% modeled traffic drop delivered only ~13% lower median latency. Next isolate read barrier overhead while retaining M8, same weights and compute; do not infer bandwidth or multiply by three.
