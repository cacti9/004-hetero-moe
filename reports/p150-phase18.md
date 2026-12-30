# Phase 18 · Native STQ 2.250 bpw with the T400 dual bank

**STQ 2.250 bpw: 17.75 → 39.58 warm tok/s at 8K; dual 40.08 at 262K.** The two opt-in modes `stq225-stock` and `stq225-dual` use alias `deepseek-v4.1-flash-1214-stq-2.25bpw`. All eight earlier modes are retained. No answer-quality result.

## T430 · Cleanup and pack identity

[Targeted cleanup](../probes/bh_p150/clean18.py) locked and checked ownership, mount, inode, link count, size, protected assets and sole openers (`fuser -I`, `lsof`) before unlinking only `.scratch/T384/source.bin` and `.scratch/T400/source.bin`. Removed **56,401,920,000 B = 52.53 GiB**, not 56.4 GiB. Btrfs reclamation lagged the immediate receipt; a subsequent `df -B1` reported 447,563,497,472 B free (416.83 GiB), versus 391,161,569,280 B before. No other cleanup. `.scratch/T430/clean.json` SHA-256 `34c9c3aa652a30778da9c8919f277876da4c381a7231269798f81783f6daa2de`.

[Upstream file](https://huggingface.co/florian862-art/DeepSeek-V4.1-Flash-1214-STQ-Basalt/blob/6b81219a3dbf5a4593e7514b4f1d121bd65fbe6d/DeepSeek-V4.1-Flash-1214-STQ-2.250bpw.basalt): 334,067,602,651 B, revision `6b81219a3dbf5a4593e7514b4f1d121bd65fbe6d`, LFS SHA-256 `970aba8080fb9cc0414af9ea0dc1790bdf2a9537a33a903c547645d4f7e95fb0` (**verified by full local readback**). [Screen](../probes/bh_p150/screen18.py) replays the pinned catalog and HTTP byte ranges for the 65,536-byte header, 447,394-byte layout and 8,066,267-byte metadata. The source uses a v2 single-file container and a v8 expert layout. CPU-only [T003 reader fixture](../probes/bh_p150/layout18.cpp) linked against T041 archives and checked all sizes and offsets. No `--gpu-plan` or live device query.

- The trunk, tokenizer, vision and DSpark section sizes and SHA-256 fields match the T409/T416 native pack. The trunk has F32, MXFP8 and BF16 tensors; direct Engram is Q6_K (768,022,850 × 210 B). Vision uses BF16 and F32. **DSpark is not a Q8_0 checkpoint**: both conversion metadata and the matching T409 GGUF directory give 42 F32, 25 MXFP8, nine MXFP4 and two BF16 tensors. A Q8_0 kernel activation format does not imply Q8_0 stored weights.
- T003 supports PAIR1 W16/W18; this file uses W16 only, gate/up 195–200 and down 196–201. Trellis bits average exactly 2.250 per weight excluding vector tails. Expert sizes 8,523,264 / 9,076,224 / 9,629,184 / 10,182,144 / 10,735,104 / 11,288,064 B occur 2,012 / 1,837 / 2,844 / 3,537 / 2,826 / 2,304 times respectively. Total 153,566,576,640 B.
- Profile ranks are zero-based. The original profile permutes 384 IDs in each of 40 layers. Every one of the 3,000 IDs at ranks 55–129 matches `v1/T400/dual_hot/ids.bin` in order. No new bank. Mean trellis bpw by rank band: 0–54 **2.37178**, 55–129 **2.32879**, 130–383 **2.20036**. All 384 individual histograms and means: `.scratch/T430/screen.json` SHA-256 `728bb889416a88c8d4783f64c630621de2fe58df32d9799caffc6acc0213c99d`. The ID and router check is not a numerical parity test.
- [Acquisition](../probes/bh_p150/fetch18.py) precheck: ResourceVol UUID `6961fa3a-b9ba-2556-2dd3-a3e82b23b539`, Control Tower approved this exact revision and free space (reply `5046c6df-0d26-4b7a-8856-cfed28ad5fa2`). Acquisition started at 09:14 KST, with 105.5 GiB projected free after reservation. Unit `p150-fetch430` invocation `b5e09541f6d24a98a60ea326a4d7a5aa` uses idle I/O class, nice 19, 3 GiB memory maximum and no cgroup swap. HTTP ranges, full local SHA-256 readback, inode stamps and a receipt are required before admission. Published the verified pack in `~/ResourceVol/p150-stq225/` after 4,232 s, leaving 113,295,151,104 B (105.51 GiB) free. `.scratch/T430/receipt.json` SHA-256 `67853dc4cb36056ff67367fcad29712098cd8ab7f8b3150450182e3636710ae5`. T435 independently checked the downloader identity and idle priority, all 2,489 range markers, catalog, log, receipt, UUID and final file stamp, without a second full read. `.scratch/T435/result.json` SHA-256 `762bb4faa6e87d0a0a4e46f081d726f14ded74dc00b473250e2b39c31a2ac235`. Both private artifact checks passed with the receipt pinned.

## T431–T434 · Private native runtime

[Build](../probes/bh_p150/build18.py) reproduced the T416 speed2 control, then relinked six host translation units against the T407 dual concurrent loader and 8,192-row workspace archive. No changes to native CUDA kernels. [Placement](../probes/bh_p150/tier18.py) skips the card interval; [lookup](../probes/bh_p150/tier18_lookup.py) rejects hot IDs before reads, swaps or promotions. Retain duplicate-first via `BASALT_BH_DUP=1`. [STQ prompt routing](../probes/bh_p150/ffn18.py) uses the existing weighted merge up to 2,048 rows; larger chunks use ordinary STQ file backing. Existing scalar and batched decode hooks precede per-expert dispatch. Serial binding, actual reductions and clean device teardown require 18D.

At **both 8,192 and 262,144 configured context**, the requested 59.50 GiB budget permits **141** max-stride homes/layer (63,664,680,960 B). The swap spare is another 451,522,560 B, padding 56,647,680 B: planned RAM allocation 64,172,851,200 B, excluding unrelated process memory. The 54-slot GPU bound is an **enforced ceiling**, not a physical VRAM estimate: use `--diag-tier-vram 54` on both arms and dual runtime guards for primary plus copies. Actual fit depends on available memory; see T436 below. The private [contract](../probes/bh_p150/contract18.py) rejects zero primary homes, incomplete seeds, mismatched RAM counts, slot overflow and bank conflicts. It does not register modes for serving.

- T041 stock ELF: `303f6aba860d258598dd2326c1c3eb796aa7bdd007a2be461c2785a58ba61422`.
- Private `.scratch/T434/stq225-dual/bin/basalt`: `1e4b2e1117452e6dcd8e62c6d4be2320983b78a20854364f0d04126507065aa0`. Build receipt `.scratch/T434/build.json`: `846dab790fdf6a4e1dd0980e2c696f6d6e41b0f379ba974fb3184e844b7f28f8`.
- CPU tests in `.scratch/T431/test.py`, `.scratch/T432/test_ffn18.py`, `.scratch/T433/test.py` and [test18.py](../probes/bh_p150/test18.py) passed: all 54 candidate primary counts × 3 RAM counts × 40 layers, six width classes, 12,280 mixed-width scenarios per eviction policy, cutoff cases 1/63/64/2048/2049, artifact checks and synthetic log rejection. Host mocks do not prove device execution.

## T436 · Hardware qualification

Exclusive approval `6e53c699-d925-4829-a903-0e5f6721a584` followed the offline work. The first preflight found an unrelated Chromium compute process. No model launched until the operator released the GPU and the 5090 and both cards passed idle checks with daily inactive and ASR active. [Supervisor](../probes/bh_p150/matched18.py) · [replay](../probes/bh_p150/table18.py).

**Admission correction.** The first 262K startup produced 140, not 141, RAM homes, tripping the strict validator before any request. It exited 0 and parked both cards (`.scratch/T436/excluded-startup/`). The resident-budget calculation is an upper bound; physical headroom also constrains placement. Pin `--diag-tier-ram 140 --diag-tier-vram 54` on both arms, retaining 59.50 GiB requested, 2,304 MiB VRAM reserve, 8,192 MiB RAM reserve, FP8 KV and direct I/O. The peer reports 63,669,534,720 allocated RAM bytes including spare and padding. Timings use frozen T389, vision off and alias `basalt`; dynamic vision is a separate smoke check.

**Audit PASS.** `.scratch/T436/audit/complete.json` SHA-256 `4b5a463ed6cead698bf8c0235b4800228dec2ef07f9c1993334c8ebb24011492`. At 262,144 configured context: 13 primary + 19 copy slots per layer, 140 RAM, 75 peer and 156 local file homes. Exactly 1,280/1,280 GPU slots filled and zero conflicts with 3,000 card IDs at steps 0 and 683. 80/80 boundary images, 4,800 NOC words and 90 sampled exact reductions (64,416 mask entries, 1,658,880 output floats); L33 used one 2,288-row local chunk with no peer hits. Decode routes 46,687/165,120 and prefill 19,594/628,800 on cards (549,120 prefill routes excluded by cutoff). Five streams, exit 0, both cards parked. Peak cgroup memory 68.37 GiB, minimum available 16.00 GiB, maximum A/B 68.99/67.71 °C; no cgroup pressure, OOM or swap. This verifies sampled execution, not full-model logits, answer quality or a full 262K prompt.

### T389 comparison

Historical [pinned references](../probes/bh_p150/compare15.py), not concurrent controls. Each row pools two fresh 17-stream starts in opposite orders. Warm = 6,144 tokens divided by summed S1/S2 decode seconds, short = mean of per-start C/F median TTFT, all other columns arithmetic means. Reads are per-engine I/O counters in GiB from S0 to S2, not per-device bandwidth. The historical T402 uses the older loader.

| Mode / configured context | Warm tok/s | Short / 2K / 8K TTFT s | Refills | Warm reads GiB | Final PSS GiB | Ready / session s |
|---|---:|---:|---:|---:|---:|---:|
| T402 speed2 8K | 100.31 | 0.62 / 7.35 / 15.36 | 3,955 | 13.29 | 63.56 | 112.24 / 203.18 |
| T420 hybrid2 8K | 69.31 | 0.85 / 10.92 / 16.45 | 9,305 | 40.75 | 62.74 | 40.95 / 160.29 |
| T420 hybrid2 262K | 68.84 | 0.83 / 10.63 / 16.41 | 9,236.5 | 40.11 | 62.73 | 41.08 / 160.83 |
| T416 mxfp4-dual 8K | 18.97 | 5.40 / 29.04 / 38.39 | 72,476.5 | 877.69 | 64.92 | 36.35 / 449.20 |
| T416 mxfp4-dual 262K | 18.81 | 5.40 / 27.82 / 37.75 | 73,165 | 875.78 | 64.95 | 37.05 / 450.09 |
| T436 stq225-stock 8K | 17.75 | 6.74 / 45.39 / 30.06 | 76,428.5 | 509.93 | 63.28 | 25.43 / 485.81 |
| T436 stq225-dual 8K | 39.58 | 3.40 / 29.51 / 30.46 | 25,978.5 | 160.42 | 63.28 | 39.27 / 291.81 |
| T436 stq225-dual 262K | 40.08 | 3.05 / 29.78 / 30.57 | 25,991 | 161.85 | 63.29 | 41.51 / 288.13 |

**8K forward only** (one start each; not the two-direction summary). Both used 14 primary + 18 copy slots, 140 RAM homes and identical chunk sizes. Same GPU and STQ pack; stock opened neither P150a, dual opened both. Warm speed increased 2.23×, while the 8K TTFT was 0.47 s longer. The 7,999-row first 20 layers and 2,668-row remaining layers both exceed the peer cutoff. No causal claim from one pair.

| T436 forward | Warm tok/s | Short / 2K / 8K TTFT s | Refills | Warm reads GiB | Final PSS GiB | Ready / session s |
|---|---:|---:|---:|---:|---:|---:|
| stq225-stock | 17.93 | 6.13 / 46.09 / 30.17 | 75,521 | 505.05 | 63.28 | 25.55 / 482.55 |
| stq225-dual | 40.01 | 3.41 / 30.03 / 30.65 | 25,590 | 158.86 | 63.25 | 39.34 / 290.65 |

[Closed-session replay](../probes/bh_p150/partial18.py) checks each stream, clocks, engine/accounting, bindings, temperatures, admission and cgroup records without producing a completion seal. `.scratch/T436/speed/{0,1}/run.json` SHA-256 `cf901bb768ff0833172bdd449a6d53a7f457d34f119d3a9b8e12c06f5f68dc75` and `10f511880c7ff077689a63b4c06246fd72334092415daeff9930a2743d3d9777`.

**Dual reverse**: 39.15 warm tok/s; the pair routed 28.07% of decode to the cards (13.90% A, 14.17% B), 26.82% of eligible prefill. Session 2 seal `4495f4485333c46f74921584b18ff14577dda2cfdcca2bafb39f8b65d7169d2d`. All three completed sessions exited 0 with no drops, pressure, OOM or cgroup swap, 624 samples, 75.00 GiB peak, 15.72 GiB minimum available, peak card temperatures 70.02/68.22 °C.

**Window boundary.** The stock forward start took 483 s and only ~430 s remained at the end of dual reverse. The time guard retired the permit at that boundary. Consequently the supervisor exited nonzero on the next permit check (`FileNotFoundError`): no fourth server started, its log is empty, its unused key was removed, and there is no `speed/complete.json`. Trace SHA-256 `1531675bf664bec19c4f412a5af101dd74c70569b2c28d8d32abd6f266db8ff5`. Both dual sessions parked both cards; postflight at 11:15 KST confirmed both serials idle, no 5090 compute or new fault, daily inactive, ASR active. No launcher switch in this window. The private [release candidate](../probes/bh_p150/release18.py) passed offline checks, including all eight legacy artifact profiles at both contexts.

**Second window.** Control Tower approval `0cdb7271-d727-4f90-b79f-50b82d91aec7` for 11:23–12:05 KST. Fresh checks found 80.74 GiB available, 5090 and both cards idle, daily inactive, ASR active. The separate stock reverse start completed 17 requests at 17.57 warm tok/s, 7.34 / 44.69 / 29.95 s TTFT and 489.06 s session; neither card opened. Peak cgroup memory 76.27 GiB and minimum live available 16.30 GiB. `.scratch/T436/stock/complete.json` SHA-256 `c5f36550320d651d9d227fc8c497ae353cda6da737ebd16c4487762ee48e4a32`. All 68 streams replayed, same placement and same chunking between arms for each direction. This is the planned stock/dual/dual/stock order **split across two windows**, not an uninterrupted ABBA.

**8K finding:** 2.23× warm throughput, 39.93% shorter sessions, 66.01% fewer RAM refills and 68.54% fewer warm reads. Short and 2K TTFT fell 49.49% and 34.98%. Startup took 13.84 s longer and 8K TTFT increased 1.33%. PSS was essentially unchanged. This is a speed result, not RAM relief or an answer-quality ranking. STQ dual lands between native MXFP4 dual and hybrid2 in this workload.

**262K dual:** `.scratch/T436/long/complete.json` SHA-256 `f64071397d477ca6402ba7c74d2217c2fd2f8d59557f2bfb3cbc5841461128f2`. Forward/reverse 40.29/39.87 tok/s with 13 primary, 19 copies and 140 RAM homes. Decode exposure 28.03% (13.83% A + 14.21% B, rounded), eligible prefill 26.82%. Both sessions parked, peak cgroup 76.74 GiB, minimum live available 16.22 GiB, peak temperatures 70.14/68.35 °C, no pressure/OOM/swap. No 262K stock timing was requested. These are the same 17 prompts per order at a higher configured context, not a long-window fill. Replay `python3 -IB probes/bh_p150/table18.py audit stock long` checks 5 audit streams and 102 performance streams, including the separately sealed first-window sessions.

### Additive release

[Installer](../probes/bh_p150/release18.py) verified the receipts, the warm and session wins, existing profiles and both stock and peer trees before switching the launcher atomically. `~/ResourceVol/p150-serving/v1/stq225-active.json` SHA-256 `0718cedae5914ba337152c262230494414dab163b068cb6415b6c767e7abae7b`; `stq225-pack.json` is the T430 receipt. [STQ guards](../scripts/p150_stq.py) pin the source stamp, exact size, SHA-256 readback receipt and UUID; no second copy of the pack or bank. [Launcher supervisor](../scripts/p150_service.py) SHA-256 `5f7abc002c75091e6f07764da3d153d1d65e1d83eca914b5e0851fd23d97ce3c`, prior `359b29f96fbba88adaf35d440c99e3961999c4a8f81bb29965e404623cc990c6` saved in `.scratch/T436/prior-service.py`. Both modes accept 8192 or 262144 and require 80 GiB available, 82 GiB cgroup max, zero cgroup swap. Stock uses the unchanged T041 image, dual the 8,192-row T434 build. No default or persistent service change. Five STQ tests and twelve daily launcher tests passed before and after activation. All ten mode preflights passed.

**Live smoke PASS.** Four independent authenticated launches on loopback port 18948 with `--vision dynamic`, the deployed model alias and a fresh private key each. Each health check verified image support; the text request returned HTTP 200 with `19` for 12 + 7. No image input or quality panel was tested. All exited 0 with zero drops and removed the temporary key. Both stock runs opened neither card. Both dual runs bound `0000040331924050` and `000004033192413D` and parked both. Dynamic vision left 31 GPU slots rather than the benchmark's 32. P/S/R = primary / total GPU slots / RAM homes per layer.

| Mode | Context | P/S/R | Ready s | Total s |
|---|---:|---:|---:|---:|
| stq225-stock | 8,192 | 14/31/140 | 24.46 | 35.53 |
| stq225-stock | 262,144 | 6/31/140 | 24.06 | 33.03 |
| stq225-dual | 8,192 | 14/31/140 | 41.27 | 48.45 |
| stq225-dual | 262,144 | 13/31/140 | 40.07 | 47.31 |

**Final postflight, 11:46 KST:** daily inactive, both peer serials idle, 5090 free of compute, no new faults, test and default ports free, ASR active. Hardware permit retired and mandatory new-approval gate restored. `.scratch/T436/postflight.json` SHA-256 `29495a38fa3da7ef1cd53752517df0626903d9a737f916d87ea395a29e7aaed3` binds the four smoke receipts and deployed hashes. See the [operator guide](p150-final.md) for commands.

### Post-move Gen4 x4 re-check

T437, 2026-12-28 KST, approved 20:00–20:25 (`d3111879…`). Sysfs confirmed **16 GT/s ×4** at Home `02:00.0`, ResourceVol `0b:00.0`, ASM4242 `15:00.0`, P150a `…4050` at `49:00.0` and `…413D` at `19:00.0`. The NVMe indices swapped; mounts were checked by UUID. The advisor's only launcher change vs T436 was the `fault` word boundary for IOMMU/DMAR. Preserved it and added a [journal regression test](../probes/bh_p150/test_daily.py): `iommu: Default domain type: Translated` passes; real faults still stop launch. All 13 tests passed.

**Direct reads:** reused [T424 `bench`](../probes/bh_p150/stripe16.py) only, 512 × 18,800,640 bytes per drive, four in flight, existing Home MXFP4 part 1 and ResourceVol T400 bank. Solo Home / ResourceVol **7.37 / 6.70 GB/s** (before 7.36 / 3.73); concurrent **7.36 / 6.77**, **13.54 GB/s** by equal-work makespan vs 7.51 before (+80%). Close but not symmetric. No stripe or test payload created. `.scratch/T437/disk.json` SHA-256 `998affb190222d6ffde9c8d2fa59f71dee8153756171eee5f87120dbc04f0a0a`.

**Deployed `stq225-dual`, T389, 262K configured, vision off.** Forward/reverse **51.81 / 50.92 tok/s**. Same ELF, flags, pack, bank, 17 prompts per direction and chunk plans, not a full-window fill. Historical 8K was 39.58; no new 8K run.

| Pair | Ready s | Warm tok/s | Short / 2K / 8K TTFT s | Refills | Warm reads GiB | Final PSS / peak cgroup GiB | Session s |
|---|---:|---:|---|---:|---:|---:|---:|
| T436 before | 41.51 | 40.08 | 3.05 / 29.78 / 30.57 | 25,991 | 161.85 | 63.29 / 76.74 | 288.13 |
| T437 after | 34.61 | **51.36** | 2.71 / 22.68 / 21.19 | 24,778 | 155.71 | 63.32 / 67.31 | 226.23 |

**+28.15% warm, −21.48% session, not a link-only effect.** Free VRAM at tier open rose 17,607→18,563 MiB. Both directions matched within each boot, but automatic primary/total GPU slots/RAM changed 13/32/140→16/34/140. The initial offline equality check rejected this comparison after successful shutdown. [Replay](../probes/bh_p150/move18.py) now checks both observed shapes explicitly (`python3 -IB probes/bh_p150/move18.py replay`); all 34 streams passed, no rerun. Overlapping load timers: peer bank 32.12→31.79 s, RAM tier 36.95→31.35 s. The faster ready time does not show a comparable USB4 loader speedup.

**Postflight 20:10 KST:** both exits 0, zero drops, 289 samples, 15.43 GiB minimum host available, 68.73/68.09°C peaks, zero swap/pressure/OOM or new faults, AER clear. Both cards parked and idle, 5090 compute free, daily inactive, ASR active. Permission retired. `.scratch/T437/long/complete.json` SHA-256 `85c5d2b700c9ad8a3eeb4901ecd78d9999a7461e7b2b78a5e31388f85703f3c8`; `closed.json` `19952867082ce268f92732a9e0f4e0651af6d7ad1875274d0e23734a1743c82c`.

**Read-only space check; nothing deleted.** [FIEMAP inventory](../probes/bh_p150/space437.py), cross-checked large directories with `btrfs filesystem du -s --raw`: T212 is **6.73 GiB exclusive** (6.724 plain, 0.004 encoded), **222.01 shared**. All other scratch excluding T437 totals 33.47 GiB exclusive, including required assets. Largest other entries: T197 reference 6.91, T429 4.16 (1.98 excluded capture, 1.98 accepted rows), T399 1.48, T373 mini 1.48, T407 1.20, T061 1.13 GiB. T050/T384/T400 each <0.002 GiB exclusive. These are logical extent lengths, not guaranteed physical savings or a deletion list; compression, metadata, hard links and shared extents matter.

With the 60 GiB floor, ResourceVol (105.51 GiB free) needs **88.96 GiB more** for a 134.47 GiB MX stripe. Scratch exclusives do not cover it. Home (279.05 GiB free) fits all 7,680 odd STQ IDs: 76,719,144,960 B from T430 v8 layout, 71.45 GiB raw or 71.454 GiB padded to 4 KiB per record, leaving ~207.60 GiB. Prefer testing STQ on Home if separately approved; bandwidth alone does not predict routed latency.
