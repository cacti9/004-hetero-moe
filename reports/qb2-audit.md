# QuietBox 2 reference vs two P150a peers

Static inspection, Dec 25 2026. [Pinned release](https://huggingface.co/yunsooJ/DeepSeek-V4.1-Flash-1214-GSQ-RCO-QB2/tree/3d55d429d969befed7effe3bc3c61b8a06ddb6f3/code). `.scratch/qb2/` holds verified HF Git/LFS objects for docs, evaluation and two source archives. Inspected in memory; no firmware, container or published scripts executed. No new weights. The stated license is Apache-2.0 for new firmware and acceleration glue; check upstream notices for any reuse.

## What it actually demonstrates according to the publisher

The hardware table and JSON specify two P300c boards (four ASICs, 480 tiles, 128 GiB, 249.3 GiB visible host RAM) despite an inconsistent intro. Strata plus custom firmware, not a stock Basalt peer. Main ISTA GSQ-RCO IQ1_M, IQ4_NL Engram, MXFP4 drafter and Q8_0 projector; T050 uses Q8_0 drafter and BF16 projector. Main experts are dequantized then requantized. Host still handles non-expert tasks including attention work and CPU vision. Their 256 GiB requirement covers a mapped 103 GiB Engram and host caches; not a minimum for a partial expert backend with direct Engram I/O.

Reported 118.34 tok/s is a **warm seven-prompt suite** with 28–80 generated tokens, concurrency one. `bench_suite_p3.py:1421,1678` uses generated tokens over engine decode duration, pooled. Peak 151.54 is not sustained, and the card reports 42.15 at 1M with just 4 output tokens. `bench_tp4_m9_wave6.json` and `silicon_results.json` are byte-identical summaries, not independent replication or raw per-token logs. No quality equivalence inferred from seven checks. The 131.8 µs layer_b1_7e_us entry is not comparable to T039 one full expert on one P150a. Do not scale rates by card count.

## Transferable design

- `DESIGN_TP4.md:115,136,140` shards the combined gate/up intermediate over four chips and shards down on K; the host merges partial outputs. Main 40×384 + DSpark 3×128 = 15,744. Release totals 2,828 hot including 384 drafter, 12,916 cold. Older design estimates differ from release. For our USB4 setup compare whole-expert placement first: avoid four-way synchronization and repeated partial reductions.
- `bh-gsq-tp4/src/bh_gsq_quant.cpp:238–300,514–617` uses 16×16 tiles. Hot BFP2_b = 80 B; cold BH-TQ1_75 = 56 B, four exponent bytes for four groups of 64, 48 bytes carrying 240 ternary codes (five trits per byte) and four bytes for 16 residual two-bit codes. `brisc_bh_gsq.cpp` expands to BFP2_b locally. Compression changes exponent sharing; not a lossless transform of arbitrary BFP2_b. `bh_tp4/ds4_bh_gguf.cpp:176–266` connects host packing to GGUF. Check actual scaling and orientation before borrowing a code path.
- `DESIGN_TP4.md:99,154–161,278–288` discusses row-packed MVMUL, alignment, fused MoE and estimates vs measurements. Adapt ideas under Metalium, not the raw firmware or hardcoded TP4 topology. No evidence of a drop-in P150a mode.

## Illustrative capacity, not an executable format

T052 budget of 29.995 GiB/card, 20 complete layers per card. 35,389,440 weights per expert → 11,059,200 B hot or 7,741,440 B cold, before allocator overhead. With 31 hot per layer, floor((29.995×2^30/20 − 31×11059200)/7741440) = 163 cold. 194 total, near the release's 15.9% hot fraction among main experts only. This fraction is illustrative, not measured heat. Under T052's fixed 31 GPU primary homes and file-first placement, 140 displace file homes, then 54 × 114874122240 / 384 / 2^30 ≈ 15.04 GiB host payload displaced on average. Native mixed IQ storage alone offers 212 per layer; uniform BFP2_B offers 145. Neither native IQ execution nor this hybrid path has been validated on P150a. Next test: actual ISTA fidelity and packing, then row-efficient execution and timing under Metalium.
