# Phase 12 · Native MXFP4 on the 5090 and two P150a cards

**Deployed under [§0L](../ADVICE.md): `mxfp4-dual` and `mxfp4-stock`.** Dual MXFP4 achieved **17.24 vs 9.09 warm tok/s** and reduced warm disk reads by 52.9%. **T391 quality is deferred** for a fresh overnight pair. There is no accepted MXFP4 answer score. The five IQ1_M modes remain available through the [operator guide](p150-final.md). [Authorization §0K](../ADVICE.md).

## T409 · Selection before any full download

The public Hugging Face searches `DeepSeek-V4.1-Flash-1214` and `basalt` returned 683 and 641 entries respectively. I found no verified original-checkpoint Basalt pack at ≤420 GiB with all native MXFP4 routed tensors and IQ4_NL Engram. This is a search result, not a proof of absence. The `kqw8` native two-part pack was the same size; the `FahadAlAlawi` mirror had identical LFS digests to jesdga. The smaller `kataguru` QuantWise V2/V3 headers held only 132,067,647,232 / 133,913,640,960 bytes of experts and 202,758,032,400 bytes of Engram, inconsistent with the requested combination. Modified checkpoints and routed IQ/STQ quantizations are not this control.

Selected the [jesdga conversion](https://huggingface.co/jesdga/DeepSeek-V4.1-Flash-1214-Basalt/tree/1e350a449593b6c9b260ddd514fce81d7bfa714a) of DeepSeek's 1214 release. The converter metadata describes an E2M1 nibble rearrangement with the original E8M0 scales, not requantization. The converter and LFS hashes identify the upstream artifacts; they are not an independent bit comparison against all official tensors.

| Part | File bytes | Pinned upstream SHA-256 |
|---|---:|---|
| `DeepSeek-V4.1-Flash-1214-01.basalt` | 288,792,511,757 | `8e4eff92411240ae426dbc2a4712b610317f6a013017bd6c6290af20fef9ad5c` |
| `DeepSeek-V4.1-Flash-1214-02.basalt` | 221,954,725,700 | `4ec246e59ccaec4e13e7825b71a477fcd34aeac5be2af86850e11d5b912b82e9` |

[Range checks](../probes/bh_p150/screen12.py) validated v3 headers, cross-part index, sizes, alignment, section bounds, canonical table ID `55421a919b0093208d370a3c87ed36bb8e544f8cdcc198feaff9d1dd8bf75b6b`, layout and metadata digests. Pass **part 01** to T003 (`b9761d8d944888a0b8de5b568f7e4b24e1f1580d`). Its `src/core/model_file.cpp` opens and checks the sibling; `src/models/deepseek41/pack.cpp` opts into parts. `model.cpp` opens expert and dense descriptors separately. Part 01 contains v5 expert blobs and tokenizer. Part 02 supplies MXFP8 dense projections (46), BF16 head and embedding, F32 tensors, direct FP8 Engram (43, 768,022,850 × 264 bytes), and a dflash DSpark section (7,959,266,880 bytes). Vision is off.

T041 `--gpu-plan` ran on temporary, sparse **metadata-only** fixtures, not weights. The complete DSpark tensor directory needed 5,263,936 bytes; a shorter preliminary prefix omitted drafter cost, and that estimate was discarded. At 8,192 context, 2,304 MiB VRAM reserve, 8,192 MiB RAM reserve, FP8 KV and 59.50 GiB resident budget, T041 reported 11,791,252,504 B weights including the drafter and 680 GPU slots. A [diagnostic relink](../probes/bh_p150/plan12.py) first reproduced T041, then propagated `spec.resident_budget` into the dry-run `TierAsk` and printed its hidden split. Both agreed on total GPU/RAM slots. Private `.scratch/T409/plan.json` SHA-256 `c7e79fb518c2640192c15084c238ee6638379c0caff923be0b7b51b5fe788d16`; diagnostic `diag.log` `e3f5a3916436668c3dcd74bc2f375d1d76a6458d9b1167fcbd4237223a217009`.

- All 40 layers use type 39 for gate/up and down. `3 × 5120 × 2304 × 17 / 32` = **18,800,640 B** per expert; 752,025,600 B per all-layer slot, 288,777,830,400 B total.
- Planned **5 primary GPU + 12 copies**, **83 RAM** per layer. The budget alone caps RAM at 84, not necessarily available after host reserve, spare and file cache. These are planner results; verify the running engine separately.
- Even allocating the entire 32,607 MiB GPU to experts would fit only **45** slots per layer, below rank 55. All 3,000 IDs matched the T041 profile at ranks 55–129. This proves seed separation, not immunity to later dynamic-copy collisions. The peer must still exclude these ranks and verify actual occupancy. No new P150a weights requested.

## T410 · Storage and acquisition

The selected pair is **510,747,237,457 bytes** (475.67 GiB). It did not fit with the 60 GiB floor on either filesystem. Before retiring IQ2, the launcher stopped advertising its three modes, rejected their `--check` calls and passed all five IQ1_M preflights. `iq1-active.json` SHA-256 `44a8acd684db0bd6b0092dc99edc9106e988149e00b6caf8a061841ffeb1ef34` names only the retained modes. Older immutable build manifests remain provenance, not selectable modes.

The one-shot guard checked mount UUIDs, inactive service, both device locks, budget and download locks, T393 receipt, exact private directory inventory, UID, mode, inode, link count and file stamps. `fuser -I` had to see just the guard on the directory and file immediately before unlink. It removed only the verified IQ2 pack (inode 23097040) and the empty `~/p150-iq2/` directory. Home free space changed from 524,341,198,848 to 809,810,206,720 bytes; ResourceVol retained 456,440,516,608 bytes. Before/after comparison found no changes among 10,795 protected metadata records, including T050, T384/T400 sources and range ledgers, banks and five IQ1_M runtimes. Private `.scratch/T410/retirement.json` SHA-256 `7983b4d9365c409a8c7f8826f4d8dae8c518373467815c4a69197ac3d500339a`.

[Downloader](../probes/bh_p150/fetch12.py): pinned 128 MiB ranges to `~/p150-mxfp4/`, preallocation, per-range resume checks, exact `206 Content-Range`, metadata comparison, full-file SHA-256 readback before final naming, then a joint identity receipt. Both full SHA-256 readbacks passed. `.scratch/T410/receipt.json` SHA-256 `6fb00992b74a76027243a1ae41076b0c3d0f13070e7afca7e40f5c55160010b8`. Home retained 279 GiB free and ResourceVol 425 GiB.

## T413 · Independent post-publication check

[CPU-only unpacking](../probes/bh_p150/check12.py) checked the two part headers, stamps, receipt and readback logs without hashing the whole pack again. Eight experts across layers 0, 19, 20 and 39 (T384 IDs 238/222/135/361, T400 IDs 322/215/89/235) matched official FP4 sources **exactly** in gate, up and down. Across 24 full matrices: **283,115,520 E2M1 codes and 8,847,360 E8M0 scales**, no mismatches. This validates samples from both halves, not every expert. `.scratch/T413/result.json` SHA-256 `5883ec8379a74c38850e6934b5a83b9a493579aa4d26d5aaf85e3c5de9db770b`.

## T411 · Actual placement and dual parity

[Build](../probes/bh_p150/build12.py) reproduced the T407 dual control byte-for-byte and adapted the model, placement and occupancy guards. Stock remains T041 `303f6aba860d258598dd2326c1c3eb796aa7bdd007a2be461c2785a58ba61422`. Dual `3972120b7c0574155d45370bda1e29277a3748e00b45cdbdf3b7f6ed4ad315d9` reuses the entire T400 bank unchanged, with concurrent writers, serial selection, duplicate-first eviction and the per-chunk prefill cutoff. No new expert download or bank conversion.

**59.50 GiB is a requested ceiling, not a reservation.** The first start rejected the speculative 78-home minimum before any dispatch and parked both cards. A [stock startup-only check](../probes/bh_p150/geometry12.py) measured 74 RAM homes with a 22.2 GiB engine floor. The revised dual guard allows 66–84 with the same overlap checks. The successful unforced dual audit measured 72 with a 22.3 GiB floor. Both had 5 primary GPU and 12 copy slots. For T412 use the same `--resident-budget-gib 59.50 --diag-tier-ram 72` for both native arms, fixing this source of variation **before** comparison. The override changes automatic file-cache headroom; it does not raise the resident budget. At 72 homes, the 73 slots including spare occupy 51.13 GiB, not 59.50. Monitor the separate host and cgroup limits.

[Guarded run](../probes/bh_p150/matched12.py), [replay](../probes/bh_p150/table12.py). Both pack descriptors required. Across all 40 layers: 5 primary, 72 RAM (ranks 5–54 and 130–151), 75 card (55–129), 232 file. A owns even, B odd. **680 GPU slots, 3,000 card homes, zero conflicts** at startup and step 606. 80/80 full boundary images, 4,800 hardware `NOC_READ` words and 88 sampled weighted reduction checks (64,260 masks, 1,525,760 bit-exact floats) passed, including mixed decode and prefill and the 2,288-token bypass. This checks routing and summation, not equality to native MXFP4 weights after GSQ BFP4 conversion. Five streams passed, zero drops, exit 0 and both parked. Peak cgroup 76.44 GiB, no swap, maximum temperatures 69.89/67.71°C. `.scratch/T411/audit/complete.json` SHA-256 `57499dbb119e705b3364b7738043d47a0f18df205cb92ed1806d5a50992e5180`.

## T412 · Matched speed

Two starts of the experiment were excluded in full. First, the server-log guard failed to expect the explicit RAM flag; the corrected parser verified those logs. Next, at 2,304 MiB VRAM reserve the third launch had **4** primary rather than 5 although total slots stayed 17. It stopped before requests and both parked. No mixing of pairs across cohorts.

The accepted comparison uses **2,496 MiB VRAM reserve** to move off this boundary. The second parity audit measured **4 primary + 12 copies, 72 RAM**. All 40 dual maps had 75 card and 233 file experts (stock: 308 file). Zero conflicts at 640 GPU slots versus 3,000 P150a experts at startup and step 611; 80 full images, 4,800 NOC words, 81 checks, 64,008 masks, 1,310,720 exact floats, clean park. `.scratch/T412/fixed/complete.json` SHA-256 `2797f23281f5b52cecc4415805aecc28417fcae71978e8e077eb2d1d981eafc2`. Both benchmark arms additionally cap VRAM slots at the observed 16 (`--diag-tier-vram 16`). Same T389 protocol, DSpark, FP8 KV, direct Engram, 8,192 context, 59.50 GiB requested, one user. Stock/dual forward, dual/stock reverse. All 68 requests passed. Stock opened neither card; both dual runs opened the requested pair and parked. Zero dropped routes, swap or cgroup limit events. Minimum host available 20.39 GiB; max A/B temperature 70.14/67.97°C.

| Metric | MXFP4 stock | MXFP4 dual | IQ1_M speed2¹ | IQ2 dual¹ |
|---|---:|---:|---:|---:|
| Ready s | 14.96 | 37.85 | 112.24 | 101.62 |
| Warm tok/s | 9.09 | **17.24** | 100.31 | 63.25 |
| Short / 2k / 8k TTFT s | 8.74 / 63.66 / 41.67 | 5.76 / 44.30 / 40.12 | 0.62 / 7.35 / 15.36 | 1.31 / 14.33 / 15.55 |
| RAM refills | 177,406.5 | 82,939 | 3,955 | 19,906 |
| Request reads GiB | 4,142.45 | 2,198.65 | 99.24 | 342.26 |
| Warm reads GiB | 2,093.72 | 986.06 | 13.29 | 107.39 |
| Final tree PSS GiB | 57.69 | 57.87 | 63.56 | 64.32 |
| Cohort cgroup peak GiB | 78.34 | 78.34 | 79.47 | 78.65 |
| Decode A / B % | — | 13.62 / 14.08 | 14.01 / 14.35 | 13.80 / 14.26 |
| Full 17-request session s | 788.15 | 499.89 | 203.18 | 240.23 |

¹ Historical [T402](p150-phase9.md), not rematched, using the old loader. T407 later measured Ready 44.88/36.07 s for speed2/iq2-dual in smoke tests. Peak is for the whole four-start unit, not a per-arm estimate. Reads are Linux engine `read_bytes` deltas, not physical drive telemetry. Warm pools the two 1,536-token generations on each start. Native stock 9.27/8.92 vs dual 17.19/17.29 tok/s. Dual covered 27.71% of decode and 26.53% of eligible prefill assignments. Despite 22.90 s extra startup, total session time fell 36.6%. This is a large relative speedup, **not** a competitive absolute speed or RAM saving versus native stock. The 8k TTFT ranges overlap. `.scratch/T412/speed/complete.json` SHA-256 `3be490ffe6c46ae2ea730ad7670fee5af045b8af697081969f3352cce2ee8230`.

## T412 · Operator deployment (§0L)

Run from the lab directory, one mode at a time:

```sh
scripts/serve_p150.sh --mode mxfp4-dual --check
scripts/serve_p150.sh --mode mxfp4-dual
# After stopping dual with Ctrl-C and waiting for both cards to park:
scripts/serve_p150.sh --mode mxfp4-stock --check
scripts/serve_p150.sh --mode mxfp4-stock
```

The [installer](../scripts/install_p150.py) `--add-native` published both verified runtime trees under `~/ResourceVol/p150-serving/v1/`. `native-active.json` SHA-256 `6d7fe5e8ee801f502d991e80a09f934d269ba27a31441a7f844ac6045241d600` pins the two engines, T410 receipt, T411 and T412 parity, shape `(4,16,72)`, accepted T412 speed and `quality: deferred`. Only receipt metadata was copied for the weights. The [launcher](../scripts/p150_service.py) checks both files in `~/p150-mxfp4/` against `native-pack.json`, including home filesystem UUID, stamps and live descriptors. Dual reuses `v1/T400/dual_hot/`; stock selects no P150a. Both source banks and both pack files retained their original identities. No IQ1_M mode changed.

All seven preflights and nine offline tests passed. [Launcher smoke](../probes/bh_p150/smoke12.py) on loopback port 18948: stock Ready 16.06 s, no P150a opens or FDs; dual Ready 35.68 s, only A (`…4050`, node 1) and B (`…413D`, node 0). Both returned authenticated HTTP 200 `19`, zero drops, SIGTERM exit 0 and ephemeral key removal. Dual parked both cards. No new AER or kernel fault, both idle, daily unit inactive, ASR still active. No automatic server start. See [operator guide](p150-final.md) for credentials and shutdown.

## T412 · Quality deferred until overnight

For both T391 arms the [transport](../probes/bh_p150/transport12.py) extends only the wall deadline and matching elapsed-time check to 600 s (2,560 tokens at 8 tok/s exceeds 300 s). Same prompts, caps, payloads, 150 s idle limit and sandbox. On Dec 27 18:50–20:55 KST the stock arm completed 48 streams and exited 0. No P150a descriptors were seen in sampled engine checks. However the independent system-wide inotify witness recorded A/B/A/B/A/B/A opens during the run. It does not identify the process. The guard stopped before the dual launch. No grading or use of these answers for comparison or deployment. Both devices subsequently idle, preflight passed, no kernel faults seen. Trace SHA-256 `1eb57217e516fe7b6d8f94f12450ab7198cf577663657b119145692438d9d8a3` (`.scratch/T412/open-witness/trace.log`). Operator-reported `tt-smi` is a plausible source; opener identity and any impact on answers are unknown. On operator pause, the fresh retry stopped during its first stock request (M04); supervisor closed the server with exit 0, zero device opens. No retry results. Resume with a new empty output location and a full stock/dual quality pair under exclusive access.
