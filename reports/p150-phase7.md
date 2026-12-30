# Phase 7 · Lower RAM budget and native IQ2

**IQ2 warm coding decode: 33.17 → 48.17 tok/s (+45.2%) with the hot bank.** IQ1_M remains the faster setup. **IQ2 stock scored highest on the 48-task test (30/48); hot IQ2 scored 23/48.** Use IQ1_M E for warm throughput. Do not assume hot offload is quality-neutral. No default change. Only P150a **49:00.0** is eligible. **19:00.0 stays quarantined**; ASR on the 4060 Ti stays active.

## T392 · One forward IQ1_M E run at 53.50 GiB

Same 1,500 direct FP4 → GSQ BFP4 experts, duplicate-first eviction, DSpark, 2,048-token prefill gate and frozen 17-request T389 workload. The smaller budget saves **5.86 GiB** of final process-tree PSS against the prior two-run E mean. Warm decode **72.48 tok/s** misses the 74–76 target; faster than historical stock, but down 10.9% from full-budget E. This is one new run, not a replicated crossover. The 2k and 8k times depend on cache history. Only the startup geometry assertions changed in the private T392 binary, not the expert kernels.

| IQ1_M | T389 A 59.50 | T389 E 59.50 | T389 E 59.50 forward alone | T392 E 53.50 forward |
|---|---:|---:|---:|---:|
| Warm coding decode tok/s | 55.68 | 81.33 | 81.54 | **72.48** |
| Median short TTFT s | 1.591 | 0.898 | 0.813 | 0.949 |
| 2k / 8k TTFT s | 17.89 / 14.25 | 11.02 / 14.76 | 8.94 / 14.66 | 13.08 / 16.35 |
| Expert refills | 23,309 | 8,894 | 8,639 | 12,746 |
| Engine reads ready → last / warm only GiB | 338.44 / 99.56 | 163.70 / 33.97 | 152.83 / 33.48 | 211.23 / 50.28 |
| Process tree PSS ready / final GiB | 63.17 / 63.50 | 63.17 / 63.56 | 63.17 / 63.54 | 57.32 / 57.70 |
| Ready / full session s | 27.68 / 186.30 | 69.32 / 181.11 | 69.30 / 177.73 | 67.34 / 191.65 |

RAM homes fell 213 → 192 per layer. Every layer had 30 primary GPU homes, 55 total GPU slots; even/odd layers had 38/37 P150a homes and 124/125 file-only homes. Decode exposure 183,846 / 1,167,840 (15.74%), eligible prompt exposure 98,548 / 669,120 (14.73%). Zero dropped routes, 124 telemetry samples, peak cgroup 77.69 GiB, no swap or limit events, ≤70.144°C sampled, clean exit and park. This point did not repeat the 48-task quality suite.

- [T392 geometry](../probes/bh_p150/home7.py), [replay](../probes/bh_p150/ram7.py), [T389 definitions](p150-phase6.md). `.scratch/T392/live/complete.json` SHA-256 `841fff85c4d6d4d50ca9c7572a2bb401068c863cc1288e7c8ada6116a47e9dc9`.

## Storage and selection (T392–T393)

Removed only the explicitly authorized obsolete `.scratch/T042/DeepSeek-V4.1-Flash-1214-STQ-1.750bpw-v2.basalt` (300,093,740,257 logical bytes) after inode, owner, lock and sole-opener checks. Btrfs free space settled at ~306 GiB from 178 GiB. The immediate `retire.json` sample predates deferred reclamation; retained T366's reflink, T050, both P150a banks and all staging. The selected 265.86 GiB file would leave ~40 GiB on ResourceVol, less than the 60 GiB floor. Used `~/p150-iq2/` on separate `/dev/nvme0n1p2` (753 GiB initially free), not the IQ1_M volume `/dev/nvme1n1p1`. This makes comparisons **between packs** sensitive to storage; the stock vs E comparisons within each pack use the same drive.

Read pinned headers, metadata and all 40 expert layout entries for both priority candidates. Filenames do not describe the effective routed precision. Counted bytes × 8 / (40 × 384 × 3 × 5120 × 2304), excluding dense, Engram and draft parameters.

| Candidate | File bytes | Routed bits/weight | Decision |
|---|---:|---:|---|
| [dbirks GSQ-RCO IQ2_XXS](https://huggingface.co/dbirks/DeepSeek-V4.1-Flash-1214-GSQ-RCO-IQ2_XXS-Basalt/tree/44ec7559fb726fd0b3933e0387f3d28150b44f3f) | 258,562,440,617 | 1.94375 | Same family and direct IQ4_NL, but 30 layers include IQ1_M (14 both projections), below requested 2.1–2.5 range. |
| [void-mckenzie UD-IQ2_XXS-IQ4NL](https://huggingface.co/void-mckenzie/DeepSeek-V4.1-Flash-1214-UD-IQ2_XXS-IQ4NL-Basalt/tree/1b36d987ddda2c2b6d2aa374c2ba7cb924f4ff46) | 285,468,907,046 | **2.30885** | Selected. One v3 pack, v5 layer layout, 156,881,387,520 routed bytes, IQ4_NL direct Engram. |

Also screened Hugging Face file listings: jesdga's 1214 listing lacked a comparable labeled single-file IQ2, jamessmhong's UD-IQ2_XXS was 310.16 GB, mixture88's STQ/AdaMix alternatives use split or standalone expert artifacts. No second full download. T003's native formats cover the selected gate/up and down types (19/16/22 and 10/16/17/18/22). Engram, DSpark and tokenizer vocabulary/merges/type section hashes agree with T050. The chat template and backbone differ, so this is a **pack comparison**, not a controlled change of scalar precision alone.

[Acquisition and validation](../probes/bh_p150/iq2.py) pins upstream revision, LFS digest, header, dimensions, all offsets and byte counts, 40 clamp values and direct Engram layout. Same verified T384 bank, no new FP4 transfer. Full-file readback matched pinned LFS SHA-256 `12e361b4c3b134e1b1fca554b26166f271b6867d28715b6b77f784f826d8e3e0`; `.scratch/T393/receipt.json` SHA-256 `1964a73e8f7f6e2c4967a2e6ec7c4cf4f8314f57b17a26aacfffec52f49e92b1`. Post-download free space: ResourceVol 305 GiB, home 487 GiB.

## T394 · Placement and reduction on IQ2

T003 stock code handles the mixed native types. [Private IQ2 overlay](../probes/bh_p150/native7.py) changes the model/path, footprint and placement guards, adds a `BH_VERIFY` owner check after GPU growth, and uses the same peer object as T392. [Receipt checks](../probes/bh_p150/guard7.py). IQ2 executable SHA-256 `550d8a88daea3af981b53d48dea8f8e89f05a4c45ba57febda19fcc48c0048ce`.

At 59.50 GiB, one slot across all layers costs 408,545,280 B; the RAM tier holds 156 experts per layer. The 5090 starts with 16 primary homes (ranks 0–15) and 19 copies (16–34). The retained bank is **not** the hottest possible placement for this pack: ranks 35–54 are in RAM, not GPU or P150a. Ranks here are zero-based.

| IQ2 per layer | Primary GPU | Copy slots (overlap RAM at seed) | Initial RAM ranks | P150a ranks | File-only count |
|---|---:|---:|---|---|---:|
| Stock | 16 | 19 | 16–171 | — | 212 |
| E even | 16 | 19 | 16–54, 93–209 | 55–92 | 174 |
| E odd | 16 | 19 | 16–54, 92–208 | 55–91 | 175 |

The stock log's 212 file count on E is *before* subtracting card ownership. All 40 E home maps validated. All 1,400 GPU slots occupied, zero conflicts with 1,500 P150a IDs both at seed and after GPU grow (step 586). RAM and GPU copies can move after seed. On five live requests, 80 decode and 20 prefill checks at L0/19/20/39 covered 64,512 assignments. **1,740,800 sampled floats matched the host reduction bit for bit**, including 2,288-token stock fallback. This tests the merge, not identity to IQ2 weights. No drops, clean park. `.scratch/T394/audit-1798276190521149502/complete.json` SHA-256 `27f32e1e768d61c0943cccd52ed7272e5d218b679e1c6c404e369aec377116e2`.

## T395s · Stock vs hot at 59.50 GiB

[Paired driver](../probes/bh_p150/paired7.py), [replay](../probes/bh_p150/table7.py). T389's 17 requests, stock/E forward then E/stock reverse. Greedy, one user, 8,192 context, direct PLE, FP8 KV, same draft settings. E includes both hot offload and duplicate-first eviction; this is not a bank-only ablation. Warm decode pools the two 1,536-token coding completions across both starts; other values average the runs. IQ1_M columns are historical T389 runs, not interleaved with IQ2.

| Metric | IQ1_M stock | IQ1_M E | IQ2 stock | IQ2 E | E vs IQ2 stock |
|---|---:|---:|---:|---:|---:|
| Warm tok/s | 55.68 | **81.33** | 33.17 | **48.17** | +45.2% |
| Short TTFT s | 1.591 | 0.898 | 2.983 | 2.196 | −26.4% |
| 2k TTFT s | 17.891 | 11.015 | 21.434 | 18.015 | −16.0% |
| 8k TTFT s | 14.253 | 14.759 | 15.397 | 15.461 | +0.4% |
| Expert refills | 23,309 | 8,894 | 64,478 | 34,600.5 | −46.3% |
| Engine reads GiB | 338.44 | 163.70 | 936.54 | 563.33 | −39.9% |
| Warm reads GiB | 99.56 | 33.97 | 407.62 | 207.84 | −49.0% |
| Final process-tree PSS GiB | 63.50 | 63.56 | 64.26 | 64.32 | +0.1% |
| Ready s | 27.68 | 69.32 | 15.19 | 59.06 | +43.88 s |
| Full 17-request session s | 186.30 | 181.11 | 250.50 | 237.62 | −5.1% |
| P150a decode / all assignments | — | 16.05% / 9.19% | — | 15.59% / 9.06% | — |

IQ2 forward 33.09 → 48.13 tok/s, reverse 33.26 → 48.21. Draft acceptance 78.38% → 83.77%. E covered 14.43% of eligible prefill assignments (4.95% of all prefill). Startup cost was recovered for this whole session; short sessions may favor stock. IQ2 E still needed 6.1× as much warm disk traffic as IQ1_M E. This is process read accounting, not physical NAND bytes. Four zero exits, 68 validated streams, 2 clean parks, no drops, 618 telemetry samples, 72.19 GiB peak cgroup, no swap/limit events, card 0 ≤69.759°C sampled. `.scratch/T395s/live/complete.json` SHA-256 `ca50036732a08d48f31cccab737890d128e889ee4ace4a4981b439497c810b0a`.

## T395q · Same frozen T391 answer suite

One new start each, IQ2 stock then IQ2 E, 48 tasks in the same order, exact request hash checks, original 2,048–2,560 token limits and same greedy settings. Grading only after shutdown, with the original [sandbox](../probes/bh_p150/sandbox6.py), hidden cases and answer keys. The three IQ1_M columns come from T391. No response repaired, excluded or retried.

| Passes | IQ1_M A | IQ1_M B | IQ1_M E | IQ2 stock | IQ2 E |
|---|---:|---:|---:|---:|---:|
| Python /20 | 7 | 10 | **11** | 10 | 7 |
| Applied math /14 | 8 | 6 | 8 | **9** | 8 |
| Factual/API /14 | 5 | 6 | 6 | **11** | 8 |
| **Total /48** | 20 | 22 | 25 | **30** | 23 |
| Pass rate | 41.7% | 45.8% | 52.1% | **62.5%** | 47.9% |
| Capped (Python/math/API) | 15 (3/5/7) | 17 (2/8/7) | 15 (3/6/6) | 8 (2/4/2) | 19 (12/5/2) |

| First vs second | Wins / losses / ties | Exact paired p |
|---|---:|---:|
| IQ2 E vs IQ2 stock | 2 / 9 / 37 | 0.0654 |
| IQ2 E vs IQ1_M E | 6 / 8 / 34 | 0.7905 |
| IQ2 stock vs IQ1_M stock | 13 / 3 / 32 | 0.0213 |

IQ2 E beat IQ2 stock on P19 and M06, lost P02/P11/P13/P17, M07/M12, D00/D04/D07. **Five of nine losses coincided with an E output cap**, including all four Python losses. All capped IQ2 responses failed. E generated 76,757 tokens vs 60,689 stock. On 28 tasks ending naturally on both, stock passed 25 vs E 22. That is a selected subset, not a replacement score. The caps are part of real service behavior; the aggregate gap is not simply a count of incorrect completed answers. These are descriptive, unadjusted two-sided binomial tests on discordant tasks. One start per arm on a small local set is not proof of a general quality difference, nor does p > .05 demonstrate equivalence. Changing the pack, computation path, placement and output trajectory prevents attributing results to a particular weight format.

IQ2 E served 3,129,699 / 21,063,840 decode assignments (14.86%) and 409,643 / 2,849,760 prefill assignments (14.37%); overall **14.80%**. No prompt bypass. All 96 streams validated, both exits clean, E parked, 2,175 telemetry samples, peak 79.23 GiB, no drops/swap/limit events, ≤70.016°C sampled. ASR stayed active. T395s and T395q replayed byte-identically. `.scratch/T395q/live/complete.json` SHA-256 `a28e6b7ce30bd4f3fbed68d0e6c1973226bd52b74e13f9bc308a262eecb26316`; task scores in `.scratch/T395q/results.log`, SHA-256 `c2789f11eee5ad84727ef7535d3e23e968bde7f907b1b9b2df83274315290817`.

**Decision:** proceed with the requested opt-in modes, not a default change. IQ2 E is faster than IQ2 stock but neither the speed nor the observed quality winner across packs. Prefer IQ2 stock if the measured answer score is the primary criterion. No evidence supports changing the bank, downloading a second pack or touching card 1 in this phase.
