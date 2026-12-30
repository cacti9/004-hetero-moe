# Campaign T028 — resident P150a gate latency, 2026-12-25

PASS: `0000:19:00.0`, 72 workers, 5120×2304 gate, 32 padded rows. Rev2 `run_gate_bench.sh` invoked directly via `exec bash -p .scratch/gate-launch/rev2/run_gate_bench.sh` with `--mount-check` then `--authorized-once`, each with seal `ad17de4532c25e0c4aa234bb1b1ecd5fdaa37550c72f0c005ad35c0ba2c75fd2`. All five invocations passed packed-oracle pre/post comparisons, exit, close, holder and journal checks. See [sequence](../.scratch/gate-launch/rev2/authorized-benchmark/sequence.log) and sibling `r{1,2,4,8,32}/device.log`.

Synchronized host enqueue through Finish, µs, nearest rank over 200 samples after initial dispatch and 10 warmups per stage. BF16 control first, then BFP2_B. Resident inputs and weights. No upload, JIT or readback in samples.

|Active|BF16 p50|p95|p99|BFP2_B p50|p95|p99|BFP2_B p50 / active row|
|---:|---:|---:|---:|---:|---:|---:|---:|
|1|250.314|260.064|278.804|187.323|191.673|202.693|187.323|
|2|251.074|257.414|278.894|188.003|193.703|211.603|94.002|
|4|252.614|263.675|277.495|187.993|192.293|231.353|46.998|
|8|251.844|260.134|281.295|187.633|195.493|210.203|23.454|
|32|252.254|261.765|270.694|187.773|196.263|205.073|5.868|

BFP2_B reduced median latency by about 25%. Per-active-row division is amortized cost when rows hit this same expert, not per-request latency. Same padded work throughout. This does not measure routing occupancy, full expert latency, transfer costs, STQ fidelity or model tokens/s. CUDA echo remains on hold pending separate NVIDIA triage.
