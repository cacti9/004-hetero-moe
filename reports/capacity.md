# C007 T005/A001 — DeepSeek V4.1 Flash 1214 capacity

**Offline estimate, not a model-load or hardware result.** At the recorded background memory pressure, neither pack fits with no peers or with two BFP4_B peers. At 1.75 bpw, hypothetical BFP2_B and source-packed storage clear the arithmetic budget; at 2.25 bpw neither does. BFP4_B is the first supported-format experiment to size on a smaller resident working set, not the default no-expert-SSD solution. For full 1.75 bpw residency, packed storage (or a validated low-level BFP2_B implementation) is a better capacity target. The 2.25 bpw packed case is close enough to reassess with exact pack and runtime measurements, not to declare a fit.

## Inputs and accounting

| Memory pool | Starting bytes (GiB) | Explicit additional charges (GiB) |
|---|---|---|
| Host | 91.728 `MemTotal` − 18.024 unavailable at sample = **73.704 `MemAvailable`** pre-runtime | Runtime **0.104** solo / **2.484** with peers (smoke worker PSS proxies); staging **0.5 / 1.0**; workspace **0.5**; unused safety floor **2.0**. Leaves **70.599 / 67.720** for routed source weights. |
| RTX 5090 | Post-context free **28.435** solo / **28.374** with peers | Non-routed pack residual **11.358 / 11.617** for 1.75/2.25 bpw respectively; extra engine/modules **0.5**; staging **0.5**; workspace **3.0**; unused floor **1.0**; add per-sequence KV and index workspace below. Remaining VRAM assigned to exclusive expert homes. |
| Each P150a | Post-init allocator free **31.831** | Staging **0.25**, workspace **1.0** (including tentative packed-format unpack scratch), unused floor **600 MiB**; **29.995** left for expert data. No KV. |

- **Observed locally, previously:** host availability/background gap from [hardware.md → Host, drivers and runtimes](hardware.md#host-drivers-and-runtimes); device free and host PSS from [coexistence.md → Round trips and device memory / Host overhead](coexistence.md#round-trips-and-device-memory). The 18.024 GiB gap accounts for existing OS/background pressure together; it is not an OS-only allocation or a reserve to subtract again. CUDA display/driver use and TT initialization reservations are already netted out of those post-init device readings. Charge full worker PSS once on the host (the combined worker snapshot includes in-process allocations for CUDA and both TTs); **do not add** the host `MemAvailable` delta, solo PSS, RSS, or two 1 GiB UMD sysmem regions on top. PSS may miss kernel/DMA costs; measured high-water marks should replace these proxies. The 62 MiB CUDA difference was visible before init and is not attributed to TT. The TT allocator sample used programmable DRAM cores disabled; it does not prove the entire free amount can be allocated with the final configuration.
- **Assumed planning allowances:** staging and workspaces are extra beyond the smoke runtime and pack-only weights in this model. Floors are unused safety room, not estimates of those same allocations; when substituting actual engine reserves, count their covered allocations only once. The 2 GiB host floor follows the [Basalt config default](https://github.com/jesdga95/basalt/blob/b9761d8d944888a0b8de5b568f7e4b24e1f1580d/docs/configuration/index.md#L198-L203); the TT 600 MiB floor borrows the CUDA peer default as a planning convention, not a TT requirement. CUDA workspace assumes bounded prefill chunks, not every long prompt materialized at once; [Basalt’s planner](https://github.com/jesdga95/basalt/blob/b9761d8d944888a0b8de5b568f7e4b24e1f1580d/src/models/deepseek41/ops_kernels.cpp#L570-L588) separates workspaces, read ahead, module room and KV and can borrow non-home expert slots. No duplicate CUDA cache slots are budgeted.
- **Pack estimates, not measured here:** [pinned Basalt 1214 STQ table](https://github.com/jesdga95/basalt/blob/b9761d8d944888a0b8de5b568f7e4b24e1f1580d/docs/models/deepseek41.md#L48-L59) gives loaded **122.1 / ~154 GiB**, not on-disk **279.5 / 311.1 GiB**. Use loaded sizes as a proxy for pack-only residency, subtract modeled routed bytes **110.742 / 142.383 GiB**, and place the **11.358 / 11.617 GiB** residual entirely on CUDA as a conservative CUDA-side estimate for trunk/shared/head and pack uncertainty. No separate drafter/vision weights are added or subtracted from the published totals: the exact breakdown and what these rounded values include are unverified. Intended serving is text-only, `--spec 0`, `--ple-io direct`; the documented **150.2 GiB Engram** is read from NVMe, not kept RAM-resident. No expert SSD reads after warmup is distinct from no Engram SSD reads. No swap or disk-backed experts counted as resident.

## Placement and bytes

[Basalt geometry](https://github.com/jesdga95/basalt/blob/b9761d8d944888a0b8de5b568f7e4b24e1f1580d/docs/precision/deepseek41.md#L5-L7) and the [tile audit](formats.md#expert-payload-sizing) give **40 × 384 = 15,360 routed experts**, each **3 × 5120 × 2304 = 35,389,440 weights**. For each move, charge the target bytes on TT and deduct only the original source bytes from host/CUDA: `src = ceil(weights × avg_bpw / 8)`, i.e. **7,741,440 / 9,953,280 B**. BFP4_B and BFP2_B require **34,560** tiles of **576 / 320 B** including exponents (effective **4.5 / 2.5 bpw**). `packed` assumes unchanged source blobs, not an executable TT tensor format. Expert placements are whole experts, aligned to 256 B by default; values below include the tile exponent overhead but not extra allocator/shard padding. Peer counts are computed per card, then rounded down to equal slots per layer over two disjoint 20-layer ranges, following the shape of [Basalt’s peer layout](https://github.com/jesdga95/basalt/blob/b9761d8d944888a0b8de5b568f7e4b24e1f1580d/docs/models/deepseek41.md#L121-L131), not implying that Basalt already supports TT.

| Source bpw | Tier | Target B/expert | TT experts/card (slots/layer) | TT weights GiB/card | TT slack GiB/card after allowances | Total source displaced, GiB | Net host saved¹, GiB |
|---:|---|---:|---:|---:|---:|---:|---:|
| 1.75 | no peers | — | 0 | 0 | — | 0 | 0 |
| 1.75 | BFP4_B | 19,906,560 | 1,600 (80) | 29.663 | +0.332 | 23.071 | 20.127 |
| 1.75 | BFP2_B (hyp.) | 11,059,200 | 2,900 (145) | 29.869 | +0.126 | 41.817 | 38.872 |
| 1.75 | packed (hyp.) | 7,741,440 | 4,160 (208) | 29.993 | +0.003 | 59.985 | 57.041 |
| 2.25 | no peers | — | 0 | 0 | — | 0 | 0 |
| 2.25 | BFP4_B | 19,906,560 | 1,600 (80) | 29.663 | +0.332 | 29.663 | 26.719 |
| 2.25 | BFP2_B (hyp.) | 11,059,200 | 2,900 (145) | 29.869 | +0.126 | 53.764 | 50.820 |
| 2.25 | packed (hyp.) | 9,953,280 | 3,220 (161) | 29.848 | +0.147 | 59.697 | 56.752 |

¹ Single request at 262,144 tokens. Net host saving is the increase in host slack vs. solo (includes extra host runtime/staging and any change in CUDA homes), not TT bytes or the pack bytes displaced. Place as many whole remaining experts as possible on CUDA after mandatory allocations; all remaining experts **need** host RAM even where the ledger cannot fit them. At one request the CUDA/host counts (no peers, BFP4_B, BFP2_B, packed) are **1,637/13,723; 1,628/10,532; 1,628/7,932; 1,628/5,412** at 1.75 and **1,245/14,115; 1,238/10,922; 1,238/8,322; 1,238/7,682** at 2.25. Their positive CUDA slack is only whole-expert rounding (1–7 MiB at one request, above the explicit 1 GiB floor). All request counts and exact headroom per pool are printed by the calculator. If supported prefill/decode/fallback still needs a copy, do not deduct the source bytes; `--retain-source` puts even the one-request 1.75 BFP4_B case at **−31.285 GiB host slack**.

## Context and host headroom

Default Basalt FP8 KV uses **920 B/token** (FP16 **3,200 B/token**, [cache precision](https://github.com/jesdga95/basalt/blob/b9761d8d944888a0b8de5b568f7e4b24e1f1580d/docs/models/deepseek41.md#L108-L118)). Add **32 MiB/active sequence**, an assumption for rings/compressors/slot state and rounding, not a page-accurate estimate ([fixed state code](https://github.com/jesdga95/basalt/blob/b9761d8d944888a0b8de5b568f7e4b24e1f1580d/src/models/deepseek41/ops_kernels.cpp#L463-L497)). Separately budget indexer workspace `72 × (tokens+1)` bytes per sequence, a conservative application of the [context planning formula](https://github.com/jesdga95/basalt/blob/b9761d8d944888a0b8de5b568f7e4b24e1f1580d/src/models/deepseek41/context_policy.hpp#L99-L112), not a claim that every slot owns a private indexer allocation. The entire KV and indexer budgets are on CUDA; the host and TT have no KV. In the equal-share aggregate scenario the total token-dependent KV is constant, but per-slot overhead grows. With a per-sequence target the aggregate reaches **2,097,152** tokens at eight requests. Actual [Basalt slot policy](https://github.com/jesdga95/basalt/blob/b9761d8d944888a0b8de5b568f7e4b24e1f1580d/docs/models/deepseek41.md#L224-L237) maps state on demand from a common pool and initially sizes the tier beside one full conversation. The budget below is not proof the engine will admit these sequences, grow its KV pool or run this many rows simultaneously.

| Requests | Aggregate target: tokens/seq | FP8 KV GiB/seq → total | Per-sequence target: tokens/seq | FP8 KV GiB/seq → total | Index GiB total (aggregate / per seq) |
|---:|---:|---:|---:|---:|---:|
| 1 | 262,144 | 0.256 → 0.256 | 262,144 | 0.256 → 0.256 | 0.018 / 0.018 |
| 2 | 131,072 | 0.144 → 0.287 | 262,144 | 0.256 → 0.512 | 0.018 / 0.035 |
| 4 | 65,536 | 0.087 → 0.350 | 262,144 | 0.256 → 1.023 | 0.018 / 0.070 |
| 8 | 32,768 | 0.059 → 0.475 | 262,144 | 0.256 → 2.047 | 0.018 / 0.141 |

**Host slack in GiB** (aggregate / per-sequence target). Negative is the extra effective host RAM needed at fixed placement, not TT free memory. Positive is extra room above the explicit safety floor.

| Source bpw | TT tier | 1 request (same) | 2 requests | 4 requests | 8 requests |
|---:|---|---:|---:|---:|---:|
| 1.75 | no peers | −28.340 | −28.376 / −28.614 | −28.434 / −29.162 | −28.564 / −30.258 |
| 1.75 | BFP4_B | −8.214 | −8.242 / −8.488 | −8.307 / −9.036 | −8.430 / −10.124 |
| 1.75 | BFP2_B (hyp.) | +10.532 | +10.503 / +10.258 | +10.438 / +9.710 | +10.316 / +8.621 |
| 1.75 | packed (hyp.) | +28.700 | +28.672 / +28.426 | +28.607 / +27.879 | +28.484 / +26.790 |
| 2.25 | no peers | −60.243 | −60.280 / −60.521 | −60.335 / −61.068 | −60.465 / −62.161 |
| 2.25 | BFP4_B | −33.524 | −33.552 / −33.793 | −33.617 / −34.340 | −33.737 / −35.434 |
| 2.25 | BFP2_B (hyp.) | −9.423 | −9.451 / −9.692 | −9.515 / −10.239 | −9.636 / −11.332 |
| 2.25 | packed (hyp.) | −3.490 | −3.518 / −3.759 | −3.583 / −4.306 | −3.703 / −5.400 |

## Checks, sensitivities and limits

- **Zero-peer sanity:** no TT charge or relief. Even before the extra workspace/reserve/model KV charges, **73.704 + 28.435 = 102.139 GiB** observed room is less than either documented pack. Using Linux `MemTotal` and inventory **32,607 MiB** CUDA *total* gives ~**123.57 GiB** gross, suggesting an illusory **1.47 GiB** surplus for 1.75 before any charges. At one request the budget requires at least **4,340 / 6,817** exclusive moves (1.75/2.25) with the combined runtime; rounded to uniform placement this is **109 / 171 per layer**. BFP4_B provides 80, BFP2_B 145, packed 208 / 161. At eight full contexts the counts required are **4,605 / 7,023** before layer rounding. The threshold alone is not sufficient if a device cannot cover its mandatory budget.
- FP16 KV at eight full 262,144-token contexts is **6.500 GiB** instead of **2.047 GiB**; at default other assumptions the 1.75 BFP2_B case still budgets **+4.166 GiB**, but the 1.75 BFP4_B gap worsens to **−14.580 GiB**. If effective host availability were *reproducibly* 6 GiB higher, 2.25 packed would move to **+2.510 / +0.600 GiB** at 1/8 full FP8 contexts while 1.75 BFP4_B would still miss. At unchanged host availability, just 5% extra TT per-expert storage makes one-request 2.25 packed miss by **6.086 GiB** instead of **3.490 GiB**. Do not treat changes in desktop memory pressure or allocator padding as fixed facts.
- Exact per-expert/matrix STQ rates and blob sizes vary; selecting hot experts may shift the bytes displaced relative to the mean. Replace estimates with selected `(layer, expert)` blob bytes and measured TT allocation/striding. Zero extra padding, bounded staging, and a 1 GiB TT workspace for conversion are hypotheses; slab fragmentation, bank limits, temporary expanded copies and multi-request prefill can move the fit. Check host memory and CUDA high-water marks during initialization and prefill, not just steady-state decode. Drafting, vision, larger prefill, prompt checkpoints, and duplicated expert caches can change peak memory.
- **Support/correctness gates:** [formats.md](formats.md) finds BFP4_B exposed in TTNN but does not prove this expert shape/config works. BFP2_B has low-level packing/unpack, not a TTNN dtype/path; packed STQ needs a local trellis decode/dequant path with bounded scratch (or it consumes more memory than modeled). Capacity does not establish accuracy after requantization, throughput, or SSD-free prefill. [engine-paths.md](engine-paths.md#unknowns-and-next-checks) calls out fallback coverage and exclusive ownership; [coexistence.md](coexistence.md#teardown-blocker-and-evidence) records a combined teardown crash despite successful round trips. Resolve and measure these before releasing source copies. The two P150a links also share one host uplink ([hardware.md](hardware.md#physical-links-usb4-tunnel-reporting-and-contention)); the calculator makes no performance prediction.

## Reproduce (offline)

From the lab root; Python standard library only, no device imports or probes:

```sh
python3 -B scripts/capacity.py
python3 -B scripts/capacity.py --peer-layers                   # no peers only
python3 -B scripts/capacity.py --kv fp16 --context per-sequence
python3 -B scripts/capacity.py --peer-extra-percent 5 --requests 1
python3 -B scripts/capacity.py --retain-source --requests 1
python3 -B scripts/capacity.py --host-available-kib 83575496 --requests 1 8
python3 -B scripts/capacity.py --help
```

The defaults use the pinned offline sources described in [engine-paths.md](engine-paths.md#reproducible-source-inspection). All reported fit values are calculations. No hardware, model downloads, checkout modifications or sibling accesses were performed for this task.
