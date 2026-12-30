# BF16 × BFP2_B/BFP4_B: source audit

**Scope and provenance.** Read-only inspection of `/home/thebe/ResourceVol/repos/FROM-GITHUB/tenstorrent/tt-metal`, HEAD `cbd2992f8c73d2f440aa67626cb841eb1510b814`; paths below are relative to that root. The checkout was already dirty (`enter.sh`, an unrelated programming-example file, and `build-arch/`); no checkout changes or builds were made. Results are source-level, not measured on hardware. The checked-in Blackhole LLK is under `tt_metal/tt-llk/tt_llk_blackhole`.

## Finding

**BFP4_B is a TTNN tensor dtype and a plausible BF16-weight matmul path, not a guarantee for every configuration. BFP2_B exists at Metal data-format, host-packing and Blackhole unpack levels, but this revision does not expose a TTNN BFLOAT2_B tensor dtype or normal TTNN conversion/matmul path.** Do not treat a low-level format enum as proof of end-to-end TTNN support, nor treat packed DRAM bytes as native 2-/4-bit multiply throughput.

## Conversion and storage

* `ttnn/ttnn/types.py:19` exposes `bfloat4_b`; `tt_metal/impl/tensor/tensor_types.cpp:102-115` recognizes BFLOAT4_B and maps BFLOAT16 to Float16_b and BFLOAT4_B to Bfp4_b, with no BFLOAT2_B mapping. `ttnn/ttnn/operations/core.py:298-321,414-420` routes from_torch into Tensor creation; the docstring describes a padding conversion path, but should not be assumed to describe every actual importer branch. Host tensor conversion explicitly tilizes row-major input and calls `pack_as_bfp4_tiles` with B exponent (`tt_metal/impl/tensor/tensor_apis.cpp:455-476`). This is quantization, not a bitcast. Source dtype, padding, layout, and optional col-tilization affect the result.
* Lower-level `tt_metal/impl/data_format/bfloat2.cpp:23-37` implements Bfp2_b host packing from float or bfloat16; `tt_metal/api/tt-metalium/data_formats/bfloat2.hpp` exposes it. It does not supply the missing TTNN dtype plumbing.
* Standard 32×32 tile: four 16×16 faces, one 8-bit shared exponent per 16-element face row (64 exponent bytes). The packed tile has its exponent section first, followed by face-ordered row-major packed data; the shared exponent is selected from each face row. See `tt_metal/impl/data_format/blockfloat_common.cpp:402-410,429-500`. `tt_metal/api/tt-metalium/data_formats/data_format.hpp:122-129` gives 320 bytes BFP2_B (256 payload + 64 exponent) and 576 bytes BFP4_B (512 + 64); BF16 is 2,048 bytes. These are full standard tiles, not arbitrary tiny-tile sizes or proof of physical allocation size. Packed values include sign; effective total rates including exponents are 2.5 and 4.5 bits/value.
* A DRAM tensor comprises tile pages, not an ordinary row-major 2-/4-bit array. Standard matmul readers use tensor accessors for the operands (`ttnn/cpp/ttnn/operations/matmul/device/kernels/dataflow/reader_bmm_tile_layout.cpp:48-61`); actual interleaving/bank placement or DRAM sharding is determined by memory configuration. Do not assume one physically contiguous expert allocation or include alignment, shard padding, allocator metadata, replication, and routing buffers in the tile payload estimate below.

## Expert payload sizing

Assume three independent dense 5120×2304 matrices, standard 32×32 tiles, no extra padding: each has 160×72 = 11,520 tiles; expert total 34,560 tiles and 35,389,440 weights. The transpose has the same tile count. This describes weight payload only, not activations or model overhead.

| Format | Bytes/tile | Bytes/matrix | Bytes/3 matrices | MiB/3 matrices |
|---|---:|---:|---:|---:|
| BFP2_B | 320 | 3,686,400 | 11,059,200 | 10.546875 |
| BFP4_B | 576 | 6,635,520 | 19,906,560 | 18.984375 |
| BF16 | 2,048 | 23,592,960 | 70,778,880 | 67.5 |

BFP2_B figures are a **hypothetical low-level tile representation**, not an available TTNN BFLOAT2_B allocation claim.

## Matmul and Blackhole compute

* `ttnn/cpp/ttnn/operations/matmul/device/matmul_device_operation.cpp:37-95` requires allocated same-device TILE operands, floating-point dtypes, 32-wide A inner tiles and 32-high B inner tiles, matching logical and padded K, positive dimensions. It does not impose equal A/B dtype in those basic checks. BFLOAT4_B additionally needs A tile height or B tile width ≥4 (`:147-169`). Compressed B on 1D/2D multicast with A tile height <16 is rejected; transposed 32×16 B tiles also rejected (`:172-214`). Other chosen configs, sharding, bias, and shape restrictions still apply; this is not an exhaustive eligibility guarantee.
* A representative DRAM-sharded kernel waits for activation and weight dataflow buffers, invokes `matmul_block`, and packs accumulated tiles (`ttnn/cpp/ttnn/operations/matmul/device/kernels/compute/bmm_dram_sharded_multicore.cpp:55-102`). That is a candidate path, not proof it is selected for a particular TTNN call. Compute fidelity, accumulation mode, config selection and partial-sum handling affect numerical behavior and speed.
* For Blackhole, `tt_metal/tt-llk/tt_llk_blackhole/common/inc/cunpack_common.h:427-454` describes BFP2_B/BFP4_B as L1 input formats and states identity ISA configuration produces BF16 register content normally or TF32 with FP32 destination accumulation; expansion to BFP8_B is also supported. `tt_metal/jit_build/data_format.cpp:137-165` normally preserves BFP format as unpack destination encoding. Thus format encoding at unpack configuration is not the actual register precision and **does not establish native packed BFP2/BFP4 matrix multiplication**. Distinguish BF16/TF32 register representation from destination accumulation precision and from math fidelity. `tt_metal/jit_build/data_format.cpp:49-56,64-84` groups BF16 and BFP*_B in the same exponent family, consistent with mixed B-family operands at this layer. Experimental face-compressed LLKs (`tt_metal/tt-llk/tt_llk_blackhole/llk_lib/experimental/llk_unpack_AB_face_compressed_mm.h`) are separate custom paths, not evidence ordinary TTNN dispatch uses BFP2.

## Minimum on-device tests before claiming support or savings

1. On the intended Blackhole and exact software revision, construct BF16 activations and BFP4_B TILE weights with `from_torch`, place in intended DRAM layout, verify dtype/spec and round-trip quantized weights against host packing, including signed values, exponent boundaries and any transpose/col-tilization. Measure actual device buffer allocation including shard padding, not only payload arithmetic.
2. Run BF16 × BFP4_B against a reference formed from the **round-tripped quantized weights**, plus BF16 baseline, using intended M/decode, K/N, layouts, program config and output dtype. Check numeric error, no hangs, and repeat after program-cache reuse with changed buffer addresses; separately test fidelity/FP32 destination accumulation choices. Record selected kernel/config and profiling to establish actual path and cost.
3. BFP2 requires an explicitly designed low-level Metal test: pack known tiles, transfer them, use a matching Bfp2_b CB/unpack + Blackhole matmul kernel, compare output to host-unpacked reference and test both normal and FP32 accumulation, bounds and repeated launches. If TTNN support is required, first implement/expose and validate the missing dtype/conversion/dispatch; this source audit supplies no claim that the low-level experiment will work end-to-end. Benchmark transfer and compute separately; neither footprint nor enum support predicts speed or accuracy.
