# C007 T004/A001 — CUDA and two P150a cards

**Data path passed; combined lifecycle failed.** On `2025msiarch` at 17:45:44–17:45:57 JST on 2026-12-24, each accelerator passed a deterministic round trip in a separate process. A fourth process held the RTX 5090 context and both P150a contexts open, uploaded all three payloads, then read them back byte-for-byte with all three contexts and buffers still live. Explicit close calls returned, but the combined worker then exited with **SIGSEGV (`-11`) in TT-Metal teardown**. The coexistence run is therefore not a clean end-to-end pass. Hardware workloads stopped there.

## Checks and reproduction

Targets follow [hardware.md](hardware.md): RTX 5090 `0000:01:00.0`, TT `/dev/tenstorrent/0` at `0000:19:00.0` (ASIC `8FB73AF33254E512`), and TT `/dev/tenstorrent/1` at `0000:49:00.0` (ASIC `616688798A8467F5`). Before opening hardware, `nvidia-smi` showed the 5090 running its desktop with no compute PIDs (1–2% GPU during run preflights); the non-target 4060 Ti at `0000:10:00.0` held an existing compute job (PID 1122, 4,718 MiB) and was not opened. `fuser` found no visible holders of the two TT nodes or eight existing UMD lock files; `lslocks`, the session/process list, and read-only inspection of running Docker device assignments showed no competing TT workload. These were nonprivileged snapshots, not an exclusive reservation or proof about hidden FDs. Confirm no other users/jobs before running and stop if uncertain.

```bash
nvidia-smi
nvidia-smi -i 0000:01:00.0 --query-compute-apps=pid --format=csv,noheader
fuser -v /dev/tenstorrent/{0,1} /dev/shm/TT_UMD_LOCK.*
lslocks -o COMMAND,PID,TYPE,MODE,PATH
loginctl list-sessions --no-legend
python3 -B scripts/coexistence_smoke.py --phase check
# Run only in a confirmed idle window, with a separate operator check for competing jobs.
# Known combined teardown blocker below; --phase cuda|tt0|tt1 runs just one target.
python3 -B scripts/coexistence_smoke.py --confirmed-idle > .scratch/coexistence-verified.log 2>&1
```

The script rechecks the targeted devices before each worker and halts at the first nonzero worker exit. The CUDA Driver API (`libcuda.so.1`, driver 620.85.02) uses the looked-up PCI BDF and a UUID visibility mask. The existing TT-Metal `build-arch` and its `python_env` (TTNN `0.1.dev1+gcbd2992`, Torch `2.15.0+cpu`, UMD `0.9.17`, KMD `2.12.0`) use `TT_VISIBLE_DEVICES` with explicit BDFs. The cluster descriptor verifies the process-local logical IDs by PCI bus: `{0: 0x19}`, `{0: 0x49}`, and `{0: 0x19, 1: 0x49}` respectively. Two earlier attempts stopped safely on incorrect identity assumptions: MMIO logical ID is not the `/dev` minor, and the descriptor's `chip_unique_ids` values are not the ASIC IDs reported by TT sysfs. They were replaced by explicit BDF filtering and descriptor bus verification.

Scratch working directories, temp paths, firmware/JIT caches, TTNN cache/config paths, and script logs were lab-local; the TT checkout tracked status was unchanged. TT programmable DRAM cores were disabled **for the worker only** (`TT_METAL_ENABLE_BLACKHOLE_DRAM_PROGRAMMABLE_CORES=0`), avoiding shared DRISC seat setup for a transfer-only check. Normal TT runtime initialization/close performs on-card RISC transitions and loads volatile runtime firmware. No explicit resets, recovery actions, PCIe resets, flashing, installs or persistent hardware configuration changes were made. **External-write exception:** the already configured OS core handler automatically saved a 36.9 MiB dump outside the lab for the combined crash (`coredumpctl info 1222257`). It was not moved or removed. The script was subsequently hardened with `RLIMIT_CORE=0` and `PR_SET_DUMPABLE=0` in the worker to suppress external dumps on reruns; hardware was not reopened to test that change.

## Round trips and device memory

CUDA used `cuMemAlloc`, H→D and D→H copies of 4,096 bytes. Each P150a used a distinct `32×32` BF16 tile (2,048 bytes), an interleaved DRAM tensor, synchronization, and bit-exact readback. The combined worker uploaded every payload before reading any back. All digests below matched the corresponding solo and combined runs; copies were host-staged and sequential, not simultaneous traffic.

| Device | Free after solo init | Free with all three live | Payload SHA-256 (solo and combined) |
|---|---:|---:|---|
| RTX 5090 `01:00.0` | 30,531,387,392 B (28.435 GiB) | 30,466,310,144 B (28.374 GiB) | `4f0b2f6c13bf66d666cee95487700bd7ad9ae869a0acc7d0259e0343577c7ff1` |
| P150a `19:00.0` | 34,178,731,008 B (31.831 GiB) | 34,178,731,008 B (31.831 GiB) | `24db1d5399ed7995b65fe178135a2ca5fdc0165c74c698f516a451a37024cc8c` |
| P150a `49:00.0` | 34,178,731,008 B (31.831 GiB) | 34,178,731,008 B (31.831 GiB) | `feae1c323d02c148c58ef5e856996ca5f2c3539aa4a5f19a9ec5f31948664952` |

Readings were taken **after context setup and before probe allocation**. CUDA `cuMemGetInfo` reported 33,710,276,608 B total visible (31.395 GiB) both times. The 62 MiB difference in CUDA free memory was already present in the pre-init NVIDIA readings (29,621 vs 29,559 MiB); this sample does not show a TT-induced VRAM penalty. Each TTNN DRAM allocator reported eight banks, 4,272,341,376 B allocatable/free per bank and zero bytes allocated after init, under the stated runtime settings. These are driver/allocator readings, **not maximum successful single allocations** or advertised capacities.

## Host overhead

Process snapshots from `/proc/self/status` and `/proc/self/smaps_rollup` in the actual workers, in KiB. Baseline is before library imports, and post-init is before allocating smoke buffers. PSS includes proportional shared pages. RSS and PSS do not account for all kernel/driver allocations.

| Worker | Baseline RSS / PSS | Post-init RSS / PSS | Increase RSS / PSS (MiB) | Threads after init |
|---|---:|---:|---:|---:|
| CUDA only | 22,292 / 11,384 | 181,840 / 109,467 | 155.8 / 95.8 | 5 |
| P150a `19:00.0` only | 20,128 / 14,923 | 1,444,860 / 1,437,335 | 1,391.3 / 1,389.1 | 41 |
| P150a `49:00.0` only | 20,104 / 14,916 | 1,436,916 / 1,429,892 | 1,383.6 / 1,381.8 | 41 |
| All three | 20,128 / 14,910 | 2,671,988 / 2,604,698 | 2,589.7 / 2,529.1 | 50 |

In the combined worker, host `MemAvailable` moved from 77,084,280 to 74,773,560 KiB (−2.20 GiB; system-wide and noisy). UMD logged IOMMU enabled and a **1 GiB regular-page sysmem region per TT card** (one warning per initialized card; no reserved hugepages). `/proc` showed `VmLck=0` and `VmPin=0`; these fields do not establish that UMD DMA mappings used no pinned memory. Host overhead is an observed snapshot, not peak demand under load or a pinned-memory capacity test.

## Teardown blocker and evidence

- The three solo processes exited zero. The combined worker's historical `all: stage PASS` line meant data verification completed and explicit closes returned; it was printed before object destruction. The parent correctly reported `all failed (exit -11)`. The current script only declares a stage passed **after clean worker exit**.
- Kernel and coredump metadata identify `libtt_metal.so`: `FDMeshCommandQueue::~FDMeshCommandQueue` → `clear_expected_num_workers_completed` → `buffer_dispatch::select_sub_device_ids`, while a Python `MeshDevice` wrapper was being destroyed. This locates the crash, not its root cause; it does not show that CUDA caused it. The runtime also warned about opening a subset of MMIO devices and suggested `MeshDevice::create_unit_meshes()`. For a later authorized window, isolate both TTs without CUDA and evaluate the existing batched unit-mesh API (`ttnn._ttnn.device.CreateDevices`); neither was attempted after the crash.
- Read-only postflight found both TT nodes still present at the expected BDFs and no visible holders, no 5090 compute PIDs, and the same 4060 Ti compute job. The filtered kernel log for the run showed the process segfault but no NVIDIA Xid, PCIe AER, IOMMU or USB4 errors. This does not prove the cards were ready for another workload; no active retry, recovery, bandwidth, contention or long-duration exercise was performed.
- Lab-local evidence: [aggregate log](../.scratch/coexistence-verified.log) (lines 8–12, 69–73, 137–141, 212–228); [combined worker](../.scratch/coexistence-wnqxftgi/all/run.log); [teardown metadata](../.scratch/coexistence-wnqxftgi/teardown.log) from `coredumpctl --no-pager info 1222257` and `journalctl -b -k --no-pager`. Earlier logs: `.scratch/coexistence-sequence.log` and `.scratch/coexistence-sequence-final.log`. These scratch artifacts are local evidence, not report dependencies to commit.
