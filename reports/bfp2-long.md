# T015/A001: long-K BF16 × BFP2_B probe (offline)

**Result:** Both fixtures passed CPU reference, file/layout, and Metalium host packer checks. The default host executable compiled and linked with physical discovery and dispatch compiled out. The gated physical host code was syntax-checked only; no device JIT, live discovery, or hardware execution took place. No installs or writes outside the lab; T011 was preserved. The lead owns any future campaign.

## Probe and exact fixtures

[`probes/bfp2_long/`](../probes/bfp2_long/) extends the [T011 reduction](bfp2-reduce.md), with byte-identical copies of its three kernels. One core at logical `(0,0)` produces one 32×32 BF16 output tile for `A[32,K] × B[K,32]`, with `K=2304` (`Kt=72`) or `K=5120` (`Kt=160`). The reader streams one A and one B DRAM page per K step into one-page CBs 0/1; with `Mt=Nt=1`, both page indices are `kt`. Compute uses HiFi4 with FP32 destination accumulation disabled (the T011 default), holds one destination register tile through the entire K loop, and packs once to CB 16. The writer drains that single BF16 tile. Host sizes pack to 2048 B per BF16 page and 320 B per BFP2_B page. The BF16 and BFP2_B variants differ only in the B buffer/CB format and B upload. BF16 uses the exact decoded BFP2_B values and runs first; a BF16 mismatch blocks BFP2_B. Each comparison checks all 1024 finite outputs numerically for exact equality (signed zeros compare equal).

`fixtures.py` uses independently labeled deterministic SHAKE streams for A and B. Tiles are distinct and nonsymmetric with values in `{-1, 0, +1}`. Each row of A has eight nonzeros; each row of B has four, with both 16-column halves nonzero and exact shared exponent 127 in every face-row group. The packed B bytes decode exactly to the original fixture weights using the independent [T007 reference/decoder](bfp2-host.md). On reading the files back, sparse integer tile accumulation on decoded packed B agreed exactly with a separate dense logical row-by-column dot product on the stored BF16 A and control B. The largest per-output sum of absolute scalar products is below 256 for both sizes. This bounds *any* scalar partial sum in the correct product, regardless of order, within the range of exact BF16 integers; the test does not need overflow or rounding tolerance to explain a mismatch.

| K | A and BF16 control (bytes each) | Packed B (bytes) | CPU output range | Nonzero outputs | Max absolute tile-prefix sum | Max sum of absolute scalar products |
|---:|---:|---:|---:|---:|---:|---:|
| 2304 | 147456 | 23040 | −28 to 30 | 970/1024 | 32 | 102 |
| 5120 | 327680 | 51200 | −43 to 38 | 994/1024 | 44 | 200 |

The expected output is 2048 bytes for either size. BF16 files use little-endian row-major BF16 within each tile; the host verifies the Metalium tilize face order before building DRAM words. BFP2_B uses the packed face order directly. Binary fixtures and SHA256 are in [`.scratch/T015/`](../.scratch/T015/) (`k2304/`, `k5120/`, `fixtures.log`, `offline.sha256`).

### CPU sensitivity

| Deliberate CPU fault, A held fixed for B faults | K=2304 detected; mismatched outputs | K=5120 detected; mismatched outputs |
|---|---:|---:|
| Omit any one product tile pair (zero its B page) | 72/72; 529–609 | 160/160; 526–609 |
| Use only a proper K prefix, including empty | 72/72; 575–987 | 160/160; 575–1001 |
| Swap any single B tile pair | 2,556/2,556; 754–854 | 12,720/12,720; 749–857 |
| Replace one B tile with its previous/next neighbor, where defined | 142/142; 681–762 | 318/318; 677–762 |
| Reverse B, rotate B +1, rotate B −1 | 3/3; 995, 990, 988 | 3/3; 999, 999, 992 |

Counts are numerically different entries out of 1024, from [`.scratch/T015/fixtures.log`](../.scratch/T015/fixtures.log). These are modeled faults, not device injections. They do not prove detection of every composite permutation. Jointly reordering matched A/B pairs is mathematically invisible to this exact sum.

## Offline verification

From the lab root, `bash probes/bfp2_long/offline.sh` reruns the host checks against the existing `build-arch` and saved T010 descriptor (no descriptor refresh). Bubblewrap exposes a read-only host filesystem, synthetic `/dev`, PID and network isolation, and writable lab `.scratch/T015` only. HOME, TMPDIR and caches are lab-local. Verified:

- Existing Metalium revision `cbd2992f8c73d2f440aa67626cb841eb1510b814`; build database, `libtt_metal.so`, and saved descriptor digests in `.scratch/T015/build-identity.log`.
- Offline host executable linked (`.scratch/T015/build.log`); gated host source passed `-DT015_ENABLE_PHYSICAL=1 -fsyntax-only` (`.scratch/T015/physical-source.log`). This did not produce a physical binary or JIT any device code.
- Both offline invocations accepted the exact fixture lengths, tilize order, absolute kernel paths and saved single-Blackhole descriptor for `0000:19:00.0`. Negative CLI checks reject the physical flag, missing mode, unsupported K, relative/missing kernels, wrong binary length and altered descriptor BDF (`.scratch/T015/offline.log`).
- Real Metalium host packer in mock mode matched all packed bytes and unpacked values at both K for FP32/BF16 and row-major batch, face-major batch and per-tile packing (`.scratch/T015/packer.log`). Mock-descriptor warnings are not hardware observations.
- `bash -n probes/bfp2_long/offline.sh`, `sha256sum -c .scratch/T015/offline.sha256`, the before/after T011 source/report manifest (`.scratch/T015/t011-preservation.log`), and T011's existing authorized manifest all passed. The T011 and T015 kernel directories compare byte-identical.

## Guarded future run (plan only)

1. Obtain fresh explicit operator authorization and exclusive reservation. Do not reuse T011 authorization or its launcher state. The lead should author/review a new one-shot launcher adapted from [T011](bfp2-reduce.md), with a new atomic campaign directory under lab scratch. No launcher using the physical flag was prepared or executed here.
2. Revalidate the offline fixtures and known runtime/library identity. In the offline sandbox, build a **separate** executable with `-DT015_ENABLE_PHYSICAL=1` using the same host compile/link flags, keeping `.scratch/T015/bfp2_long` offline-only. Exercise saved-descriptor mode with that executable before mounting a target. Freeze the exact authorized executable, fixture files, kernels, runtime identity, and launch parameters with a new manifest; recheck it before each K. The gated executable requires `--physical-authorized` and exact `TT_VISIBLE_DEVICES=0000:19:00.0`, rejects simulator/mock/emulation settings and checks single-device PCIe discovery and the live descriptor before opening.
3. In the reserved session, preflight immediately before each K: exact approved node/BDF/ASIC and expected clock, no matching device or UMD lock holders, no relevant new kernel faults, and no overlapping campaign. If reauthorized for the T011 target, verify `/dev/tenstorrent/0`, BDF `0000:19:00.0`, ASIC `8FB73AF33254E512`, and 800 MHz per historical T011 guard. These checks do not replace reservation. Use a fresh isolated sandbox with only the authorized accelerator visible, original writable shared UMD lock inodes, and read-only host root except the authorized lock binds and lab-local per-run HOME/cache/runtime. Bind lab-backed scratch as `/tmp` (preserve T010/T011 `O_TMPFILE` semantics) and verify mounts, inodes and dump suppression. No exposure of other accelerators.
4. Run one `K=2304` invocation, then at most one `K=5120` invocation only after success at the first K. Use an operator-approved hard deadline per invocation including JIT and close (T011 precedent: 115 s TERM + 5 s KILL grace). Capture command, timestamps, status, comparison and close markers, and kernel journal pre/postflight even on failure. Require status 0, BF16 control and BFP2_B both `mismatches=0 max_abs=0`, explicit close returning true, wrapper release, and a clean kernel postflight before advancing or declaring success. Any missing evidence, mismatch, timeout, or device/teardown fault stops the sequence; no reset, retry or automatic recovery. Escalate to the operator.

A future exact pass would establish correctness only for these sparse signed fixtures, output tile and unchanged T011-style kernel path, not general BFP2 accuracy, other exponents, TTNN support, or performance. Failing BF16 would leave the mixed format untested; failing BFP2_B after a BF16 pass would prioritize the mixed-format path, not by itself prove a hardware limitation.
