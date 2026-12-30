# QFN M-Q1 · Can two Blackholes beat Basalt on Flash-Next?

**2026-12-29 · M55 / T474–478 · decision: conditional GO for M-Q2 only; HOLD the full port.** Start with the single DQ6_K pack and measure stock first. The useful question isn't whether 4-bit weights fit. It's whether the *avoided CPU/PCIe work* beats a new dependency at almost every layer. A similar 5090/9950X already reports ~238 conversational tokens/s without a peer. In the middle scenario below, a 47-hot split loses, even with optimistic overlap. If the probe can't overturn that result, stop at solo. Don't retire MXFP4.

Evidence boundary: public metadata/docs, read-only source and earlier lab receipts, **not** a model-file inspection, build, device test, or allocation measurement. No hardware, service, deployment, download or deletion in M-Q1. GB/s is decimal, GiB is binary. Values labeled caps, scenarios and gates are proposals. No M-Q2 authorization implied.

## 1 · What to pin and where to intercept

### Inventory

[Basalt distributor tree](https://huggingface.co/api/models/jesdga/Qwen3.8-Flash-Next-Basalt/tree/b6a694483e1b7b5608b573830874ebaac1134359) · [card](https://huggingface.co/jesdga/Qwen3.8-Flash-Next-Basalt/blob/b6a694483e1b7b5608b573830874ebaac1134359/README.md) · revision `b6a694483e1b7b5608b573830874ebaac1134359`. These are engine-maintainer packs, not original Qwen releases. LFS SHA-256 values are published pins, **not** locally verified digests. Use tree sizes, not the rounded/older card table.

| Single file | Bytes | GiB | LFS SHA-256 |
|---|---:|---:|---|
| `Qwen3.8-FN-NVFP4-DQ6_K.basalt` | 131,681,979,197 | 122.638400 | `177f9b70c63ecd7efd17fc705ad85a8c8253d59e4f04dd10a001b556d15fad33` |
| `Qwen3.8-FN-NVFP4-DQ8.basalt` | 132,367,747,589 | 123.277071 | `c96e8f301df7156d0ee7cf6158dd210bbeec4ef8a80418a427826955d0e3fe69` |
| `Qwen3.8-FN-UD-Q4_K_XL.basalt` | 115,307,561,176 | 107.388535 | `1e33bd4837ec26f5771509e3f8e2ab911af4562264e6fb8e0993d6711da00c01` |

Each is a **v2 container** with tokenizer, weights including PLE, MTP, vision projector and int8 hyper-connection table; profile comes from the engine. Neither a second checkpoint nor `convert/` is required. NVIDIA [NVFP4](https://huggingface.co/nvidia/Qwen3.8-Flash-Next-NVFP4) codes/scales retained (reordered); Q8_0 head and embedding, self-distilled draft dense; suffix selects **dense**, not routed precision. DQ6_K uses Q6_K where rows allow it; shared down K=640 stays Q8_0. DQ8 costs another 685,768,392 bytes. [Unsloth](https://huggingface.co/unsloth/Qwen3.8-Flash-Next-GGUF) UD is a different GGUF-derived mix (~71.7 GiB of experts total according to the model card, original MTP); don't apply the type-40 stride to it or infer uniform Q4 from its name. Exact per-section offsets, UD type histogram, embedded draft and tensor hashes await file verification. Distributor's 100×512 WikiText-2 decode evaluation vs BF16, int8 KV, 5090+5060 Ti: KLD / top-1 agreement **.0624 / 91.65%**, **.0561 / 92.25%**, **.0496 / 92.63%** respectively. Not coding quality or a BFP4 result. Default DQ6_K isolates the intended fast baseline; don't buy three baselines.

All three: [Qwen Community License 1.0](https://huggingface.co/jesdga/Qwen3.8-Flash-Next-Basalt/blob/b6a694483e1b7b5608b573830874ebaac1134359/LICENSE), **not** the engine's MIT. Retain notices including in derivatives. Commercial product/service above 100M MAU or US$20M monthly revenue: prominent model name. If licensee or affiliate operates a Model-as-a-Service or AI Work Assistant business, separate Qwen license before commercial use except qualifying internal use with no third-party access to software, outputs or capabilities. Check definitions before sharing a bank or endpoint.

### Source verdict and arithmetic contract

Pin [Basalt b9761d8](https://github.com/jesdga95/basalt/tree/b9761d8d944888a0b8de5b568f7e4b24e1f1580d) (`.scratch/T003/basalt`, 0.11.0) for both arms. [Model](https://github.com/jesdga95/basalt/blob/b9761d8d944888a0b8de5b568f7e4b24e1f1580d/docs/models/qwen38-flash-next.md) · [precision](https://github.com/jesdga95/basalt/blob/b9761d8d944888a0b8de5b568f7e4b24e1f1580d/docs/precision/qwen38-flash-next.md) · [conversion](https://github.com/jesdga95/basalt/blob/b9761d8d944888a0b8de5b568f7e4b24e1f1580d/docs/model-file/qwen38-flash-next.md). **Source yes, binaries no**: both `.scratch/T{041,392}/build/CMakeCache.txt:35` select only `deepseek41`; known models aren't built models. Need a private sm_120 `BASALT_MODELS=qwen4exp` build with matching profile, not a rebase or replacement server. [Upstream snapshot](https://github.com/jesdga95/basalt/tree/f3f0a0d9d9c66c4a6e4624ee295224ef11b15c42) still documents DQ6_K, uses separate `ExpertSource` branches and verifier `dm_begin`; no newer revision identified as necessary. Re-audit on any bump. Basalt wins on integration evidence (this pack, CPU complement, compact KV, prompt and MTP machinery, known local build route), **not** proven performance vs Strata, llama.cpp or vLLM. No inspected engine supplies this USB4 tier out of the box.

[Qwen config](https://huggingface.co/Qwen/Qwen3.8-Flash-Next/blob/812d96e10a0dd82b69d749e68693698cf6c36daa/config.json) · [model](https://huggingface.co/Qwen/Qwen3.8-Flash-Next/tree/812d96e10a0dd82b69d749e68693698cf6c36daa) · [technical report](https://arxiv.org/abs/2608.30320). Basalt paths below relative to `src/models/qwen4exp/` unless noted.

- Text: **L=48, E=512, k=10, K=2560, F=640**, separate sigmoid-gated F=640 shared expert. Every fourth layer QSA (12), others recurrent Gated DeltaNet (36). Keep both, routing, shared, GR, PLE and draft on the stock side. QSA has 24 query / 2 KV heads of 256, 64 rotated dims; indexer selects microblocks (4 cells, budget 2048), not a 2048-cell permanent store. `decode/verify/record_qsa.cpp` and `prefill/qsa.cpp` call block selection; don't route long contexts into the legacy single-block `topk_512` limited to 32768. Test beyond that boundary.
- Gated residual (GR): four streams, normalized FP32 read, rank-320 bottleneck SiLU with division by four **inside** it, elementwise sigmoid read, per-stream `2 sigmoid(inject/4)` write; do not ship the four residuals. Router BF16 × FP32, normalized softmax top-10, lower ID wins ties (`kernels/native_router.cu`, `decode/layer_ops.cpp`). Routed `down(SiLU(gate(x)) * up(x))`, **no clamp**; weight once, add separately gated shared once, then GR write. Keep native FP32 routing order, including the selected-sum floor, not a host re-sort.
- `tools/convert/{checkpoint_experts.py:225–262,325–365,model_sections.py:448–463}`: v6 **expert section** within v2, type 40 not dense planes. Gate/up `[640,2560]`, down `[2560,640]`, row-major 921,600 bytes each. Per 64 weights: four UE4M3 scale bytes then 32 E2M1 bytes; each 16-group pairs j with j+8. Multiply by block scale **and** matrix FP32 scale from logical tail at 2,764,800 (`<gate,up,down,0>`). Reject sign-bit/0x7f scales and invalid tensor scales. No padding of K=640. Basalt decode uses q8_1 input and intermediate (32 values/36 B), not the other model's W4A16 path. Large NVFP4 prompt chunks can use W4A4 at 1024+, otherwise MMQ. Preserve prompt arithmetic for comparisons.
- `load/vision.cpp`, `kernels/ngram.cpp`, `src/ngram/ple_reader.cpp`: 16 two/three-gram head lookups, 160 elements/row. Official `ple_layer_ids=[2]`; Basalt checks `blk.1.ple_key.weight` and gathers before that layer. Verify packed naming; don't shift indices by hand. `--ple-io direct` requests direct reads with bounded cache, may fall back to buffered I/O; `ram` maps/locks the table. These are **not expert reads**. MTP has separate Q2_0 experts and KV. At p use main residual at p and selected next token, retain only anchor + accepted prefix per slot; don't commit rejected/padded GDN, QSA, PLE or MTP state.

### Hook map: medium-to-large host port, not a tier flag

[Existing overlay](../probes/bh_p150/overlay.py) edits DeepSeek's `ExpertTier`, `ops_kernels_routed.cpp` and prompt FFN. Reuse serial binding, guards, transport lifecycle and begin/join **contract**, not string patches or the CUDA-peer protocol.

1. At `load/{sources,cache_size,cache_fill,resident_plan}.cpp`, build one stable `(layer,id) → owner,slot` map from the pinned profile. Keep external IDs out of CUDA hits, CPU/file misses, promotion, warm-up, eviction and lending for decode; protect 47 homes through KV growth. Missing ≠ external. Assert a disjoint union of all 24,576 keys and exact per-row pair conservation. Separate explicit **phase** maps for prompt bypass.
2. First support only host-planned verifier windows. `decode/verify/record_layer.cpp:361–488` publishes x/IDs **before** shared work but ordinary `doorbell_publish_res` doesn't publish route weights. Extend mapped payload with original FP32 weights, valid rows, sequence and layer; publish after data. `execution.cpp:429–547` `serve_poll` after load fence: classify before pool work, submit grouped BF16 x/nonempty external routes, overlap stock shared and local hits. Publish local plan flags when safe; join into an independent, zeroed, finite-checked weighted vector before final completion/consumer, store fence and sequence check. In `record_moe.cpp` exclude external parts from native weighted reduction, add returned vector once before GR. Preserve layer-zero PLE collection and wait release on failure; never enqueue a copy behind a graph waiting for that copy. Time actual CUDA-visible completion, not just worker or host wait.
3. `expert_resources.cpp`, `expert_plan.cpp::dm_sync`, `expert_execution.cpp::dm_begin`, `record_layer.cpp`: device tail uses its own kinds/rings, zero-doorbell can skip host entirely. Disable unsupported plans and fast paths explicitly or extend each, including batched capture/commit, ordinary `decode/session_loop.cpp`, short reads and failure paths. No dummy CUDA pointer for Blackhole. Compare forced-path solo **and** unmodified best solo. Freeze adaptation and keep lossy shortcuts off.
4. Audit `prefill/{routing,ahead,expert_stream,peer_experts,combine}.cpp` separately. First bypass P150a for **all** prompt chunks using original NVFP4 host backing. A decode-exclusive owner is not proof that its prompt weights exist. If no backing, refuse bypass; require a different, timed prompt plan. No automatic replay after partial commit or device error.

## 2 · Memory ledger

### 5090: fixed payload vs admission budget

Text only, no adapters, int8 KV explicitly (default fp16), full cells C, no streaming/external pools, same weights across slots. `decode/{session_internal.hpp,session.cpp:45–64,161–174,layer.cpp:75–140,220–237}`, `load/memory_plan.cpp:544–750`. One serialized NVFP4 expert **2,764,816 B** × 24,576 = **67,948,118,016 B**. Profiled cache pitch `align256` = **2,765,056**, so one uniform rank over 48 layers costs **132,722,688 B** (verify pitch at load; flat cache and generic 144-byte alignment differ). 47 ranks = 2,256 slots = **6,237,966,336 B**. Effective ranks are budget equivalents, not what a global profile necessarily allocates per layer.

| Fixed or conditional DQ6_K component | Bytes / rule |
|---|---:|
| GDN qkv/z/out, QSA q/k/v/o, shared gate/up Q6_K and shared down Q8_0 | `[36×22528 + 12×19456 + 48×1280]×2560×210/256 + 48×640×2560×34/32` = 2,405,990,400 |
| BF16 routers; shared scalar gate weights | 125,829,120; 245,760 |
| Q8_0 vocab 248320 × 2560 | 675,430,400 each head and embedding; latter mapped on host, 8192 hot rows 22,282,240 on device |
| HC8 down/up if 97 pairs × 320 × 10240 × 2 matrices × 34/32 | 675,430,400; account separately for injections, norms, indexer, GDN small tensors, PLE projections and packed forms |
| Draft Q2_0 512 × 1,382,400; [tuned dense metadata](https://huggingface.co/jesdga/Qwen3.8-Flash-Next-Basalt/blob/b6a694483e1b7b5608b573830874ebaac1134359/convert/mtp/rt/dense-tuned.json) | 707,788,800 + 116,099,072 = 823,887,872 before HC8 substitutions / extra binds |
| GDN persistent, FP32 per sequence | `36×4×(48×128²+3×10240)` = 117,669,888 |
| PLE history per sequence | `9×10240×4` = 368,640 |

Main K+V per QSA cell = 2×2×(256+4×2) = **1056** bytes including half scales per 64. Per QSA state without RoPE add `(C/4+2)×512` pooled keys and 2560 bytes (tail, dead key, flags, positions, slack/alignment). One shared RoPE `256C`. Thus extra slot `S=118,042,624 + 12×(1056C+(C/4+2)×512+2560)` including session 4096 allowance, **not** another copy of the execution buffers. Main state uses S plus RoPE before working buffers. For these page-aligned counts:

| C per slot | Raw 12-layer int8 KV | Raw fp16 alternative | S bytes | S + RoPE |
|---:|---:|---:|---:|---:|
| 32,768 | 415,236,096 | 805,306,368 | 583,653,376 | 592,041,984 |
| 131,072 | 1,660,944,384 | 3,221,225,472 | 1,980,356,608 | 2,013,911,040 |
| 262,144 | 3,321,888,768 | 6,442,450,944 | 3,842,627,584 | 3,909,736,448 |

`decode/mtp/{load,stores}.cpp`: **verify width 8**, window 32768, no extra stores: 32,864 working cells ×1056 = 34,704,384 B for long contexts. With batch stores, 16,384 rollback + lookahead + page gives 49,252 cells, **52,010,112 B** per full ring before mapping granularity; budget working plus main and per-slot stores, not just one. Host backing for the windowed working KV is `1056C+1024` (138,413,056 / 276,825,088 B). Distinguish cap from physically backed pages: default elastic starts around 32K, then can reclaim experts; don't quote startup slots as 262K capacity.

**Proposed hard envelope, not measured VRAM:** 5 GiB trunk incl head/hot embed/HC etc., 1 GiB draft weights, 4 GiB workspace (session scratch, draft rings, verify, graphs, logits, prompt staging/loans and mapped page tables), 2 GiB unavailable/reserve incl runtime/fragmentation. Keep **20 GiB** for main state and experts. Count caps instead of adding the payload table twice. `floor((20 GiB − B×S − 256C)/(48×pitch))`:

| C | B1 / B4 / B8 uniform ranks available | Remaining GiB after 47 ranks, B1 / B4 / B8 |
|---:|---|---|
| 32K | 157 / 144 / 126 | 13.64 / 12.01 / 9.83 |
| 128K | 146 / 101 / 42 | 12.31 / 6.78 / −0.60 |
| 262K | 132 / 45 / none | 10.55 / −0.19 / −14.50 |

**B1 fits on paper; not eight full 262K sequences.** Use B4/B8 short matched histories (≤32K each) first. Negative cells fail this envelope, not universal impossibility except where raw bytes alone exceed memory. B1 can likely do better than 47: reprice a larger CUDA hot set before paying for a full bank. Every additional GiB costs ~8 uniform ranks. Actual free VRAM, indexed tensor forms, reserve (stock 700 MiB can shrink), late allocations, elastic backing and loan minimum are unknown. No unique exact loaded VRAM or hot count follows from the filename. Require logged plan vs actual peaks, context growth and per-layer placement before admission.

### Blackhole: physical card limits, not marketing capacity

Static audit of `.scratch/T368/bh-gsq-tp4/src/{bh_gsq_abi.h:10–44,206–234,264–326,bh_gsq_device.cpp:624–804,2058–2195,2298–2417,2631–2667,brisc_bh_gsq.cpp:1413–1434,3120–3180,4064–4197,5530–5570,5906–6062}` and [wrapper](../probes/bh_p150/bh_peer.cpp). One serial per layer (even A, odd B), 24 layers/card, eight channels, 120 workers, BFP4 9 B/16 values. Q denotes **partitions**, not bit width. Low scratch `[256,288)` MiB/channel, pool `[320,4080)` MiB/channel, 3,942,645,760 usable bytes/channel.

| Property | Q=1 (choose) | Q=2 |
|---|---:|---:|
| Local F; GU / down 16-row strips | 640; 80 / 160 | 320; 40 / 160 |
| GU workers; down workers | 80; 120 (40 get two) | 40; 120 (40 get two) |
| GU strip bytes × strips/channel | 23,040 × 10 | 23,040 × 5 |
| Down strip bytes × strips/channel | 5,760 × 20 | 2,880 × 20 |
| `slot_stride` per channel; `pool.max_slots` | 345,600; 11,408 | 172,800; 22,816 |
| Slots/card at 465; last uint32 delta | 11,160; 3,856,550,400 | 22,320; 3,856,723,200 |
| Delta-only max slot index (`UINT32_MAX / stride`, floor) | 12,427 | 24,855 |
| Uniform experts/layer physically possible | 475 | 475 |

64-byte aligned strips, two reusable run descriptors, slot delta `((local_layer×width+rank)×Q+q)×stride`. Check **base + delta + tile offset + extent in uint64** before narrowing; never infer fit from delta. Both layouts cost 2,764,800 B/expert. At 465: **30,855,168,000 B/card**, endpoint 4,192,440,320, free 85,749,760 B/channel. At 475 only 2,805,760 B/channel spare; reserving default top scratch instead (limit 4064 MiB) caps at 473. All 512 would end at **4,582,277,120**, >2³² and 304,087,040 beyond channel limit, even though last deltas fit. No such layout.

**No firmware change indicated statically.** Generic GU K chunks 2048+512, down 640/320, no special 5T3S K-split, strip steal or SUB64. Largest BFP4 chunk 18,432 B fits 64 KiB stage. Decode input/output each 81,920 B at 16 rows; 96 KiB hidden buffer limits waves to 76/153 token-partitions. Q1 T8 all ten shared requires two waves, not necessarily two doorbells. SUB32 prefill Q1 GU gather 163,840 B, H 40,960 B. Require actual QFN KAT. Replace old shape/5T3S/stride assertions, [quarter writer](../probes/bh_p150/quarter.hpp), ID extents and clamp; pass limit 0. Q2 would need paired gate/up slices and rebuilt down headers, not a half-blob memcpy.

Decode ≤16 rows/window; `BH_MOE_MAX_EXPERTS=128` entries, 32+96×entries bytes. Group rows by ID; commands/window `ceil(Q U_peer/128)` if nonempty. Prefill ≤500 entries (16,064 B); all 512 → 500+12 at Q1, 465 one command, Q2×465 two. Don't enlarge the 16 KiB command area by changing the count constant. Enable existing host chunk/accumulator logic instead of wrapper rejection. FP32-y worst scratch/channel at full 500-entry chunk `1920T+16000+align64(20QT)+align64(40QT)` = 8,126,080 B at T4096 Q1. Bound token IDs, preserve accumulators, test empty tiles; fitting is not a reason to enable it.

### DDR5: no SSD expert reads is a policy, not a property of fitting GDDR

NVFP4 Q8_0 PLE: 320,001,536 × 170 = **54,400,261,120 B (50.664 GiB)**, not the 90-byte IQ4_NL example (26.822 GiB). For direct mode budget 1,048,576 cached rows × (170+8) = **178 MiB** at capacity before bookkeeping, 256 default inflight. Check actual direct mode, faults and cache hits. `--ple-io ram` plus a 63.282 GiB expert arena already exceeds RAM. Avoid full arena and a second pinned copy; don't keep a resident host copy of the converted bank.

For an explicit **8 GiB other-host cap** (incl draft backing, checkpoints, worker and DMA buffers, page tracking, staging, metadata, loan/swap spares), mapped embedding + direct cache + **16 GiB untouched**, minimum *starting MemAvailable* = `8+16+(675430400+178 MiB+host expert bytes)/GiB`. Minimize prompt cache, bound chunk and disable swaps; reject if the cap is exceeded.

| Host NVFP4 strategy | Expert bytes | Starting GiB required |
|---|---:|---:|
| Solo 146 CUDA ranks, exact complement | 48,572,287,488 | 70.04 |
| Solo 132 CUDA ranks, exact complement | 50,430,243,840 | 71.77 |
| Dual 47 CUDA, retain NVFP4 prompt backing for 465 | 61,710,693,120 | 82.28 |
| Full original arena once | 67,948,118,016 | 88.09 |
| Dual, genuinely exclusive, no prompt bypass | 0 | 24.81 |

Round thresholds **up** in admission. 96 decimal GB is 89.41 GiB before OS use; 96 GiB installed isn't 96 free either. With 80 GiB available, dual shadow leaves ~13.72 GiB, **not** 16; ≥12 requires 78.28 GiB. RAM PLE instead of direct cache with no shadow requires ~75.30 GiB but forces a different prompt path. Solo and dual with backing are plausible, not guaranteed. A read-only mmap alone doesn't guarantee residency. Require pinned verified complement through prompt loans, no extra arena, no swap, cgroup peak/headroom and zero post-Ready expert-file reads **including faults/refills**; count PLE separately. If short, increase CUDA ranks, shrink context/cache or stop. Don't disguise NVMe bypass as zero SSD.

## 3 · Performance model and falsification test

### Evidence vs assumptions

Operator observation: **Strata IQ3_S ~200 tok/s** here. Not a matched trace or equivalent precision. Stronger external check: [tselle, Nov 30, 2026](https://github.com/jesdga95/basalt/blob/b9761d8d944888a0b8de5b568f7e4b24e1f1580d/docs/community/runs/qwen3.8-flash-next/5d92eb323d73.json), one 575 W 5090 + 9950X, 90 GiB, measured RAM 65.3 GB/s, H2D 55.5 GB/s, NVFP4 (suffix unspecified), int8 KV, max 66,661, Basalt `8ae2792528`. Reports **238.3 chat, 481.3 structured, 237.4 prose**, aggregate field 387.9, mean draft lengths 2.2/6.9/2.0, acceptance 72.9/98.1/64.4%, prefill 10,309/11,130 tok/s at 16K/64K. Neither 387.9 nor the distributor's dual-NVIDIA result is a local baseline. Report category and work done, not just aggregate.

Physical checks: 480 routed reads × 2,764,800 = **1.327 GB**/plain token without reuse; impossibly perfect 5090 residency would cost ≥0.74 ms for those bytes alone at 1792 GB/s. All-DDR at 90 GB/s costs ≥14.75 ms. For one active P150a per layer at 512 GB/s, ten reads cost ≥54 µs/layer, five ≥27 µs; don't add both cards' bandwidth for dependent layers. BF16 x+y is 10,240 B/row/layer, plus commands and staging. [Phase 1](p150-phase1.md) solo echo 10 KiB **each direction** p50 11.53 µs, 40 KiB 30.56 µs; 3.03 GB/s combined at 128 KiB, lower concurrent. Historical full-width marginal 58.1 µs per 19,906,560 bytes scales to 8.1 µs by bytes alone, ignoring worse strip utilization and synchronization. Not QFN or CUDA join timings.

### Reproducible scenarios, not predictions of a measured gain

Short warm contexts, full backing, fixed placements (solo ~130–150 effective CUDA ranks vs dual 47); no prompt amortization. Let B be active slots, tᵢ real verify rows including anchor, R their sum, t=max tᵢ. Conditional independent survival p=.73 gives expected committed `A=Σᵢ Σⱼ₌₀…tᵢ₋₁ pʲ`. A reported acceptance percentage isn't necessarily this conditional p. Use actual **kept** counts later. Illustrative inputs chosen for a strong solo and favorable peer reuse, not inferred from a route trace:

```
common ms = 3 + .25(R−1) + .28(t−1)   # trunk, local work, head, PLE, draft
Us = B + .55(R−B)                    # distinct expensive solo misses per layer
Up = 5B + 3(R−B)                     # distinct external experts per layer
solo service µs/layer = 46 Us         # ~60 GB/s effective per fresh blob
peer service µs/layer = 32 + 13 Up + 3R  # handoff/base, expert, incremental DMA
round ms = common + .048 max(0, service − 13)   # 48 joins; 13 µs local overlap
tok/s = 1000 A / round ms
```

Us and Up are **assumptions** about popularity, reuse and residual traffic, not a consequence of slot share. Approximate one fresh weight read per distinct expert; repeated-row compute, wave spill, slowed CUDA work or fallback can cost more. The fixed common term holds the two arms' local work equal for isolation. Replace with per-arm traces. Losing the 13 µs overlap adds 0.624 ms per round here; it cannot hide a 226 µs call.

| B1 real rows T | Uniform distinct, all owners | Expected kept | Solo / dual round ms | Solo / dual committed tok/s |
|---:|---:|---:|---|---|
| 1 plain | 10.0 | 1.00 | 4.58 / 7.18 | 218 / 139 |
| 2 | 19.8 | 1.73 | 6.33 / 9.72 | 273 / 178 |
| 3 | 29.4 | 2.26 | 8.07 / 12.27 | 280 / 184 |
| 4 | 38.8 | 2.65 | 9.82 / 14.81 | 270 / 179 |
| 5 | 48.1 | 2.94 | 11.56 / 17.36 | 254 / 169 |
| 6 | 57.1 | 3.14 | 13.31 / 19.91 | 236 / 158 |
| 7 | 66.0 | 3.29 | 15.05 / 22.45 | 219 / 147 |
| 8 | 74.7 | 3.41 | 16.79 / 25.00 | 203 / 136 |

Stress the assumptions. T4: conditional p=.644 → 237/157; p=.981 → 396/262. With p=.73 and 9–20 µs per peer expert instead of 13, dual spans **219–136**. Uniform independent top-k sets across rows give `E[U]=512(1−(1−10/512)^R)`; multiply by 465/512 only under uniform routing. That gives ~35 peer IDs at T4, not 14, and ~95 dual tok/s. Conversely if solo pays 5 fresh misses at T4 rather than 2.65, service becomes 230 µs and dual approaches break-even. **The experiment must measure both miss distributions.** Log distinct routes and bytes separately for (i) best solo, (ii) solo constrained to the same 47 homes and planner as the candidate, (iii) peer replay. Beating (ii) but losing to (i) is a no-go. If 47 misses too often, replay a 128-hot / 384-peer split using the same one-layer pool; that needs only 47.46 GiB across both cards and 15.82 GiB of CUDA cache, within the B1 envelope even at 262K. Same retained output and common work: T4 must beat ~122 µs/layer to tie solo, **≤103 µs** for +10%, or ≤194 µs merely to match 200 tok/s. A fast bare doorbell isn't sufficient.

| Active slots / row allocation | R | Solo / dual aggregate tok/s | Per slot mean |
|---|---:|---|---|
| 4 plain | 4 | 335 / 226 | 84 / 56 |
| 8 plain | 8 | 367 / 252 | 46 / 31 |
| 4 × 3 | 12 | 374 / 249 | 93 / 62 |
| 8: four × 2, four × 1 | 12 | 391 / 266 | 49 / 33 |

These examples use a conservative host round budget. `load/window_rows.hpp`, `serve/session.cpp`, `decode/verify/{expert_resources,batch_execution}.cpp`: default S=8 nominal arenas B1/4/8 = 8/32/64, **not** guaranteed simultaneous drafts. Partial-resident device plan caps at floor(256/10)=25 rows if allocated; without tail, round budget for B4/8 is at most 12 given sufficient arena. Slots get uneven windows. Slot segment ≤16, distinct store IDs, rejected and graph padding excluded. Fast multi-slot draft requires compatible KV/head/graphs; a serial fallback changes the estimate.

At T4/T8 worst 40/80 IDs fit one Q1 command; Q2 at T8 can exceed 128. Twelve rows worst 120 fits Q1, but 120 peer pairs can need multiple waves. If extending to 25 rows, split into ≤16-row windows, worst 160+90 entries → 2+1 commands/layer; regroup and price reuse lost at seams. Do not extrapolate the 12-row table to an unsegmented 32/64-row call.

### Prompt policy

**Bypass first**, same chunk choice, original NVFP4, same CPU participation, bounded backing and no SSD expert traffic. A full-touch 465-rank sweep is 61.71 GB/chunk, ~1.11 s if all transferred at 55.5 GB/s; CPU participation, lending, caching, partial touches and real bandwidth change it. Don't assume every 8K chunk fits a 4 GiB workspace without a loan. With ~8–16K chunks as feasible, planning ranges below discount the community prefill for shorter prompts, possible smaller loans, different rig and dispatch. They are sensitivity scenarios, not confidence intervals. Times exclude load, queue and first decode.

| Policy | Prompt tok/s assumed | 8,192 tokens (s) | 34,122 tokens (s) |
|---|---:|---:|---:|
| Stock | 4,000–9,000 | 0.91–2.05 | 3.79–8.53 |
| Dual decode, prompt bypass, less CUDA residency | 3,000–7,000 | 1.17–2.73 | 4.87–11.37 |
| Forced peer, illustrative 5–10 active peer pairs/row | ~500–1,000 | 8.19–16.38 | 34.12–68.24 |

Last row: historical T2048 prefill ~46k single-expert rows/s **per layer** for a 7.2× larger expert; ideal byte scaling then divide by 48×5…10 gives ~690–1380 tok/s before small groups, transfer and joins; discount to stress-test. Just x+y at sustained 3.03 GB/s costs 1.33/5.54 s with every row active, before CUDA staging; don't double-charge DMA already inside timings. [Phase 23](p150-phase23.md) removed a cutoff but increased 34K TTFT 16.247→38.734 s on another model. Require matched TTFT, not utilization. If the bank is truly exclusive and prompt bypass impossible, this is a separate kill risk.

### Proposed M-Q2 pass/fail contract — no run authorized

1. **Offline after Go:** one pinned DQ6_K, length + full SHA, validate v2 sections, offsets, shapes, scales, profile and blind CPU parser against the stock scalar reference. Test alternating signs, subnormal scales, last row and non-unit tails. Reconstruct each matrix with its own scales, then repack BFP4 in strip order with a fixed rounding rule; never reinterpret NVFP4 as BFP4. Freeze layer (e.g. trunk L24), 47/465 map, inputs, error thresholds and prompts before scoring. Private build only. Any identity, capacity, bounds or clamp failure stops.
2. **Separately authorized solo first:** verify idle/safety and 5090-only scope, no 4060 Ti or ASR. Pin same int8 KV, direct PLE, cache/chunk, profile and real input lengths, no cache reuse. Measure plain, default MTP and diagnostic T2/4/8 at B1, B4, B8 on disjoint chat/code/structured prompts (≥3 repeats, ≥512 committed tokens per active slot, fixed sampling/seed, 8K and 34,122 prompt timing separately). Record startup, TTFT, warm aggregate/per-slot, p95 gaps, accepted/kept, per-layer IDs, weights, hit/unique/copy counts, actual overlap and non-overlapped miss time. Confirm 128K/262K budgets separately from used tokens. Require correct outputs vs same-path stock, zero dropped routes, swap and post-Ready expert reads, ≥12 GiB available (target 16). If solo is broken, resolve before attributing losses to peers. If solo already meets 200, keep it as the control, not an automatic peer win or veto.
3. **Fidelity before silicon:** capture matched mixed x and routes across early/mid/late layers and prompt/decode, with independent held-out prompts; offline sample outside L24 without building extra banks. ≥256 nonempty held-out rows per stratum. Compare frozen NVFP4 q8_1 reference vs CPU BFP4/BF16 approximation and separately hardware vs packed CPU oracle. Score full weighted top-10 routed vector and peer-only residual, no shared dilution. Proposed full-vector `||Δ||₂/max(||ref||₂,1e−6)` median ≤5%, p95 ≤12%, median cosine ≥.995 in **each** stratum; report tiny-norm cases separately, no nonfinites. No tuning on held-out rows. [Phase 2](p150-phase2.md) errors on another source, [Phase 17](p150-phase17.md) held-out regression: neither establishes Flash-Next quality. A pass still needs later full-model logits and answer checks.
4. **Only with explicit device permit** for 5090 + serial A/B: verify daily inactive and devices idle, normal health/thermal/space guards, volatile firmware and active KAT, no service changes. One layer, same bank on each card in turn, exact boundary/NoC and sampled readback; verify empty/single/mixed/all-peer rows, seams and rejected prefixes. Exact ownership and merge vs replay of returned bits, all finite, inactive zero, hardware vs identical packed CPU math p95 relL2 ≤2%, max ≤5%. Any timeout, fault/AER, guard violation or park failure stops immediately; release safely, report, no automatic reset/retry. No unapproved recovery.
5. **Speed kill switch:** replay real per-layer group-size/reuse histograms through one-layer CUDA publish → host → DMA → compute → joined CUDA consumer, and matched local-only control, ≥100 warm samples per key bucket per serial. Price all 48 dependent layers with measured overlaps, not just L24's favorite routes. Include forced-host overhead vs fastest stock. Use slower card timings as stress case, actual kept outputs and a further 10% acceptance haircut. **No M-Q3** unless projected median B1 ≥max(200, 1.10× matched solo) on the mixed set, B4 and B8 aggregate each ≥solo, p95 decode gaps ≤1.10× solo, and backed bypass 8K and 34K TTFT each ≤1.05× solo. Unmeasured gates stay open, not passed. A batch-only or RAM-only win needs an explicit change of objective. Report and stop for decision even on success.

## 4 · Disk staging, no cleanup

Use supplied free-space snapshot **Home 205 / ResourceVol 173 GiB**, not live telemetry. Recheck ≥60 GiB each through peak staging under future approval. No symlink swap into serving, second download cache, cross-volume copy, raw NVIDIA checkpoint or double bank.

| Stage | New payload | Remaining Home / ResourceVol GiB |
|---|---|---|
| M-Q2 Home single resumable `.part` → verify → same-FS rename | 131,681,979,197 B | 82.362 / 173 |
| M-Q2 ResourceVol one layer, conservative all 512 (465 only = 1,285,632,000 B) | 1,415,577,600 B | 82.362 / 171.682 |
| M-Q3 ResourceVol 48×465, keep probe too | 61,710,336,000 B | 82.362 / 114.209 |

Payload excludes metadata, build, logs, filesystem allocation and CoW; reserve e.g. another 4 GiB Home and 16 GiB ResourceVol for those, still above floors. Stream the bank into its own temporary final-size file and rename; another full-bank copy would break the ResourceVol floor. Home cannot hold two packs at once under the floor. **No deletion needed for either milestone.** Keep `~/p150-mxfp4/` (~476 GiB) and all deployed modes; no reason to sacrifice a working control. M-Q1 stops here pending operator decision.

## 5 · CUDA+Blackhole Hints / Traps

> **Scope:** QFN type 40, Basalt b9761d8, T368 generic BFP4. Static candidates for [the hints collection](nvidia-tt-hints-plan.md), **not execution-tested**.
>
> **Blob ≠ slot.** Tail at logical end−16, not pitch−16. Witness: unequal matrix scales, poison padding, compare final down row. `reopen_if:` section version or cache allocator changes.
>
> **A delta can fit while the address wraps.** Check base + delta + strip extent in 64 bits against the reserved channel end. Witness: reject 512/card-layer, admit 465, probe first/last strips. `reopen_if:` scratch, sharding or channel map changes.
>
> **A host hook can see no work.** Zero-doorbell skips it; ordinary publication lacks weights. Witness: selected pairs = local + external, one weighted sum, sentinel on missing completion, all graph modes. `reopen_if:` router fusion, batch plan or ring ABI changes.
>
> **No decode spill ≠ prompt backing.** Witness: bypass after eviction with expert-read counters and PLE counted separately. `reopen_if:` cache loans or context policy changes.
