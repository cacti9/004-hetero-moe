# T026/A001 — pinned-host CUDA ↔ P150 echo harness (offline)

**Implemented and mock-tested. No hardware was queried or opened for this task, and there are no hardware timings.** The [harness](../probes/host_echo/host_echo.py) is independent of the gate smoke and does not load a workload ELF or execute an accelerator compute kernel.

## Targets and method

Use the RTX 5090 at `0000:01:00.0` and **one** Blackhole P150a per process: `0000:19:00.0` / ASIC `8FB73AF33254E512`, or `0000:49:00.0` / ASIC `616688798A8467F5`. See [hardware inventory: device map and topology](hardware.md#per-device-map-and-background-readings) and [coexistence: checks and reproduction](coexistence.md#checks-and-reproduction). The two TT branches share the ASM4242 host uplink, so two separate single-card runs do not measure concurrent capacity. The old `/dev/tenstorrent/{0,1}` numbers are not selectors. Live preflight resolves the selected ASIC's `by-id` link to the current character device and checks the full sysfs PCI BDF, driver and PCI IDs. The worker gets an exact BDF visibility mask, requires a singleton TT descriptor with the matching PCI bus, then opens that process-local logical ID and checks the mesh. CUDA is masked by the 5090 UUID from a BDF-targeted preflight; the worker independently checks count, full BDF and device name through the CUDA Driver API. These guards are not a device sandbox or a reservation.

Each row is 5,120 little-endian raw BF16 words = 10,240 B. A unit mesh holds one interleaved DRAM `MeshBuffer` with 2,048 B pages (five pages per row); no layout conversion, padding, TTNN/Torch, or arithmetic is needed. TT writes the payload to DRAM and reads back the same allocation. The outbound and return CUDA allocations are distinct, as are the two CUDA host allocations, both made with `cuMemHostAlloc`. The worker refuses CUDA host-page-table mode in which the CUDA API does not guarantee `cuMemHostAlloc` page-locking. This does **not** register those allocations for TT DMA.

| Rows | Bytes per transfer leg | TT DRAM pages | Staged mode: explicit CPU copy bytes per echo |
|---:|---:|---:|---:|
| 1 | 10,240 | 5 | 20,480 |
| 2 | 20,480 | 10 | 40,960 |
| 4 | 40,960 | 20 | 81,920 |
| 6 | 61,440 | 30 | 122,880 |
| 8 | 81,920 | 40 | 163,840 |
| 32 | 327,680 | 160 | 655,360 |
| 128 | 1,310,720 | 640 | 2,621,440 |

- **`shared` (default):** CUDA D→H to the outbound pinned pointer → TT H→DRAM from that pointer → TT DRAM→H into the return pinned pointer → CUDA H→D from that pointer. **Zero explicit application payload copies** inside the interval. TT uses the host addresses as ordinary CPU pointers. This is not peer DMA or an end-to-end zero-copy path.
- **`staged` (optional control):** the same four synchronized transfer legs, with one explicit `memmove` to a separate pageable TT-side staging buffer on the outbound path and another from a separate TT-side staging buffer into pinned CUDA memory on the return path. The report records each call's wall time, their per-sample sum, and `2 × bytes_per_leg` copied by the application. Staged and shared results are separate experiments, not interchangeable samples.
- **Runtime staging:** the raw TT `MeshCommandQueue` calls do not supply a TT `PinnedMemory` object. The local TT sources show writes forwarded through `write_shard_to_device`/`write_to_device_buffer` and reads through the completion queue/readback copy path (`tt_metal/distributed/mesh_command_queue_base.cpp:290–343,448–526`, `tt_metal/distributed/fd_mesh_command_queue.cpp:908–1040`, and `tt_metal/impl/dispatch/cq_backing.cpp:454,531` in the checkout identified in [hardware.md](hardware.md#checkout-revisions-local-no-fetch)). Such driver/runtime copying and dispatch are included in the corresponding TT wall timings, not independently measured here. Application copy counts exclude that hidden traffic, helper metadata and untimed preparation/readback.

## Timing and checks

The wall clock is Python `perf_counter_ns`: start immediately before CUDA D→H submission and stop after CUDA H→D completion. Both CUDA legs use an async driver call **followed by default-stream synchronization**. Both TT legs use the blocking mesh queue API. The interval includes host call/dispatch overhead and the explicit staging copies if selected. There is no intentional overlap. Four device legs each carry the table's `bytes_per_leg` logical payload. The modeled CUDA→P150→CUDA round-trip payload is `2 × bytes_per_leg`, not `4 ×` (the latter counts payload at all four API boundaries). Neither quantity is measured link traffic.

Contexts and per-size buffers are created outside the interval. Before each trial, the harness seeds the CUDA source with deterministic, trial-changing finite BF16 words, poisons the separate destination and host buffers, and syncs. After the interval it reads the **CUDA destination** back separately and compares every byte. The first failure aborts, including during warmup; there are no discarded failed samples or automatic retries. Generation, seeding, poison, validation readback, comparison, summaries and teardown are untimed. These excluded operations still affect cache and system state; this is a serial, warm-buffer microbenchmark, not a cold-start, routing, expert, or overlap benchmark.

`result.json` gives raw integer nanoseconds and nearest-rank p50/p95/p99 for every stage, explicit CPU-copy sum and full RTT at each size. RTT percentiles are taken from full trial intervals, not summed leg percentiles. Defaults: 20 discarded warmups and 1,000 measured trials **per size**; all trials are validated. Very small sample counts make high percentiles uninformative. `result.json` is published only after the worker exits zero and the target postflight passes. Even a valid-looking `candidate.json` from an interrupted process is not a result. This distinction matters: the old CUDA-plus-two-TT worker verified all data then exited via `SIGSEGV` in TT teardown ([coexistence finding](coexistence.md#teardown-blocker-and-evidence)). This probe's one-TT/native-wrapper teardown is unverified on hardware.

## Reproduce

Offline from the lab root (no accelerator imports/device checks in these commands):

```bash
python3 -B -m unittest discover -s probes/host_echo -p 'test_*.py' -v
python3 -B probes/host_echo/host_echo.py build
```

The offline build consumes the existing TT-Metal `build-arch` compiler flags, headers and libraries read-only; it compiles/links only and prints the path to `libhost_echo.so` below `.scratch/host-echo/build-*/`. This task's compile/link succeeded; its [build log](../.scratch/host-echo/build-fxcjofm0/build.log) and [offline mock results](../.scratch/host-echo/mock-tests.log) are local artifacts. The tests exercise both paths at all seven sizes, a deterministic clock for stage and warmup boundaries, nearest-rank math, stale/corrupt/dropped data, bus-map and live-entry guards, and publication suppression after a mock worker crash. They do not exercise CUDA/TT ABI calls or memory transfers on devices.

**Future live run only after separate campaign authorization:** use the recorded lab machine and compatible prebuilt TT checkout/libraries (including its existing `python_env/bin/python` with PyYAML), Linux CUDA driver and `libcuda.so.1`, `nvidia-smi`, `fuser`, accessible PCI sysfs and TT ASIC `by-id`, and sufficient DRAM/VRAM and pinned-memory budget. At maximum size the pair of CUDA pinned buffers occupies 2.5 MiB of payload space, apart from runtime host allocations. Confirm the topology/identity and an idle reserved window with the operator for the target CUDA device and TT subsystem (including potential competing users or hidden holders); a bare `fuser` snapshot cannot prove exclusivity. Ensure the 4060 Ti and the non-selected P150 are not assigned to the workload. With an authorized sandbox, apply device-node restrictions compatible with the existing driver/runtime. Do not relax identity guards or use resets to make the probe pass. Run one BDF per process; inspect log and state before scheduling another. Example for **one** authorized link:

```bash
ADAPTER=/absolute/path/from/the/build/command/libhost_echo.so
python3 -B probes/host_echo/host_echo.py run --adapter "$ADAPTER" \
  --tt-bdf 0000:19:00.0 --host-path shared --warmup 20 --samples 1000 --confirmed-idle
```

For `0000:49:00.0` use a separate authorized run. Logs, descriptor/temp, firmware/JIT cache paths, and results use `.scratch/host-echo/run-*/`; CUDA and TT are initialized only inside the guarded child, and kernel core dumps are disabled there. A real run will still use normal driver facilities (including TT UMD shared-memory locks and volatile firmware/device initialization). An error, hang or abnormal exit is a campaign stop for operator review, not permission to retry or reset. Keep the TT checkout and shared libraries read-only. No benchmark, install, reset, device discovery, or device open was performed for this offline deliverable.
