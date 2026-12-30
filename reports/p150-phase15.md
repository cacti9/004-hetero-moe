# Phase 15 · hybrid2 (T419–T423)

> **Retired by operator decision, 2026-12-29 (T443).** The launcher rejects `hybrid2`. Its runtime, activation and bank receipts, and dedicated `v1/mxfp4_hot/` bank were removed. Commands and results below are historical. The nine remaining modes do not depend on this bank.
>
> Offline cleanup removed 55.731370 GiB of deployment files and 0.650077 GiB of scratch builds (logical size). After Btrfs sync, ResourceVol gained **55.924721 GiB** (60,048,711,680 bytes), reaching 161.032387 GiB free; Home remained at 276.341904 GiB free. Source, historical logs and benchmark receipts were retained. Receipt `.scratch/T443/done.json` SHA-256 `1ac480877f7be964f417230ce028e0ba1992d11eb1532db0a057607c24456171`.

**Mixed expert formats work, but the projected 85–95 tok/s and 65–75% four-bit decode share did not materialize at 8K.** This is a separate option, not a replacement for `speed2` or native MXFP4. Neither route counts nor reduction parity measure answer quality.

## Design

Option A: [build](../probes/bh_p150/build15.py) a private runtime, no download, repack or extra weight file. Use IQ1_M's trunk, Engram, DSpark, vision and scalar layer layouts. The stock per-expert route isn't a drop-in solution: a single storage layout cannot describe two different file offsets and record widths for these packs. Instead [separate storage from dispatch](../probes/bh_p150/homes15.py). Each of 40 layers has these **initial** homes, indexed by zero-based hot-profile rank, not expert ID:

| Rank | Home | Format |
|---|---|---|
| 0–11 | 5090 fixed arena, read directly from T410 part 01 | MXFP4 (39/39) |
| 12–16, 92–296 | 210 RAM homes | IQ1_M pack's original types |
| 17–91 | P150a A on even layers, B on odd, T417 `mxfp4_hot` | GSQ BFP4 |
| 297–383 | 87 cold file homes | IQ1_M pack |

The 20 dynamic GPU slots per layer are IQ copies, not extra homes. Refills change IQ residency. Neither the fixed arena nor P150a IDs can be promotion targets. Chunks above 2,048 tokens bypass P150a (including the 2,288-row dev crossover); don't infer prefill precision from decode. `kMaxChunk=8192`, 59.50 GiB requested budget, 1,792 MiB VRAM reserve, 12 primary + 20 copies at both contexts. Expert payloads: 9,024,307,200 B fixed GPU + 5,983,027,200 B dynamic GPU + 62,821,785,600 B RAM (excluding staging). The 262,144-token setting is not a full-window fill test.

[Decode](../probes/bh_p150/decode15.py) groups by native type pair for both singleton and speculative windows. [Prompt MMQ](../probes/bh_p150/prompt15.py) separates direct MX pointers from the original IQ batches; scalar-only read-ahead and decode fast paths are bypassed. Type-39 primaries must be resident; they are never fetched from the IQ file. CPU checks covered 15,360 IDs, 600 prompt and 600 decode mock cases. This changes more than weight precision: GPU coverage, RAM homes, cold reads and batching all change too.

## Live qualification

[Supervisor](../probes/bh_p150/matched15.py) and [replay](../probes/bh_p150/table15.py), `.scratch/T420/{audit8,audit,speed,long}`. Each audit read all 480 native GPU records back byte-for-byte and verified 80 P150a boundary images and 4,800 NOC_READ words. Initial and final occupancy checks: 1,280 GPU slots populated, 3,000 card IDs, zero conflicts. Both contexts had exact isolated vs mixed GPU rows for one mixed singleton (L1) and one mixed three-token window (L0); MMQ logs covered both formats on all 40 layers. GPU replay uses the same kernel independently per route, not a scalar reference. `BH_VERIFY` sampled L0/19/20/39 weighted reductions against host merge: 88 checks / 1,623,040 floats at 8K and 83 / 1,500,160 at 262K, bit-exact. This does not establish full-model logit parity.

## T389 timings

[Comparison](../probes/bh_p150/compare15.py) uses two fresh starts per setting, forward/reverse, 17 requests each, vision off. Warm pools S1/S2 decode time, short averages the two per-start medians; refills and engine read deltas are per-start means, not NVMe telemetry. Historical controls use the same workload, not contemporaneous A/B. T402 used the old loader (112.24 s ready; the later T407 loader check measured 44.88 s). T418 was not deployed; T416 remains the native control.

| Mode / context | Warm tok/s | Short / 2K / 8K TTFT s | Refills | Warm reads GiB | Final PSS GiB | Ready s |
|---|---:|---|---:|---:|---:|---:|
| T402 speed2 8K | 100.31 | 0.62 / 7.35 / 15.36 | 3,955 | 13.29 | 63.56 | 112.24 |
| T416 native 8K | 18.97 | 5.40 / 29.04 / 38.39 | 72,476.5 | 877.69 | 64.92 | 36.35 |
| T416 native 262K | 18.81 | 5.40 / 27.82 / 37.69 | 73,165 | 875.78 | 64.95 | 37.05 |
| T418 native 8K | 18.32 | 5.43 / 29.27 / 38.98 | 78,021.5 | 931.46 | 64.91 | 36.63 |
| T418 native 262K | 18.28 | 5.39 / 27.73 / 37.75 | 76,487 | 913.71 | 64.94 | 37.09 |
| T420 hybrid2 8K | 69.31 | 0.85 / 10.92 / 16.45 | 9,305 | 40.75 | 62.74 | 40.95 |
| T420 hybrid2 262K | 68.84 | 0.83 / 10.63 / 16.41 | 9,236.5 | 40.11 | 62.73 | 41.08 |

At 8K, 232,468 of 2,337,600 logical decode pairs used native GPU MX (9.94%) and 892,567 used BFP4 (38.18%): **48.13% combined**. At 262K: 238,433 + 910,784 of 2,362,320 (10.09% + 38.55%, **48.65% combined**). The rest used the IQ pack. These are unweighted routed pairs across the entire decode workload, not unique tokens, gate mass or an accuracy metric. BFP4 isn't lossless MXFP4. The smaller IQ cache and fixed primaries coincide with over twice as many refills as speed2. Hybrid is ~31% slower than speed2, but 3.65× the deployed native warm rate at 8K. Individual rates: 70.55/68.11 and 67.41/70.33. Peak cgroup 79.93 GiB, minimum live host available 18.34 GiB; no service swap, OOM, drops or faults. Ready VRAM free 6,364 / 6,344 MiB (vision off). All runs parked cleanly.

## Release

[Additive installer](../probes/bh_p150/release15.py) installed a ~120 MiB runtime and pinned receipts. All eight mode preflights and 12 offline tests passed. `scripts/serve_p150.sh --mode hybrid2 --max-context 262144 --vision dynamic` (or omit context for 8K). Both authenticated text smokes returned HTTP 200 `19`, alias `deepseek-v4.1-flash-1214-hybrid-mxfp4-iq1_m`, Ready 41.27 s, A+B only, zero drops, clean SIGTERM/park. No image request tested. Daily service inactive, ASR active. No defaults changed.

SHA-256, private evidence in `.scratch/T420/`:

- ELF `a5a40a7b59a5e3412c60fb0e1889091228d97476c604681c195902ad9b952856`
- audit8 `6877ba49cb34293b0ea81116570706f93bdef0cc21072efbc7671bf1c884c19b`
- audit `4ded8b8199035dc769091b9fdecd9f252b435eb3e52b3f7719c5a0d25baff677`
- speed `8d51c9494d3472ab219a426acf31d586bc94d657512962f9eb869a3f4b859735`
- long `274ad090e6b35e903f88039f4cbcaf753bf3faff153ca983e4fe0c15b7fa93bc`
- `v1/hybrid-active.json` `b294503e92e16176fc1960af239b8223115ea8e15d445d2b1c7a9cc6d65df802`
