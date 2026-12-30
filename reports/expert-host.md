# T031 — full-expert host variants

**Result: both host ELFs built; all five offline packed-reference cases passed. The physical ELF was not executed.** No accelerator discovery, device access, launcher, installs, or modifications to T030 or other prior artifacts were performed. This is not a physical smoke or campaign approval.

## Data and acceptance contract

[`fixture.hpp`](../probes/expert_host/fixture.hpp) verifies exact sizes and SHA-256 for all three T030 packed BFP2 weights, the selected BF16 input, four selected packed-oracle BF16 stages, and the five T031 kernel sources. [`build.py`](../probes/expert_host/build.py) pins the T030 manifest SHA-256 before deriving the fixture table. A run consumes only the selected case; STQ files are not hardware acceptance references. The loader also checks BFP2 code/exponent validity, BF16 finiteness and inactive rows, and nonzero reference norm for each active row. Input is unpacked from K-tile-major row-major tiles into logical BF16 and repacked into Metalium's TL/TR/BL/BR 16×16 face order, with the earlier lane in the low 16 bits. The physical path reads gate, up, hidden and output after enqueueing the entire chain, inverse-tilizes into logical `[32,N]`, and compares each stage. No intermediate host transfer feeds another stage.

The comparator checks global and worst-active-row relative L2, worst active-row cosine, active max-absolute error, **zero nonfinite lanes across all rows**, and **zero nonzero inactive lanes** (either zero sign is accepted). Every condition must pass at every stage.

| Stage | Global and per-row relative L2 max | Per-row cosine min | Max absolute error |
|---|---:|---:|---:|
| Gate / up | 0.010 | 0.9999 | 0.125 |
| Hidden | 0.030 | 0.9990 | 0.50 |
| Output | 0.040 | 0.9990 | 0.25 |

These are fixed exploratory smoke limits, **not hardware-qualified tolerances**. The previous [gate campaign](gate-bench-device.md) is useful context only (relative L2 about 0.0017 using its gate comparator); hidden/output allow more error for SFPU approximation and propagation but not for layout faults, missing rows, or STQ requantization loss. The offline STQ substitution failed the packed-reference output gate (relative L2 `0.92678506` in this direction, cosine `0.72568745`, max absolute error `3.4492188`).

## Physical host contract and fault handling

The built host expects arguments `ROWS /absolute/fixture /absolute/kernels 11x10 --physical-authorized`, where `ROWS` is `1|2|4|8|32`. Inputs for a future campaign are [`.scratch/full-expert`](../.scratch/full-expert/) and [`probes/expert_host/kernels`](../probes/expert_host/kernels/). [`host.cpp`](../probes/expert_host/host.cpp) adopts the [successful gate campaign](gate-bench-device.md) target: exact `TT_VISIBLE_DEVICES=0000:19:00.0`, DRAM programmable cores disabled, fast dispatch, no mock/simulator/emulation, core dumps suppressed, one available Blackhole PCIe chip and one MMIO mapping, with the matching BDF and physical PCI device index `1` ([saved gate UMD descriptor](../.scratch/gate-launch/rev2/authorized-benchmark/r1/tmp/umd_KOKk59/cluster_descriptor.yaml)). Validated files and plan precede discovery. This host guard is **not** an authorization boundary or a substitute for the lead's read-only/frozen mounts, ASIC identity, leases, holder/overlap checks, quiet/health attestation, timeout, and complete postflight.

The live pre-dispatch worker checks use the pinned SDK's `get_sub_device_ids`, `worker_cores(TENSIX, …)`, `num_worker_cores`, and logical↔translated worker APIs. They require an 11×10 grid, one active subdevice, 110 available TENSIX workers, membership for every planned logical worker, and unique round-tripping translations. The CPU plan independently checks core-set coverage and actual factory down-reader offsets for tiles `0–109` and `110–159`. [`factory.hpp`](../probes/expert_host/factory.hpp) keeps T030's five workloads and DRAM/CB layout, with allocation geometry checks. Same-queue order is gate, up, activation, down wave 0 and down wave 1. The copied kernels differ from T030 only in the projection acquire comment: ordinary FP32 SyncHalf release remains, and acquire is **not** treated as a clear. Entry requires clean firmware or a completed compatible prior program as described in [T034](expert-dst.md); this host never retries or reuses interrupted work.

[`lifecycle.hpp`](../probes/expert_host/lifecycle.hpp) marks the only queue potentially dirty before the first upload; the backend owns workloads, device buffers and readback destinations, and the fixture owns upload storage. `Finish` is attempted on success and after partial upload/enqueue/readback failures. On a successful drain, workloads are destroyed before buffers and explicit mesh close precedes wrapper release. On failed drain, resources stay live through explicit close; if close succeeds, the invocation still fails. On false/throwing close, the physical branch exits nonzero without unwinding into unsafe buffer/mesh destruction or retrying close. That is a failed teardown, not evidence of device recovery. The offline ELF contains the linked factory but rejects `--physical-authorized` before SDK discovery; the physical ELF contains the real discovery, unit-mesh, transfer and dispatch code ([symbol check](../.scratch/expert-host/symbols.log)).

## Offline verification

Built [offline](../.scratch/expert-host/expert_host_offline) and [physical](../.scratch/expert-host/expert_host_physical) ELFs with the existing T025 SDK compiler and libraries plus the system `libcrypto`. See [build log](../.scratch/expert-host/build.log) and [ELF hashes](../.scratch/expert-host/binaries.sha256). [`test.py`](../probes/expert_host/test.py) independently unpacked BFP2 quadrants, recomputed the FP32 GEMMs/BF16 boundaries and CPU activation, and generated output face pages by slicing quadrants. For **each of 1, 2, 4, 8 and 32 rows, all four stages matched the T030 BF16 oracle bit-for-bit**; the actual offline ELF reported relative L2 and max-absolute error `0`, cosine `1`, no nonfinite values, and no nonzero padding. Upload layout was independently checked for all 160 pages against Metalium `untilize_nfaces`; sentinel cases pin lane, face and tile ordering. CPU-only controlled activation vectors cover clamp boundaries, signs, zero and extreme negative input; this does not test the device SFPU.

Negative tests covered malformed arguments, refusal of physical mode by the offline ELF, missing/truncated/hash-mismatched fixtures, kernel hash mismatch, reserved BFP2 codes/nonfinite exponents, invalid BF16/padding/norm, truncated readback, NaN/Inf handling, nonzero padding (including down tile 110), a wrong STQ reference, and a zeroed hidden stage. Lifecycle faults were injected into open/build, all four uploads, all five workload enqueues, all four readbacks, drain, and explicit close. The model checks drain-before-release, retains live resources after failed drain through close, and checks the fatal path does not release them when both fail. See [test log](../.scratch/expert-host/test.log).

Reproduce builds and offline tests from the lab root, without an accelerator node in the sandbox:

```sh
out="$PWD/.scratch/expert-host"
mkdir -p "$out/tmp"
bwrap --die-with-parent --unshare-net --ro-bind / / --dev /dev --proc /proc \
  --bind "$out" "$out" --chdir "$PWD" --setenv HOME "$out" --setenv TMPDIR "$out/tmp" \
  --setenv XDG_CACHE_HOME "$out" --setenv PYTHONDONTWRITEBYTECODE 1 \
  --setenv OPENBLAS_NUM_THREADS 1 --setenv OMP_NUM_THREADS 1 -- /bin/sh -ec \
  'python3 probes/expert_host/build.py > .scratch/expert-host/build.log 2>&1; python3 probes/expert_host/test.py > .scratch/expert-host/test.log 2>&1'
```

**Remaining:** T030's object cross-builds used synthetic descriptors; no new live/runtime descriptor generation, JIT/link, physical 110-worker placement, real queue ordering, DST entry, SFPU arithmetic, live teardown, or device error bounds were demonstrated. The smoke does not measure expert latency or establish model quality. See [T030](full-expert.md), [T033](full-expert-review.md), and [T034](expert-dst.md).
