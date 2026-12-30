# T024 — Independent Multicore Gate Projection Correctness Review

**Review scope:** Offline static, source-level, numerical, and cross-compilation audit of `probes/gate_multicore/` against T017 (`probes/bfp2_long/`), T022 fixtures (`.scratch/T022/`), T023 offline artifacts (`.scratch/T023/`), and pinned TT-Metal checkout `cbd2992f8c73d2f440aa67626cb841eb1510b814` (`/home/thebe/ResourceVol/repos/FROM-GITHUB/tenstorrent/tt-metal`). No accelerator devices were opened or enumerated, no physical execution was performed, and no existing implementation or TT-Metal files were modified.

---

## 1. Executive Summary and Launch-Readiness Verdict

**Verdict: `READY WITH CONDITIONS`**

### Summary
An independent line-by-line review of the host program factory (`probes/gate_multicore/metal_host.cpp`), the three device kernels (`probes/gate_multicore/kernels/{reader,compute,writer}.cpp`), the T022 real-weight fixtures (`.scratch/T022/manifest.json`), and the pinned TT-Metal implementation found **no functional blockers** in the multicore mapping, DRAM interleaved addressing, 320-byte `Bfp2_b` page handling, circular buffer protocol, NoC barriers, compute kernel semantics, or host tilize/untilize/control-decode logic.

Independent offline verification performed during this review established:
1. **Device kernel compilation (new evidence beyond T023):** Using the pinned Blackhole SFPI cross-compiler (`runtime/sfpi/compiler/bin/riscv-tt-elf-g++`) with the exact Blackhole Tenstorrent flags from T017 (`-Wall -Werror -std=c++17 -mcpu=tt-bh`, `NUM_DRAM_BANKS=8`, `NUM_L1_BANKS=110`), `reader.cpp` compiles cleanly for NCRISC for both the BF16 control CTAs (`2,2048,2,2048`) and mixed `Bfp2_b` CTAs (`2,2048,2,320`), and `writer.cpp` compiles cleanly for BRISC (`2,2048`) with zero warnings and exit status `0` (artifacts in `.scratch/T024/jit_check/`). `compute.cpp` is byte-identical (`diff` exit `0`, SHA-256 `ce3e1d5a0293d7310a486af062ea2e1114f23cfd48e86d174ff093d39f751b27`) to the silicon-verified T017 kernel (`probes/bfp2_long/kernels/compute.cpp`).
2. **Fixture and artifact integrity:** All 16 T022 binaries match `.scratch/T022/manifest.json` byte-for-byte, and all 8 entries in `.scratch/T023/metal-host.sha256` pass `sha256sum -c`. In `gate.bfp2`, all 737,280 exponent bytes lie in `[119, 124]` (unbiased `[-8, -3]`), zero bytes have `e == 0` or `e == 255`, and zero 2-bit codes equal `2`.
3. **Actual P150a worker grid verified:** The reserved P150a card (`0000:19:00.0`) has `harvest_mask: 192` (`0b11000000`, 2 harvested Tensix columns), which maps in `tt_metal/core_descriptors/blackhole_140_arch.yaml:60-66` to `compute_with_storage_grid_size() = 11x10` (110 cores, matching T017's `-DNUM_L1_BANKS=110`). Read-only offline execution of `.scratch/T023/metal_host` with `11x10` passed all host checks.

### Required Conditions Before Physical Launch
1. **Build and seal a separate physical artifact + audited one-shot launcher** (as already deferred by T023): compile with `-DT023_ENABLE_PHYSICAL=1` into a dedicated campaign directory, verify SHA-256 of the binary, kernels, libraries, and T022 fixtures immediately before launch, use a lab-backed writable `/tmp` mount, preserve the four shared writable `/dev/shm/TT_UMD_LOCK.*_0_PCIe` host inodes, set `TT_METAL_ENABLE_BLACKHOLE_DRAM_PROGRAMMABLE_CORES=0`, enforce bounded timeouts, and obtain fresh exclusive operator authorization.
2. **Pass the actual P150a grid `11x10` (not `8x9`)** to `metal_host` and validate `11x10` in offline preflight checks; passing T023's modeled `8x9` will immediately fail `metal_host.cpp:127`.
3. **Explicitly decide on `fp32_dest_acc_en` before sealing the launch manifest:** On dense real weights with `K = 5120`, keeping `.fp32_dest_acc_en = false` exposes both the BF16 control and `Bfp2_b` runs to 16-bit BF16 destination accumulation drift that can approach or breach `rel L2 <= 0.10` / `max_abs <= 0.75` if Blackhole FPU's 16-bit Dest accumulation has truncation bias (see **HIGH-1**). Either keep `.fp32_dest_acc_en = false` intentionally for the first parity run while recognizing a BF16-control numerical failure may reflect 16-bit Dest precision rather than a kernel bug, or switch to `.fp32_dest_acc_en = true` as a clean 1-line pre-launch improvement (declared upfront as a config change, without relaxing thresholds).

---

## 2. Findings by Severity

### BLOCKER
None verified. No functional correctness defect was found that would cause memory corruption, deadlock, illegal DRAM/L1 addressing, out-of-bounds page access, kernel compile failure, or wrong tile/face mapping.

---

### HIGH

#### [HIGH-1] Dense `K = 5120` Accumulation with `fp32_dest_acc_en = false` Risks Failing the `0.10 / 0.75` Gate on Both BF16 Control and `Bfp2_b` (Verified Risk; Hardware Rounding Mode Unverified Offline)
- **Files and lines:**
  - `probes/gate_multicore/metal_host.cpp:85` (`ComputeConfig{.math_fidelity=MathFidelity::HiFi4,.fp32_dest_acc_en=false,.compile_args={1,KT,1}}`)
  - `probes/gate_multicore/metal_host.cpp:94-98` (`compare()`, thresholds `rel <= 0.10` and `maxabs <= 0.75`)
  - `probes/gate_multicore/kernels/compute.cpp:58-71` (160 sequential `matmul_tiles` accumulations into DST tile `0`)
- **TT-Metal source references:**
  - `tech_reports/op_kernel_dev/accuracy_tips/accuracy_tips.md:51-56` and `tech_reports/op_kernel_dev/accuracy_tips/images/matmul_acc_vs_k.png`
  - `tech_reports/matrix_engine/matrix_engine.md:79-84`
  - `tt_metal/tt-llk/tt_llk_blackhole/llk_lib/llk_math_common.h:48-49` (`ALU_ACC_CTRL_Fp32_enabled`)
  - `tt_metal/tt-llk/tt_llk_blackhole/common/inc/cunpack_common.h:761,841` (`ALU_ROUNDING_MODE_Fpu_srnd_en = false`)
- **Explanation:**
  T017 (`probes/bfp2_long/main.cpp:79`) passed exact comparison at `K = 5120` with `fp32_dest_acc_en = false` ONLY because T015's sparse `{-1, 0, 1}` fixture was constructed so every partial sum remained an exact integer `<= 256` (`probes/bfp2_long/fixtures.py:120`), suffering zero BF16 rounding. The T022 real-gate fixture has dense standard-normal BF16 activations and 55.1% nonzero `Bfp2_b` weights (`|w| ∈ [3.91e-3, 1.25e-1]`, RMS `2.01e-2`), accumulated over `Kt = 160` tiles (`320` `K = 16` MVMUL face steps).
  - TT-Metal's own empirical plot (`accuracy_tips/images/matmul_acc_vs_k.png`) shows `HiFi4` with `fp32_dest_acc_en = false` reaching **~0.075 relative L2 at `K = 5000`** and **~0.12 at `K = 6000`**, whereas `HiFi4` with `fp32_dest_acc_en = true` tracks PyTorch FP32 at **~0.0018** across all `K <= 10000`.
  - Independent numerical modeling on the exact T022 fixtures (`.scratch/T024/audit_numerics.py`) yields:

| Active rows | Oracle RMS / Max Abs | `FP32 Dest -> BF16` (`fp32_dest_acc_en=true`) | `BF16 Dest K=16` RNE model | `BF16 Dest K=16` RTZ (trunc) model |
|---:|---:|---:|---:|---:|
| 1 | 1.364 / 4.796 | rel L2 `0.00166` / max `0.0151` | rel L2 `0.0221` / max `0.1786` | rel L2 `0.3917` / max `1.7148` |
| 2 | 1.422 / 5.284 | rel L2 `0.00170` / max `0.0153` | rel L2 `0.0212` / max `0.1836` | rel L2 `0.3884` / max `2.0890` |
| 4 | 1.446 / 5.259 | rel L2 `0.00166` / max `0.0154` | rel L2 `0.0211` / max `0.1987` | rel L2 `0.3840` / max `2.1727` |
| 8 | 1.426 / 5.590 | rel L2 `0.00166` / max `0.0156` | rel L2 `0.0213` / max `0.2925` | rel L2 `0.3851` / max `2.3810` |
| 32 | 1.440 / 6.465 | rel L2 `0.00166` / max `0.0156` | rel L2 `0.0212` / max `0.2889` | rel L2 `0.3860` / max `2.9152` |

  Under unbiased RNE-like 16-bit Dest rounding, `0.10 / 0.75` passes with 2.5×–4.5× margin; under RTZ/biased 16-bit Dest writeback (or compounded across HiFi4 passes), BOTH the BF16 control and `Bfp2_b` branches would fail `0.10 / 0.75` by ~3–4× despite correct kernel execution.
- **Expected failure mode:** BF16 control executes cleanly with finite outputs and zero padding, but fails `compare()` (`rel_l2 > 0.10` or `max_abs > 0.75`), causing `metal_host.cpp:127` to skip the `Bfp2_b` branch and exit `1`. Conversely, if it passes with `rel_l2 ~ 0.02–0.08`, the wide `0.10 / 0.75` gate cannot catch subtle 1–5% numerical errors.
- **Smallest recommended correction:**
  - Because each core computes only **1 output tile** (`Mt = 1, Nt = 1`), DST only needs 1 tile slot; `SyncHalf` with `fp32_dest_acc_en = true` provides 4 FP32 DST slots (still 4× headroom), requires zero changes to `compute.cpp`, `reader.cpp`, `writer.cpp`, or CB sizes, and lowers expected error by >10× (`rel_l2 ≈ 0.0017`, `max_abs ≈ 0.016`).
  - If T023's exact `fp32_dest_acc_en = false` configuration is kept for the initial parity smoke test, preserve the frozen `0.10 / 0.75` thresholds without post-hoc relaxation and record the actual BF16-control vs `Bfp2_b` error delta; if BF16 control alone breaches `0.10 / 0.75` while closely matching `Bfp2_b`, declare a separate follow-up experiment with `.fp32_dest_acc_en = true` (and tighter thresholds).
- **Suggested verification method:** On the first physical `rows=1` smoke run, inspect BF16 control `relative_l2` and `max_abs` directly against the table above; in any follow-up with `.fp32_dest_acc_en = true`, verify `chlkc_descriptors.h` emits `DST_ACCUM_MODE = true` and `pack_src_format[16]` reflects FP32-to-BF16 packing.

---

#### [HIGH-2] Live P150a Grid Is `11x10` (Non-Rectangular 72-Core Mapping), Whereas T023 Offline Evidence Only Tested `8x9` (Verified Operational Trap / Coverage Gap)
- **Files and lines:**
  - `probes/gate_multicore/metal_host.cpp:76,110,127` (`require(actual_grid.x==gx&&actual_grid.y==gy,"live grid differs from approved grid")`)
  - `probes/gate_multicore/metal_offline.sh:29` (passes `8x9`)
  - `probes/gate_multicore/offline.py:42` (tests `layout((8,9))`)
  - `reports/gate-multicore.md:13`
- **TT-Metal source references:**
  - `tt_metal/core_descriptors/blackhole_140_arch.yaml:60-66` (`2xharvested`, `col`, `1` HW CQ -> `start: [0, 0]`, `end: [10, 9]`, i.e., `11x10 = 110` cores)
  - `tt_metal/llrt/core_descriptor.cpp:139-148,186-200` (`popcount(harvest_mask) == 2` -> `2xharvested`)
  - `tt_metal/impl/device/device.cpp:724-737`
  - `.scratch/T017/authorized-sequence/k5120/tmp/umd_6hRs8l/cluster_descriptor.yaml:27` (`harvest_mask: 192` = `0b11000000`) and `.scratch/T017/authorized-sequence/k5120/device.log:32` (`-DNUM_L1_BANKS=110`)
- **Explanation:**
  The reserved P150a (`0000:19:00.0`) has 2 harvested Tensix columns (`harvest_mask = 192`), leaving 12 active Tensix columns minus 1 dispatch column = **`11x10`** logical compute-with-storage workers. All T023 offline checks passed `8x9` (1 rectangle: `[(0,0)-(7,8)]`). On the real `11x10` grid, `cores(11, 10)` maps `nt = 0..71` onto an L-shaped 2-rectangle core set: `[(0,0)-(10,5)]` (66 cores) + `[(0,6)-(5,6)]` (6 cores).
  - Our offline check confirmed that `.scratch/T023/metal_host ... 11x10 --check-descriptor ...` succeeds, and TT-Metal's `add_circular_buffer()` (`program.cpp:1550`) and `KernelGroup::KernelGroup()` (`program.cpp:1092`) both merge the 72 single-core ranges into those 2 disjoint rectangles cleanly.
- **Expected failure mode:** Launching the physical binary with T023's `8x9` argument will fail immediately after `create_unit_mesh()` with `"live grid differs from approved grid"`, wasting a one-shot authorization.
- **Smallest recommended correction:** Configure the physical launcher with `11x10` for `0000:19:00.0` (verified against `harvest_mask` in preflight/descriptor) and include `11x10` in the pre-launch offline validation suite.
- **Suggested verification method:** Run `metal_host <rows> <fixtures> <kernels> 11x10 --check-descriptor <saved.yaml>` offline for all row counts and verify `actual_grid == (11, 10)` in the first physical smoke log.

---

### MEDIUM

#### [MEDIUM-1] Exception Path Inside `run()` Destroys `MeshBuffer`s and `MeshWorkload` Before Queue Drain or `dev->close()` (Verified Lifetime Hygiene Defect)
- **Files and lines:**
  - `probes/gate_multicore/metal_host.cpp:77-92` (`A, B, C, workload` local to `run()`, non-blocking `EnqueueMeshWorkload(cq, workload, false)` at line 89 before blocking `EnqueueReadMeshBuffer` and `Finish`)
  - `probes/gate_multicore/metal_host.cpp:127-128` (`catch(...)` calls `dev->close()` without draining)
- **TT-Metal source references:**
  - `tt_metal/distributed/mesh_buffer.cpp:402` (`MeshBuffer::~MeshBuffer() { deallocate(); }`)
  - `tt_metal/distributed/mesh_device.cpp:1200-1260` (`MeshDeviceImpl::close_impl`)
  - `tt_metal/distributed/fd_mesh_command_queue.cpp:232-251` (`FDMeshCommandQueue::~FDMeshCommandQueue` calls `clear_expected_num_workers_completed()` unless an exception/ECC-halt state was recorded)
- **Explanation:**
  On normal completion and on comparison-failure early exit, `run()` calls blocking `EnqueueReadMeshBuffer(cq, out, C, true)` followed by `Finish(cq)` before `A`, `B`, `C`, and `workload` go out of scope, and the outer block drains again before `dev->close()` and `dev.reset()`. That normal path is strictly compliant with `reports/mesh-lifetime.md`.
  However, if an exception is thrown inside `run()` **after** `EnqueueMeshWorkload(cq, workload, false)` and **before** `Finish(cq)` completes (for example, inside `EnqueueReadMeshBuffer`), C++ stack unwinding destroys `C`, `B`, `A`, and `workload` while device work may still be queued/in-flight, before `catch(...)` invokes `dev->close()`. (By contrast, if `untilize_nfaces` throws at line 91, `Finish(cq)` has already completed.)
- **Expected failure mode:** Under a host-side exception during readback or enqueue, host allocator metadata for `A`/`B`/`C` is freed while the CQ is still active, risking noisy teardown warnings or secondary faults during `dev->close()`. (If the device itself hung, `Finish(cq)` would block until the external `timeout` kills the process, which is expected under the bounded launcher.)
- **Smallest recommended correction:** Change `EnqueueMeshWorkload(cq, workload, false)` to blocking (`true`) or wrap the post-enqueue region in `run()` with a best-effort `Finish(cq)` guard before buffer destruction only when appropriate (note: blocking `EnqueueMeshWorkload(..., true)` adds negligible overhead for a single-shot diagnostic and guarantees execution finishes before `EnqueueReadMeshBuffer` is even entered).
- **Suggested verification method:** Code inspection plus offline unit test of exception paths; confirm clean close/release markers on physical execution.

---

#### [MEDIUM-2] Host Binary Does Not Verify Fixture SHA-256s or `TT_METAL_ENABLE_BLACKHOLE_DRAM_PROGRAMMABLE_CORES=0` (Verified Launch-Boundary Gap)
- **Files and lines:**
  - `probes/gate_multicore/metal_host.cpp:48-68` (checks file byte sizes and data validity, not SHA-256)
  - `probes/gate_multicore/metal_host.cpp:124` (checks `TT_VISIBLE_DEVICES`, `TT_METAL_SIMULATOR`, `TT_METAL_MOCK_CLUSTER_DESC_PATH`, `TT_METAL_EMULE_MODE`)
- **TT-Metal source references:**
  - `tt_metal/llrt/rtoptions.cpp:60-63,1131-1137`
  - `tt_metal/impl/context/metal_env.cpp:124-139,271-277` (when unset on Blackhole with FW >= 19.12.0.0 — P150a runs 19.17.1 — DRAM programmable cores are auto-enabled!)
- **Explanation:**
  1. `metal_host.cpp` does not hash `gate.bfp2`, `input-r*.bf16`, or `oracle-packed-r*.f32` (already noted in `reports/gate-multicore.md:31`). A wrong-version fixture with matching dimensions would pass size/finiteness checks.
  2. Both T010 (`reports/bfp2-device.md:52`) and T017 (`device.log:22`) explicitly set `TT_METAL_ENABLE_BLACKHOLE_DRAM_PROGRAMMABLE_CORES=0` to keep the runtime HAL strictly on Tensix/Eth without bringing up DRAM programmable cores. Leaving it unset on FW `19.17.1` changes the HAL initialization path relative to T010/T017.
- **Expected failure mode:** Silent fixture drift if an operator points at stale files, or an unintended change in Blackhole HAL initialization (enabling DRISC cores unused by this probe) if the launcher omits `TT_METAL_ENABLE_BLACKHOLE_DRAM_PROGRAMMABLE_CORES=0`.
- **Smallest recommended correction:** Enforce both in the physical one-shot launcher (matching `scripts/run_bfp2_t017.sh`): run `sha256sum -c` on a sealed manifest covering binary, kernels, shared libs, and `.scratch/T022` fixtures immediately before launch, and export `TT_METAL_ENABLE_BLACKHOLE_DRAM_PROGRAMMABLE_CORES=0`.
- **Suggested verification method:** Verify launcher preflight fails on a mutated fixture hash and verify the device log prints `TT_METAL_ENABLE_BLACKHOLE_DRAM_PROGRAMMABLE_CORES=0 — force disabling DRAM programmable cores`.

---

### LOW

#### [LOW-1] Missing `e == 0` Exponent Guard in Host BF16 Control Decoder (`metal_host.cpp:63`)
- **Files and lines:** `probes/gate_multicore/metal_host.cpp:61-65`
- **TT-Metal / reference source:** `probes/bfp2_host/run.py:115-116` (`require(1 <= exponent <= 254, ...)` when `code != 0`); `tt_metal/impl/data_format/bfloat2.cpp:209-240`
- **Explanation:** Line 63 checks `require(code != 2 && e != 255, "invalid packed gate")` and constructs `uint16_t v = code == 0 ? 0 : uint16_t((e << 7) | (code == 3 ? 0x8000 : 0))`. If a future packed weight file contained `code != 0` with `e == 0`, this would silently produce `±0.0` in BF16 instead of rejecting a non-normal exponent. **Verified not triggered on T022:** all exponents in `.scratch/T022/gate.bfp2` are in `[119, 124]`, and the generated control tensor matches `control_reference.py` byte-for-byte (`SHA-256 20c4249a82e2b3c73be9ff7528b9c079ad35433241e19143aa2ddce6ed990dea`).
- **Expected failure mode:** None on T022 fixtures; silent zeroing of denormal-exponent nonzeros on hypothetical malformed future fixtures.
- **Smallest recommended correction:** Change line 63 guard to `require(code != 2 && (code == 0 || (e >= 1 && e <= 254)), "invalid packed gate");`.
- **Suggested verification method:** Add a 1-byte negative unit test (`e = 0, code = 1`) in offline checks.

---

#### [LOW-2] Sparse Physical Audit Milestones Compared to T017 (`metal_host.cpp:40-42,89,125-129`)
- **Files and lines:** `probes/gate_multicore/metal_host.cpp:40-42,89,125-129` vs `probes/bfp2_long/main.cpp:53,171,173,177,186,189`
- **TT-Metal source references:** N/A (host audit hygiene; see `reports/bfp2-long-device.md:27,32`).
- **Explanation:** Unlike `probes/bfp2_long/main.cpp`, `metal_host.cpp` does not print `RLIMIT_CORE=0/0 PR_GET_DUMPABLE=0`, descriptor path / logical chip ID, `unit mesh open returned`, stage labels (`begin BF16 control` / `begin BFP2_B`), `workload enqueue returned; reading output`, or `queues drained; closing mesh`. Both stages emit the identical line `"enqueue workload\n"` (`metal_host.cpp:89`). Also `compare()` (`metal_host.cpp:94`) does not assert `got.size() == ref.size()`.
- **Expected failure mode:** No functional failure; reduced diagnostic clarity if a timeout or fault occurs between open, JIT, control execution, packed execution, readback, and close.
- **Smallest recommended correction:** Add the 5–6 T017-style milestone `std::cout` prints (and `require(got.size() == ref.size(), ...)` in `compare()`).
- **Suggested verification method:** Inspect stdout in offline and first physical smoke logs.

---

#### [LOW-3] `CoreRangeSet` Constructed Unmerged From 72 Single-Core Ranges (`metal_host.cpp:76`)
- **Files and lines:** `probes/gate_multicore/metal_host.cpp:76` (`std::vector<CoreRange> ranges; for(auto c:cs) ranges.emplace_back(c,c); CoreRangeSet all(std::move(ranges));`)
- **TT-Metal source references:** `tt_metal/common/core_coord.cpp:168-196` (`CoreRangeSet(ttsl::Span<const CoreCoord>)` builds merged rectangles directly) vs `core_coord.cpp:204-206` (`CoreRangeSet(std::vector<CoreRange>&&)` keeps all 72 unmerged 1×1 ranges); `tt_metal/impl/program/program.cpp:1092,1550` (both `KernelGroup` and `CircularBufferImpl` merge ranges internally).
- **Explanation:** Constructing `CoreRangeSet` from 72 single-core `CoreRange`s triggers O(N²) overlap validation and stores 72 ranges on `Kernel::core_range_set_`, although `ProgramImpl::add_circular_buffer` and `KernelGroup` both call `merge` so runtime dispatch still uses 1–2 rectangles.
- **Expected failure mode:** Minor host-side setup overhead only; no functional failure.
- **Smallest recommended correction:** Replace lines 76's range loop with `CoreRangeSet all(ttsl::Span<const CoreCoord>(cs));` (or `all = all.merge_ranges();`).
- **Suggested verification method:** Verify `all.num_cores() == 72` and `all.ranges().size() == 2` on `11x10` (`1` on `8x9`).

---

### PERFORMANCE ONLY

> **Note:** Performance observations below are strictly separated from correctness. None of these affect functional correctness or launch readiness for a correctness smoke test, and none should be implemented in T024.

#### [PERF-1] 72× Redundant Activation Reads Dominate DRAM Traffic (86.0% of Total BFP2_B Traffic) and Create a 72-Way DRAM Bank Hotspot
- **Files and lines:** `probes/gate_multicore/kernels/reader.cpp:12-16`
- **TT-Metal source references:** `tt_metal/hw/inc/internal/dataflow/dataflow_api_addrgen.h:19-43` (DRAM bank = `page_id % NUM_DRAM_BANKS`, with `NUM_DRAM_BANKS = 8` on Blackhole).
- **Theoretical DRAM traffic analysis:**

| Buffer / Traffic Component | Unique Size | Issued DRAM Traffic (72 Workers) | Bank Distribution (`NUM_DRAM_BANKS = 8`) |
|---|---:|---:|---|
| `A` (`160 × 2048 B`, BF16) | 327,680 B (320.0 KiB) | **23,592,960 B (22.50 MiB)** | All 72 workers read page `kt` from **1 bank (`kt % 8`) simultaneously** |
| `B` packed (`11,520 × 320 B`, `Bfp2_b`) | 3,686,400 B (3.52 MiB) | 3,686,400 B (3.52 MiB) | `(kt*72 + nt) % 8 == nt % 8`: **9 workers/bank**, balanced across all 8 banks |
| `B` control (`11,520 × 2048 B`, BF16) | 23,592,960 B (22.50 MiB) | 23,592,960 B (22.50 MiB) | `(kt*72 + nt) % 8 == nt % 8`: **9 workers/bank**, balanced across all 8 banks |
| `C` (`72 × 2048 B`, BF16) | 147,456 B (144.0 KiB) | 147,456 B (144.0 KiB) | 9 writes/bank, disjoint |
| **Total (`Bfp2_b` path)** | **4,161,536 B (3.97 MiB)** | **27,426,816 B (26.16 MiB)** | **6.59× amplification; 86.0% is redundant `A` reads** |
| **Total (BF16 control path)** | **24,068,096 B (22.95 MiB)** | **47,333,376 B (45.14 MiB)** | **1.97× amplification; 49.8% is redundant `A` reads** |

- **Observation:** For `Bfp2_b`, redundant `A` reads erase almost the entire 6.4× memory-bandwidth savings of 2-bit weights (26.16 MiB issued vs 3.97 MiB unique; even worse than BF16 unique weight size!). Because `A` is only **320 KiB** total, future optimization should read each `A[kt]` once from DRAM (e.g., via 1–8 DRAM-adjacent sender cores) and **NoC-multicast** `A[kt]` to the 72 worker cores (or pre-broadcast/L1-shard `A` across cores), cutting total `Bfp2_b` DRAM traffic by **6.59×** and eliminating the 72-way single-bank hotspot.

#### [PERF-2] Single-Buffered CBs and Synchronous Per-Page NoC Read Barriers Prevent Compute/DMA Overlap
- **Files and lines:** `probes/gate_multicore/metal_host.cpp:80-81`; `probes/gate_multicore/kernels/reader.cpp:13-16`
- **Observation:** CB0, CB1, and CB16 are allocated with 1 tile each (4.4 KiB/core mixed, 6.1 KiB/core control out of ~1.5 MiB L1/core), and `reader.cpp` issues `noc_async_read_barrier()` after reading `A[kt]` and again after reading `B[kt*72+nt]`. Compute (`TRISC`) and reader (`NCRISC`) strictly serialize on every tile, and `A`/`B` reads within a `kt` step do not overlap. Future optimization: double-buffer CB0/CB1 (2–4 tiles each), reserve both CB0 and CB1 before issuing both `noc_async_read_page` calls, and wait on a single `noc_async_read_barrier()` per step (or batch multiple `kt` tiles per barrier).

#### [PERF-3] Padded-Row Compute Overhead, Multi-Tile Output Blocking, and Non-Contiguous CB Indices
- **Files and lines:** `probes/gate_multicore/metal_host.cpp:80-81,85`; `probes/gate_multicore/kernels/compute.cpp:55-86`
- **Observation:**
  - For decode (`rows = 1`), 31 of 32 tile rows are zero-padded (23.59 MFLOPs useful vs 754.97 MFLOPs computed; 32× padding overhead on `A`). Future decode kernels can use tiny tiles (`16×32` or `1×32` where supported for `Bfp2_b`, or `in0` row-height specialization) and DRAM-sharded weights (`device->get_optimal_dram_bank_to_logical_worker_assignment`).
  - CB indices `{0, 1, 16}` trigger TT-Metal's non-contiguous CB index debug note (`tt_metal/impl/program/program.cpp:1354-1401`); using `{0, 1, 2}` trims per-core CB dispatch config size slightly (purely a minor dispatch micro-optimization).

---

## 3. Checklist of Verified Invariants

| # | Review Area | Status | Verified Evidence |
|---|---|---|---|
| 1 | **Program factory** | **PASS (with grid condition HIGH-2)** | `cores(gx, gy)` generates 72 unique `(n % gx, n / gx)` coords inside `[0, gx) × [0, gy)`. `CoreRangeSet` has `num_cores() == 72`; `add_circular_buffer` (`program.cpp:1550`) and `KernelGroup` (`program.cpp:1092`) merge into 1–2 rectangles (`[(0,0)-(10,5)] + [(0,6)-(5,6)]` on Blackhole `11x10`). Reader (`RISCV_1`), writer (`RISCV_0`), and compute (`TRISC`) run on disjoint processors on all 72 cores. Each core `cs[nt]` gets distinct `nt ∈ [0, 71]` with zero overlapping writes. |
| 2 | **DRAM addressing** | **PASS** | `MeshBuffer::create` uses `ReplicatedBufferConfig` + `DeviceLocalBufferConfig{.page_size=page, .buffer_type=BufferType::DRAM}` (default `TensorMemoryLayout::INTERLEAVED`, `mesh_buffer.hpp:31-37`). Sizes: `A = 160 × 2048 = 327,680 B`, `B_bfp2 = 11,520 × 320 = 3,686,400 B`, `B_ctrl = 11,520 × 2048 = 23,592,960 B`, `C = 72 × 2048 = 147,456 B` — all exact multiples of `page_size` and Blackhole `DRAM_ALIGNMENT = 64 B` (`320 = 5 × 64`, `noc_parameters.h:379,391`). `TensorAccessorArgs(*MeshBuffer)` emits `{IsDram(2), aligned_page_size}` (`tensor_accessor_args.cpp:107-124,140-143,193`); device `TensorAccessor(args, base_addr)` inherits `InterleavedAddrGen<true>` with `page_size = AlignedPageSize` (`tensor_accessor.h:547-557`). All 160 A pages, 11,520 B pages, and 72 C pages are strictly in-bounds; `address() <= UINT32_MAX` checked at `metal_host.cpp:86`. |
| 3 | **Circular buffers** | **PASS** | Per-core local L1 CBs (not globally allocated, `circular_buffer_config.cpp:46-50`). Formats: CB0 `Float16_b` (2048 B), CB1 `Bfp2_b` (320 B) or `Float16_b` (2048 B), CB16 `Float16_b` (2048 B). All page sizes divisible by Blackhole `L1_ALIGNMENT = 16 B` (`noc_parameters.h:375,383`). Exact balance: reader reserves/pushes 160×1 on CB0 and CB1; compute waits/pops 160×1 on CB0 and CB1 and reserves/pushes 1×1 on CB16; writer waits/pops 1×1 on CB16. Single-page producer-consumer protocol matches T017 identically; deadlock-free. |
| 4 | **Reader kernel** | **PASS** | `reader.cpp` compiles cleanly for Blackhole NCRISC (`-Wall -Werror -std=c++17`) for both CTA sets (`2,2048,2,320` and `2,2048,2,2048`). `a_args` at CTA 0 and `b_args` at `a_args.next_compile_time_args_offset()` (offset 2) match `metal_host.cpp:82`. Runtime args `{aa, ba, nt}` match `metal_host.cpp:87`. Reads `A` page `kt` and `B` page `kt * 72 + nt` for `kt = 0..159`, with `noc_async_read_barrier()` before every `cb_push_back`. Shared read-only DRAM reads across 72 workers are functionally safe (hardware NoC/DRAM controllers arbitrate concurrent reads; contention is performance-only). |
| 5 | **Compute kernel** | **PASS (with precision risk HIGH-1)** | `probes/gate_multicore/kernels/compute.cpp` is **byte-identical** to silicon-proven `probes/bfp2_long/kernels/compute.cpp`. Compile-time args `{Mt=1, Kt=160, Nt=1}`. Uses `compute_kernel_hw_startup<SrcOrder::Reverse>(cb_in0, cb_in1, cb_out)` (correctly mapping `in0/BF16 -> SrcB` and `in1/Bfp2_b -> SrcA`, `compute_kernel_hw_startup.h:68-75`) and `matmul_init(cb_in0, cb_in1)`. Proper DST lifecycle: `tile_regs_acquire` -> 160× `matmul_tiles(cb_in0, cb_in1, 0, 0, 0)` -> `tile_regs_commit` -> `tile_regs_wait` -> `cb_reserve_back`/`pack_tile(0, cb_out)`/`cb_push_back` -> `tile_regs_release`. HiFi4 configured; `fp32_dest_acc_en = false` precision risk documented in **HIGH-1**. |
| 6 | **Writer kernel** | **PASS** | `writer.cpp` compiles cleanly for Blackhole BRISC (`-Wall -Werror -std=c++17`) with CTAs `2,2048`. Runtime args `{address, nt}` match `metal_host.cpp:87`. Waits on CB16 (1 page), writes to disjoint DRAM page `nt ∈ [0, 71]` via `noc_async_write_page(nt, out, get_read_ptr(16))`, completes with `noc_async_write_barrier()` (ensuring DRAM visibility before kernel exit and host readback), then `cb_pop_front(16, 1)`. |
| 7 | **Host & fixture layouts** | **PASS (minor guard LOW-1)** | `input-r*.bf16` is 160 row-major 32×32 BF16 pages (`gate_fixture/run.py:62`); `metal_host.cpp:56-58` converts each tile with `tilize_nfaces` and verifies all 1,024 face-order positions `(2*(r/16)+c/16)*256 + (r%16)*16 + c%16` bitwise. `gate.bfp2` is `kt*72+nt` page-ordered, 64 exponent bytes + 256 packed 2-bit code bytes in face order (`gate_fixture/run.py:21-29`, verified against T007 scalar decoder & Metalium packer in `bfloat2.cpp`). C++ BF16 control decode matches independent NumPy vectorized reference byte-for-byte (`SHA-256 20c4249a82e2b3c73be9ff7528b9c079ad35433241e19143aa2ddce6ed990dea`). Output readback unpacks 72 pages, applies `untilize_nfaces` (bijection verified at `metal_host.cpp:114-116`), and scatters tile `nt` to `logical[r*2304 + nt*32 + c]`. Active vs padded rows validated on inputs, oracles, and outputs. |
| 8 | **Resource lifetime** | **PASS on normal/fail paths (exception gap MEDIUM-1)** | Normal and comparison-failure paths follow `reports/mesh-lifetime.md`: blocking `EnqueueReadMeshBuffer`, `Finish(cq)` inside `run()`, local `MeshBuffer`/`MeshWorkload` release on return, outer `Finish(cq)`, explicit `dev->close()`, `dev.reset()`, and exit `0` only if `pass && closed`. Exception unwind inside `run()` noted in **MEDIUM-1**. |
| 9 | **Numerical acceptance criteria** | **CONDITIONAL (see HIGH-1)** | Thresholds (`rel L2 <= 0.10`, `max_abs <= 0.75`, finite outputs, exact numeric-zero padded rows) correctly compare against `oracle-packed-r*.f32` (not STQ, whose requantization rel L2 is `0.43–0.45`). Zero-reference norm is handled explicitly (`ref2 ? sqrt(err2/ref2) : (err2 ? INFINITY : 0)`). Defensible for a first `fp32_dest_acc_en = false` smoke test **only if** Blackhole FPU's 16-bit Dest rounding is near-unbiased (RNE-like, modeled `rel_l2 ≈ 0.021`, `max_abs ≈ 0.18–0.29`); not sufficient if hardware exhibits RTZ truncation bias (modeled `rel_l2 ≈ 0.39`, `max_abs ≈ 1.71–2.92`), and far looser than achievable with `fp32_dest_acc_en = true` (`rel_l2 ≈ 0.0017`, `max_abs ≈ 0.0156`). Do not relax thresholds after observing hardware results. |
| 10 | **Performance observations** | **Documented (PERF-1..3)** | Bottlenecks quantified above; 6.59× DRAM traffic amplification from 72× un-multicast `A` reads + single-buffered CBs + per-page read barriers. No performance changes made in T024. |

---

## 4. Remaining Uncertainties Requiring Physical Execution

1. **Blackhole FPU 16-bit Dest accumulation behavior at dense `K = 5120`:** Offline review cannot prove whether Blackhole's silicon FPU `MVMUL` with `DST_ACCUM_MODE = false`, `HiFi4`, and `ALU_ROUNDING_MODE_Fpu_srnd_en = false` behaves closer to our RNE model (`rel_l2 ≈ 0.021`, passes `0.10 / 0.75`) or suffers truncation bias across 320 face accumulations / 4 HiFi4 phases (fails `0.10 / 0.75`). Only silicon execution of the BF16 control and `Bfp2_b` stages resolves this.
2. **BF16-control vs `Bfp2_b` hardware equivalence on real exponent regime `[-8, -3]`:** T017 verified `Bfp2_b` silicon execution only at exponent `127` (`2^0`) with sparse `{-1, 0, 1}` weights. T022 exercises biased exponents `[119, 124]` (`2^-8` to `2^-3`) with dense BF16 activations across 72 cores; physical execution is needed to confirm Blackhole's `Bfp2_b` unpacker matches the decoded BF16 control across non-unit exponents and face boundaries under real dynamic range.
3. **Full TT-Metal JIT, program dispatch, and L1/DRAM allocation on 72 cores (`11x10` 2-rectangle `CoreRangeSet`):** While `reader.cpp` and `writer.cpp` cross-compiled cleanly offline with `riscv-tt-elf-g++`, end-to-end runtime linking, `chlkc_descriptors.h` generation, fast-dispatch command encoding for 72 per-core RTA vectors across a 2-rectangle `KernelGroup`, DRAM allocation of the 23.6 MiB control buffer + 3.7 MiB packed buffer, and multi-core `Finish()` / `MeshDevice::close()` teardown have never executed on silicon.
4. **72-way concurrent DRAM bank read latency and thermal/power behavior:** Concurrent lockstep reads of `A[kt]` from a single DRAM bank across 72 active Tensix cores should be functionally sound, but actual execution time and clean completion within the bounded launcher timeout require silicon confirmation.

---

## 5. Recommended First Physical Smoke Test

Execute **only after** fresh explicit operator authorization, exclusive single-card reservation of `0000:19:00.0`, and sealing a separate physical build (`-DT023_ENABLE_PHYSICAL=1`) and atomic one-shot launcher modeled on `scripts/run_bfp2_t017.sh`:

1. **Single minimal shape first (`rows = 1`):**
   - Start with `rows = 1` ONLY (`input-r1.bf16`, `gate.bfp2`, `oracle-packed-r1.f32`) in a single bounded invocation before attempting `rows ∈ {2, 4, 8, 32}`. `rows = 1` exercises all 72 cores, all 160 K-tiles, all 11,520 `Bfp2_b` pages, full untilization, active-row accuracy, AND 31 padded zero rows simultaneously.
2. **Exact launch configuration and guards:**
   - Grid argument: **`11x10`** (verified against `compute_with_storage_grid_size()` and `harvest_mask = 192`).
   - Environment: `TT_VISIBLE_DEVICES=0000:19:00.0`, `TT_METAL_ENABLE_BLACKHOLE_DRAM_PROGRAMMABLE_CORES=0`, fresh lab-local `TT_METAL_CACHE` / `HOME` / `TMPDIR`, lab-backed writable `/tmp`, read-only root, sole `/dev/tenstorrent/0`, original writable host inodes for `/dev/shm/TT_UMD_LOCK.*_0_PCIe`, no simulator/mock/emule env vars.
   - Preflight: verify BDF `0000:19:00.0`, ASIC `8FB73AF33254E512`, AICLK 800 MHz, `fuser` exit 1 (idle), clean kernel journal, and `sha256sum -c` on a sealed manifest covering the physical executable, kernels, `libtt_metal.so`, and all `.scratch/T022` fixtures.
   - Timeout: bounded external deadline (e.g., 115 s `TERM` + 5 s `KILL`, matching T017).
3. **Strict pass/stop gating:**
   - Stage 1: **BF16 control** must run first, report finite outputs, `padding_nonzero = 0`, `relative_l2 <= 0.10`, and `max_abs <= 0.75`. If it fails, skip `Bfp2_b`, drain, close cleanly, and stop (do not retry or relax thresholds; compare control error against the **HIGH-1** RNE/RTZ table to diagnose whether `fp32_dest_acc_en = true` is required in a separately declared follow-up experiment).
   - Stage 2: **`Bfp2_b` packed** runs only if Stage 1 passed, under the identical predeclared limits (`relative_l2 <= 0.10`, `max_abs <= 0.75`, `nonfinite = 0`, `padding_nonzero = 0`). Also record the difference between BF16 control and `Bfp2_b` metrics (expect them to be nearly identical if the `Bfp2_b` unpacker matches the BF16 control).
   - Postflight: verify `explicit close=1`, `mesh wrapper released`, process exit `0`, inspector `chlkc_descriptors.h` showing CB1 code `15` / `320` B for the mixed variant vs code `5` / `2048` B for control, zero holders/locks, and byte-identical pre/post kernel journal.
4. **Progression:** Only after `rows = 1` passes all numerical, JIT-descriptor, close, and postflight gates should a separately authorized follow-up sweep `rows ∈ {2, 4, 8, 32}` (and optionally evaluate `fp32_dest_acc_en = true` with tightened tolerances).
