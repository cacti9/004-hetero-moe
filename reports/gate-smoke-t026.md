# T026 — P150a multicore gate smoke

**Verdict: BLOCKED at mount check; the device workload was not launched.**

## Command and evidence

From the lab root, ran once:

```bash
bash scripts/run_gate_t025.sh --mount-check > .scratch/T025/mount-check.log 2>&1
```

The command exited **1** at approximately 2026-12-25 11:08:08 +09:00. [The mount-check log](../.scratch/T025/mount-check.log) contains 45 successful hash checks but no sandbox `command:` line or mount-check success line. The launcher created `.scratch/T025/mount-test.WFcuGZ6o/` and `.scratch/T025/lock-mountpoints/`; `.scratch/T025/mount-check.passed` and `.scratch/T025/authorized-smoke/` are absent.

## Precise blocker

The frozen launcher's [`check_target()`](../scripts/run_gate_t025.sh#L69) requires `/dev/tenstorrent/0` to map to BDF `0000:19:00.0` and ASIC `8FB73AF33254E512`. After the failure, metadata-only checks (`ls -ld`, `readlink -e`, `stat`) showed that the sysfs device for `/dev/tenstorrent/0` resolves to **`0000:49:00.0`**, and the authorized ASIC's by-id symlink resolves to **`/dev/tenstorrent/1`**, not `/dev/tenstorrent/0`. This explains the silent exit at `prepare_mounts`, before the sandbox command is printed or executed. Neither device node was opened by the worker.

## Metrics, teardown, and postflight

`bash scripts/run_gate_t025.sh --authorized-once` was **not run**. There are no BF16 control or BFP2_B metrics against the packed CPU oracle (`.scratch/T022/oracle-packed-r1.f32`); relative L2, maximum absolute error, nonfinite values, and nonzero padding were not measured. The authorized execution's preflight, timeout, queue drain, mesh close, process exit, and postflight were not reached; no clean-close claim is made.

Stopped without retry, remapping, reset, recovery, rebuild, or modification to frozen inputs. The mount-check evidence was left in place.
