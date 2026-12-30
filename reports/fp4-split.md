# T143/A001 — exact native two-plane FP4, offline

**The split works numerically, but keep [T139](fp4-expand.md)'s pre-expanded BFP8_B as the first latency control.** The split saves 17.65% of weight storage vs that control, only 11.94% of M8 requested bytes with activation reuse, and doubles dense projection work. It needs no per-group scale computation or scalar expansion at inference. Source supports investigating transpose; neither the mixed-format schedule nor its speed is verified on hardware.

## Encoding and CPU evidence

[Checker](../probes/fp4_split/check.py), [hashes, counts and projection results](../probes/fp4_split/results.json). Run `python3 -IB probes/fp4_split/check.py --real` (one BLAS thread; omit flag for synthetic only). Read only [T133](iq-source-fixture.md)'s six SHA-pinned private FP4 files. All model-derived planes in memory only. No SDK build/execution, model download, device access or throughput measurement.

For one E2M1 lane with sign σ, magnitude `m/2`, `m∈{0,1,2,3,4,6,8,12}`, and unsigned E8M0 scale byte S per output × K32, the weight is

`Q+R = σ floor(m/2)·2^(S−127) + σ (m mod 2)·2^(S−128)`.

* Physically tile **[N,K]**, not [K,N], within each 32×32 B page; global schedule still `kt*Nt+nt`. Face order TL/TR/BL/BR, 16 rows per face, row-major, low bits first. Each face row now shares a single S across its 16 K lanes. Planes have independent 64-byte exponent sections, then 512 or 256 payload bytes. Store sign only on nonzero magnitudes. Zero face row → zero exponent. Code checks `2≤S≤252` so all nonzero plane values are ordinary finite normals.
* **BFP4_B**: let `q=floor(m/2)` (≤6); for a nonempty face row `j=2−floor(log2(max q))`. Use E=`S+2−j` and signed magnitude `q<<j`. Decoded unit `2^(E−129)` reconstructs Q exactly, including rows whose maximum is small. **BFP2_B**: nonempty row E=`S−1`, codes 0/1/3 for 0/+1/−1; unit `2^(E−127)`. This is actual plane packing, not block integer math. See pinned `tt_metal/impl/data_format/blockfloat_common.cpp:137–201` for decoding semantics.
* Independently unpacked each plane from serialized bytes, transposed back into logical `[K,N]`, and summed against a direct level-table FP32 decoder. **All 35,389,440 values** across 34,560 tile pairs exact after canonicalizing 2,042,364 negative zeros to +0. Synthetic tests include all 256 packed input bytes, S sweep, signed zeros, hand-authored golden bytes in all four faces, and rejected scales. No native SDK byte comparison claimed.
* Eight BF16-rounded normal input rows per projection, PCG64 seed 143001, no layer chain. Dense binary64 `X(Q+R)` matched `XQ+XR` exactly in this test. FP32 CPU K32 partials with one accumulator show why exact weights do **not** imply output parity. Versus direct unsplit decoded FP4, processing Q then R within each K256 changed 2 of 77,824 final BF16 values; all-K Q then all-K R changed 4. Maximum FP32 absolute difference 1.91e−6 across these tests. These are host summation-order probes, not Blackhole, activation-quantization or model-quality tests.

## Sparse residual?

R is nonzero just for magnitudes 0.5 and 1.5: **8,390,544 lanes (23.71%)**. Although 29.19% of residual face rows are empty, **no empty face or tile**; each tile has 113–362 live lanes. Also packed and checked an adaptive version: when a face row's maximum m ≤7, store m directly in BFP4_B using the same normalization with `S−1` and zero its residual. This leaves 6,320,147 lanes (17.86%), 43.06% empty face rows and *still no empty face or tile*. No tile-level contraction savings. Masking/compacting individual rows would need a new unpack/data path and does not reduce the ordinary 320 B pages or dense MVMUL count.

## Blackhole path, source only

Local `tt-metal` HEAD `cbd2992f8c73d2f440aa67626cb841eb1510b814`; paths below relative to `tt_metal/` (`BH` = `tt-llk/tt_llk_blackhole`).

* `hw/inc/api/compute/matmul.h:90–125,154–186`: reversed startup (`in1` weight maps to SrcA); `matmul_init(in0,in1,1)` sends transpose to both unpack and math, then `matmul_tiles` accumulates into acquired DST. `tt-llk/common/tensor_shape.h:252–260` admits 8×32 by full 32×32. `BH/llk_lib/llk_math_matmul.h:844–875` disallows transposed 32×16 and 16×32 B, not full B. Do not rely on the Quasar-only MxFp4 path.
* `BH/llk_lib/llk_unpack_AB_matmul.h:325–369` enables within-face transpose. `BH/llk_lib/llk_math_matmul.h:210–226,265–289,379–403,428–438` has partial-face transpose address modifiers and a four-MVMUL replay per fidelity phase: the transposed SrcA face walk swaps faces 1 and 2. `BH/common/inc/cunpack_common.h:427–454` lists BFP4_B and BFP2_B unpack, not a dual-plane fused operation. Check one-hot and face-boundary impulses through each typed CB separately first.
* Start with HiFi4, FP32 DST, one final BF16 pack. Hold A until both planes consume it. Use separate typed B CBs. Correctly reconfigure SrcA (see `hw/inc/api/compute/reconfig_data_format.h:50–67,192–209`) and restore transpose/MM state between formats, including tile strides; short init alone is not a general descriptor repair. Prove live DST preservation, clean entry, unpack/math sequencing and CB lifetimes before relying on a shared accumulator. No pack/reload or kernel boundary between planes is assumed. Separate rounded outputs change the precision contract; even one extra FP32 M8 partial write/read per projection owner would add 622,592 B before any merge overhead.

## Traffic and break-even gates

Using [M8 group8 scheduling](expert-m8-launch.md): 72 + 72 + 110 + 50 owners, 160/160/72/72 K32 steps in serial waves. 34,560 tile visits per single plane. Baseline 17,960,960 nonweight requested bytes includes 17,694,720 repeated 512 B activation reads. No physical counters, bridge local fills, allocator overhead or host transfers.

|Representation|Weight bytes/tile|Expert weight B|Total requested B|Dense projection FLOPs|
|---|---:|---:|---:|---:|
|T139 compressed, expand on read|544|18,800,640|36,761,600|566,231,040 + expansion work|
|Pre-expanded BFP8_B|1,088|37,601,280|55,562,240|566,231,040|
|Two planes, A reused|896|30,965,760|48,926,720|1,132,462,080|
|Two planes, A reread|896|30,965,760|66,621,440|1,132,462,080|

Split = **7 bpw**, 64.7% larger than compressed FP4. For each K256 group, retain 8 A pages and both B planes plus one output: `4096+4608+2560+512=11,776 B` before extra buffering/code. Even with one DRAM fetch the A CB is consumed twice. In fixed Q,R group order the critical path has 112 inter-plane format transitions (39+39+17+17); alternating group order Q,R then R,Q could reduce this to 58 but changes accumulation order. Keeping the whole A per owner instead costs 81,920 B for gate/up or 36,864 B down for A alone; then one switch per wave suffices.

* Versus pre-expanded BFP8_B, **6,635,520 B** saved with reuse. In a serialized bandwidth-plus-extra-work model at an illustrative 200 GB/s of effective requested traffic this buys **33.18 µs total**, only **71.5 ns per extra critical-path K32 step** including its share of switches. Without reuse even the byte saving disappears. In a perfect-overlap roofline using common effective projection rate P and bandwidth B, a win requires `P/B > 1,132,462,080 / 55,562,240 = 20.38 FLOP/B`; the full byte-ratio benefit requires ≥23.15 FLOP/B. Neither model is measured.
* Versus inline compressed T139 BFP8 expansion, the split **adds** 12,165,120 B even with reuse (60.83 µs at the same illustrative bandwidth). Avoiding T139's 2,200 generic RV32 instructions/tile matters only if enough expansion delay is exposed to pay for those bytes, second contraction and format changes. Do not treat instruction counts as elapsed time. Measure the single-plane reference first; consider split for capacity relative to pre-expanded weights, not as a demonstrated latency optimization.
