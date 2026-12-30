# Phase 14 · MXFP4-aligned dual bank

> **Removed 2026-12-29 (T443).** The operator retired [hybrid2](p150-phase15.md), the only deployed user of `v1/mxfp4_hot/` (ranks 17–91). That bank is gone. Native MXFP4 still uses [Phase 13](p150-phase13.md) and `v1/T400/dual_hot/` (ranks 55–129).

The aligned bank passed parity and increased P150a decode share by ten percentage points, but warm decode slowed in all four matched directions. No answer-quality claim.

## T417 — local build

The Phase 13 launcher caps **total** GPU slots at 16 per layer. Both observed placements used 16, either 4 permanent + 12 copies or 16 copies. Ranks are **zero-based**. Keep 0–15 for initial GPU placement and leave rank 16 in RAM. Move the P150a interval from 55–129 to **17–91**, 75 experts × 40 layers, even layers on A, odd on B. For `p` permanent homes the 82 RAM homes are `p..16` and `92..156+p`. Physical slots alone cannot ensure disjointness after promotion: the loader skips all owned IDs, placement rejects owned copies, lookup rejects leaked IDs and the occupancy checks verify the inverse map after prompt loans. Offline tests covered all 40 permutations and every permitted `p` (0–8) and total slot count (6–16, greater than `p`).

`probes/bh_p150/bank14.py` and `pack14.cpp` read T410 part 01 locally using the verified type-39 layout. Reorder each block's low/high halves into adjacent E2M1 codes and restore its E8M0 scale plane; use the original T385 GSQ BFP4 strip converter. The bank stays in full-width strip order for the established loader's 4×576 quarter layout. No downloads. Sixteen trial records and a full 3,000-record build passed. All **1,480** overlapping records (29,461,708,800 bytes, ranks 55–91) matched T400 byte-for-byte. No changes to the T400 bank, T384/T400 sources or native pack. CPU-only build: four threads, idle I/O priority, 2 GiB cgroup limit, 334 s. ResourceVol retained 369 GiB free.

Two readbacks, staged under `.scratch/T417/mxfp4_hot/`:

- `bank.bin` 59,719,680,000 bytes, SHA-256 `27ed4c8d24ec942298f0c2ca2a4b29125a67709b5896b4d288e0145b041a359d`
- `ids.bin` 12,000 bytes, SHA-256 `309120e821c3961117fefbaa74b804380471ade904cf4d8977c552393a7a69a4`
- `T417/manifest.json` `7594ad6d6b5c96495c7ee7857bd3481195287fee2691c9f2558489dc6047b10a`
- `T418/bank.json` `231a1c5c56decbad57e40a917ec3c2dbe9f478f275049cd535833ab2a88062f0`

## T418 — qualification and decision

`build14.py` reproduced T416 exactly before changing the two placement units and peer directory check. An initial private draft still required the T400 suffix and was discarded before any live run. The aligned candidate SHA-256 is `974c552b88f52cfdc24bb9f37d17b2984e9a036229fe86a616bc9fed00da8006`. Historical audit and T389 replay remain byte-identical. `matched14.py --check`, `release14.py check`, `smoke14.py --check` and 11 offline tests passed. The aligned guard rejects old rank logs. No changes to the active launcher or bank selection.

Window `acf164e2-74ee-4212-bd41-4740d114a650`. 262K audit: 80 boundary images, 4,800 hardware words, 98 exact reductions (416,262 mask entries and 1,909,760 output floats); both sides of the 2048+240 split and 320 tiled calls covering L8/L16 passed. Zero conflicts in four occupancy checks; no drops, cutoff, hardware faults, cgroup swap or memory events. The first offline replay compared the permit to the previous candidate; fixed the validator to bind the current protocol, rechecked T416 and replayed the unchanged T418 receipt.

Two T389 starts per context in forward/reverse order, compared to the corresponding T416 runs, not contemporaneous ABBA. Same placement at each setting, 82 RAM homes per layer, 16 GPU slots, 4 primary at 8K and 0 at 262K. Harmonic warm rates, other metrics arithmetic means or combined shares.

| Metric | T416 8K | T418 8K | T416 262K | T418 262K |
|---|---:|---:|---:|---:|
| Warm tok/s | 18.97 | 18.32 | 18.81 | 18.28 |
| Short / 2K / 8K TTFT s | 5.40 / 29.04 / 38.39 | 5.43 / 29.27 / 38.98 | 5.40 / 27.82 / 37.69 | 5.39 / 27.73 / 37.75 |
| Card decode share % | 27.76 | 37.80 | 27.54 | 37.66 |
| Refills | 72,476.5 | 78,021.5 | 73,165 | 76,487 |
| Warm logical reads GiB | 877.69 | 931.46 | 875.78 | 913.71 |
| Final PSS GiB | 64.92 | 64.91 | 64.95 | 64.94 |
| Ready / total s | 36.35 / 449.20 | 36.63 / 461.61 | 37.05 / 450.09 | 37.09 / 459.01 |

At 8K the initial resident union still covers ranks 0–160. The change moves some hot ranks away from the dynamic GPU candidate pool. The forward run reported less VRAM use among remaining tier lookups (43.7% → 38.0%); CPU-pool batch time barely moved (116.94 → 116.08 s). File refills increased in both directions. Generated trajectories can also change, so these counters do not isolate the cause. T418 peak cgroup 77.26/80.23 GiB, minimum available 15.55/15.72 GiB. Both cards parked after every run. No mode switch or candidate launcher smoke per decision `4ab9aa06-8f49-4a8a-88c9-36e17ee90741`. Directory rename preserved both sealed bank file identities. Active native and IQ1_M banks untouched.

Replay: `python3 -IB probes/bh_p150/matched14.py audit replay` (also `speed` and `long`). `.scratch/T418/{audit,speed,long}/complete.json` SHA-256:

- `f86a8de2b0e08a9e216b283a156cfcd2631bcf019eae7e1b1e3d0b53088c0f26`
- `dee48ef8c665f50277a5682bd62b662d3ccd5ea26c3f4b22f3618a0d0cdbd958`
- `979cd0dfaed38a006b926624d5276d5b75476f8e639ab6485e6ccb938934ed99`
