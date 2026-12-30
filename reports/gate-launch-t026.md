# T026 — corrected P150a launcher, offline verification

**Verdict: launcher correction passes offline; physical launch is blocked by the current boot journal.** No mount check, guarded physical invocation, accelerator open, reset, recovery, rebuild, or write to T025 or to the TT-Metal checkout was performed in this follow-up. The original [T025 mount-check failure](gate-smoke-t026.md) remains unchanged. Obtain fresh operator authorization only after the journal blocker has been investigated and a read-only precheck is clean; do not bypass the guard.

## Target and guard corrections

- [`scripts/run_gate_t026.sh`](../scripts/run_gate_t026.sh) fixes the identity at BDF `0000:19:00.0` and ASIC `8FB73AF33254E512`, not at a device index. [`gate_policy_t026.py`](../scripts/gate_policy_t026.py) resolves the canonical ASIC by-id symlink directly to a numeric character node, rejects conflicting by-id aliases or duplicate registrations, and corroborates the PCI sysfs, class device link, class `dev`, and `/sys/dev/char/<major>:<minor>` reverse mapping. Live metadata was **`/dev/tenstorrent/1`, `508:1`**, with PCI path ending `16:00.0/17:00.0/18:00.0/19:00.0` (see [metadata-only log](../.scratch/T026/metadata-only.log)). Nothing falls back to node 0.
- Four existing, distinct, writable 56-byte host locks were observed: `/dev/shm/TT_UMD_LOCK.{ARC_MSG,CHIP_IN_USE,MEM_BARRIER,PCIE_DMA}_1_PCIe`. Missing, aliased, wrong-size, or unusable locks fail before sandbox launch. No lock was acquired or created in the host namespace. The mount pass marker binds to the boot ID, physical index, node identity and all four lock inodes; the launcher revalidates the snapshot before launch and during postflight. The mount helper independently checks the sole visible accelerator node and its sysfs binding, the exact four shared inode binds, read-only root and `/dev/shm`, lab-backed `/tmp`, and zero core limit, before exec. It was syntax-checked, not run in a real mount namespace.
- Holder screening is keyed to the same physical index: the driver's `/proc/driver/tenstorrent/<index>/pids` must be available and empty, `fuser` must show no holders on the resolved node and four locks, and `lslocks` must show neither target-index locks nor `tt-drisc-seats`. The overlap screen includes T025 and T026. Host lock presence was checked, not holder state or `tt_aiclk`; the latter two remain live gates. The preflight still requires `800` MHz, a readable current-boot kernel journal, and the original no-overlap checks.
- The unchanged executable `.scratch/T025/gate_multicore_physical` (SHA-256 `8eb060e041e8a8ee963389276a3632c032963829db1bf164f73cd03b772c0418`) has no physical `/0` dependency in its guard: `validate_physical_environment()` requires the exact BDF in `TT_VISIBLE_DEVICES`, DRAM programmable cores disabled, and no simulator/mock/emulation environment. The binary requires a single available/PCIe Blackhole chip with the reserved BDF in its descriptor. The launcher retains the sealed row count 1, grid `11x10`, 72 cores, BF16 control first, packed oracle comparison, ordered milestones, thresholds (`relative L2 <= 0.10`, `max_abs <= 0.75`, finite, exact zero padding), verified close, single atomic authorization directory, and `115s TERM + 5s KILL` workload bound. The stricter gate also prevents expected-warning text from masking an error-level message.

## Provenance: logical vs. physical IDs

The relevant source blobs were compared byte-for-byte with TT-Metal `cbd2992f8c73d2f440aa67626cb841eb1510b814`'s UMD gitlink `b255b89df1d2529eb63dc0153237da6fa8635153`; see [source identity log](../.scratch/T026/pinned-source-identity.log).

| Pinned source (relative to UMD) | Finding |
|---|---|
| `tt-umd/src/pcie/pci_device.cpp:258,414,1323–1355` | Enumerates numeric basenames in `/dev/tenstorrent`, matches BDF via `TT_VISIBLE_DEVICES`, and retains the numeric device number when opening the path. Only the validated target node will be visible in the sandbox. |
| `tt-umd/src/topology/topology_discovery.cpp:218,295–321,559` and `topology_discovery_base.hpp:190–192` | The sole chip is assigned logical ID `0` from the counter; `mmio_device_id` is the communication device number. |
| `tt-umd-workload/src/cluster.cpp:175–186` | The first set in the UMD opening message is the logical chip set; the second vector is populated from the MMIO IDs. Current expected message: `Opening local chip ids/PCIe ids: {0}/[1] and remote chip ids {}`. A valid future reversal to node 0 expects `{0}/[0]`; the descriptor still reports `logical=0`. |
| `tt-umd/src/tt_device/protocol/pcie_protocol.cpp:76,145`, `tt-umd/src/tt_device/firmware/blackhole_device_firmware.cpp:65–71`, `tt-umd/src/tt_device/tt_device.cpp:319`, `tt-umd-workload/src/chip/local_chip.cpp:242–260` | DMA and ARC use the physical PCIe/MMIO device number; memory barrier and chip ownership use that same communication ID. |
| `tt-umd/src/utils/lock_manager.cpp:23–34`; `tt-umd-utils/api/tt-umd-utils/robust_mutex.hpp:33,73–83`; `tt-umd-utils/src/robust_mutex.cpp:250–309` | Lock name is `TT_UMD_LOCK.<TYPE>_<physical-id>_PCIe`. UMD can resize an incompatible file; the launcher instead refuses it, requiring the 56-byte x86-64 glibc wrapper (`40 + 8 + 4 + 4`). |
| Lab [`metal_host_t025.cpp:90–99,852–861,962–974`](../probes/gate_multicore/metal_host_t025.cpp#L852) | Binary guard is BDF-based, validates the single-chip descriptor and then uses its logical ID for the mesh. |

## Journal blocker and offline evidence

The new journal policy accepts narrowly defined discovery records (e.g. BAR assignment, link capability, Blackhole discovery and enabling, and IOMMU group enrollment) without treating every target BDF or driver-name match as a fault. AER, PCIe bus errors, DMA/IOMMU faults, link drops, hotplug timeouts, and unrecognized target/driver messages fail closed. Postflight still requires identical pre/post kernel message snapshots, even for newly appearing nonfault messages.

The read-only offline journal check exited **1** on **59** records: [classifier output](../.scratch/T026/journal-offline-assessment.log), [raw snapshot](../.scratch/T026/kernel-offline-snapshot.log), and [timestamped excerpts](../.scratch/T026/journal-relevant-timestamps.log). In particular, the **target's upstream port `0000:18:00.0`** logged repeated `Timeout on hotplug command` messages, including at **2026-12-25 10:58:28 +09:00**. The other branch `0000:16:01.0` also logged `Link Down` at **11:07:37 +09:00**. The target discovery at 11:07:36 reported **2.000 Gb/s** available, limited by a **2.5 GT/s PCIe x1** upstream link at `0000:16:00.0`. The bandwidth report is not itself classified as a fault, but the hotplug timeouts and link-down events prevent a clean preflight. These records do not establish an accelerator computation failure or prove current link health.

Offline verification:

```bash
bash -n scripts/run_gate_t026.sh
bash -n scripts/check_gate_mount_t026.sh
python3 -IB scripts/test_gate_t026.py
bash scripts/run_gate_t026.sh --verify-manifest-only
```

- [17 fixture tests](../.scratch/T026/offline-tests.log) passed, including both index orders, wrong BDF, wrong major/minor or reverse map, duplicate class or ASIC alias, missing/aliased/incompatible locks, wrong/mixed logical/physical log IDs, and real-fault vs. discovery messages. Device fixtures use ordinary files with mocked `lstat` character metadata; no device node was opened.
- [All 45 original T025 entries](../.scratch/T026/t025-preservation.log) and [all 65 T026 entries](../.scratch/T026/manifest-verification.log) verified. The [new manifest](../.scratch/T026/authorized.sha256) includes the original entries, original manifest, [new config](../.scratch/T026/launch_config.json), four new scripts, and 14 verified source blobs. Manifest SHA-256: `93b5408ccb35bc1aca229729b459be336b2fe9b26c427762cd4d7e82cef210a8`.
- Neither `.scratch/T026/mount-check.passed` nor `.scratch/T026/authorized-smoke/` exists. No device metrics, close/exit, or postflight were measured. If the blocker is resolved and fresh authorization is granted, the required sequence remains `bash scripts/run_gate_t026.sh --mount-check`, then only on success `bash scripts/run_gate_t026.sh --authorized-once` once.
