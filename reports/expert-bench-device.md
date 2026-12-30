# T039 — P150a resident full-expert benchmark

**All five cases passed**, Dec 25 2026 JST. [Authoritative sequence](../.scratch/expert-bench-launch/authorized-benchmark/sequence.log); each `r{1,2,4,8,32}/` alongside holds `device.log`, `parsed-metrics.json`, health and holder evidence. Target 0000:19:00.0 only, previously clean T038 execution under standing reservation. See [clean-entry reasoning](expert-smoke-device.md). No CUDA or second card.

Same optimized BFP2_B L0/E0 weights, synthetic activations, BF16 stage boundaries and 32 padded rows throughout. Host steady-clock interval covers gate, up, clamped SwiGLU and two down waves enqueued in order with **one Finish**. One initial dispatch (691–699 ms, may include JIT) and 10 warmups excluded. 200 samples per case, nearest ranks 100/190/198. No transfer, stage readback or validation in the timed loop. One series per size, no confidence interval. First and final validation metrics agreed at printed precision at all stages. No nonfinite or incorrect padded lanes. All device, holder, metadata, journal and log checks passed.

|Active rows for this expert|p50 µs|p95 µs|p99 µs|p50 / row µs|Final packed relative L2|
|---:|---:|---:|---:|---:|---:|
|1|517.872|547.252|668.612|517.872|0.001564|
|2|516.523|522.402|538.353|258.262|0.001977|
|4|516.233|523.523|532.283|129.058|0.002097|
|8|517.624|521.463|525.234|64.703|0.001882|
|32|516.404|522.724|533.274|16.138|0.001955|

**Interpretation:** fixed padded work gives nearly flat median latency. These are rows routed to one expert, not a serving batch. A uniform independent top-6-of-384 routing example at 8 requests gives `384*(1-(1-6/384)^8) = 45.46` expected distinct experts for 48 assignments, only 1.056 assignments per distinct expert in aggregate. Real routing could be much more concentrated. Under [T020's illustrative 145 slots per layer](layout-capacity.md), uniform routing gives `40*6*145/384 = 90.625` expected offloaded assignments at one token. Serializing them at this single expert's p50 costs about 46.9 ms before transfers. This scenario is neither measured model latency nor a bound: placement, overlap, concurrency and routing are unknown. Packed accuracy is separate from the large [STQ conversion loss](full-expert.md).

## Reproduction and evidence

`python3 -IBS scripts/seal_expert_bench.py` extends the frozen T038 seal, validates T037 binary and fixtures, and tested five synthetic logs and 45 negative cases. Seal creation is exclusive. Lead ran `exec bash -p scripts/run_expert_bench.sh MODE 2a6a496610f08831c055d569f25f559688642f8e92e10a5598befbab7eaa2927` in separate shells for `--verify-manifest-only`, `--mount-check`, then `--authorized-once` with additional `--attest-clean-entry` for this last mode only. Markers consumed; preserve the original evidence. See [timing contract](expert-bench.md). No retries.
