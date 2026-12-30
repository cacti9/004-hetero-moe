# T060/A001 — guarded M8 gate launcher, offline

**Prepared and sealed, not authorized.** [`run_gate_m8.sh`](../scripts/run_gate_m8.sh) is the lead-only future launcher for BDF `0000:19:00.0`, ASIC `8FB73AF33254E512`, physical PCIe index `1`. This task did not run its mount check or authorized mode, take live health/journal samples, discover a device, or execute any accelerator/kernel/firmware. T059 and frozen T022/T025/T028/T039/T040 inputs and evidence were not edited. No installs or network.

## What is gated

- [`host.cpp`](../probes/gate_m8_launch/host.cpp) compiles a physical-capable single-case worker around T059's **unchanged** factory, kernels, CPU oracle and compute timing boundary. It requires the in-namespace token, reserved visibility, fast dispatch, DRAM programmable cores disabled, and no mock/simulator/emulation; it suppresses dumps before any physical discovery. Once allowed, it requires a singleton Blackhole descriptor for logical `0`/physical `1`, opens just one unit mesh and verifies the 11×10/110-worker TENSIX map. It first poisons both output buffers, validates and saves M32/M8 complete BF16 readbacks before and after 10 warmups/200 samples per arm. Its `[pre|post] oracle PASS` markers are emitted only after T059's finite, inactive-lane-zero and matched packed-reference checks. Transfers, output retention, and oracle checking are outside enqueue-through-`Finish` samples. Explicit queue drain/close/wrapper release uses the sealed T031/T039 lifecycle, retaining in-flight objects when drain fails and avoiding destructor retry on failed explicit close.
- Eight **fresh processes**, ordered `k32-r1,r2,r4,r8`, then `k5120-r1,r2,r4,r8`. Every first-group case must pass both shapes' readbacks and padding, successful lifecycle/exit, independent holder and metadata checks, passive journal and JIT/readback audit. Only then does the supervisor exclusively create `k32-passed`, bound to this seal. The outer script and in-namespace verifier both reject K5120 without that marker. The atomic campaign directory consumes the attempt on any failure. There is no retry or continuation path.
- Inherits T039/T040 rev2 host restrictions: exact recovery boot/node/by-id/ASIC/link/lock snapshot, 800 MHz; KMD/fuser/lslocks and known-launcher overlap checks; unchanged T028 link/AER/power and journal policy. Uses `tt_echo_health.py` for bracketed kernel/index captures at mount, preflight and postflight, with no cursor filtering. The private `/dev` exposes one TT character device and only the four existing `_1_PCIe` lock inodes are writable under `/dev/shm`. Root, SDK, fixtures and kernel inputs are read-only; per-case cache/tmp/home and logs are lab-backed. The mount pass is tied to the supplied seal and stable target snapshot. The worker rechecks the hash-pinned 13-file case manifest in its namespace. These checks are not a reservation or protection against a hostile host.
- Each workload has a 115 s timeout plus 5 s kill grace; the mount-only probe 25 s plus 5 s. Immediate holder/sysfs captures are attempted even on timeout, exit or log failure. Passive coverage allows up to 30 s for journal arrival and 45 s total from the post-exit monotonic marker. The separate raw/JIT audit runs after journal postflight under a 15 s limit plus 2 s kill grace. Stop on any nonzero gate without touching the next case; preserve the attempt and escalate rather than resetting/retrying.
- Under `.scratch/T060/authorized-gate-m8/<case>/` the launcher leaves private `cache/tt-metal/`, saved raw M32/M8 BF16 readbacks, `device.log`, parsed metrics, immediate/health/journal evidence, and `jit-audit.json` with SHA-256 inventory. Audit independently checks raw readback size, finiteness and zero padding in face order, plus both runtime compute descriptor geometries/HiFi4/FP32, the generated wrappers, and paired reader/writer and TRISC ELFs. The original JIT cache remains in place, including after failed validation. Runtime behavior and the strict artifact contract are untested on hardware; an unexpected log/artifact must fail shut, not be whitelisted during a campaign.

## Offline evidence

Ran `bash -p probes/gate_m8_launch/offline.sh` in the device-free, network-unshared build sandbox only. [Build](../.scratch/T060/build.log): both variants linked against pinned Metalium `cbd2992f8c73d2f440aa67626cb841eb1510b814`; no physical ELF invocation. [Refusal](../.scratch/T060/refusal.log): offline ELF rejects physical mode before discovery. [Lifecycle](../.scratch/T060/lifecycle-test.log): inherited T039 fault injection passed. [Parser tests](../.scratch/T060/parser-tests.log): **8** synthetic logs with archived real runtime diagnostics and **148** negatives; **1** synthetic retained-artifact set with **7** negatives; **2** archived rev2 bracket snapshots with **6** continuity negatives. These are not runtime qualification. Both shell launchers passed `bash -n`.

[Seal](../.scratch/T060/seal.log): **15,360** paths, including unchanged verified T039/T040 rev2 dependency sets, T059 source hashes, exact T022 cases, new launch/build/test files, and the binary/dependency closure. `gate_m8_physical` SHA-256 `fa715cdf22bcbb8516a5ee09c70be08587adaf70ba56355cf21798802136cc6e`. [Verify-only](../.scratch/T060/verify.log) succeeded; [incorrect digest](../.scratch/T060/wrong-seal.log) was refused. Neither physical marker exists. The offline build/seal script does not overwrite this seal.

## Commands for lead review only

From `/home/thebe/ResourceVol/repos/my-labs/004-hetero-moe`, in **separate non-root shells**, with the current sealed recovery boot and only after explicit operator approval/reservation for both physical phases. Execute in order, stopping on any failure. Mount and authorized commands consume their respective one-shot paths. Clean-entry attestation must apply to the exact reserved card/clock and known-compatible state; the T059 kernel's DST acquisition is not a clear. No second P150a, CUDA device or competing shared-link workload. The mount check is not itself workload authorization.

```bash
exec bash -p scripts/run_gate_m8.sh --verify-manifest-only d0e911c3b9057fde4cddf9293f17f4691933fe287b22501affa6fc9be8249214
```

```bash
exec bash -p scripts/run_gate_m8.sh --mount-check d0e911c3b9057fde4cddf9293f17f4691933fe287b22501affa6fc9be8249214
```

```bash
exec bash -p scripts/run_gate_m8.sh --authorized-once d0e911c3b9057fde4cddf9293f17f4691933fe287b22501affa6fc9be8249214 --attest-clean-entry
```

On physical phases read `.scratch/T060/mount-approved-probe/sequence.log` and `.scratch/T060/authorized-gate-m8/sequence.log`, respectively. A short-K PASS is a gate to trying long K, not proof of expert-level or serving performance.
