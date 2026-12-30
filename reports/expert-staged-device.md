# T091 — host-staged M8 on P150a 19:00.0

[Protocol](expert-staged-launch.md). After T086 clean close and fresh checks, ran `exec bash -p scripts/run_expert_staged.sh --mount-check 1b499d2a4f3e70497ab55c51efe15fe275c97f40165124062883cc8afbf5f58b` then separately `--authorized-once` with same digest and `--attest-clean-entry`. Consumed, no rerun. All four [sequence gates](../.scratch/T087/authorized-expert-staged/sequence.log) passed, including scatter, stage checks, artifacts, holders and postflight. See sibling `r*/device.log` and `r*/paired-ns.csv`. Host µs after first use and ten warmups, 200 alternating pairs per case. 800 MHz, 1/8/2/4 order.

|Rows|Resident p50|Staged p50 / p95 / p99|Difference of medians|
|---:|---:|---:|---:|
|1|190.852|271.583 / 279.232 / 308.483|80.731|
|2|191.232|274.003 / 284.653 / 315.723|82.771|
|4|191.452|277.153 / 286.153 / 293.403|85.701|
|8|191.732|288.373 / 302.183 / 343.514|96.641|

One ready host FP32 group through BF16 gather/pack, 81,920 B padded write, five resident workloads, blocking same-size read, unweighted FP32 scatter. R1 is 1.2% above T088's 268.343 µs proxy. Staging including software is ~30% of r1 median by difference; not isolated PCIe time. Host buffers ordinary, fixed BF16-derived FP32 data, STQ-derived weights, no CUDA mapping, routing, joins, queue competition or second card. Not Basalt end-to-end.

`python3 -IBS scripts/ista_service_budget.py --staged-range` → `.scratch/T091/sensitivity.json`; prior T088 scenario reproduced exactly. Replacing the fixed charge with smallest and largest measured medians gives A01 complete refill-145 1.677–1.781 s serialized for 6,176 expert groups on held-out request 2, A02 cold-130 exclusive 9.033–9.592 s for 33,261 groups. Charging the slowest measured p95 on every group gives 1.866 s and 10.051 s respectively, not a bound. In that sensitivity 5,124/5,302 fully covered positive waits exceeded or equaled local A01 demand. No implied saved time: T089 shows later read and promotion behavior can change, and actual placement, quality and integration remain untested.
