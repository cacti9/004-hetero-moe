# T051 — 5090-only ISTA concurrent coding

`bash scripts/run_basalt_warm.sh batch1`, Dec 25 2026. T050 stock settings except eight slots, 512 tokens each and independent case-tagged prompts from `probes/basalt_client/concurrent_code.py`. Two ordered sweeps on one resident server; no prompt reuse, no reasoning. All 30 streams validated for 15,360 completion tokens; no output correctness claims.

|Clients|Median first text s|Median end-to-end s|Aggregate completion tok/s including prefill|
|---:|---:|---:|---:|
|1|3.52|15.43|33.18|
|2|3.30|19.06|52.98|
|4|6.70|31.00|62.75|
|8|12.53|55.84|66.20|

Pooled completion usage divided by sum of group makespans. These are simultaneous client counts, not measured MoE row occupancy. Four to eight clients gained only 5.5% throughput and increased median latency 80%. Two rounds only; order, cache heat and request mix can affect these numbers. Not comparable to T050 decode-only 5120-token rates.

Peak service memory 75.7 GiB, swap 0; sampled free VRAM minimum 2784 MiB, available RAM minimum 15229 MiB; RAM 213 experts/layer; 2.0% file-classified lookups. Server exit 0 and postflight passed. [Telemetry](../.scratch/T051/batch1.log), [requests](../.scratch/T051/batch1/sweep.jsonl), [server](../.scratch/T051/batch1/server.log).
