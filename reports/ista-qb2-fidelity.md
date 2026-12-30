# T054 — CPU-only fidelity of QB2 packing on ISTA L0 E0

**Result:** On this IQ1_S expert, the released hot/cold packing defaults produce **28.5–34.6% relative L2 weight error and 53.2–57.0% full-expert output error** on seeded synthetic activations. Cold gives slightly *lower* weight and individual projection relative L2 and higher full-expert cosine, but *higher* full-expert relative L2 at every tested input RMS. Neither tier should be treated as an interchangeable decoded-IQ expert on this evidence. This is a fidelity probe, not a model-quality verdict.

## Input and source path

- L0 E0 from the [T050 verified Biomanticus pack](basalt-ista-warm.md), pinned HF revision `ed00b24c5d3ceae144c645eabb262fb964266a49`. The [T049 cached header, meta and layout](../.scratch/T049/) establish single-part v2, `experts` base **459,276,288**, v5 index `0 19 19 0 6912000`, layout/meta SHA-256 agreement with the cached header, and layer clamp 10. The probe stat-checks the local file size, then makes **one `pread` of 6,912,000 B (6.592 MiB)** at that offset; it does not read the rest of the pack or rehash the 241 GB file. Slice SHA-256 `f1c58137cd7d577e5941808cc3e6d0180284758fa0ef990138328ab1fd8bb6b9`.
- Basalt v5 blob order is `[gate | up | down]` ([converter](../.scratch/T003/basalt/tools/convert/model_sections.py#L393-L447)): gate/up `[2304,5120]`, down `[5120,2304]` in `[output,input]` convention, 2,304,000 B and 46,080 IQ1_S blocks per projection. The *pack name* says IQ1_M, but this expert's three actual type IDs are IQ1_S (19). No assertion that original GGUF expert bytes or the publisher's packed cache were independently fetched/compared.
- IQ1_S decode takes a 50-B block (`fp16 d`, 32 low grid index bytes, 8 LE `uint16` headers). Each 32-weight group uses `d*(2*scale_bits+1)` and signed `1/8` added to each grid lane before scaling. Reviewed the [Basalt CPU decoder](../.scratch/T003/basalt/src/kernels/cpu/ggml/ggml_quants.c#L1258-L1283) and [CPU table](../.scratch/T003/basalt/include/basalt/ggml/ggml_common.h#L1054-L1059) at `b9761d8d944888a0b8de5b568f7e4b24e1f1580d`. Independent check uses a scalar byte walk and integer eighths with the separately encoded [packed 2-bit grid literal](../.scratch/T003/basalt/tools/ggufq.py#L841-L847). All 2,048×8 table lanes agree, including a third check against local llama.cpp `3cf03257f219afbe7334045ff7c6a06ac68c627d` (`ggml/src/ggml-common.h:1135`, `ggml-quants.c:2650`). Tested all indices in 64 synthetic blocks, and **774 real blocks** (first/last plus 256 random per projection) bit-for-bit, max difference zero.

## Released QB2 host packing reproduced

Source: [QB2 pinned release `3d55d42`](https://huggingface.co/yunsooJ/DeepSeek-V4.1-Flash-1214-GSQ-RCO-QB2/tree/3d55d429d969befed7effe3bc3c61b8a06ddb6f3/code), the two verified archives in [`.scratch/qb2/`](../.scratch/qb2/), and [T052/T053 audit](qb2-audit.md). Inspected text only. Archive SHA-256s: `bh-gsq-tp4-m9.tar.gz` `7dd8e720f2d97f17ebcf6f58af33d384414b38f78f5f142b150777a3861a809a`; `strata-bh-tp4-wave6.tar.gz` `ed481745e165765f075784638f9702cbb3d604d6a1f4a1fee39dfdd9175ff613`.

- [Release launcher](../.scratch/qb2/bench_suite_p3.py#L1102-L1148) sets `BH_TP4=1`, `BH_EXPERT_FMT=hybrid` ([CLI default](../.scratch/qb2/bench_suite_p3.py#L2248-L2253)), `BH_PRELOAD=1`, `BH_MOE_FUSED=1`, `BH_MOE_OUT_BF16=1`, and prefill/fused-expert flags. `bh_tp4/ds4_bh_rt.cpp:507–545` maps hybrid to BFP2 hot; `bh_tp4/ds4_bh_gguf.cpp:5630–5634,5944–5956` uses TQ1_75 cold and forwards the expert GSQ flag to **both**. The launcher does not set `BH_EXP_GSQ_OPT`; released runtime defaults it **off**. No exponent search or dense/head GSQ flag substituted. The publisher reports hybrid tier counts, not a complete inherited environment or original cache bytes; a non-default inherited `BH_EXP_GSQ_OPT` or `--env` override cannot be ruled out for the silicon numbers.
- `ds4_bh_gguf.cpp:155–172,209–266` dequantizes directly to float32, **no BF16 weight intermediate**. Four 576-wide intermediate shards; each chip packs its own gate rows, then up rows, then down strips sliced on K. 16 output rows × 16 K columns/tile; pack chunks contain up to 2,048 K columns (gate/up chunks 2048+2048+1024, down shard 576), with all chunk exponents preceding all chunk payload bytes. No difference in tile boundaries when slicing down at a multiple of 16, but sharding changes the serialized chunk layout.
- **Hot BFP2_b** (`bh-gsq-tp4/src/bh_gsq_quant.cpp:82–94,112–117,238–320`): one exponent per fixed K column over 16 output rows, from max absolute float32 exponent (under 7 suppressed). Nonzero codes if `|w| >= 0.5*2^(e-127)` (half tie keeps the magnitude); sign/magnitude `0/1/3` for `0/+/-`, rows packed least-significant first. 16 exponent + 64 data bytes/tile.
- **Cold BH-TQ1_75** (`bh_gsq_quant.cpp:514–621,748–784`): each group is **four adjacent K columns × 16 output rows**, traversed column-first. Float32 sequential mean absolute value × `1.4f`, followed by one Lloyd update averaging magnitudes at or above half the initial scale. Floor alpha with `1e-30f`; round in log2 via mantissa `>= 0x3504F3`, then exponent clamp [7,254]; all-zero groups are encoded as zero. Quantize by the final half threshold, including ties. Per tile: four exponent bytes; then four LE bytes with row-15 codes and 48 bytes with three base-3 bytes per column for rows 0–14. `brisc_bh_gsq.cpp:466–563` splats each shared exponent to its four columns and maps ternary `0/1/2` to BFP2 `0/1/3` by LUT. This expansion preserves the cold reconstruction, **not** the original hot bytes or hot error.

**Byte verification:** Hand-specified position/sign/zero fixtures, hot half tie, cold float32 exponent-quantization boundary, and 2048+16 short chunk passed. A second scalar encoder matched exact bytes for first/middle/last strips of **every projection on every chip** (36 strips per format), plus the seeded short-chunk fixture. All cold strips decoded identically via the direct base-3 reader and a separately assembled BRISC-style LUT expansion to hot layout. Per-format sizes:

| Payload | B per 16×16 tile | B per projection/chip | B per expert/chip | B per expert |
|---|---:|---:|---:|---:|
| Original IQ1_S | — | — | — | 6,912,000 |
| Hot BFP2_b | 80 | 921,600 | 2,764,800 | 11,059,200 |
| Cold BH-TQ1_75 | 56 | 645,120 | 1,935,360 | 7,741,440 |
| Cold expanded in hot layout | 80 | 921,600 | 2,764,800 | 11,059,200 |

Cold is 30% smaller than hot but **12% larger than this original IQ1_S blob** (hot +60%); this excludes device channel strip placement/slot padding. The [machine-readable results](../probes/ista_qb2/results.json) include hashes of each input projection and each packed chip/role, cold expansion hashes, and all unrounded metrics. The byte checks compare independent CPU implementations against the reviewed serialization, not hardware capture or the release cache.

## Fidelity vs decoded IQ1_S

Input: NumPy PCG64 seed `54001`, 32 independent standard-normal vectors per RMS (0.25, 1, 4), each normalized to the stated RMS. Weight-only path uses FP32 GEMMs and stable sigmoid in software. Full expert: `g = Gx`, `u = Ux`, `h = SiLU(min(g,10))*clip(u,-10,10)`, `y = D h` with four K partials summed in FP32. This clamp order matches `bh_gsq_kernels.sfpu:75–90` as reviewed in the archive. Gate/up projection metrics are **before** the clamp. Down-only gets the same decoded-IQ hidden on both sides, so it isolates down weight error. Results aggregate all entries for each RMS; relative L2 = `||candidate − ref||₂ / ||ref||₂`. At RMS 4 the IQ gate/up clamp rates were 4.82% / 9.22%; at the two lower RMS values no gate/up clamp fired in any format.

| Weights | Hot rel. L2 | Hot cosine | Cold rel. L2 | Cold cosine |
|---|---:|---:|---:|---:|
| Gate | 29.66% | .9583 | 28.74% | .9629 |
| Up | 29.44% | .9591 | 28.54% | .9639 |
| Down | 34.60% | .9456 | 34.30% | .9544 |

All RMS groups, **hot / cold relative L2**:

| Input RMS | Gate | Up | Gated hidden | Down only | Full expert | Full cosine (hot / cold) |
|---|---:|---:|---:|---:|---:|---:|
| 0.25 | 29.68 / 28.72% | 29.43 / 28.48% | 40.48 / 40.88% | 34.43 / 33.97% | **53.60 / 57.03%** | .8701 / .8792 |
| 1 | 29.63 / 28.65% | 29.27 / 28.39% | 40.49 / 41.07% | 34.20 / 33.82% | **53.16 / 57.01%** | .8726 / .8814 |
| 4 | 29.58 / 28.63% | 29.44 / 28.49% | 39.72 / 39.08% | 34.71 / 34.45% | **53.65 / 55.66%** | .8730 / .8855 |

An extra **BF16-boundary sensitivity** variant rounds input, gated hidden and each chip's isolated expert output before FP32 sum (round-to-nearest-even). Compared to decoded IQ evaluated with the *same* BF16 boundaries, full relative L2 at RMS 1 is 53.16% hot / 57.01% cold. Rounding the IQ reference alone changes its output by ~0.32–0.33% relative L2 across the three RMS groups. This is informed by the BF16 input, output flag and hidden path in `ds4_bh_gguf.cpp:2701–2785` and `brisc_bh_gsq.cpp:4319–4329,4362–4366`; it is not SFPU/TT math or fused-output parity. Real fused decode weights and accumulates several routed outputs plus shared on each chip before output rounding, not separately rounding the output of an isolated unit-weight expert.

**Limits / next step:** No other experts, mixed types or layers; no real hidden states, route weights/selection, shared expert, logits, perplexity, latency or hardware runs. FP32 CPU projections and exact mathematical SwiGLU isolate weight packing; they do not emulate MVMUL accumulation, SFPU approximation, on-chip summation order, production activation quantization for IQ kernels, or prefill/dispatch. Determine whether the error persists on real activation traces and across representative routed experts and quant types before making model-quality or placement decisions.

## Reproduction

From repository root with existing NumPy (run used 2.5.5) and the T049/T050 files:

```sh
OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 python3 -B probes/ista_qb2/run.py --self-test
OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 python3 -B probes/ista_qb2/run.py \
  --llama-header /home/thebe/ResourceVol/repos/Xolotl/third_party/llama.cpp/ggml/src/ggml-common.h \
  > .scratch/T054/results.json
```

`--llama-header` is optional; default still cross-checks the two pinned Basalt table representations. [Probe](../probes/ista_qb2/run.py) and [packing/decoding](../probes/ista_qb2/formats.py) run only first-party analysis code plus local Python/NumPy. No devices, network, installs, vendor scripts or firmware execution. No dumped weights or packed weight bytes retained.
