# T025 — Multicore Gate Projection Corrections and Physical Launch Readiness

**Verdict: `READY FOR AUTHORIZED SINGLE-CARD SMOKE TEST`**

**Status:** All correctness, numerical-precision, grid-mapping, resource-lifetime, input-validation, and guarded-launch conditions from the [T024 independent review](gate-multicore-review.md) have been implemented and verified offline inside a device-free Bubblewrap sandbox under `.scratch/T025/`. No physical hardware was opened, enumerated, or executed. No prior reports or T022/T023/T024 artifacts were modified.

---

## 1. Disposition of T024 Findings

| T024 ID | Severity | Disposition | Exact Resolution / Rationale |
|---|---|---|---|
| **HIGH-1** | HIGH | **Resolved** | Enabled `.fp32_dest_acc_en = true` in `probes/gate_multicore/metal_host_t025.cpp:498` for both BF16 control and mixed `Bfp2_b` stages while retaining `MathFidelity::HiFi4`, BF16 activations, packed `Bfp2_b` / BF16 control weights, BF16 output, and unchanged thresholds (`rel L2 <= 0.10`, `max_abs <= 0.75`, finite outputs, exact zero padding). Verified against pinned Blackhole LLK sources and cross-compiled `compute.cpp` for TRISC0/1/2 with `DST_ACCUM_MODE = true`. |
| **HIGH-2** | HIGH | **Resolved** | Set expected physical grid to **`11x10`** (validated in `launch_config.json`, `run_gate_t025.sh`, and `validate_gate_t025.sh` across `rows ∈ {1, 2, 4, 8, 32}`). Preserved fail-closed live grid verification (`metal_host_t025.cpp:445-455`) and explicitly asserted all 72 assignments: `(0,0)..(10,5)` (66 cores) + `(0,6)..(5,6)` (6 cores) merged into 2 disjoint ranges. Retained `8x9` as an optional synthetic offline check. |
| **MEDIUM-1** | MEDIUM | **Resolved** | Refactored stage and session lifetime into `StageDrainGuard`, `run_stage_lifecycle`, and `run_session_lifecycle` (`metal_host_t025.cpp:277-423`). Queued work is drained (best-effort, `noexcept`) before stage buffers/workload unwind; destructors never throw; original exception diagnostics are preserved; explicit `dev->close()` precedes `dev.reset()`; 10 fault/lifecycle scenarios verified via `--self-test-lifecycle`. |
| **MEDIUM-2** | MEDIUM | **Resolved** | Sealed 45-entry frozen SHA-256 manifest (`.scratch/T025/authorized.sha256`) and `launch_config.json` verified by `scripts/run_gate_t025.sh` immediately before launch. Enforced `TT_METAL_ENABLE_BLACKHOLE_DRAM_PROGRAMMABLE_CORES=0` in both the launcher (`run_gate_t025.sh:91`) and the host binary itself (`metal_host_t025.cpp:855-862`). |
| **LOW-1** | LOW | **Resolved** | Added strict BFP2_B exponent/code validation in `decode_bfp2_control_words()` (`metal_host_t025.cpp:150-169`): rejects `code == 2`, `e == 255`, and `code != 0 && e == 0` while accepting valid zero groups (`code == 0 && e == 0`). Verified exact match on T022 `gate.bfp2` and added unit + malformed-file negative tests. |
| **LOW-2** | LOW | **Resolved** | Added full T017-parity diagnostic milestones covering core dump suppression, discovery, descriptor/logical ID, mesh open, live grid verification, per-stage construction/upload/enqueue/readback/drain/release, comparator metrics, outer drain, explicit close return, and wrapper release. Added `got.size() == ref.size()` assertion in `compare_output()` (`metal_host_t025.cpp:234`). |
| **LOW-3** | LOW | **Resolved** | Constructed `CoreRangeSet` cleanly from `ttsl::Span<const CoreCoord>` (`metal_host_t025.cpp:133-140`), producing canonical merged rectangles (2 ranges on `11x10`, 1 on `8x9`) directly. Tightened `parse_grid()` (`metal_host_t025.cpp:102-116`) to reject signs/whitespace. |
| **PERF-1..3** | PERF ONLY | **Deferred (non-goal)** | Activation multicast, double buffering, DRAM sharding, tiny-tile decode, and contiguous CB renumbering are explicitly out of scope for T025 correctness preparation. |

---

## 2. Exact Files Created / Changed

Prior T022/T023/T024 baseline files (including `probes/gate_multicore/metal_host.cpp`, `probes/gate_multicore/kernels/*.cpp`, `probes/gate_multicore/build.py`, `probes/gate_multicore/metal_offline.sh`, and `.scratch/T022..T024/`) were **preserved unchanged** as a reproducible baseline.

**New source and script files:**
- `probes/gate_multicore/metal_host_t025.cpp` — corrected host implementation with `.fp32_dest_acc_en = true`, `11x10` validation, RAII drain/release/close lifecycle, strict BFP2_B decoder validation, physical env gates, diagnostic milestones, and built-in `--self-test-decoder` / `--self-test-lifecycle` harnesses.
- `scripts/build_gate_t025.py` — device-free builder for `.scratch/T025/gate_multicore_offline` and `.scratch/T025/gate_multicore_physical` (`-DT025_ENABLE_PHYSICAL=1`).
- `scripts/check_gate_kernels_t025.py` — offline Blackhole SFPI `riscv-tt-elf-g++` cross-compilation checker for `reader.cpp`, `writer.cpp`, and `compute.cpp` (TRISC0/1/2 with `DST_ACCUM_MODE = true`, `HiFi4`).
- `scripts/check_gate_mount_t025.sh` — mount-namespace verifier (both `--offline-sandbox` and physical pre-exec modes).
- `scripts/run_gate_t025.sh` — T025 guarded single-card one-shot launcher (`--verify-manifest-only`, `--mount-check`, `--authorized-once`).
- `scripts/validate_gate_t025.sh` — complete Bubblewrap offline build, cross-compilation, positive/negative test, manifest sealing, and tamper-test suite.
- `reports/gate-multicore-ready.md` — this readiness report.

**Generated offline artifacts (under `.scratch/T025/` only):**
- `.scratch/T025/gate_multicore_offline` (SHA-256 `73d90d3662ac397ffa4693cdc690aa78dd1890bef52d002a195f157f09088c87`)
- `.scratch/T025/gate_multicore_physical` (SHA-256 `8eb060e041e8a8ee963389276a3632c032963829db1bf164f73cd03b772c0418`)
- `.scratch/T025/launch_config.json` (SHA-256 `0278026962f06d1a996a3cd5cc0c2b4d335ae1f5c316c2af12624c414f151bbc`)
- `.scratch/T025/authorized.sha256` (45 sealed entries)
- `.scratch/T025/kernel_cross_compile/` (9 compiled Blackhole RISC-V `.o` objects)
- `.scratch/T025/{sandbox-mount,runtime-identity,build-offline,build-physical,ldd-physical,kernel-cross-compile,self-tests,offline-positive,offline-negative,manifest-tamper}.log`

---

## 3. Build and Verification Commands

Run from the repository root (`/home/thebe/ResourceVol/repos/my-labs/004-hetero-moe`):

```bash
bash scripts/validate_gate_t025.sh
```

This executes inside a single device-free Bubblewrap namespace (`--unshare-net --unshare-pid --ro-bind / / --dev /dev --proc /proc --bind .scratch/T025 .scratch/T025 --bind .scratch/T025/tmp /tmp`, zero accelerator nodes) and performs:
1. Device-free sandbox mount + `tmpfile()` check (`scripts/check_gate_mount_t025.sh --offline-sandbox`).
2. Preservation checks for T023 (`sha256sum -c .scratch/T023/metal-host.sha256`), T022 (all 16 files against `.scratch/T022/manifest.json`), T017 compute kernel identity (`diff -u`), T024 report presence, and pinned TT-Metal HEAD `cbd2992f8c73d2f440aa67626cb841eb1510b814`.
3. `bash -n` syntax validation on all T025 shell scripts.
4. Build and link of `gate_multicore_offline` and `gate_multicore_physical` via `scripts/build_gate_t025.py` + `ldd` resolution check against `build-arch/tt_metal/libtt_metal.so` and `libtt-umd.so.0`.
5. Blackhole RISC-V cross-compilation of all 9 kernel objects via `scripts/check_gate_kernels_t025.py`.
6. `--self-test-decoder` and `--self-test-lifecycle` on both executables.
7. Positive offline runs for `rows ∈ {1, 2, 4, 8, 32}` on `11x10` (plus `rows = 1` on `8x9`), including full 23,592,960-byte BF16 control verification against `.scratch/T023/control-reference.bf16`.
8. 25 negative tests (offline auth refusal, physical env guards, grid/path/descriptor negatives, 7 malformed fixture cases).
9. Sealing `.scratch/T025/launch_config.json` and `.scratch/T025/authorized.sha256`, verifying with `bash scripts/run_gate_t025.sh --verify-manifest-only`, and running 4 disposable manifest tampering tests.

---

## 4. Offline Results and Evidence Paths

All checks exited `0` (total wall time ~23 s):

| Check | Result | Evidence Log |
|---|---|---|
| Device-free sandbox mount & `tmpfile()` | **PASS** (read-only `/`, no `/dev/tenstorrent`, lab-backed `/tmp`) | `.scratch/T025/sandbox-mount.log` |
| Prior T022/T023/T024 & TT-Metal identity | **PASS** (16/16 T022, 8/8 T023, HEAD `cbd2992f...`, SFPI 8.5.0) | `.scratch/T025/runtime-identity.log` |
| Offline & physical host ELF builds | **PASS** (0 warnings, 0 errors under `-std=c++20 -O2 -Wall -Wextra`) | `.scratch/T025/build-offline.log`, `.scratch/T025/build-physical.log` |
| Loader dependency resolution | **PASS** (resolves `build-arch` `libtt_metal.so` & `libtt-umd.so.0`) | `.scratch/T025/ldd-physical.log` |
| Blackhole RISC-V kernel cross-compilation | **PASS** (9/9 objects `rc=0`, including TRISC0/1/2 `DST_ACCUM_MODE=true`) | `.scratch/T025/kernel-cross-compile.log` |
| Decoder & mocked lifecycle self-tests | **PASS** (both ELFs: 6 decoder cases, 10 lifecycle/fault scenarios) | `.scratch/T025/self-tests.log` |
| Positive offline suite (`rows 1,2,4,8,32`, `11x10` + `8x9`) | **PASS** (full BF16 control match, `ranges=2` on `11x10`, `logical=0`) | `.scratch/T025/offline-positive.log` |
| Negative offline suite (25 cases) | **PASS** (all fail closed before any discovery) | `.scratch/T025/offline-negative.log` |
| Manifest verification & 4 tamper tests | **PASS** (45/45 OK; all 4 tamper copies failed closed with `rc=1`) | `.scratch/T025/manifest-tamper.log` |

Note on T022 CPU oracles (unchanged from T022/T023): kernel correctness is compared exclusively against `oracle-packed-r1.f32` (BF16-decoded activation × decoded `Bfp2_b` gate). `oracle-stq-r1.f32` (requantization loss: `rel L2 = 0.451266`, `max_abs = 2.419368` at `rows = 1`) is sealed in the manifest for provenance only and is never subtracted from kernel error.

---

## 5. FP32 Destination Accumulation Compatibility Analysis

Verified against pinned TT-Metal (`cbd2992f8c73d2f440aa67626cb841eb1510b814`) Blackhole host format tables and LLK sources:

1. **Host descriptor generation (`tt_metal/jit_build/data_format.cpp:177-220, 266-288`):**
   - `unpack_src_format` / `unpack_dst_format`: CB0 = `Float16_b` (5), CB1 = `Bfp2_b` (15) [mixed] or `Float16_b` (5) [control], CB16 = `Float16_b` (5).
   - `pack_src_format` with `fp32_dest_acc_en = true` on Blackhole: for output CB16 (`Float16_b`), `is_exp_b_format(Float16_b)` selects `pack_src_format = Float16_b` (5), while `pack_dst_format = Float16_b` (5).
   - `chlkc_descriptors.h` sets `DST_ACCUM_MODE = true`, `DST_SYNC_MODE = DstSync::SyncHalf`, `MATH_FIDELITY = HiFi4` (4).
2. **Unpacker (`tt_metal/tt-llk/tt_llk_blackhole/common/inc/cunpack_common.h:395-404, 427-455`):**
   - `is_unpacker_format_conversion_supported_fp32_acc(Float16_b, Float16_b, true)` returns `true`.
   - `is_unpacker_format_conversion_supported_fp32_acc(Bfp2_b, Bfp2_b, true)` returns `true` (`unpack_src_format == unpack_dst_format`); hardware unpacks B-side block-float operands into TF32 SrcA registers when `is_fp32_dest_acc_en = true`.
   - `compute_kernel_hw_startup<SrcOrder::Reverse>(cb_in0, cb_in1, cb_out)` maps `in0` (BF16) -> SrcB and `in1` (`Bfp2_b` / BF16) -> SrcA consistently across UNPACK and MATH.
3. **Math / DST allocation and sync (`tt_metal/tt-llk/tt_llk_blackhole/llk_lib/llk_math_common.h:48-49, 133-179`; `tech_reports/matrix_engine/matrix_engine.md:79-84`):**
   - `_llk_math_hw_configure_<true>` sets `ALU_ACC_CTRL_Fp32_enabled = 1` and `ALU_ACC_CTRL_SFPU_Fp32_enabled = 1`.
   - In `DstSync::SyncHalf`, FP32 mode reduces per-half DST capacity from 8 tiles to **4 FP32 tiles**. Because `compute.cpp` uses `Mt = 1, Nt = 1` and only DST tile index `0`, 1 of 4 slots is used.
4. **Packer and DST clear (`tt_metal/tt-llk/tt_llk_blackhole/common/inc/cpack_common.h:475-496`; `llk_pack_common.h:65-96`):**
   - `configure_pack<true>` sets `PCK_DEST_RD_CTRL_Read_32b_data = 1` (reading 32-bit FP32 datums from DST) and converts directly to BF16 (`Float16_b`) into CB16 during `pack_tile(0, cb_out)`.
   - `tile_regs_release()` invokes `_llk_pack_dest_section_done_<DstSync::SyncHalf, true>()`, issuing `TT_ZEROACC(CLR_HALF, /*is_fp32_dest_acc_en=*/true, ...)` so the full 32-bit DST half is cleared.
5. **Cross-compilation proof:** All 6 compute object files (`TRISC0/1/2` for both BF16 control and mixed `Bfp2_b`) compiled cleanly with `DST_ACCUM_MODE = true` and `-Wall -Werror` (`.scratch/T025/kernel-cross-compile.log`).
6. **Performance caveat:** Enabling `fp32_dest_acc_en = true` halves DST capacity and runs Dest/packer reads in 32-bit mode, which is **not** assumed to have zero performance cost; it is selected here strictly to guarantee numerical correctness over `K = 5120` (modeled `rel L2 ≈ 0.0017`, `max_abs ≈ 0.016`).

---

## 6. Resource Lifetime and Exception-Safety Changes

`probes/gate_multicore/metal_host_t025.cpp` replaces the flat `run()` function from T023 with two composable RAII controllers (`run_stage_lifecycle` and `run_session_lifecycle`):

1. **Stage ownership order:** `StageResources` owns `A`, `B`, `C` (`std::shared_ptr<MeshBuffer>`) and `workload` (`std::unique_ptr<MeshWorkload>`). `StageDrainGuard` is declared *after* `StageResources`, guaranteeing C++ destroys `StageDrainGuard` *before* `StageResources`.
2. **Drain-before-release on unwind:** `StageDrainGuard` marks the queue dirty immediately before host-to-device upload (`metal_host_t025.cpp:337`). On normal completion, blocking readback and explicit `Finish(cq)` mark `drained = true`, followed by explicit `release_resources()` (`workload`, then `C`, `B`, `A`). On any exception after `build_and_allocate`, `~StageDrainGuard() noexcept` runs best-effort `Finish(cq)` inside a `try/catch` before `StageResources` releases any buffer; on partial allocation failure (before `mark_queue_dirty`), no spurious queue drain runs and partial buffers unwind cleanly.
3. **Session teardown:** After both stages (or after BF16 control fails and skips `BFP2_B`), `run_session_lifecycle` drains the command queue, calls `dev->close()`, releases the `shared_ptr<MeshDevice>` wrapper (`dev.reset()`), and returns `pass && closed`. On any post-open exception, stage resources have already unwound, then outer `catch(...)` performs best-effort drain, best-effort `dev->close()`, and `dev.reset()` without throwing, and rethrows the original exception so `main()` logs the exact root error and exits `1`.
4. **Offline fault verification:** `--self-test-lifecycle` verified 10 mocked scenarios (normal 2-stage pass, control fail skipping packed, open fail, grid mismatch, partial alloc fail, upload fail, enqueue fail, readback fail, compound readback+drain+close fail preserving the original readback message without terminating, and `close()` returning `false`).

---

## 7. Manifest and Launcher Validation

- **Frozen manifest:** `.scratch/T025/authorized.sha256` seals 45 files: both ELFs, `metal_host_t025.cpp`, `reader.cpp`/`compute.cpp`/`writer.cpp`, T022 `rows=1` fixtures (`gate.bfp2`, `input-r1.bf16`, `oracle-packed-r1.f32`, `oracle-stq-r1.f32`, `manifest.json`), saved P150a descriptor, `compile_commands.json`, `riscv-tt-elf-g++`, all 24 resolved shared libraries from `ldd`, `tmpfile-host-repro.py`, `launch_config.json`, and all 5 T025 scripts.
- **Frozen launch configuration (`.scratch/T025/launch_config.json`):** `0000:19:00.0`, ASIC `8FB73AF33254E512`, grid `11x10`, 72 worker cores, `active_rows = 1`, `padded_rows = 32`, `K = 5120`, `N = 2304`, `fp32_dest_acc_en = true`, `math_fidelity = HiFi4`, `dram_programmable_cores = 0`, `max_relative_l2 = 0.10`, `max_abs_error = 0.75`, `timeout = 115s TERM + 5s KILL` (<= 120 s max).
- **Tamper verification:** `scripts/run_gate_t025.sh --verify-manifest-only` passed on `.scratch/T025/` and failed closed (`rc = 1`) on all 4 disposable tampered copies (`launch_config.json`, `gate_multicore_physical`, `gate.bfp2`, `compute.cpp`).
- **One-shot physical guard:** `scripts/run_gate_t025.sh --authorized-once` requires a prior `--mount-check` pass, refuses any `T025_MANIFEST_DIR_OVERRIDE` or simulator/mock/emule env var, atomically claims `.scratch/T025/authorized-smoke` via `mkdir`, re-verifies the manifest and live target/idle/journal state before launch, enforces strict ordered milestone + threshold + UMD close verification in `pass_log()`, diffs pre/post kernel journals, and performs no retries, resets, or recovery.

---

## 8. Remaining Uncertainties Requiring Physical Execution

1. **Silicon execution of `Bfp2_b` × `Float16_b` with `fp32_dest_acc_en = true` on Blackhole:** T017 ran single-core `Bfp2_b` at exponent `127` with `fp32_dest_acc_en = false`; T025 is the first silicon test combining `fp32_dest_acc_en = true`, real T022 exponents `[119, 124]`, and 72 active cores on a 2-rectangle `11x10` `CoreRangeSet`.
2. **End-to-end runtime JIT, fast-dispatch RTA delivery, and DRAM allocation:** Offline cross-compilation validates object compilation against TT-Metal's Blackhole headers, but actual runtime linking, `chlkc_descriptors.h` generation, 72-core per-core RTA dispatch, 23.6 MiB control + 3.7 MiB packed DRAM allocation, and multicore teardown can only be verified on silicon.
3. **Actual runtime latency and 72-way DRAM bank contention:** Lockstep activation reads across 72 workers hitting bank `kt % 8` are functionally safe, but total wall-clock time (including cold JIT of both variants) must be confirmed well within the 115 s TERM / 120 s KILL bound.

---

## 9. Exact Proposed Future Physical Launch Commands

**DO NOT RUN WITHOUT FRESH EXPLICIT OPERATOR AUTHORIZATION AND EXCLUSIVE RESERVATION OF `0000:19:00.0`.**

From the repository root (`/home/thebe/ResourceVol/repos/my-labs/004-hetero-moe`):

```bash
# Step 1 (pre-launch mount namespace verification; does not open accelerator):
bash scripts/run_gate_t025.sh --mount-check > .scratch/T025/mount-check.log 2>&1

# Step 2 (only after Step 1 exits 0 and fresh operator authorization is granted; one-shot):
bash scripts/run_gate_t025.sh --authorized-once
```

---

## 10. Final Verdict

**`READY FOR AUTHORIZED SINGLE-CARD SMOKE TEST`**

All T024 correctness, precision, grid, lifecycle, decoder, and launch-safety conditions are implemented and verified offline with preserved prior evidence and a sealed manifest. The next step requires explicit operator authorization to run the two-step mount-check and one-shot `rows = 1`, `11x10` single-card smoke test on P150a `0000:19:00.0`.
