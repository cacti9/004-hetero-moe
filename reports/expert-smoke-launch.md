# C007 T036 — sealed T031 full-expert r1 launcher

**Offline ready, not authorized or run.** This is one active-row=1 invocation of the existing T031 physical ELF (`9be8c0755413ce4ace8ec5e03f078c62a81fc89ed7c8f871ceb7cd3502f979c0`), grid `11x10`, against T030's selected packed oracle. It is not a latency benchmark, a tolerance qualification, or authorization for any other row, device, workload, or recovery action. The lead owns reservation, approvals and execution. No live target probe, accelerator access, mount attempt, rebuild, install, or prior-artifact edit was performed here.

## Seal and direct invocations

**Manifest SHA-256: `4536569cd6c11db2c072b573731dbf21fca323a623d82eda3ab1fff0df9bb51b`** — [15,284-entry manifest](../.scratch/expert-smoke/launch.sha256), [build evidence](../.scratch/expert-smoke/seal-build.log), [actual offline verify](../.scratch/expert-smoke/seal-verify.log). The seal pins the launcher and its helpers, the exact T031 ELF and source/kernels/pins, T030 manifest plus only the three weights and r1 input/four packed BF16 references, T028 recovery data and health modules, prior gate SDK/host pins, and additional SDK JIT/compiler inputs, host utilities, system Python and x86-64 ELF dependencies (including `libcrypto.so.4`). The [file-only generator](../scripts/generate_expert_smoke_seal.py) uses static ELF inspection; it does not start the physical ELF or the runtime loader. The launcher checks both SDK Git commits and the absence of a global loader preload. This is a content seal for this frozen host, not a snapshot of the whole OS or permissions; keep the host, SDK, inputs and scripts frozen through postflight. Boot, PCI topology, journal, locks, holders, clock and link state are checked independently at run time.

From the lab root, invoke **one command per shell**. Do not put it in a pipeline, command substitution, background wrapper, or long-lived parent `bash -c` whose argv embeds the physical invocation. `exec` replaces the matching parent; no exemptions were added to the overlap gate. Read logs in a separate command.

Offline verification (no `/dev`, mount, session, or journal checks):

```sh
exec /usr/bin/bash -p scripts/run_expert_smoke.sh --verify-manifest-only 4536569cd6c11db2c072b573731dbf21fca323a623d82eda3ab1fff0df9bb51b
```

**Only after the lead obtains fresh mount-only authorization for this digest:**

```sh
exec /usr/bin/bash -p scripts/run_expert_smoke.sh --mount-check 4536569cd6c11db2c072b573731dbf21fca323a623d82eda3ab1fff0df9bb51b
```

**Only after that mount check passes and the lead obtains separate approval for this one r1 smoke:**

```sh
exec /usr/bin/bash -p scripts/run_expert_smoke.sh --authorized-once 4536569cd6c11db2c072b573731dbf21fca323a623d82eda3ab1fff0df9bb51b --attest-clean-entry
```

The attestation is not an automatic hardware inference or a privilege boundary. The lead must document the exclusive reservation and a clean firmware/worker entry, or a demonstrably compatible completed history leaving the first FP32 DST half clear on **all 110 workers**, including cores 72–109 that skip the first three expert stages. Idle holders, a mount pass, and a quiet journal do not prove the DST invariant. Do not proceed from an unknown, aborted or incompatible history. Keep the reservation until postflight completes. See [T034 DST analysis](expert-dst.md) and the [T031 contract](expert-host.md). The launcher never resets, repairs, redispatches or reuses interrupted work.

## Gates and evidence

- [`scripts/run_expert_smoke.sh`](../scripts/run_expert_smoke.sh) adapts the successful [gate rev2 launcher](../.scratch/gate-launch/rev2/run_gate_bench.sh). T026/T028 resolve the `blackhole-8FB73AF33254E512` by-id hop to the exact `0000:19:00.0` BDF, matching sysfs/character-device identity and pinned recovery boot/locks. The launcher additionally requires physical index `1` and 800 MHz. It captures KMD PIDs, `fuser`, `lslocks`, the overlap roster and session list before launch; checks overlap again after the full health sample; and rechecks the snapshot at launch. Any unexpected result from a required check is a refusal. The mount-only pass file records this digest and the exact snapshot; the smoke cannot use the old gate marker.
- Fresh per-phase sandbox: clear environment, unshared network, read-only root/SDK/fixture/kernel/ELF, no CUDA or second TT node, only `/dev/tenstorrent/1`, same four writable host UMD lock inodes inside read-only `/dev/shm`, run-backed writable `/tmp` and cache/home, core limits zero. [`scripts/check_expert_smoke_mount.sh`](../scripts/check_expert_smoke_mount.sh) validates effective mount flags, bound node/lock identity, temp-file behavior and exact in-namespace ELF argv before `exec`. Mount-only never invokes the ELF. The smoke is one invocation, TERM at **115 s**, KILL after **5 s**. The fresh `authorized-smoke` directory atomically consumes that attempt, including preflight or teardown failures after its creation; no retry loop. Never delete or reuse either attempt directory to work around a refusal.
- On bounded command exit, immediately take the monotonic marker and collect all three holder channels even on command/clock failure; separately compare immediate link/identity/AER metadata. Log validation and passive journal postflight do not depend on a successful process exit or other postflight results. If the exit marker is valid, the sealed T028 implementation requires natural journal records to cover exit within **30 s of exit**, then completes full unchanged/append-only preflight/wait stream and health review within **45 s of exit**. It verifies the recovery prefixes, 900 s recorded quiet, ≤60 s freshness, independent stream agreement, no new faults/loss/identity changes and zero exposed AER counters. No journal marker injection or flush. An unavailable marker, coverage deadline miss, nonzero exit or any gate failure means no PASS.
- [`scripts/expert_smoke_launch.py`](../scripts/expert_smoke_launch.py) validates actual T031 strings, not gate benchmark timing lines. In order: shared-lock proofs, `/tmp` proof, mount proof, host core guard, reserved discovery, sole UMD logical `0` → physical `1`, DRAM programmable cores disabled, fresh descriptor path under this run's `tmp` with BDF/index, 110-worker grid/two down waves, five workload builds/enqueues, four packed readbacks, queue drain, explicit mesh close `1`, wrapper release, gate/up/hidden/output metrics and aggregate `rows=1` pass, then UMD close and destructor. It rejects duplicate, missing or out-of-order milestones, unrecognized warning/error lines and malformed or out-of-bounds metrics. The permitted diagnostics are narrowly derived from the saved gate runtime envelope. A conservative rejection on unexpected physical log output is possible; preserve the evidence for review, do not retry.

| Stage | Global and worst-row relative L2 max | Minimum row cosine | Active max absolute error |
|---|---:|---:|---:|
| Gate, up | 0.010 | 0.9999 | 0.125 |
| Hidden | 0.030 | 0.9990 | 0.50 |
| Output | 0.040 | 0.9990 | 0.25 |

Every stage must print `nonfinite=0`, `nonzero_padding=0`, and `pass=1`; at r1 both relative L2 measures must agree. These are T031 exploratory thresholds, not qualified hardware limits. After a future run, look at `.scratch/expert-smoke/mount-approved-probe/sequence.log` and `.scratch/expert-smoke/authorized-smoke/sequence.log`; the latter is authoritative for `EXPERT SMOKE PASS`. `authorized-smoke/r1/` retains `device.log`, `parsed-metrics.json`, immediate holder/sysfs captures and pre/post/journal-wait evidence. Parsed metrics alone are not a physical pass.

## Offline evidence

Both shell scripts passed `bash -n`. [`scripts/test_expert_smoke_launch.py`](../scripts/test_expert_smoke_launch.py) passed [16 tests](../.scratch/expert-smoke/offline-tests.log): synthetic positive/negative parsing against saved T028 envelope and T031 milestones, actual shell argv construction and index refusals, direct-exec and wrapper overlap behavior using only dummy PIDs, one-attempt/no-retry ordering under stubbed process/clock/holder/metadata/log/journal and preflight failures, and positive/negative passive journal replay including continuity, late faults and deadlines. The historical coverage first arrived +16.273901 s after exit; this is replay evidence only. The [synthetic log](../.scratch/expert-smoke/synthetic.log) and [parsed metrics](../.scratch/expert-smoke/synthetic-metrics.json) are not T031 hardware output. The [old gate digest was refused](../.scratch/expert-smoke/seal-negative.log) and a [disposable dependency mutation was refused with a matching manifest digest](../.scratch/expert-smoke/dependency-tamper-negative.log). The full [prior gate rev2 seal verified unchanged](../.scratch/expert-smoke/prior-gate-seal-verify.log). Neither physical phase directory exists.
