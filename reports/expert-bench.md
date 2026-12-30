# Resident full-expert benchmark (T037)

Offline implementation only; **no physical timing or performance claim**. No launcher or device discovery was run. Both executable variants were built and mock-tested in a device-free, network-unshared sandbox.

`probes/expert_bench/bench.cpp` reuses the T031 host's frozen factory, fixture and kernel pinning, core-dump/environment/descriptor/grid guards, comparison routines, and `run_session` cleanup. It accepts the T031 row counts 1, 2, 4, 8 and 32 and the approved 11x10 grid. The physical binary retains the explicit `--physical-authorized` and reserved-device checks; the offline binary refuses physical execution. The lead controls any future physical campaign.

The physical path uploads input and all three weights once using blocking writes. It measures the actual first dispatch as host `steady_clock` elapsed time covering exactly five asynchronous workload enqueues followed by one `Finish`; first dispatch may include first-use compilation/setup. Outside timing it reads back and validates gate, up, hidden, and final output (the final output covers both down-projection waves). Then it performs 10 untabulated warmups and 200 measured dispatches, each with the same enqueue-to-Finish boundary, followed by another complete validation. Only after successful validation does it print the first time and p50/p95/p99 in nanoseconds. Percentiles use nearest rank, indices 100/190/198 (one-based). This is synchronized host wall latency, not device kernel duration; no transfers, comparison, reporting, or session cleanup are included. First-dispatch validation precedes the warmup and sample series, but necessarily follows the timed first dispatch.

## Verification

- `.scratch/expert-bench/build.log`: both offline and physical-gated binaries compiled and linked with the pinned T025 toolchain and T031 input/kernel hashes. No physical binary was executed.
- `.scratch/expert-bench/self-test.log`: inherited T031 layout, comparison negatives and lifecycle fault-injection self-tests passed.
- `.scratch/expert-bench/mock.log`: device-free mock verifies exact clock/enqueue/Finish ordering for all 211 dispatches, pre-series and post-series validations, nearest-rank percentiles on varying durations, and failures in upload, each of five enqueues, Finish, validation, reporting and drain. It checks drain-before-release and retention until close on drain failure. T031 self-tests additionally exercise the inherited lifecycle paths.
- `.scratch/expert-bench/refusal.log`: offline executable rejects physical mode without discovery.

The mock does not establish real queue semantics, hardware numerical accuracy, or timing. First-use effects, live placement, error handling in the SDK and actual teardown remain unverified on hardware. The physical-gated build uses the existing pinned SDK build configuration, including its inherited compile flags.

Rebuild and test from the repository root, with only the benchmark scratch directory writable:

```sh
out="$PWD/.scratch/expert-bench"
mkdir -p "$out/tmp"
bwrap --die-with-parent --unshare-net --ro-bind / / --dev /dev --proc /proc \
  --bind "$out" "$out" --chdir "$PWD" --setenv HOME "$out" \
  --setenv TMPDIR "$out/tmp" --setenv XDG_CACHE_HOME "$out" \
  --setenv PYTHONDONTWRITEBYTECODE 1 -- /bin/sh -ec '
    python3 probes/expert_bench/build.py > .scratch/expert-bench/build.log 2>&1
    g++ -std=c++20 -Wall -Wextra -Werror probes/expert_bench/test.cpp -o .scratch/expert-bench/mock-test
    .scratch/expert-bench/mock-test > .scratch/expert-bench/mock.log 2>&1
    .scratch/expert-bench/expert_bench_offline --self-test > .scratch/expert-bench/self-test.log 2>&1'
```
