# C007 T013/A001 — grouped dual-TT probe (offline only)

**Offline checks passed. Grouped hardware behavior is untested.** No device opens, discovery calls, idle checks, resets, or hardware runs were performed. The probe is separate from `scripts/coexistence_smoke.py`; nothing in that campaign was changed. No installs or external checkout writes were performed.

## Probe and comparison

[`probes/grouped_tt/probe.py`](../probes/grouped_tt/probe.py) uses CPU-only Torch and the same T006 workload: two different `1×1×32×32` BF16 tiles, uploaded to DRAM before either is read back. Both child meshes and both tensors are live during readback. Shape, dtype, and all 2,048 bytes per card must match. The seed and digest are fixed to [T006](teardown.md#authorized-test-results):

| Full PCI BDF | Seed | Expected SHA-256 |
|---|---:|---|
| `0000:19:00.0` | 43 | `24db1d5399ed7995b65fe178135a2ca5fdc0165c74c698f516a451a37024cc8c` |
| `0000:49:00.0` | 69 | `feae1c323d02c148c58ef5e856996ca5f2c3539aa4a5f19a9ec5f31948664952` |

- The worker pins the two BDFs via visibility and requires the live Metal descriptor's exact full BDF set, two Blackhole PCIe/MMIO logical chips, and matching TTNN enumeration before `CreateDevices`. It does not assume `/dev` minors are logical IDs. The [saved dual descriptor](../.scratch/coexistence-cb5r9zbz/dual-tt/tmp/umd_gDXKLg/cluster_descriptor.yaml) maps `0 → 0000:19:00.0`, `1 → 0000:49:00.0`. Its full BDFs are unquoted; PyYAML's default YAML 1.1 resolver interpreted them as sexagesimal floats. The probe's safe-loader subclass preserves those scalars as BDF strings.
- Unlike two calls to `open_device`, one `ttnn.CreateDevices(ids)` returns a `dict[int, MeshDevice]` of **two 1×1 children**, with a shared scoped device set and parent mesh in the default context. It is not a single application-visible 1×2 mesh. The probe checks the keys and each child's logical device and architecture. One `ttnn.CloseDevices(original_map)` returns `None`; the native binding iterates an ID-sorted `std::map` and calls `close()` on each child. It is not atomic and does not follow T006's reverse-open order. See [Python wrapper](https://github.com/tenstorrent/tt-metal/blob/cbd2992f8c73d2f440aa67626cb841eb1510b814/ttnn/ttnn/device.py#L125-L145), [native API](https://github.com/tenstorrent/tt-metal/blob/cbd2992f8c73d2f440aa67626cb841eb1510b814/ttnn/cpp/ttnn-nanobind/device.cpp#L289-L350), [grouped mesh implementation](https://github.com/tenstorrent/tt-metal/blob/cbd2992f8c73d2f440aa67626cb841eb1510b814/tt_metal/distributed/mesh_device.cpp#L598-L687), and [lifetime review](mesh-lifetime.md#comparison-and-evidence).
- Both queues drain before tensor deallocation and again before grouped close. The worker logs discovery, `CreateDevices` begin/return, readbacks, both drains and tensor release, `CloseDevices` begin/return, and app-held wrapper release separately. The parent logs the bounded worker status; a success line inside the child is not a process-exit test. No queue handles are retained. On a Python read/upload failure it stops workload and attempts cleanup; if creation raises before returning a map, no Python close call is possible. A native signal or hang can prevent cleanup entirely. A fault *inside* grouped close still cannot be attributed to a particular child by these application logs alone.
- The [T006 separate-open worker](teardown.md#authorized-test-results) got both exact digests but exited `-11`; `49:00.0` finished its combined close/release callback, `19:00.0` did not. The prior stack implicated queue destruction, not a diagnosed ownership bug. T013 changes the ownership/close path and distinguishes explicit close from app wrapper release. It also uses full BDF validation, layered drains, and a tighter sandbox. A future grouped pass would distinguish behavior on this configuration, not identify a cause or show that independent opens are safe. A fail before `CreateDevices` or before both reads is not a teardown reproduction. Do not rerun the separate-open failure as part of this proposal.

## Offline verification

```bash
bash probes/grouped_tt/offline.sh
```

[Transcript](../.scratch/T013/offline.log): exit `0`. Python compilation and Bash parsing passed; there is no new native build, and the existing native library was neither rebuilt nor installed. In Bubblewrap with no accelerator nodes, masked PCI sysfs, no network, read-only root and a lab-backed `/tmp`, the actual Python binding was imported (Torch `2.15.0+cpu`); introspection confirmed `CreateDevices(Sequence[int], ...) -> dict[int, MeshDevice]` and `CloseDevices(Mapping[int, MeshDevice], /) -> None`. No device/discovery API was called on the real binding. The [ELF evidence](../.scratch/T013/build-identity.log) lists `_ttnn.so` build ID `b5eb36b1d21ba9183a5bf83fb4551a99f8f59961`, resolving Metal and UMD to the same build IDs as [T010](bfp2-device.md#offline-findings). Those IDs identify the inspected build, not the historical T006 executable or exact source provenance.

Saved-descriptor and negative tests checked remapped logical IDs, a single card, wrong PCI domain, extra chips/IDs and duplicate MMIO entries. Real CPU BF16 payload generation and mock devices verified both T006 digests, both tensors remaining live through readback, drain/release/close order, and no retained test child references, including injected create/upload/read/close failures. No-consent, direct-worker, and already-claimed one-shot guards refused before preflight. Real host-process core suppression (`RLIMIT_CORE=0/0` and `PR_GET_DUMPABLE=0`), glibc `tmpfile()` and a same-inode writable lock overlay were verified in the device-free sandbox with a **lab fixture** lock. Neither the real preflight's passing branch nor the live device/lock mounts were exercised.

## Proposed bounded launch — not authorization

Only after the lead/operator reviews post-fault health and ownership, confirms both cards exclusively idle and reserved immediately before launch, and explicitly allows normal writes to the **eight existing host UMD lock inodes** for this trial:

```bash
# Proposal only; do not execute under T013/A001 offline authorization.
bash probes/grouped_tt/run.sh --authorized-once --confirmed-idle-and-lock-writes
```

[`run.sh`](../probes/grouped_tt/run.sh) claims `.scratch/T013/physical` once, including on failed preflight. It checks node/BDF/ASIC and 800 MHz for both cards, refuses missing/non-writable existing locks, requires `fuser` exit 1 with no output and no TT matches in `lslocks`, and logs sessions and the post-T006 kernel journal. These are sanity checks, not a reservation mechanism or assurance of health; the operator must review other users/jobs and any ambiguous result. No idle claim is made here.

The clean-env worker sandbox has only the two TT nodes, no CUDA nodes, no network, a read-only host root, and lab-local work/home/cache/config/temp paths. Its `/tmp` is a writable bind of the lab temp directory; `TMPDIR` alone does not satisfy Metal's `std::tmpfile()` ([T010 blocker](bfp2-device.md#exact-new-blocker-and-offline-confirmation)). The only explicitly writable host files outside the lab are the existing shared lock inodes, mounted over a read-only `/dev/shm` directory without copying them; UMD arbitration stays shared. If that exception is not authorized or extra writes are needed, stop rather than relocate locks or relax the sandbox. Discovery can interact with UMD before `CreateDevices`. Ordinary initialization/close may transition device firmware and state; the launcher performs no explicit reset/recovery.

One worker only: TERM at 55 seconds, KILL five seconds later. Accept only both expected readback digests, completed drains, `CloseDevices returned`, wrapper release, and `bounded_worker_exit=0`. Preserve `.scratch/T013/physical/{launch,worker}.log` and preflight evidence. On any refusal, mismatch, crash, timeout, or nonzero exit, stop and leave the claim/evidence intact; no retries or automatic recovery. The lead owns any further decision.
