# C007 T006/A001 — dual-TT teardown isolation

**Authorized dual-TT test: bit-exact readbacks, teardown SIGSEGV without CUDA.** The one hardware worker exited `-11`; the bounded command exited `1`, not a timeout. Hardware work stopped at that fault. The first read-only check alone had not confirmed exclusive idle ownership; the single test ran only after the operator explicitly confirmed and reserved both cards. See [authorized test results](#authorized-test-results).

## Prior failure and lifetime change

[The coexistence report](coexistence.md#teardown-blocker-and-evidence) and [combined run](../.scratch/coexistence-wnqxftgi/all/run.log) record correct readbacks from all three accelerators and a worker exit of `-11` after explicit closes. [The captured stack](../.scratch/coexistence-wnqxftgi/teardown.log) shows `FDMeshCommandQueue::~FDMeshCommandQueue` → `clear_expected_num_workers_completed` → `buffer_dispatch::select_sub_device_ids` during `MeshDevice` wrapper destruction. In the old Python code, `ExitStack` deallocated the TT buffers, but the payload list still referenced tensor wrappers during close, and the devices list kept both mesh wrappers alive until the worker frame unwound. That is evidence of lifetime ordering, not a root-cause diagnosis.

[`scripts/coexistence_smoke.py`](../scripts/coexistence_smoke.py) now accepts `--phase dual-tt`, which selects both TT BDFs and verifies their logical IDs by descriptor PCI bus. It skips the NVIDIA preflight and CUDA Driver API path, masks CUDA devices, and rejects a CUDA-enabled Torch build before importing TTNN. The default sequence has not gained a new hardware phase. Both TT tiles remain live until readback. Teardown synchronizes before deallocation, removes each tensor reference from its payload slot, and synchronizes again before closing either mesh. No Python command-queue handles are taken; the native queues remain runtime-owned and their destruction is not established by the synchronization calls. The close callbacks release the script's mesh wrapper references one at a time, in reverse open order. A stage pass still requires worker exit `0`, not just a successful readback or close line.

## Read-only and host-only results

At `2026-12-24 18:16:25 +09:00`, `python3 -B scripts/coexistence_smoke.py --phase check-tt` returned `0` and reported:

| Node | PCI BDF | ASIC | `tt_aiclk` |
|---|---|---|---:|
| `/dev/tenstorrent/0` | `0000:19:00.0` | `8FB73AF33254E512` | 800 MHz |
| `/dev/tenstorrent/1` | `0000:49:00.0` | `616688798A8467F5` | 800 MHz |

`fuser` returned `1` with no output on both nodes and all eight existing UMD locks; `lslocks` showed no TT path matches. `loginctl` showed one user session plus the same user's manager. The filtered kernel journal showed the prior PID `1222257` segfault, with no later matching TT/PCIe/IOMMU errors in that readout. These checks do not certify device health or exclusive access. Invoking `--phase dual-tt` **without** confirmation returned `2` before launching a worker. See [preflight transcript](../.scratch/teardown-preflight.log).

`python3 -B .scratch/teardown-host-test.py` returned `0` ([log](../.scratch/teardown-host-test.log)). This verified the real host process's `RLIMIT_CORE=0/0` and `PR_GET_DUMPABLE=0`, which the worker now checks before importing runtimes. The host still uses a piped `systemd-coredump` handler, so the non-dumpable check matters in addition to the limit. Mocked paths verified dual-only routing, lab-local launch paths, tensor deallocation and queue drains before either mesh close on both success and injected readback failure, reverse close/wrapper release, and no continuation after an injected worker `-11`. These were mocks, not TTNN lifecycle or hardware validation. Python AST parsing and `git diff --check` also passed.

## Authorized one-shot command

The operator confirmed both P150a cards were idle and reserved for one test. The read-only preflight was rerun immediately before the following bounded command was executed once, from the lab root:

```bash
python3 -B scripts/coexistence_smoke.py --phase check-tt
# Continue only if the check passes and an operator confirms both cards are idle.
(ulimit -c 0 && timeout --kill-after=5s 60s \
  python3 -B scripts/coexistence_smoke.py --phase dual-tt --confirmed-idle) \
  > .scratch/teardown-dual-tt.log 2>&1
rc=$?
printf 'bounded_dual_tt_exit=%s\n' "$rc" >> .scratch/teardown-dual-tt.log
```

## Authorized test results

- At `18:17:49 +09:00` on 2026-12-24, the [authorized preflight](../.scratch/teardown-authorized-preflight.log) exited `0`: both expected BDF/ASIC pairs at 800 MHz, no visible holders on either node or eight shared locks (`fuser` `1`). The launcher repeated the same checks successfully.
- The [bounded-command log](../.scratch/teardown-dual-tt.log) and [worker log](../.scratch/coexistence-cb5r9zbz/dual-tt/run.log) show `CUDA_VISIBLE_DEVICES` empty, Torch `2.15.0+cpu`, no CUDA initialization, and TT logical ID `0 → 0x19`, `1 → 0x49`. The worker verified `RLIMIT_CORE=0/0` and `PR_GET_DUMPABLE=0` before imports. Both cards remained open for both 2,048-byte BF16 readbacks:

  | TT PCI BDF | SHA-256 (bit-exact; matches the prior baseline) |
  |---|---|
  | `0000:19:00.0` | `24db1d5399ed7995b65fe178135a2ca5fdc0165c74c698f516a451a37024cc8c` |
  | `0000:49:00.0` | `feae1c323d02c148c58ef5e856996ca5f2c3539aa4a5f19a9ec5f31948664952` |

- At `18:17:53`, buffer release and queue drains completed. Mesh `49:00.0` logged close returned and wrapper reference released. Mesh `19:00.0` logged `closing mesh` but not close completion. With the close and wrapper-drop inside the same callback, the log alone cannot tell whether the native explicit close or the subsequent wrapper destruction faulted. Worker PID `1284293` exited `-11` (SIGSEGV); the parent and outer bounded command exited `1` after about four seconds (no timeout, no stage pass).
- The [read-only postmortem](../.scratch/teardown-dual-tt-postmortem.log) places the fault at address `0x38`, instruction offset `0x923795` in `libtt_metal.so`, matching the historical combined worker's fault offset and address. No new stack was captured; `coredumpctl` reported `No coredumps found` for this PID. This reproduces the teardown fault without CUDA and despite draining queues and dropping the script's tensor references; it does not establish the underlying ownership bug.

**Next step:** Keep hardware work stopped. Review native mesh/queue ownership and shutdown order against the prior stack before proposing a separately authorized comparison with the batched `CreateDevices` path. That path was not tested. No retries, resets, recovery, or other device runs followed the fault.
