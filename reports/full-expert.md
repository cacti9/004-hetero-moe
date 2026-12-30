# T030 — offline full-expert fixture and scheduling contract

**Status: offline implementation, not device-validated or dispatch-ready.** A full five-stage Metalium factory and activation kernel now compile offline, along with a deterministic CPU oracle and two-wave schedule. The executable deliberately never opens or dispatches a device; no live program construction, synchronization, activation, numerical or lifecycle behavior has been verified. T028's numerical gate stages passed their packed comparisons but its guarded smoke did not pass postflight; see [T028](gate-smoke-t028.md).

## Fixture and numerical contract

[`oracle.py`](../probes/full_expert/oracle.py) locally decodes the existing T014 L0/E0 source, verifies its hash and each float64 projection hash against T014, and applies the T021 group-SSE optimizer separately to all three FP32-cast matrices. It writes `gate.bfp2`, `up.bfp2` and `down.bfp2` under [`.scratch/full-expert/`](../.scratch/full-expert/), with 320-byte pages in K-tile-major, N-tile-minor order; each page is four 16×16 face-row groups as in [T022](gate-fixture.md). Dimensions are gate/up 5120×2304, down 2304×5120. Exponent search ranges were -62..-1 for gate/up and -61..-1 for down. The generated gate is byte-identical to T022. Vector unpack checks every weight against the optimized matrix; six pages of each matrix additionally match the independent T007 scalar encoder and decoder. This is not a fresh Metalium packer test.

For each active row count 1, 2, 4, 8 and 32, the deterministic input seed is `20261224 + rows`; its BF16 page stream is byte-identical to T022. Inactive rows are zero. The oracle evaluates FP32 matmuls, rounds gate and up independently to BF16 (round-to-nearest-even), applies `silu(min(gate,10))*clip(up,-10,10)` in FP32, rounds the hidden to BF16, performs FP32 down matmul, then rounds output to BF16. Sigmoid exponent is capped at 80 for numerical safety. Both packed-weight and FP32-cast decoded-STQ paths use these same boundaries. Intermediate and output files are little-endian BF16, logical row-major `[32,N]`, **not Metalium face-order pages**; input is K-major row-major tiles. The reference assumes these explicit boundaries; it is not bit-exact device accumulation or a specification of an as-yet-unwritten activation kernel. Manifest lists sizes and SHA-256s.

Output packed versus STQ, active rows only (relative L2 / cosine):

| rows | relative L2 | cosine |
|---:|---:|---:|
| 1 | 0.68823 | 0.72569 |
| 2 | 0.64613 | 0.76975 |
| 4 | 0.64274 | 0.76910 |
| 8 | 0.64551 | 0.76703 |
| 32 | 0.64955 | 0.76275 |

These differences are **STQ-to-BFP2 requantization loss**, not device/kernel error; both references include BF16 boundaries. Optimized gate/up/down weight relative L2 is 0.43646/0.43951/0.43983. This differs methodologically from the ordinary host-packer, no-BF16-boundary experiment in [T016](stq-fidelity.md). Compare any future device output to the packed oracle first; compare packed to STQ separately. Tolerances must be established for the actual device arithmetic and sigmoid approximation.

## Down scheduling and verification

The host-only schedule uses wave 0 for N tiles 0–109 on all 110 logical cores, wave 1 for N tiles 110–159 on the first 50 cores, with local core index `nt % 110` mapped to `(index % 11, index / 11)`. The factory enqueues these as consecutive workloads on the same mesh queue, with absolute N offsets supplied to both reader and writer and DRAM buffers retained through blocking final readback. This relies on queue ordering and has not been validated on a live device. [`plan.cpp`](../probes/full_expert/plan.cpp) checks no overlap within each wave and exact coverage; [`test.py`](../probes/full_expert/test.py) compares the independently generated C++ schedule against the Python manifest, checks hashes, all padding, input identity, BF16 ties, and clamp examples.

Fixture generation and tests exited 0 in a `bwrap` sandbox with networking unshared, synthetic `/dev`, read-only `/` except `.scratch/full-expert`, local HOME/TMPDIR/cache, single-threaded BLAS and no bytecode writes. Logs: [`run.log`](../.scratch/full-expert/run.log), [`test.log`](../.scratch/full-expert/test.log); [manifest](../.scratch/full-expert/manifest.json). The schedule checker compiled with `g++ -std=c++17 -Wall -Wextra -Werror -O2`. The host factory compiled and linked against the preexisting T025 Metalium flags/libraries, and 13 Blackhole kernel objects cross-compiled, including all three activation TRISCs; see [`full-build-test.log`](../.scratch/full-expert/full-build-test.log). Cross compilation uses synthetic generated descriptors and placeholder accessor compile arguments: it is a source/object build, not a live JIT, full kernel link, or proof that generated runtime accessor arguments work. No device enumeration, hardware access, download, install, or external write was performed.

Reproduce from repository root (the local T014, T022, and T003 artifacts and installed NumPy/compiler are prerequisites):

```sh
mkdir -p .scratch/full-expert
out="$PWD/.scratch/full-expert"
bwrap --die-with-parent --unshare-net --ro-bind / / --dev /dev --proc /proc \
  --bind "$out" "$out" --chdir "$PWD" --setenv HOME "$out" --setenv TMPDIR "$out" \
  --setenv XDG_CACHE_HOME "$out" --setenv PYTHONDONTWRITEBYTECODE 1 \
  --setenv OPENBLAS_NUM_THREADS 1 --setenv OMP_NUM_THREADS 1 -- /bin/sh -c \
  'python probes/full_expert/oracle.py && g++ -std=c++17 -Wall -Wextra -Werror -O2 probes/full_expert/plan.cpp -o .scratch/full-expert/plan && python probes/full_expert/test.py'
```

## Metalium implementation and remaining work

[`metal_host.cpp`](../probes/full_expert/metal_host.cpp) defines a factory allocating DRAM for input, three BFP2 weights, gate/up outputs, hidden and output. It builds gate, up, fused clamped-SiLU multiplication, then two down workloads and enqueues them in order without an intermediate host transfer. The generalized reader uses K and N strides at runtime; compute uses HiFi4/FP32 destination and BF16 pack. The activation uses the pinned Blackhole `clamped_silu_glu_tile` SFPU API on two BF16 inputs and packs BF16. All stages use one output tile per core and preserve the existing gate circular-buffer protocol. The host accepts pre-tilized, face-order BF16 input words, while T022 input files are row-major tiles: **there is no fixture-loading/tilizing or readback-untilizing entry point**. The executable intentionally exposes only a device-free test, not a physical launcher.

Rebuild inside the sandbox above by replacing its final shell command with `python probes/full_expert/build.py && python probes/full_expert/cross_compile.py && OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 python probes/full_expert/test.py`. The build depends on the existing T025 log for pinned compiler flags and prebuilt Metalium libraries; the cross-compile script is derived from `scripts/check_gate_kernels_t025.py` and writes only in `.scratch/full-expert`. Host tests cover grid mapping, runtime reader arguments, complete 160-tile coverage and rejection of a malformed wave, but do not instantiate a mesh device or program. The script also compiles extra BF16-control variants for comparison; actual projection stages use BFP2.

Before any separately authorized physical run, add validated fixture loading/tilization and final untilization/comparison, a controlled launcher with lifecycle and fault-path queue draining, and device-free program/JIT tests where feasible. Review actual CB ownership, SFPU initialization and FP32 destination register synchronization, queue dependencies and buffer lifetimes, and validate generated accessor arguments and kernel linkage. The SFPU sigmoid is not necessarily identical to CPU `exp`, and no numerical tolerance is established. Then compare packed intermediates/output and padded rows on hardware under an approved guard. No such evidence exists here. Synthetic seeded inputs, one expert and CPU emulation do not establish model quality or performance.
