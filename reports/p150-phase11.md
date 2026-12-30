# Phase 11 · `ram2-lite` deployed

**Use `ram2-lite` for the lowest measured process memory, not maximum throughput.** With two P150a cards and the IQ1_M pack, it averaged **43.61 GiB final process-tree PSS** and **71.01 warm tok/s**. That saves 19.96 GiB vs `speed2` at a 29.2% throughput cost. It beat the earlier IQ1_M stock rate by 27.5%, but 8k TTFT was slower. [Operator guide](p150-final.md) · [Authorization §0J](../ADVICE.md) · M38/T408.

```sh
scripts/serve_p150.sh --mode ram2-lite --check
scripts/serve_p150.sh --mode ram2-lite
```

## Cleanup

ResourceVol free space increased from **191.32 to 425.25 GiB** (205,423,038,464 → 456,610,029,568 bytes; **+233.94 GiB**) after filesystem sync, stable on the next check before building. This is net space, not the sum of logical sizes on Btrfs. Only these targets were removed:

- `.scratch/T373/full/bank.bin` — obsolete cold bank, inode 10534640; retained its IDs and manifest.
- `.scratch/T400/fp4_hot/` — intermediate half-bank directory, inode 10587559; retained `dual_hot/`.
- `.scratch/T366/` — old Engram experiment, inode 10533689, including its rejected Q6_K pack.

The one-shot local guard verified the volume UUID, private ownership, pinned path/inode/size/mode listing, no symlinks, mount crossings or hard links, inactive service, exclusive device/budget/download and target locks, and sole visible `fuser -I` ownership on all 53 entries. It rechecked the inventory before deletion, used individual file unlinks and empty directory removals, and compared 13,725 protected metadata records before and after. Both T384/T400 `source.bin` files (28,200,960,000 bytes each), both plans, range ledgers and header sets, T050, `~/p150-iq2/` and the installed files were retained. Private `.scratch/T408/cleanup.json` SHA-256 `6b4deffe6b2f3d0e6978c3684744ab3c372050d3112b3d0626afbfa8d5e4f0ad`.

## Placement and parity

[Build](../probes/bh_p150/build11.py) recompiled the original T407 RAM tier and relinked byte-identical `ram2` (`9e30b6ac…`). Only its startup placement assertion changed. Same dual-writer objects, T400 bank, 5090, duplicate-first policy, per-chunk ≤2,048 prefill cutoff, adaptive DSpark, and 8,192 context. No new weights.

39.50 GiB = 42,412,802,048 B; floor division by 299,151,360 bytes per RAM slot across the 40 layers gives **141** slots per layer. All 40 maps verified 30 primary GPU ranks 0–29, 141 RAM ranks 30–54 and 130–245, 75 card ranks 55–129 and 138 file ranks 246–383. That is **246 distinct non-file homes** vs 243 on the stock control. The extra 25 GPU copy slots are not additional homes. No GPU/card conflicts. A (`…4050`) owns even layers, B (`…413D`) odd.

[Audit](../probes/bh_p150/lite11.py): five dev requests. All 80 first/last expert legacy byte images and 4,800 independent `NOC_READ` samples passed. At L0/19/20/39, 93 `BH_VERIFY` reductions covered 64,440 mask entries and **1,679,360 bit-exact floats** vs the host merge, including mixed decode/prefill and the 2,288-token fallback. Zero drops, clean dual park. This establishes sampled weight and reduction parity, not identical generated answers.

## Frozen T389 comparison

Two fresh `ram2-lite` starts, forward and reverse, 17 requests each, all validated. Same workload digest `d5bd4643655c765fb76d79e32e37a2b04976875ea76ccf1da186496ba17ddaa0`. Historical controls are [T389 stock A](p150-phase6.md) and [T402 dual](p150-phase9.md), not simultaneous runs. **T402 Ready used the old loader**; the current launcher smoke times for `speed2`/`ram2` are 44.88/42.88 s. Do not attribute the difference in historical Ready entirely to the budget.

| IQ1_M mode | Budget GiB | Benchmark Ready s | Warm tok/s | Short / 2k / 8k TTFT s | Final PSS GiB | Peak cgroup GiB¹ |
|---|---:|---:|---:|---|---:|---:|
| Stock 5090 | 59.50 | 27.68 | 55.68 | 1.59 / 17.89 / 14.25 | 63.50 | 79.07 |
| `speed2` | 59.50 | 112.24 | 100.31 | 0.62 / 7.35 / 15.36 | 63.56 | 79.47 |
| `ram2` | 53.50 | 110.19 | 92.03 | 0.73 / 8.71 / 16.59 | 57.71 | 79.06 |
| **`ram2-lite`** | **39.50** | **40.03** | **71.01** | **1.11 / 14.92 / 20.24** | **43.61** | **68.89** |

| IQ1_M mode | RAM refills | Request reads GiB | Warm reads GiB | A / B decode share | Total decode share |
|---|---:|---:|---:|---|---:|
| Stock 5090 | 23,309 | 338.43 | 99.56 | — | 0% |
| `speed2` | 3,955 | 99.24 | 13.29 | 14.01% / 14.35% | 28.36% |
| `ram2` | 6,294.5 | 130.89 | 22.37 | 14.05% / 14.26% | 28.30% |
| **`ram2-lite`** | **17,008.5** | **262.82** | **66.28** | **13.93% / 14.30%** | **28.23%** |

¹ Peak is the maximum for the whole cgroup including transient file cache. The historical groups also ran other arms, so their peaks are cohort bounds, not isolated mode peaks. Warm pools two 1,536-token coding requests after S0 per start. Short TTFT is the mean of per-start medians over 12 short prompts. Other non-peak metrics are two-start means; decode shares pool logical routed assignments, not tokens. Refills are unbuffered expert counts. Reads are engine `read_bytes` deltas Ready→last and post-S0→post-S2, not physical NAND counters. More distinct homes do not guarantee better hit rates: the lite tier refilled 2.70× as many experts as `ram2` despite nearly identical card exposure.

Forward/reverse respectively: Ready 40.016/40.052 s, warm 70.88/71.14 tok/s, refills 16,207/17,810, warm reads 65.49/67.06 GiB, final PSS 43.599/43.612 GiB. 2k TTFT varied 12.39–17.44 s with order. Across 219 samples: zero swap, drops, cgroup max/OOM events, or new kernel faults; peak A/B 68.99/66.56 °C. No answer-quality rerun.

**Memory limits:** The benchmark used the 82G comparison envelope; its 68.895 GiB peak exceeded the suggested 64–68G range. The deployed limit is **`MemoryMax=76G`, `MemorySwapMax=0`**, with 7.1 GiB above that measured peak. Admission is **≥48 GiB `MemAvailable`**, not a guarantee the full 141-slot allocation will fit at that boundary. Basalt still reserves 8 GiB and sizes the tier against available memory; smaller placements fail closed. The 12 GiB live host guard remains. At the observed ~44.5 GiB draw, allow roughly **57 GiB or more** before launch to retain that margin. This desktop started at 81.68 GiB available and reached a minimum **37.18 GiB**, not the hoped-for 45 GiB free. No artificial desktop load or near-floor live test.

## Deployment and replay

The [installer](../scripts/install_p150.py) `--add-lite` checked the two receipts and T407 pins, then published a new `~/ResourceVol/p150-serving/v1/ram2-lite/` directory by rename under both device locks. ELF SHA-256 `7723528884a7dacc694e64bb0f1a83dd229a91427de55e95c29eb523b2d979d5`. No new bank or model. All 11,724 prior deployment entries retained identity and metadata excluding access time. Original manifests unchanged.

Eight offline tests passed, including the exact 48 GiB admission boundary and swapped serials. All eight launcher preflights passed. [Live smoke](../probes/bh_p150/smoke9.py) via `scripts/serve_p150.sh --mode ram2-lite --port 18948`: Ready **36.47 s**, authenticated HTTP 200 `19`, only A+B opened and verified by serial FDs, zero drops, SIGTERM parked both, key removed, exit 0. No AER or new faults. Post-check passed; ASR active, no 4060 Ti work or server left running.

Offline replay: `python3 -IB probes/bh_p150/table11.py`. Private SHA-256 receipts under `.scratch/T408/`:

- `audit/complete.json` `1fdc4efa9d71ed15868c52a73e2b15b35b7c45e96f60a3e5ccf5673451eed87f`
- `bench/complete.json` `a100053f254755fbf03dedd1d00684d1e5bd2451d0b1b6b5ab63a577834c9569`
- `table.log` `4758715f7069d4fb7f6731063a7fd7c16492101abef5cd5ded3c4d77505feb3d`
- `ram2-lite.json` `5c58e73f6661945dc8d2199cad32513acfc4ea0c79147ac159f9a6ac6856f72c`

**Stop for Control Tower review. Phase 12 not started.**
