# C007 T010/A001 — P150a BFP2_B device readiness

**Final result: PASS on P150a `0000:19:00.0`.** The BF16 control and mixed BF16 × packed BFP2_B identity matmul each matched all 1,024 reference values exactly (numerical BF16 comparison), then the single-card mesh closed cleanly and the bounded process exited `0`. The first physical invocation had stopped before unit-mesh open on a read-only `/tmp`; the one separately authorized invocation with a lab-backed `/tmp` is the [passing run](#authorized-lab-tmp-invocation-pass). No further attempts were made.

## Original blocker (cleared by the operator for this invocation)

The pinned source is TT-Metal `cbd2992f8c73d2f440aa67626cb841eb1510b814`. In that tree, `tt_metal/third_party/umd/tt-umd-workload/src/chip/local_chip.cpp:257–260,303` initializes the per-device `MEM_BARRIER` and `CHIP_IN_USE` locks and takes the chip-use lock. `tt_metal/third_party/umd/tt-umd/src/utils/lock_manager.cpp:191–199,246–255` shows that even the KMD-backed PCIe path constructs a composite mutex with the shared-memory mutex for cross-version coordination. `tt_metal/third_party/umd/tt-umd-utils/src/robust_mutex.cpp:262–264,316–323,418–443,479–486` opens POSIX shared memory `O_RDWR`, maps `PROT_READ|PROT_WRITE, MAP_SHARED`, and uses the shared mutex on lock/unlock. The files already exist; using them still writes shared memory. This is not inferred just from source: the exact resolved UMD ELF imports `shm_open` and `mmap` and its `RobustMutex::open_pthread_mutex()` passes `PROT_READ|PROT_WRITE` and `MAP_SHARED` to `mmap` ([disassembly](../.scratch/T010/umd-mmap-disassembly.log)). A read-only `/dev/shm` cannot satisfy `O_RDWR`/the writable mapping, and a private or relocated lock directory would break interprocess arbitration. Neither was attempted. Releasing this blocker requires explicit authorization for the existing shared UMD synchronization state; do not bypass it.

## Offline findings

- **Matching physical-capable build.** Under a clean loader environment, the new host ELF and the existing TTNN `_ttnn.so` resolve the same `build-arch/tt_metal/libtt_metal.so` (ELF build ID `fa03feb7eb2d58cb7843411f73569247cd0c68aa`) and `build-arch/tt_metal/third_party/umd/lib/libtt-umd.so.0` (UMD 0.9.17, build ID `29ecb82eb55aac7f151185c2bd34fd6815a5d151`). [The prior solo run](../.scratch/coexistence-wnqxftgi/tt0/run.log) records physical Blackhole topology, KMD 2.12.0, firmware bundle 19.17.1, only local chip/PCI ID 0 and no remotes, logical 0 → bus `0x19`, verified BF16 readback and normal close. The configured `TT_UMD_BUILD_SIMULATION=ON` enables an additional backend; it is not evidence of a simulator-only executable (physical and simulator branches coexist in `tt_metal/third_party/umd/tt-umd/src/topology/topology_discovery.cpp:278–307`). This establishes runtime provenance and historical physical use, not success of this program on silicon. See [ELF evidence](../.scratch/T010/offline.log).
- **Single target.** The probe requires exactly `TT_VISIBLE_DEVICES=0000:19:00.0` and rejects simulator/mock/emulation overrides before discovery. UMD's PCIe enumeration applies the BDF filter before constructing local TT devices (`tt_metal/third_party/umd/tt-umd/src/pcie/pci_device.cpp:267–314`; `topology/topology_discovery.cpp:295–307`). The probe then requires one available and one PCIe device, and parses Metal's own serialized live descriptor: one Blackhole chip, one MMIO chip and exact full BDF before creating its unit mesh. It uses the discovered logical ID, not the `/dev` minor. The saved target descriptor passed; saved wrong-card and two-card descriptors both failed with exit `1` inside a device-free sandbox. These validation tests do not perform current physical discovery.
- **Kernels and fixtures.** T007 SHA-256s and binary sizes passed. An independent face-order/little-endian decode of the packed tile agreed with all 1,024 BF16 words in `expected.bin` (0 bit differences). All three lab kernel sources are present and hashed in the offline log. Metal accepts absolute source paths (`tt_metal/impl/kernels/kernel.cpp:53–57,138–141`); the probe rejects relative paths or missing files. The existing SFPI `riscv-tt-elf-g++` reports `8.5.0`; Metal selects `<runtime-root>/runtime/sfpi` first (`tt_metal/jit_build/build.cpp:273–290`). Source review: the reader's two single-page reserve/read/barrier/push sequences feed CB0/CB1, compute initializes from the two input CBs and output CB16 and balances the wait/pop and tile-register protocol, and writer waits/writes/barriers/pops one page. The host passes `M=K=N=1` consistently and uses 2048/320/2048-byte BF16/BFP2_B/BF16 pages in the mixed case. That is static review, not successful JIT, allocation or BFP2_B compute evidence.
- **Fail-fast and close.** The revised probe verifies both `RLIMIT_CORE=0/0` and `PR_GET_DUMPABLE=0` (the latter is set in the post-`exec` probe). The BF16 control runs first. A mismatch breaks the loop before mixed program construction or JIT; exceptions exit the run path and do not continue to mixed. On normal or comparison-failure paths it drains the queue with workload resources in scope; those resources are released on return, then it drains again, calls explicit close, releases the wrapper, and requires both `close()` and zero process exit. Milestones distinguish enqueue/JIT, readback, close return and wrapper release. The fail-fast and close paths were inspected and built, not exercised on hardware. See [probe source](../probes/bfp2_matmul/main.cpp), [mesh lifetime review](mesh-lifetime.md), and [historical dual-card fault](teardown.md).

## Reproduction and exit status

From the lab root, perform the build and descriptor test without exposing accelerator devices. These commands require the existing TT checkout/build and Bubblewrap; both returned `0` in T010. Build and scratch writes were restricted to `.scratch/T010`, the TT checkout was read-only, and no install was performed.

```bash
set -eu
W="$PWD/.scratch/T010"; mkdir -p "$W"/{home,tmp,cache}
offline() (
  ulimit -c 0
  bwrap --die-with-parent --unshare-net --ro-bind / / --dev /dev --proc /proc \
    --bind "$W" "$W" --chdir "$PWD" --clearenv --setenv PATH /usr/bin:/bin \
    --setenv HOME "$W/home" --setenv TMPDIR "$W/tmp" \
    --setenv XDG_CACHE_HOME "$W/cache" --setenv TT_PROBE_OUT "$W" "$@"
)
offline python3 -B probes/bfp2_matmul/build.py > "$W/build.log" 2>&1
sha256sum -c .scratch/T007/SHA256SUMS
offline "$W/bfp2_matmul" .scratch/T007/weights.bin .scratch/T007/expected.bin \
  "$PWD/probes/bfp2_matmul/kernels" --check-descriptor \
  .scratch/coexistence-wnqxftgi/tt0/tmp/umd_jkHUTZ/cluster_descriptor.yaml
```

The [read-only preflight](../.scratch/T010/preflight.log) returned `0` at `2026-12-24T18:28:40+09:00`. Checks used only target node/sysfs/BDF/ASIC, host lock/process state, and the kernel journal (not a runtime invocation):

```bash
node=/dev/tenstorrent/0
cls=/sys/class/tenstorrent/tenstorrent!0
asic=/dev/tenstorrent/by-id/blackhole-8FB73AF33254E512
test -c "$node" && test "$(basename "$(realpath -e "$cls/device")")" = 0000:19:00.0 \
  && test "$(realpath -e "$asic")" = "$node"
< "$cls/tt_aiclk" tr -d '\n'; printf '\n'
fuser -v "$node" /dev/shm/TT_UMD_LOCK.*_0_PCIe  # expected: exit 1 with no output
lslocks -n -o PID,COMMAND,PATH | grep -E 'tenstorrent/0|TT_UMD_LOCK\..*_0_PCIe|tt-drisc-seats'
loginctl list-sessions --no-legend
journalctl -k --since '2026-12-24 18:17:54' --no-pager | grep -Ei '19:00\.0|tenstorrent|AER:|IOMMU.*fault'
```

The target read 800 MHz; `fuser` found no visible holders on the target node or its four existing lock files; no matching `lslocks`/journal entries appeared in the checks. These observations are not a health certification or exclusive-ownership proof. For a separately cleared run, repeat preflight immediately before launch. Keep shared arbitration intact, configure a fresh lab-local runtime working/temp/home/cache directory (`TT_METAL_RUNTIME_ROOT` points to the existing checkout, `TT_METAL_HOME` and `TT_METAL_CACHE` to the lab, `TT_METAL_ENABLE_BLACKHOLE_DRAM_PROGRAMMABLE_CORES=0`), expose only the reserved card, and bound the single process externally (e.g. TERM at 115 seconds, KILL at 120). Ordinary open/close entails runtime firmware and on-card RISC transitions; do not perform explicit resets or recovery. The initial write constraint stopped the first preflight here; the operator later allowed the four existing UMD lock mappings for the one shot recorded below. The initial and additional authorizations have both been consumed; **do not rerun**.

Artifacts: [host build log](../.scratch/T010/build.log), [offline test log](../.scratch/T010/offline.log), [initial preflight log](../.scratch/T010/preflight.log), [host executable](../.scratch/T010/bfp2_matmul). The pre-existing tracked TT checkout modifications were unchanged.

## Authorized one-shot outcome

The operator explicitly permitted normal updates to the four existing `/dev/shm/TT_UMD_LOCK.*_0_PCIe` lock files, without permitting any other external writes. The [mount check](../.scratch/T010/mount-check.log) verified a read-only root, a sandbox `/dev` exposing only the reserved TT node, and four writable bind mounts with the **same host device/inode** as the live lock files. Lock coordination remained shared; no private lock copies were used. All test artifacts and the designated runtime temp, working and cache paths were lab-local.

Commands used from the lab root (the second is a record, **not** authorization to rerun):

```bash
bash -n probes/bfp2_matmul/run_t010.sh
bash probes/bfp2_matmul/run_t010.sh --mount-check
bash probes/bfp2_matmul/run_t010.sh --authorized-once  # executed once; directory guard now refuses reuse
```

- **Preflight:** `2026-12-24 18:33:48 +09:00`; `/dev/tenstorrent/0` matched `0000:19:00.0` and ASIC `8FB73AF33254E512`, at 800 MHz. `fuser` returned `1` without output on the target device and its four locks; no target lock matches or relevant kernel faults were visible. The exact `timeout`/Bubblewrap command, with TERM after 115 seconds and KILL after 120, is in [launch.log](../.scratch/T010/physical/launch.log).
- **Physical evidence:** [device.log](../.scratch/T010/physical/device.log) verified `RLIMIT_CORE=0/0`, `PR_GET_DUMPABLE=0`, Blackhole topology, firmware bundle `19.17.1`, KMD `2.12.0`, local chip/PCI IDs `{0}/[0]` and no remote chips. UMD startup returned normally and [the live descriptor](../.scratch/T010/physical/tmp/umd_sQi95S/cluster_descriptor.yaml) mapped logical `0` to `0000:19:00.0`. No other card was opened.
- **Failure:** while creating the unit mesh, before its open-return milestone, Metal reported `Cannot capture compiler version for .../runtime/sfpi/compiler/bin/riscv-tt-elf-g++ : Read-only file system`. Neither the BF16 control nor BFP2_B began; no probe kernel JIT or numerical data exists. This is a launch-environment failure, not a compiler-reported kernel error or a BFP2_B finding.
- **Close and exit:** no unit-mesh handle returned, so there was no explicit mesh-close or wrapper-release milestone. UMD did log normal device close and cluster-destructor completion after the exception. The bounded invocation and one-shot launcher both returned **`1`**, in the same wall-clock second as launch, with no timeout or signal. The [read-only postflight journal check](../.scratch/T010/physical/kernel-postflight.log) reported no new matching kernel faults. No retry, explicit reset or recovery followed.

### Exact new blocker and offline confirmation

`tt_metal/jit_build/jit_build_utils.cpp:95–102` creates an anonymous output file with `std::tmpfile()` **before** spawning the compiler version query. This is separate from `TT_METAL_CACHE` and from `TMPDIR`. In a device-free reproduction with the same read-only root, glibc `tmpfile()` returned `EROFS` despite a writable lab-local `TMPDIR`; bind-mounting a lab-local scratch directory at sandbox `/tmp` made the identical call succeed (`/tmp/#… (deleted)`), with no writes to host `/tmp` ([reproduction script](../.scratch/T010/tmpfile-host-repro.py), [log](../.scratch/T010/tmpfile-host-repro.log)). For a separately authorized run, add a lab-backed writable `/tmp` mount in addition to `TMPDIR` and vet the sandbox offline first. No second attempt was made under the initial authorization. Its logs and resolved command remain unchanged. The separately authorized lab-`/tmp` run below used a new guarded directory and flag.

## Authorized lab-tmp invocation: PASS

After the operator explicitly re-reserved the same card and authorized one additional bounded invocation, the [offline mount check](../.scratch/T010/mount-check-lab-tmp.log) verified `tmpfile()` succeeds with `/tmp` mapped to a lab directory, only `/dev/tenstorrent/0` is available, and all four shared UMD lock mounts still have the same writable host device/inode pairs. No other host writes were permitted. Commands executed from the lab root, recorded for reproducibility only (the run directory guard now rejects reuse):

```bash
bash -n probes/bfp2_matmul/run_t010.sh
bash probes/bfp2_matmul/run_t010.sh --mount-check
bash probes/bfp2_matmul/run_t010.sh --authorized-lab-tmp-once
```

- **Idle and local-only:** the [preflight and exact command](../.scratch/T010/physical-lab-tmp/launch.log) identify the target as `/dev/tenstorrent/0` / `0000:19:00.0` / `8FB73AF33254E512` at 800 MHz at `18:36:32 +09:00` on December 24, 2026. `fuser` returned `1` with no visible holder on the node or four target locks. The process verified `RLIMIT_CORE=0/0` and `PR_GET_DUMPABLE=0`. It exposed no second TT or CUDA device, used existing shared lock files and a fresh lab cache, and ran under TERM at 115 seconds / KILL at 120 seconds. The lab-backed `/tmp` was `.scratch/T010/physical-lab-tmp/tmp`; no host `/tmp` writes were required.
- **Live topology:** the [device log](../.scratch/T010/physical-lab-tmp/device.log) records physical Blackhole, firmware bundle `19.17.1`, KMD `2.12.0`, local chip/PCI IDs `{0}/[0]`, and no opened remote chips. The [live descriptor](../.scratch/T010/physical-lab-tmp/tmp/umd_qdCZxb/cluster_descriptor.yaml) shows logical `0` mapped to full BDF `0000:19:00.0`; the single unit mesh opened successfully.
- **BF16 control, then mixed:** using the T007 fixtures verified above, `I_BF16 × W_BF16 → BF16` returned **0/1,024 mismatches, max_abs=0**. Only then did `I_BF16 × W_BFP2_B → BF16` return **0/1,024 mismatches, max_abs=0**. Both were compared against T007's independently decoded reference, not the pre-quantization source. Exact numerical comparison treats `+0` and `-0` as equal.
- **JIT:** cache telemetry recorded **0/18 hits** for the run. The [inspector program log](../.scratch/T010/physical-lab-tmp/generated/inspector/programs_log.yaml) identifies distinct build variants for both programs' lab-local reader, writer and compute sources; the cache contains their BRISC/NCRISC and three TRISC ELFs per variant. The [BF16 compute descriptor](../.scratch/T010/physical-lab-tmp/cache/tt-metal/tt-metal-cache14748238596093287689/kernels/compute/377140422843963710/chlkc_descriptors.h) shows a 2,048-byte CB1; the [mixed compute descriptor](../.scratch/T010/physical-lab-tmp/cache/tt-metal/tt-metal-cache14748238596093287689/kernels/compute/2497308320553221900/chlkc_descriptors.h) shows a 320-byte CB1, unpack format code `15` (`Bfp2_b`), BF16 code `5` for CB0/16, and HiFi4. This corroborates that the packed stage used the mixed kernel rather than the BF16 control variant.
- **Clean completion:** the queue drained, explicit mesh close returned true (`1`), the wrapper was released, and UMD logged device close and cluster destructor completion. The bounded process and launcher exited **`0`** at `18:36:36 +09:00`, about four seconds after preflight. The [read-only postflight journal check](../.scratch/T010/physical-lab-tmp/kernel-postflight.log) showed no new matching faults. No further retries, explicit resets, recovery, or opens followed. The first invocation remains in `.scratch/T010/physical/`; the TT checkout's tracked status was unchanged.

**Scope:** This validates one low-level single-core, one-tile Blackhole `matmul_tiles` identity case with HiFi4 and default destination accumulation. It does not establish TTNN BFP2 support, native packed execution or throughput, broader numerical behavior, or a fix for the separate dual-card teardown fault.
