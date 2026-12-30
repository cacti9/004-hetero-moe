# T052/A001 — ISTA placement on two P150a cards (offline)

**Native mixed-IQ storage is the only robust zero-spill candidate in this comparison.** With the T005 reserves, two cards store **212 native experts/layer uniformly** (or **218 / 212** in the two 20-layer ranges). Keeping T050's 31 CUDA primary homes and replacing file homes first would eliminate all **5,600** routed file homes and release **20.060 GiB** of occupied host expert payload (20.883 GiB at the card-local counts). **222** just clears the zero-spill target at **145/layer** and releases only **1.393 GiB**; +5% per-expert overhead brings it down to 138/layer, leaving 80 file homes. **224 / 244 / 444** reduce file spill but release no host RAM under file-first placement. These are storage results, not evidence that native IQ or the BFP tiers can run the full ISTA inference path on TT.

## Evidence and geometry

The [T049 v5 layout](../.scratch/T049/experts.layout) (SHA-256 `3a8665835c385ae95cbb301ff0d3ca128a03b6a762126c52dd1e0e0f34ac2e0b`) gives one exact length per layer, the same for all 384 experts in that layer. Each blob has two gate/up matrices of the same type and one down matrix, each with `5120 × 2304` weights. The script checks type geometry (`46,080 × (2 × gate/up block B + down block B)`), contiguous offsets, the 40 layer records and the declared **114,874,122,240 B** routed section (106.985 GiB). It does not apply a nominal 1.75 bpw to these records. One complete model-wide slot costs **299,151,360 B** (147,363,840 B on layers 0–19, 151,787,520 B on layers 20–39). See [GGUF type IDs](../.scratch/T003/basalt/include/basalt/artifact/gguf_reader.hpp#L69-L91) and [T049 metadata validation](basalt-ista-warm.md).

| Gate/up | Down | Exact B/expert | Layers |
|---|---|---:|---:|
| IQ1_S | IQ1_S | 6,912,000 | 16 |
| IQ1_S | IQ1_M | 7,188,480 | 4 |
| IQ1_S | IQ2_XXS | 7,649,280 | 13 |
| IQ1_S | IQ2_XS | 8,017,920 | 1 |
| IQ1_M | IQ2_XXS | 8,202,240 | 1 |
| IQ1_S | IQ2_S | 8,386,560 | 3 |
| IQ2_XXS | IQ2_XXS | 9,123,840 | 1 |
| IQ2_XXS | IQ2_S | 9,861,120 | 1 |

The [T050 startup log](../.scratch/T050/ista1/.cache/basalt/8a03640ef3154ea5/engine.log#L4-L16) and [attach log](../.scratch/T050/ista1/.cache/basalt/8a03640ef3154ea5/engine.log#L221-L223) reconcile `31 + 213 + 140 = 384` unique homes per layer plus **25 GPU copies** from RAM. The copies raise attached GPU slots to 56/layer, not exclusive homes to 56. Exact native payloads: **9,273,692,160 B** GPU primary, **63,719,239,680 B** RAM (59.343 GiB, matches 59.3 GiB and exact RAM load plan), **41,881,190,400 B** file (39.005 GiB, matches 39.0 GiB warning). The extra GPU copies represent **7,478,784,000 B** of source-equivalent payload, not an independent GPU allocator measurement. With one spare per layer, RAM spans are 64,018,391,040 B before and **64,063,799,296 B (59.664 GiB)** after per-layer 2 MiB rounding. Neither occupied bytes nor span bytes are whole-process RSS. T050 was 5090-only, 8,192 context, direct Engram, 8,192 MiB RAM and 2,304 MiB CUDA reserve; the older STQ 262k context/full-machine budgets are not substituted for this actual baseline.

## Capacity and exclusive placement

Each card starts with T004's measured post-init **34,178,731,008 B**, less T005's **256 MiB staging + 1 GiB workspace + 600 MiB idle floor**: **32,207,408,128 B (29.995 GiB)** available for routed experts. No TT KV; non-routed work stays where T050 put it. One card owns layers 0–19 and the other 20–39. Compute each card's capacity as `floor(budget / sum(aligned expert bytes of its layers))`; uniform is the smaller of those limits. Native keeps the source bytes (no TT unpack-on-load expansion assumed). Digits are gate/up/down; each projection uses 11,520 tiles, with 320 B for BFP2_B or 576 B for BFP4_B, including exponents; 256 B alignment changes none of the base sizes. See [T004 free memory](coexistence.md#round-trips-and-device-memory), [T005 charges](capacity.md), and [T015 padding sensitivity](layout-capacity.md#results-and-sensitivity). Native is a compact storage target, not a tested TT tensor format. The BFP capacities do not transfer STQ requantization quality measurements to IQ.

| Storage | Target B/expert | Card A / B max slots/layer | Uniform slots/layer | A / B slack at uniform (MiB) | RAM / file homes/layer, file first | File homes left | Host payload released (GiB) |
|---|---:|---:|---:|---:|---:|---:|---:|
| Native mixed IQ | 6,912,000–9,861,120 | 218 / 212 | 212 | 921.5 / 27.1 | 141 / 0 | 0 | 20.060 |
| 222 | 11,059,200 | 145 / 145 | 145 | 129.4 / 129.4 | 208 / 0 | 0 | 1.393 |
| 224 | 14,008,320 | 114 / 114 | 114 | 256.0 / 256.0 | 213 / 26 | 1,040 | 0 |
| 244 | 16,957,440 | 94 / 94 | 94 | 312.3 / 312.3 | 213 / 46 | 1,840 | 0 |
| 444 | 19,906,560 | 80 / 80 | 80 | 340.4 / 340.4 | 213 / 60 | 2,400 | 0 |

**Do not credit file bytes as RAM relief.** With 31 fixed CUDA primary homes and `k` exclusive TT homes per layer, file-first gives `file=max(0, 140−k)` and `RAM=min(213, 353−k)`. At exactly **140**, spill is gone but RAM is unchanged. Native at 212 and 222 at 145 move **72** and **5** additional RAM homes per layer, respectively; using padded v5 spans the model saves **20.064 / 1.402 GiB**. At native card-local maxima, RAM homes are **135 / 141** in the two ranges. If instead RAM is the priority, RAM-first keeps all 5,600 original file homes (for every base capacity here); e.g. **224** leaves **99 RAM** homes/layer, removing **31.761 GiB** of RAM payload but not eliminating spill. Neither policy predicts actual hot-expert identities or SSD read volume. A GPU or host mirror kept solely for fallback does not free its backing bytes.

| Storage | GiB/card needed for 140 (A / B) | Uniform: base / +1 GiB extra reserve / +5% allocation / both |
|---|---:|---:|
| Native mixed IQ | 19.214 / 19.791 | 212 / 205 / 202 / 195 |
| 222 | 28.839 / 28.839 | 145 / 140 / 138 / 134 |
| 224 | 36.530 / 36.530 | 114 / 111 / 109 / 105 |
| 244 | 44.220 / 44.220 | 94 / 91 / 90 / 87 |
| 444 | 51.910 / 51.910 | 80 / 78 / 77 / 74 |

222 has **1.156 GiB/card** above its 140/layer allocation (about **4.0%** of that allocation before rounding); at +1 GiB reserve it fits 140 with **zero** occupied host payload released. Native still clears 140 under both sensitivities. With these reserves, **224/244/444 cannot reach 140 on every layer even if counts vary by layer**: the required whole-model target payload exceeds both cards' combined budgets. The table is not a bin-packing bound for alternate native ranges or mixed target formats.

## Planner effects and limits

- **Keeping 31 CUDA homes is a policy choice.** Applying stock [`plan_homes`](../.scratch/T003/basalt/include/basalt/core/tier_policy.hpp#L64-L89) to hypothetical TT peer counts may switch the main GPU to **copies-only**. With `left=384−k`, that rule needs current `ram_slots ≥ left` and machine-level `ram_cap ≥ left + min(31,left)` (or a negative cap sentinel for explicit RAM sizing). At native `k=212` the thresholds are **172 and 203**, so holding both inputs at 213 for illustration yields **0 GPU primary / 172 RAM / 0 file** and only **11.423 GiB** released. `ram_cap=202` would retain the 31 primary homes at the same current room. At `k=145` the thresholds are **239 and 270**; the frozen example stays at 31 GPU primary / 208 RAM / 0 file. `213` is an observed home count, **not** an observed `ram_cap`; the copies-only GPU count and routing would have to be re-planned, not added as a fixed 25 to zero homes. Stock Basalt's peer mechanism isn't TT support.
- **A real replan does not hold the T050 budget fixed.** The [planner](../.scratch/T003/basalt/src/core/expert_tier.cpp#L299-L379) sizes RAM above reserves and one swap place, then can charge a file ring and cache allowance when spill is present. Removing spill can change those allowances, available RAM, and the copies/home choice; pin bookkeeping also varies. The normal v5 fixed-width allocation [keeps its spare](../.scratch/T003/basalt/src/core/expert_tier_ram.cpp#L183-L225) unless the separate compact predicate is enabled; don't import v8 compact accounting here. A custom unequal count would need per-layer host allocation for the corresponding span savings; allocating all layers to the maximum RAM count would forfeit that extra saving. None of these estimates is a predicted RSS, a long-context fit, or a measured teardown/pin success.
- **Zero expert-file homes is not zero disk I/O.** It would require correct exclusive TT execution in decode, all prompt/prefill paths and fallbacks before deleting host backing; otherwise a mirror or file fallback is still needed. Direct Engram and other reads are separate; [T050's 37,303 queued refills and 1.9% file lookups](../.scratch/T050/ista1/.cache/basalt/8a03640ef3154ea5/engine.log#L239-L241) are not predictions for a different layout. Timing/quality, shared-uplink contention, actual sharding/padding, and native IQ unpack/compute remain unverified. Prior live coexistence did not pass cleanup ([T004](coexistence.md)).

**Reproduce:** `python3 -IBS scripts/ista_placement.py --layers > .scratch/T052/model.txt`. See [complete output with all 40 layers](../.scratch/T052/model.txt), [independent boundary and malformed-input checks](../.scratch/T052/check_model.py), and [test result](../.scratch/T052/checks.txt). The calculator checks T050 home/copy and byte counts, source conservation, tile geometry, and whole-slot limits per card. Two runs compared byte-identical. No device access, weights read, network, builds or heavy jobs; temporary outputs stayed under `.scratch/T052`.
