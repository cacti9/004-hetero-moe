# P150a Phase 4 — selective prefill, smaller cache and card 1 isolation

[Directive §0B](../ADVICE.md) · [Phase 3 matched baseline and isolation history](p150-phase3.md) · C007 M19–M20

**Decision: one usable P150a.** Prefer card 0 with the 2,048-token prefill cutoff for a warm service, or stock for quick cold runs. Card 1 remains quarantined. Stop here for review before Phase 4C; no new weights downloaded.

## 4A · T379 — matched single-user serving

**GO for sustained use at 59.5 GiB.** With the cutoff, warm decode rose **57.24 → 69.27 tok/s (+21.0%)**, and 2k TTFT fell **20.7%**. 8k came back close to stock (**14.28 → 14.47 s**, +1.4%, still slightly slower both times). The earlier +23.7% did not repeat exactly. The earlier split build measured 16.78 s at 8k, but was not a fourth arm here.

**Conditional GO for memory pressure at 53.5 GiB.** Final PSS fell **5.79 GiB** vs stock, with **60.14 tok/s (+5.1%)** pooled. The two gains were +10.0% and just +0.44%; the latter Rust sample was slower. 8k TTFT cost 1.93 s. Do not promise a universal speed win. Neither arm paid for startup in this 17-request session. Keep stock for cold starts. No defaults changed.

**Protocol.** Same T050 ISTA IQ1_M pack, RTX 5090, Ryzen 9950X, DSpark, direct I/O, FP8 KV, 8,192 context, zero prompt reuse, no change to eviction. One server at a time, **A B C C B A**. Each arm repeats with the same speed prompts first, then reverses the order of the 14 scored prompts. No generated code is executed. The frozen [T378 requests and rubrics](../probes/bh_p150/workload.py) have SHA-256 `d5bd4643655c765fb76d79e32e37a2b04976875ea76ccf1da186496ba17ddaa0`.

- A: stock T041 `303f6aba860d258598dd2326c1c3eb796aa7bdd007a2be461c2785a58ba61422`, 59.50 GiB.
- B: card 0, 59.50 GiB. C: card 0, 53.50 GiB. Both run the saved T376 ELF `67098178ebaa7d4563b42003ae166ab8705e03aa3c662910a4393fe187654c73`, not the T377 split build. [Prefill gate](../probes/bh_p150/prefill.patch): dispatch only for eligible chunks of **T ≤ 2,048**; larger chunks use the original local path. Decode stays accelerated. The threshold applies to actual chunk size, not total prompt length.
- Card 0 = `49:00.0`, serial `0000040331924050`, 120 workers, Gen4 ×4 endpoint behind ASM4242 Gen4 ×2, 1 MiB KMD NoC DMA. T373 GSQ BFP4, 4 × 576, 75 experts/layer on L0–19. No new pack or bank. Card 1 excluded from serving. No ASR or 4060 Ti changes.

Reproduction from the repo root with the private inputs from T378, an unused T379 output directory and [generator](../probes/bh_p150/phase4a.py):

```sh
python3 -B probes/bh_p150/phase4a.py
python3 -B .scratch/T379/paired.py --pair
# After PASS T379, replay the sealed logs/requests, review unique answers by hash:
python3 -B .scratch/T379/summarize.py --answers
# Record decisions in probes/bh_p150/review4.json, then:
python3 -B .scratch/T379/summarize.py
python3 -B probes/bh_p150/table4.py
```

Warm rate pools the two 1,536-token Python and Rust generations per start using engine decode seconds, excluding the 512-token warm-up. TTFT is client time to first content. Short TTFT is the mean of the two per-start medians over 12 short questions. The 2k and 8k prompts are different repository reviews: compare arms **within** each prompt. PSS is sampled over the service tree, not the configured budget, system free RAM or cgroup peak. Reads are engine `/proc` `read_bytes` from ready to last response; logical expert refills are counted separately. Neither is a device NAND counter. Two starts per arm are descriptive, not a confidence interval or a general answer-quality benchmark.

### Measurements

| Start | Warm tok/s (Python / Rust) | Short median s | 2,047 TTFT s / prompt tok/s | 8,000 TTFT s / prompt tok/s | Refills | Reads GiB | PSS warm / final GiB |
|---|---:|---:|---:|---:|---:|---:|---:|
| A forward | 56.49 (55.75 / 57.25) | 1.60 | 16.73 / 123 | 13.87 / 579 | 22,299 | 327.40 | 63.46 / 63.50 |
| B forward | 67.77 (66.15 / 69.47) | 1.09 | 13.67 / 151 | 14.22 / 564 | 13,885 | 230.33 | 63.47 / 63.55 |
| C forward | 62.14 (60.70 / 63.65) | 1.16 | 16.59 / 124 | 16.28 / 493 | 19,952 | 295.42 | 57.61 / 57.69 |
| C reverse | 58.28 (60.05 / 56.61) | 1.48 | 17.17 / 119 | 16.14 / 497 | 20,886 | 312.55 | 57.61 / 57.72 |
| B reverse | 70.84 (70.02 / 71.68) | 1.41 | 14.59 / 141 | 14.73 / 544 | 14,146 | 243.29 | 63.47 / 63.58 |
| A reverse | 58.02 (58.86 / 57.20) | 2.03 | 18.90 / 108 | 14.68 / 547 | 22,784 | 353.89 | 63.45 / 63.51 |

- A / B / C: short **1.81 / 1.25 / 1.32 s**; draft acceptance 82.58 / 84.53 / 80.92%. Generated paths vary. B speedups +19.97% and +22.10%. All logs show the 1,024 + 1,022 and 7,999 chunk plans. B/C each used 340 peer prefill calls per start (36,483–36,555 pairs), down from 420 with splitting. Decode calls/pairs in run order: 19,910/44,947; 20,528/47,227; 21,543/45,917; 21,092/44,160.
- A/B primary 30, attached 55, RAM 213, file 141; C RAM 192, file 162, same GPU placement. No route drops. Ready PSS **63.17 / 63.18 / 57.32 GiB**; after warm **63.45 / 63.47 / 57.61**, final **63.50 / 63.56 / 57.71**. Mean refills 22,541.5 / 14,015.5 / 20,419 (−37.8% / −9.4% vs A); request reads **340.65 / 236.81 / 303.98 GiB**, warm pair 95.69 / 59.06 / 86.30 GiB. Not zero spill.
- Startup reads **78.58 / 105.59 / 99.73 GiB**; time to ready **27.57 / 65.07 / 62.92 s**. Bank load 38.06 / 38.01 / 37.84 / 37.92 s. No optional pre-quartering trial: no evidence isolating conversion from transfer time and no second disk layout needed to test the cutoff. Summed client times **154.10 / 125.96 / 145.07 s**; complete sessions including start and stop **186.80 / 196.29 / 212.82 s**.
- 102 responses validated, [35 unique answer ratings](../probes/bh_p150/review4.json), **14/14 each start** against the frozen criteria, not identical text. Two C++ variants correctly specify reserving before taking the pointer but add an imprecise “or before the push”: reallocating `reserve` after taking the pointer can itself invalidate it. Long code generations are speed probes only. No quality superiority or equivalence claim.
- All six clean exits, four peer parks, sampled peak 1,350 MHz / 69.503 °C / 70 W. 762 resource samples, 76.77 GiB peak under 82 GiB, zero swap/max/OOM, no new kernel alarm, ASR active. Near the transition from B forward to C forward a separate low-priority, CPU-only T380 build ran 7.47 s (388 MiB peak); no concurrent hardware probe.
- Evidence: `.scratch/T379/start.sha256`, `.scratch/T379/live/{0..5,trace.log,complete.json}`, complete SHA-256 `c23b72d6bac70597c089a98bb342babe90c0d0d856cea57e41635f45837f92d2`; [table replay](../probes/bh_p150/table4.py).

## 4B · T380 — one bounded isolation

**BLOCKER for card 1 compute, not a diagnosis of dead hardware.** Both control checks passed. Neither revealed a concrete defect to fix, so **no card 1 DMA, compute retry, or dual-card serving**. The earlier `19:00.0` AMD-Vi read fault and BAR-only numerical failure remain unresolved. The original launcher interlock remains in force.

Commands executed once, after the T379 build inputs were sealed (CPU build only during T379, hardware only after `PASS T379`):

```sh
systemd-run --user --collect --pipe --wait -p MemoryMax=2G -p MemorySwapMax=0 -p CPUQuota=100% -p RuntimeMaxSec=100 --working-directory="$PWD" /usr/bin/python3 -B probes/bh_p150/isolate.py build
python3 -B probes/bh_p150/isolate.py run
```

[Isolated build and guards](../probes/bh_p150/isolate.py) · [constructor diagnostic](../probes/bh_p150/isolate.inc). Binary `c0ea0545d4cfb71f8f225f513629387acadfd770ec41e0e7db78cb7cbacd6bf1`. The private build removes the DMA allocation branch. The run gate consumes its one shot on creation of the first log. KMD 2.12.0, bundle 19.17.1.0, both Gen4 ×4, IOMMU groups 26 and 25 active. Exclusive sequential opens, 4 GiB / no swap / 120 s per unit, both exit 0. No new kernel matches, endpoint AER or thermal trips, both heartbeats advanced and clocks returned to 800 MHz, no holders, ASR active.

1. **Card 0 MMIO only, same L20**. T374 `peer_test.cpp` unmodified: same seed, activations, mini-bank, layer, slots and CPU reference. `BH_DIAG=bar1` and `BH card=1` refer to the logical second half of the bank; the control forces the sole physical device to **0** (`49:00.0`, `GRID id=0`, `MOE id=0 dma=0`). Loaded 796,262,400 B in 0.918 s. 800 B command, 61,440 B each way. Worst T6 relative L2 **0.00969746**, versus the earlier failing card 1 row at **0.999079**. 67 calls, 248 pairs, clean worker park. T1–6 host medians over 11 calls each: **770, 1,510, 2,197, 2,881, 3,543, 4,224 µs**. This is not a universal MMIO-path failure. Even the good card's T1 misses the 300 µs target.
2. **Card 1 BAR4 only** (`19:00.0`, serial `000004033192413D`). No worker firmware launch. Verified translated channel coordinates `(17/18,12/15/18/21)` → physical `(0/9,0/2/9/5)` before writing. Wrote eight distinct 64 B patterns at the same 320 MiB offset via WC BAR4 `write_dram`, then independently read 16 words per channel through `TENSTORRENT_IOCTL_NOC_READ` (KMD reserved 2 MiB window). **8/8 channels, 512/512 bytes matched.** This tests one location per channel, not bulk bank integrity, worker-side reads or compute.
3. **PCIe endpoint and IOVA**. Both BAR0 NoC2AXI `0x1fd00000 + 0x4044` reads gave `0x18611002`, active X=2 by `blackhole_detect_pcie_noc_x`; both NoC0 tables translated `(19,24)` to `(2,0)`. No evidence for changing the constant. No host mapping was created, so no live IOVA exists here. T374 did not record a card 1 IOVA for the original `0x3e5d2c0` event. The card 0 mapping from another run cannot establish the fault offset. Do not create a fresh DMA mapping to infer a historical address.

Evidence `.scratch/T380/bar0.log` SHA-256 `ed85dec7b11db8f53881a60556f7dd898d6b81226ace1863edbc33c38bf8e85c`, `read1.log` `5e7e753c78f7d7cd8b20c92a07ae89101cb1f2b940fa201cb66ecbe4d65ed9a8`.
