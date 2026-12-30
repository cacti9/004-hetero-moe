# T028 — single P150a multicore gate smoke

**Verdict: both numerical stages met the packed-oracle limits and the workload closed and exited `0`; the guarded smoke did not pass.** The frozen launcher exited `1` because its captured postflight journal did not extend to the workload-exit marker. The one-shot was consumed. No retry, recovery, or follow-up device access was performed.

## Commands and preflight

Ran these frozen-launcher commands once, in order, from the lab root:

```bash
bash scripts/run_gate_t028.sh --verify-manifest-only
bash scripts/run_gate_t028.sh --mount-check
bash scripts/run_gate_t028.sh --authorized-once
```

[Manifest verification](../.scratch/T028/smoke-verify.log) exited `0`. [Mount check](../.scratch/T028/smoke-mount-check.log) exited `0` with only the reserved P150a (`0000:19:00.0`, ASIC `8FB73AF33254E512`, `/dev/tenstorrent/1`, `508:1`) visible, the four expected existing `_1_PCIe` shared lock inodes, read-only root, lab-backed `/tmp`, and zero core limit. The live [authorized preflight](../.scratch/T028/authorized-smoke/sequence.log#L86) passed: `800` MHz, no reported holders or overlaps (`fuser_exit=1` with an empty holder log), and `2184.701 s` of recorded quiet with no journal blockers. The device log confirmed UMD logical `{0}` / physical `[1]`, no remote chips, and the `11x10` live grid with 72 assigned cores in two ranges.

## Device result

The invocation used one active row (32 padded), BF16 control followed by packed `BFP2_B`, HiFi4 with FP32 destination accumulation, and the existing `115s TERM + 5s KILL` bound. Both stages compared against [the same packed CPU oracle](../.scratch/T022/oracle-packed-r1.f32) ([fixture load and comparator](../probes/gate_multicore/metal_host_t025.cpp#L184)).

| Stage | Relative L2 (limit `0.10`) | Max absolute error (limit `0.75`) | Nonfinite | Nonzero padding |
|---|---:|---:|---:|---:|
| BF16 control | 0.0016669 | 0.0151 | 0 | 0 |
| BFP2_B | 0.0016669 | 0.0151 | 0 | 0 |

[Device log](../.scratch/T028/authorized-smoke/r1/device.log#L53): both stages reached readback, queue drain, and resource release. The outer queues drained, explicit mesh close returned `1`, the mesh wrapper was released, and UMD logged both device close and cluster destructor completion. The [sequence log](../.scratch/T028/authorized-smoke/sequence.log#L93) reports `bounded_device_exit=0` at **11:44:27.667 +09:00**, approximately **3.876 s** after launch at **11:44:23.792 +09:00**. No timeout fired.

## Exact postflight failure

The launcher stopped at [`run_gate_t028.sh:280`](../scripts/run_gate_t028.sh#L280): `T028 refused: journal index does not cover the workload exit marker`. The last captured journal record was at `78802727500` monotonic µs (seq `7329400`, **11:44:13.927 +09:00**). The workload-exit marker was `78816463672` µs: **13.736172 s later**. The launcher exited **1** at **11:44:28.702 +09:00**. This is a journal coverage failure, not a recorded numerical failure or kernel fault.

The saved pre/post snapshots contain identical decoded kernel and index records (7,038 and 32,171 respectively); the [postflight snapshot](../.scratch/T028/authorized-smoke/r1/health-postflight/summary.json) lists zero classified journal blockers **within the captured coverage**. Saved pre/post sysfs metadata matched, with zero in all 27 exposed AER counters and 33 optional counters unavailable. Missing exit coverage prevents a full postflight pass. The launcher did not reach its final `pass_log` validator or postflight holder checks. The device and pre/post evidence remains under `.scratch/T028/authorized-smoke/r1/`; no later check was substituted for the failed guard.
