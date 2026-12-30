# T007/A001 — CPU-only Metalium BFP2_B packing

**Result: PASS against the pinned, alignment-aware reference.** The real `pack_as_bfp2_tiles` produced 320 bytes per standard 32×32 tile. Four deterministic finite tiles passed for both FP32 and BF16 inputs: **0 exponent/payload byte mismatches**, and **0 decoded-bit mismatches** for both the independent decoder and Metalium's CPU unpacker. Packing the tiles individually or as a batch, and supplying row-major or face-major input, gave identical bytes. The same test exposed **two FP32 lanes that differ from ideal rounding without pre-alignment**, described below. No hardware or simulator was opened.

## Evidence

- **Layout/sign:** 64 exponent bytes precede 256 payload bytes. Face order is top-left, top-right, bottom-left, bottom-right; within each face, rows are consecutive. Face row `g` uses exponent byte `g` and payload bytes `64 + 4*g` through `67 + 4*g`. Within a payload byte, columns run from the least to most significant two-bit field. Codes `00`, `01`, `11` decode to `+0`, `+2^(E-127)`, `-2^(E-127)` respectively for the normal exponents tested; the encoder never emitted `10` (negative zero). The golden tile's exponent byte 0 is `0x7b` and first payload word in byte order is `c4 d0 dd 00`. Its first four row-major BF16 words are `0000 3d80 0000 bd80`.
- **Zeros:** All 320 bytes of the mixed `+0`, `-0`, and signed subnormal tile were zero. An additional fixture exercised the smallest FP32 normal (`2^-126`) alongside flushed subnormals. Loss counts compare values, so changing `-0` to `+0` does not inflate them; the output bits were checked separately.
- **Shared exponents / outlier:** Adding `-64` at `(row 0, col 15)` made exponent byte 0 equal 133 and zeroed all 15 other nonzero values in that face row. The next row of the same face and the other face in the same logical row stayed at exponent 127; both controls retained all eight lanes with `|x| > 0.5`. A separate face row tested large exponent gaps (`2^100` alongside `-2^126`).
- **Rounding:** At unit scale 1, `±0.5` ties to zero, values sufficiently above that threshold round to `±1`, and magnitudes `1.5` and `1.75` stay at 1 after saturation. At row 0, columns 6 and 7, FP32 inputs `±(0.5 + 2^-24)` would round to `±1` in a direct real-scale quantizer. The pinned implementation first shifts the significand to the block scale and drops the low bit, making the aligned magnitude exactly `0.5`; both lanes pack as `00`. A value two FP32 steps above the midpoint, `0.5 + 2^-23`, packs as `01`. This is an observed **rounding difference vs ideal**, not a sign, exponent, or layout discrepancy. BF16 conversion of those one-ULP FP32 probes already lands on `±0.5`, so there was no corresponding BF16 discrepancy.

The independent Python reference computes the scale with `frexp`, then quantizes the magnitude in units of that scale. For the pinned-behavior check, it floors the normalized magnitude onto a `2^-23` grid before ties-to-even and clamps the magnitude to 1; for the ideal check it omits that floor. Both models flush source exponents of zero. The separately implemented decoder consumes the real packed bytes and emits row-major BF16 words; the test also checks Metalium's CPU unpacker bitwise against the reference.

| Fixture | Inputs | Expected quantization/flush loss vs source: changed of 1,024 / nonzero-to-zero / max abs | Additional packing difference vs ideal |
|---|---|---|---|
| Golden | FP32 and BF16 | 704 / 320 / 14 | none |
| Zero/subnormal | FP32 and BF16 | 512 / 512 / 7.35e-40 | none |
| Outlier/control | FP32 and BF16 | 62 / 54 / 1.27e30 | none |
| Rounding | FP32 | 13 / 4 / 0.75 | 2 more nonzero-to-zero lanes |
| Rounding | BF16 | 13 / 8 / 0.75 | none |

The table uses the ideal model **at the input dtype**; the loss from converting FP32 fixtures to BF16 is not counted as BFP2 loss. The tests check exact bytes against the alignment-aware model with no tolerance.

## Reproduce and hand off to T008

Run from the lab root:

```bash
set -o pipefail
probes/bfp2_host/run.py 2>&1 | tee .scratch/T007/host-probe.log
sha256sum -c .scratch/T007/SHA256SUMS
```

`run.py` checks the revision and relevant tracked sources, compiles unmodified `bfloat2.cpp` and `blockfloat_common.cpp` using the existing `build-arch` compile flags (without the PCH), and explicitly links those objects into the probe. It reuses existing `build-arch` libraries for dependencies including mock HAL/UMD and BF16 conversion. An alternate path to the same pinned and built checkout can be supplied as the only argument. Prerequisites are the local Linux/x86-64 build tree, compiler/dependencies already referenced by that tree, Python 3.11+ and working Bubblewrap namespaces. The test ran with GCC 16.2.1 on an AMD Ryzen 9 9950X; the CPU advertises the flags for the pinned AVX-512 auto-dispatch path. Alternate SIMD paths were not forced independently.

Bubblewrap makes the host filesystem read-only except `.scratch/T007`, uses a fresh `/dev` with no accelerator nodes, and disables networking. Environment, build/temp/cache paths, and core-dump suppression are set by the harness. `TT_METAL_MOCK_CLUSTER_DESC_PATH` uses the checked-out Blackhole `p100_cluster_desc.yaml` solely to supply the HAL metadata needed by the packer. UMD logged mock descriptor board/harvesting warnings and explicitly logged that device driver calls were mocked; there was no blocker. The status of the initially dirty Metalium checkout was unchanged. No installs or other lab access were needed.

The following files are written after all comparisons pass. The second run regenerated identical hashes. Both files are headerless; no tile transpose is applied.

| Lab-local path | T008 contract | SHA256 |
|---|---|---|
| `.scratch/T007/weights.bin` | One packed 320-byte BFP2_B tile, actual Metalium output | `1b757842dcf5aa213046d904753096480357143bad322863358c27498323482f` |
| `.scratch/T007/expected.bin` | 2,048 bytes, independently decoded 32×32 BF16, row-major little-endian | `eccc8dabe44739004d3645a7d30b5fb39c3a52fb0a78a3efd36d9ef2bd627f59` |

T008 should compare device decoding to `expected.bin`, not to the pre-quantization FP32 fixture. The golden tile uses BF16-exact source values and yields identical packed bytes via either entry point. `.scratch/T007/host-probe.log` records the test output. There is no device-unpack, matmul, TTNN dtype, or model accuracy claim here; nonfinite inputs and tiny tiles were not tested.

**Source references** (paths relative to `tt-metal` at `cbd2992f8c73d2f440aa67626cb841eb1510b814`): `tt_metal/impl/data_format/bfloat2.cpp:23–37,62–69` (API and HAL lookup), `tt_metal/impl/data_format/blockfloat_common.cpp:369–394` (dispatch to CPU tile encoder), `tt_metal/impl/data_format/bfp_tile_encode.hpp:24–35,74–96` (padding, face order), `tt_metal/impl/data_format/bfp_simd.hpp:17–56,114–166` (alignment, rounding, sign, dispatch), `tt_metal/api/tt-metalium/data_formats/data_format.hpp:122–129` (standard tile sizes), and `tt_metal/llrt/get_platform_architecture.hpp:111–138` / `tt_metal/llrt/tt_cluster.cpp:536–545` (mock metadata and driver path). Background: [formats.md](formats.md).
