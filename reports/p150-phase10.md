# Phase 10 · Fast startup deployed in Phase 10b

**Current state:** The [operator launcher](p150-final.md) now uses one pipelined writer per selected card. `speed2` reached Ready in **44.88 s** versus 112.50 s on the Phase 9 launcher. Default adaptive DSpark is unchanged. See the Phase 10b deployment record below.

**Original Phase 10 decision (superseded for the loader only):** The private loader saved 33–45 seconds, with exact sampled memory images and weighted reductions. However, only **3/24** paired greedy responses matched token for token. Even an unchanged Phase 9 `speed2` repeat matched **0/6**. This blocks the [§0H](../ADVICE.md) deployment gate; it does not show that the loader caused the differences. Neither speculative change won. No new weights, on-disk bank, 48-task rerun or serving defaults. Scope: M36, T404–406.

## 10A · Measure before changing the loader

[Profile](../probes/bh_p150/profile10.py) on A (`…4050`), MMIO only, 32 existing T384 experts (637,009,920 B). One legacy pass measured **194.0 ms** for reads and hints, **23.6 ms** for quarter preparation outside slot writes, **660.0 ms** in `write_expert_slot` including 5T3S packing. A separate CPU redirection measured 29.5 ms inside the slot routine, 47.8 ms including quarters; that is not an extra cost to add. In the matched full `speed2` baseline the corresponding times were **17.70 / 1.92 / 61.95 s**. The actual legacy path already configures the eight BAR4 windows once, copies tiles to mapped addresses and fences per quarter. It does not reprogram a TLB per tile.

| WC transfer on A | GB/s, first / reverse pass |
|---|---:|
| 27,648 B chunks, fence each | 0.9683 / 0.9682 |
| Contiguous `memcpy` | 0.9704 / 0.9705 |
| Contiguous AVX2 non-temporal | 0.9705 / 0.9703 |
| Contiguous AVX-512 non-temporal | 0.9703 / 0.9705 |

The legacy slot rate was 0.9652 GB/s. Each transfer method included independent KMD NoC word checks on eight channels. No useful non-temporal advantage. At 0.9705 GB/s, **serialized** 59.72 GB writes alone take ~61.5 s. The 35–55 s dual goal was out of reach on this measured path, not a universal PCIe bound. `.scratch/T404/profile.log` SHA-256 `43d577cec396bb2dcaf697ec95592bc577c7b8cd7211c2b507136c61aaaed807`.

### Private candidate

[Out-of-tree build](../probes/bh_p150/build10.py) reproduced each Phase 9 executable digest before substitution. [Pipeline](../probes/bh_p150/loader10.inc): start after serial resolution, device initialization and ID indexing; overlap the model's host/GPU load. Four direct readers prepare [channel images](../probes/bh_p150/fill10.inc) for the next stripe while one writer transfers the current stripe, including across the even/odd card boundary. Use 15 experts per stripe rather than a full layer because WC was already saturated; two buffers total ~570 MiB plus per-worker scratch. Eight contiguous copies per stripe, no concurrent BAR4 writers, no duplicate bank. `ExpertTier::attach` joins and propagates load errors before use; peer submission checks again, and shutdown waits for pending loads. `speed2.fast` spent 63.71 s writing and only 0.46 s waiting for stripes. Single-card Ready reached the 30–40 s target.

**Audit:** five `speed2` dev streams with `BH_VERIFY`. On every layer both the first and last expert were reconstructed independently by the old `write_quarters` / `write_expert_slot` with stores redirected to host slices. All **80 × 19,906,560 B** compared equal across all eight channels. Additionally 4,800 independent KMD `NOC_READ` words matched at the beginning, middle and end of every stripe/channel transfer. Not a full physical readback. At layers 0, 19, 20 and 39, **92** reduction samples covered 64,452 masks and 1,689,600 output floats bit-exact against host merge, including mixed decode, eligible prefill and a 2,288-token fallback. Both cards parked. `.scratch/T404/audit/complete.json` SHA-256 `6024991b524e282e401dd43677efb6e3440b0ea1b5c5b9c959ce0c5270eedacb`.

## 10B · DSpark windows

[Source audit](../probes/bh_p150/rounds10.md) and [diagnostic patch](../probes/bh_p150/rounds10.patch) cover the initial solo token and the subsequent continuous slot, even with `--max-running 1`. The startup message is **the neural cap** (`min(max_window(), 5+1)`), not the model cap. Default suffix match length 3 enables `kMaxT=8`; both packs actually saw `most=8` and width 8. The peer already uses its shared prefill kernel for decode T>6, while counting those pairs as logical decode. Only 4/451 and 7/452 rounds reached T≥7; no native-wide kernel change was justified.

Diagnostic starts used the fast loader, with identical counters for each comparison. Histograms are actual slot rounds after the first emitted token on `S0,S1,S2`. Each row reconciles to 1,213 slot tokens plus three initial tokens. `5/5` excludes lookup overrides and suffix-extended offers: five offered, all five actually verified, no grammar mutation. `Pruned` is the policy's pre-lookup recommendation below six when exactly five offered. `Suffix` counts selected lookup windows; `extended` counts seven-draft offers that already include a lookup tail (`propose_after`), not seven neural drafts. These events need not be disjoint. See [replay](../probes/bh_p150/table10.py).

| Pack / policy | T=1,2,3,4,5,6,7,8 | Pruned | 5/5 | Suffix / extended | Warm accepted drafts/round | Warm tok/s |
|---|---|---:|---:|---:|---:|---:|
| IQ1_M adaptive | 8,172,145,67,26,29,0,4 | 27/55 | 20/28 | 3 / 5 | 1.80 | **86.17** |
| IQ1_M `--spec 8 --suffix-draft 4` | 3,173,203,59,13,20,1,1 | 17/32 | 12/15 | 3 / 6 | 1.64 | 84.52 |
| IQ1_M full DSpark | 3,0,2,1,0,332,0,2 | overridden | 92/327 | 5 / 5 | 2.56 | 72.72 |
| IQ2 adaptive | 13,156,113,89,28,46,2,5 | 36/77 | 33/41 | 6 / 7 | 1.84 | **54.26** |
| IQ2 full DSpark | 3,0,1,0,1,325,0,3 | overridden | 97/321 | 5 / 4 | 2.71 | 49.79 |

- **A:** Raising the cap to eight would be a no-op. Explicit eight with a stricter lookup threshold did not help. The first suffix run parked cleanly but its receipt was rejected: the placement-log parser did not expect the extra inline flags. Excluded it and required the exact extra fields on the fresh `fixed.suffix4` start.
- **B:** `drafts_ahead` normally grows from the last width, then `DraftPolicy` can shrink the offer. The private one-slot intervention requested five and took up to five when not overridden by lookup or limited by context. It improved accepted drafts per round but **lost 15.6% / 8.2% throughput** on IQ1_M / IQ2. Full-block acceptance was high only on the blocks selected by the adaptive policy; forcing full windows reduced it to 28.1% / 30.2%. None of A or B matched all four Phase 9 code/math streams. Logging itself can perturb timing, so these comparisons are directional, not uninstrumented speed estimates.
- **C:** Skipped. The unconditional full-block experiment missed 35%. In addition, `session_decode.cpp` clamps to one five-row `DsparkDraft`, a single `last_drawn_` and verifier features. A second neural step would need a new anchor/feature handoff and changes to the captured drafter state, not just a window setting. No graph surgery.

## 10C · Short matched gate

[Workload](../probes/bh_p150/short10.py) digest `035965b1ced08199a3c6e77895f77a3d3e0e9923ae1e1ff02e0f686da099389a`. Same T389 prompts S0/S1/S2, T391 math M00, T389 L2/L8; caps 192/512/512/128/96/96. Greedy temperature 0, no thinking, unchanged seeds, one fresh resident at a time. Order by mode: `speed2` old→fast, `ram2` fast→old, `iq2-dual` old→fast, `speed` fast→old. One start per cell; `speed2` has one additional unchanged baseline control. No C++ diagnostics in these pairs. [Harness](../probes/bh_p150/run10.py) uses copies of the runtime with the same small Python protocol tap on both sides. The executable hashes are exactly the Phase 9 pins or private fast pins. The tap records **integer `T` and `BT 0` IDs** before text conversion. Replay validates native counts, ordering, request bodies, client hashes, tier, exposure, resource events and clean exit.

Warm pools the two 512-token coding streams over engine decode time, not Phase 9's two 1,536-token streams. **Do not compare these rates directly to 100.31 tok/s.** Accepted = reported accepted drafts per decode window; emitted = tokens including bonuses after the first solo token per request, per window. TTFT here is the short S0 warm-up and the individual 2k/8k reviews, in seconds. Ready includes load and readiness checks. A single pair is not a regression confidence interval.

| Mode | Ready s old → fast | Warm tok/s old → fast | Accepted / emitted old → fast | TTFT short / 2k / 8k old → fast | Exact |
|---|---:|---:|---|---|---:|
| speed2 | 112.71 → **67.68** | 83.35 → 85.47 | 1.69 / 2.68 → 1.70 / 2.70 | 1.60 / 6.95 / 15.24 → 1.61 / 6.97 / 15.16 | 2/6 |
| ram2 | 110.47 → **67.66** | 80.28 → 79.10 | 1.56 / 2.56 → 1.54 / 2.54 | 2.14 / 7.95 / 16.28 → 2.12 / 7.90 / 16.38 | 1/6 |
| iq2-dual | 99.99 → **65.99** | 54.20 → 53.09 | 1.79 / 2.78 → 1.66 / 2.66 | 2.57 / 14.29 / 15.45 → 2.54 / 14.25 / 15.27 | 0/6 |
| speed | 70.02 → **37.43** | 65.11 → 63.67 | 1.27 / 2.26 → 1.28 / 2.27 | 2.49 / 9.36 / 14.77 → 2.64 / 11.39 / 15.03 | 0/6 |

First unequal native token index (zero-based; `=` means identical length and every ID):

| Compared to first Phase 9 start | S0 | S1 | S2 | M00 | L2 | L8 |
|---|---:|---:|---:|---:|---:|---:|
| speed2 fast | = | 16 | 59 | 0 | = | 38 |
| speed2 **same Phase 9 ELF again** | 190 | 129 | 59 | 0 | 26 | 12 |
| ram2 fast | 130 | 298 | 57 | 64 | 26 | = |
| iq2-dual fast | 74 | 121 | 27 | 49 | 50 | 6 |
| speed fast | 129 | 62 | 61 | 64 | 26 | 40 |

The unchanged repeat reached Ready in 112.66 s and 86.41 tok/s. Even its M00 initial token differed, before that response's speculative rounds. Adaptive timing, moving GPU copies and mixed execution may affect the served trajectory, but this comparison cannot localize the cause. Exact sampled GDDR6 layout and host merges do **not** establish deterministic end-to-end logits. No relaxed prefix criterion, answer rescoring, or retries to select agreeing samples. **No candidate qualified for deployment.**

### Evidence and operating state

`python3 -IB probes/bh_p150/table10.py` replays the accepted starts offline. `.scratch/T406/table.log` SHA-256 `f1c537e65501ed0ad0a731313808a9c586f686744ffc9fb44b678f46e242f53f` lists every accepted `complete.json` digest, native protocol digest, timings and resource samples. The failed suffix parser attempt has no completion receipt. Private captures include generated material; do not publish them. The diagnostic and fast binaries remain outside `~/ResourceVol/p150-serving/v1/`. All four deployed ELF hashes were rechecked against Phase 9. ASR active, no 4060 Ti work or persistent server, post-run `speed2 --check` passed. This was the end of M36.

## Phase 10b · Concurrent BAR4 audit and six-mode deployment (M37 / T407)

[§0I](../ADVICE.md) replaced the greedy reproducibility requirement **only for loader deployment** with deterministic checks on the weight image and weighted reductions, plus hardware health. The earlier end-to-end variability still applies. No DSpark policy or CLI changes, model downloads, answer tests or long throughput reruns.

### One bounded dual-writer test

The [private build](../probes/bh_p150/build10b.py) reproduced each prior control ELF and the T404 `speed` pin. For dual modes the two writers own separate cards, two stripe buffers each, and disjoint immutable queues of 100 stripes each. They share a read-only direct-I/O file via positional reads. Both finish before attach or dispatch. T404's channel packing and registered bank coordinates are unchanged.

One [full `speed2` audit](../probes/bh_p150/audit10b.py) reached Ready at **44.488 s**, beating the serialized 67.677 s by **23.189 s**, above the 5 s threshold. A and B spent 31.092 and 31.491 s in writes (31.561 and 31.951 s total per writer). `BH global write_s=62.582` is the **sum** across writers, not elapsed time. The entire 59,719,680,000-byte bank completed in **32.036 s** wall time (~1.86 GB/s combined). Resource peak 75.5 GiB, swap zero.

- Both boundary experts on each of 40 layers matched legacy CPU byte images on all eight channels: **80/80**. Each of 1,600 channel transfers passed beginning/middle/end independent KMD `NOC_READ` checks: **4,800/4,800** words. This samples physical memory; it is not a full hardware dump.
- Five requests passed with zero dropped routes. At L0/19/20/39, **92** `BH_VERIFY` checks covered **64,446** route mask entries and **1,684,480** bit-exact floats, including mixed prefill/decode and long-chunk fallback. Both cards parked, zero AER, no new kernel faults.
- Receipt `.scratch/T407/audit/complete.json` SHA-256 `fcef84287310c2fccc4a38e749fb9f88c685717783514d04a70207c45fd09614`. A post-run replay initially compared Python tuples with JSON lists. Normalizing the writer records to lists restored exact replay on the original sealed receipt; **no second hardware audit**.

### Deployment and launcher checks

`python3 -IB scripts/install_p150.py --fast-upgrade` staged and verified six new engines and recovery copies under both device locks. Each ELF was replaced by rename; a single atomic `fast-pins.json` publication after all six hashes passed makes the set visible to the launcher. Uncommitted peers cannot launch. Exceptions before publication restore the previous files; an interrupted uncommitted migration can resume from known old/new pins. Manifest SHA-256 `92a5b2c1725487d0a9daa9f2c8b703a1a2f4fbd901f7a68e123859caf0e7faad`. `iq2-stock`, both packs, both banks, the venv and prior payload manifests were not replaced.

| Mode | Earlier launcher Ready s | T407 Ready s | Bank wall s | Deployed ELF SHA-256 |
|---|---:|---:|---:|---|
| speed | 69.27 | 39.27 | 35.39 | `54a3f1a5f2d3dcd14897c7ee4030803304cbdf7983aae8d2e0e8dde231287c03` |
| ram | 68.08 | 36.07 | 32.31 | `86fa6e648715be88c77b7518720f797380c5f68251554f19894385295014007e` |
| iq2 | 58.88 | 36.47 | 32.20 | `727ec80a8c693f5c4cbe0d4552d2beb198408bc9e33ac37b40a67cfb9f4d18b4` |
| speed2 | 112.50 | **44.88** | 31.89 | `2d4e729cf6861366854ea4d147503f4f529d69dbfb87c0d0119ce5a738211728` |
| ram2 | 111.30 | 42.88 | 31.86 | `9e30b6ac53c9fefeb6d9e810a987486780c5212facc08cbc001e54c30652c168` |
| iq2-dual | 100.89 | 36.07 | 32.19 | `106aefc80df17158fee470964a3ed8f801e29b38ce42f07e649a811018ae12f1` |

Earlier launcher values are historical T397/T396 singles and T403 duals, not a new crossover. One fresh start per upgraded mode, port 18948. Seven preflights passed before and after. All six [smoke checks](../probes/bh_p150/smoke10b.py) returned HTTP 200 and `19`, verified the exact serial-bound FDs and independent device-open records (A only or A+B), zero drops, clean SIGTERM, park, key removal and exit 0. AER remained zero; no new matching journal events. Seven offline tests passed including a simulated failed publish with rollback. `speed2 --check` passed again after shutdown. ASR active, 4060 Ti untouched, daily service inactive.

Offline replay: `python3 -IB probes/bh_p150/audit10b.py audit report` and `python3 -IB probes/bh_p150/smoke10b.py report`. Per-mode receipts in `.scratch/T407/<mode>.json`; `smoke.log` SHA-256 `c820d709f1bc0a5460cac8bb017392d158ff5de7165bb3b183e0e419f9f4c6fe`. **Stop for Control Tower review.**
