# Phase 5 — one P150a across all 40 layers

[Directive §0C](../ADVICE.md) · [Phase 4 controls](p150-phase4.md) · C007 M21–M22

**GO for warm performance; quality not settled.** At 59.50 GiB, 40-layer placement plus duplicate-first delivered **77.21 vs 57.32 tok/s (+34.7%)** and **56.6% fewer logical expert refills**. At 53.50 GiB it delivered **70.42 tok/s (+22.9%)** and **5.80 GiB lower final PSS**. Both met their speed targets. The strongest evidence for the additional gain is the matched eviction toggle, not a comparison to the previous run's layout. Keep stock available for cold use. One rubric miss; no new serving default. **Pause before Phase 6.**

## Placement and safeguards (T381–382)

- Reuse T373 `bank.bin` (`08789c67f0febc66a0a592141e47b65575b66957e6572fe40ccc0fb92b279ee2`) and the pinned T003 profile. In each pair of layers, take ranks **245–282 inclusive on even layers**, **245–281 on odd** (zero-based). Expert `r` in a source layer starts at record `75*l+r`; on card 0 its compact index is `ceil(75*l/2)+r`. No global frequency optimization or changes to the underlying T050 ISTA IQ1_M pack. Source width remains 75; resident width alternates 38/37. Verify profile IDs and ownership at startup. 1,500 GSQ BFP4 experts, 6,000 quarter slots, 29,859,840,000 bytes. No layer goes to card 1. Decode windows above the small ABI limit use prefill format; ordinary prefill chunks above 2,048 use the local engine.
- [Private generator](../probes/bh_p150/global.py) · [loader](../probes/bh_p150/global_load.inc) · [dynamic duplicate preference](../probes/bh_p150/duplicate.patch). With `BASALT_BH_DUP=1`, only change the victim on a full RAM miss. Recheck the GPU slot owner, reverse mapping, nonbusy status, RAM presence and protection of **all** current IDs. Preserve vacancy priority and stock fallback. Do not evict the primary GPU home or modify GPU ownership. Subsequent GPU recall/retirement can still leave an expert file-only; the fixed-copy T334 savings are not assumed. Synthetic tests in `.scratch/T381` exercised busy/stale slots, ties, multiple misses, protected IDs and retirement.
- Initial precheck stopped before opening a device. Kernel USB4 `0-3` disconnected at 12:43:03 and re-enumerated `49:00.0` at 12:43:04 local, with two hotplug timeouts. Operator confirmed an intentional replug and authorized **card 0** requalification. [Recheck](../probes/bh_p150/requalify.py) pins the exact reviewed journal including this event and the prior `19:00.0` fault; rejects new events. Serial `0000040331924050`, group 26, Gen4 ×4, KMD NoC DMA, bundle 19.17.1.0. Both mini and full T374 controls repeated: 61,440/61,440 input bytes exact, max sampled CPU proxy relative L2 1.024%, full load 32.93 s, clean park, no new errors. `.scratch/T382/recheck/{dma0,fulldma0}.log`. **Card 1 remains quarantined.**
- The first global development start stopped on `bad BH route` after 36 prefill calls and parked. The original peer required strictly positive routing weights. T003 selects using biased scores, but uses **unbiased** weights; `logf(1.f + expf(x))` in `src/kernels/cuda/router.cu` can round to zero. Retain zero-weight pairs with their exact coefficient while rejecting negative, nonfinite or unowned routes. Earlier attempt preserved under `.scratch/T382/positive-only/`; no measured requests from that attempt.

### Commands

From repo root with prior private inputs, final source versions and clean output paths. Build is CPU/CUDA compilation, not a hardware probe. Requalification shown for provenance, **not** a standing authorization to retry a device after a new event.

```sh
python3 -B probes/bh_p150/global.py prepare
python3 -B probes/bh_p150/global.py dup
systemd-run --user --collect --unit=p150-link382 -p MemoryMax=20G -p MemorySwapMax=0 -p RuntimeMaxSec=1500 -p StandardOutput=append:$PWD/.scratch/T382/link.log -p StandardError=inherit /usr/bin/bash "$PWD/.scratch/T382/link.sh"
# after link and operator confirmation, once only
python3 -B probes/bh_p150/requalify.py
# On the actual run only the peer was recompiled after the positive-only stop:
# python3 -B probes/bh_p150/global.py peer; bash .scratch/T382/link.sh
python3 -B probes/bh_p150/phase5.py audit
sha256sum -c .scratch/T382/start.sha256
python3 -B .scratch/T382/serve.py --dev
```

### Live qualification

**PASS.** Five authenticated development requests, T382 ELF `ca47edb61414d1607c565a19bcfd6833d1a523064dc2bedaec2292842be25baf`. Diagnostic confirmed zero coefficients starting at L36, t0, experts 110, 111, 186. Duplicate-first changed 1,185 victims. Card 0 completed 3,764 decode calls / 5,821 pairs, 160 prefill calls / 5,383 pairs, then parked. `BH_VERIFY` checked layers 0, 19, 20, 39: 88 decode samples T1–6 and 20 prefill samples T62/65/92/113/2288, 64,668 mask entries and **1,873,920 floats bit-exact** against host reduction of the same peer and local returns. L0 and L39 both had mixed hits and a no-offload long chunk. This is not equality to original IQ weights or an independent validation of every BFP4 expert.

Evidence `.scratch/T382/audit-1798258779028082839/complete.json` `f17116587040bcbdc0a22b487ceeaf7d33459bbde23923865ccbff040c7a03ac`. Audit-time `phase5.py` archived beside that receipt; the benchmark generator changed the expected PASS format from list-of-lists to the actual list-of-tuples and pins this receipt. No ELF change between successful audit and measurement.

## T383 — matched serving protocol

[Generator](../probes/bh_p150/phase5.py) reuses the sealed T379 runner and T378 workload. **A D B C C B D A**, first four forward, last four reverse after the same warm section. A = stock T041 59.50 GiB. D = global card 0 59.50 GiB, stock eviction. B = same with duplicate-first. C = same as B at 53.50 GiB. D vs B isolates the dynamic toggle. T379's 20-layer setup was not rerun here. `BH_VERIFY` off. T050 stock pack, RTX 5090 + 9950X, DSpark on, direct I/O, 8,192 context, FP8 KV, one live server, no prompt reuse. Warm rate pools two 1,536-token generations per start after 512 warm-up tokens, using engine decode time. Short TTFT is the mean of each start's 12-question median. Compare long TTFT within each review, not between reviews. No generated code executed.

```sh
python3 -B probes/bh_p150/phase5.py bench
sha256sum -c .scratch/T383/start.sha256
python3 -B .scratch/T383/paired.py --pair
# After PASS T383
python3 -B .scratch/T383/summarize.py --answers
# Record rubric decisions by answer key in probes/bh_p150/review5.json
python3 -B .scratch/T383/summarize.py
python3 -B probes/bh_p150/table5.py
```

### Results

| Mean except pooled warm rate | A stock | D global | B global + dup | C global + dup, smaller |
|---|---:|---:|---:|---:|
| Warm tok/s | 57.32 | 69.05 | **77.21** | **70.42** |
| Warm change vs stock | — | +20.5% | +34.7% | +22.9% |
| Short TTFT s | 1.67 | 1.17 | **0.89** | 1.08 |
| 2,047 TTFT s | 18.27 | 15.15 | **11.90** | 13.43 |
| 8,000 TTFT s | **14.46** | 14.50 | 14.75 | 16.19 |
| Logical expert refills | 22,746 | 13,903 | **9,881** | 14,089 |
| Request reads GiB | 342.03 | 227.17 | **177.42** | 226.31 |
| Warm pair reads GiB | 96.31 | 56.25 | **37.50** | 55.19 |
| PSS ready / warm / final GiB | 63.17 / 63.45 / 63.50 | 63.18 / 63.47 / 63.56 | 63.18 / 63.47 / 63.56 | **57.32 / 57.61 / 57.71** |
| Startup reads GiB | 78.07 | 106.16 | 105.65 | 99.90 |
| Ready s | **27.60** | 69.23 | 69.23 | 67.12 |
| Sum of 17 client latencies s | 154.21 | 126.03 | **112.81** | 125.05 |
| Full session incl. start/stop s | **186.59** | 200.40 | 187.18 | 196.81 |
| Rubric passes across two starts | 28/28 | 28/28 | 27/28 | 28/28 |

| Start | Warm tok/s (Python / Rust) | 2k TTFT s / prompt tok/s | 8k TTFT s / prompt tok/s | Refills | Changed victims | Request GiB | Score |
|---|---:|---:|---:|---:|---:|---:|---:|
| A forward | 57.09 (57.70 / 56.49) | 17.42 / 118 | 14.17 / 567 | 22,218 | — | 326.49 | 14 |
| D forward | 68.66 (68.82 / 68.50) | 14.47 / 142 | 14.42 / 556 | 13,613 | — | 218.48 | 14 |
| B forward | 77.68 (78.26 / 77.12) | 11.29 / 182 | 14.89 / 541 | 9,942 | 4,010 | 175.52 | 13 |
| C forward | 70.69 (71.61 / 69.79) | 10.79 / 191 | 16.05 / 501 | 13,451 | 3,921 | 209.67 | 14 |
| C reverse | 70.16 (71.62 / 68.76) | 16.08 / 128 | 16.33 / 494 | 14,727 | 3,918 | 242.96 | 14 |
| B reverse | 76.75 (76.77 / 76.73) | 12.51 / 164 | 14.61 / 552 | 9,820 | 3,921 | 179.32 | 14 |
| D reverse | 69.44 (68.50 / 70.40) | 15.83 / 130 | 14.58 / 550 | 14,193 | — | 235.85 | 14 |
| A reverse | 57.56 (58.47 / 56.68) | 19.13 / 107 | 14.75 / 544 | 23,274 | — | 357.58 | 14 |

**Eviction mattered.** B vs D at the same budget and placement: +11.8% warm throughput, −28.9% refills, −21.9% request reads, −21.4% 2k TTFT. Both orders improved. D alone was close to T379's 69.27 tok/s with 20 layers; that cross-run comparison cannot isolate placement. The B gains vs A were +36.1% and +33.3%; C gained +23.8% and +21.9%. Short and 2k TTFT improved 46.8% and 34.9% for B; 8k was still 0.29 s slower on average and C cost 1.73 s. C's 2k result was order-sensitive. Draft acceptance A/D/B/C = 83.63/83.98/84.11/82.50%. These are end-to-end observations on different generated trajectories, not fixed-output kernel timings.

**Resources.** GPU 30 primary / 55 attached; RAM/file 213/141 except 192/162 for C. No drops. PSS is the sampled process tree, not cgroup peak. Reads are engine `read_bytes` deltas between ready and final sample (−48.1% B, −33.8% C), not physical NAND traffic. Refills remain nonzero. Card 0: 29,778–31,082 decode calls and 52,032–53,596 pairs per accelerated start; 679 prefill calls and 45,494–45,768 pairs. Six card 0 parks and eight clean exits. 980 samples, 77.70 GiB peak of 82, no swap/max/OOM, peak sampled 70.144 °C / 68 W / 1,350 MHz. No new AER, IOMMU, Xid, or hotplug events; ASR active, no remaining device holders.

**Startup.** Mean B bank time 42.54 s vs T379's 37.99 s. The per-record read/hint section took 9.17 s, `write_expert_slot` 30.95 s, other quarter preparation/overhead 0.99 s. The rest includes initialization and checks. Pre-quartering alone could save little on this path; the next-record readahead hint did not hide the reads. A dedicated read pipeline might overlap some of the 9 s, but was not measured. No alternate bank created. B saved 41.4 s of client time but cost 41.6 s extra to ready: effectively tied over this short cold session, not a cold-start win.

**Quality.** 136 validated requests, 112 graded, [47 unique answers by key](../probes/bh_p150/review5.json). Reused the earlier rubric decisions on 25 identical keys and reviewed the remaining 22 without run labels. B forward C2 (`e9ae64e0ad`) showed a normal referenced `setTimeout` but claimed immediate exit; its parenthetical `unref()` correction did not make the given example demonstrate the requested behavior. Reverse passed. No other rubric misses. The 14-item panel is too small to infer degradation or neutrality, and the long speed generations were not graded. Do not attribute the miss to one component.

**Receipts.** `.scratch/T383/start.sha256` `0a204e4637d5188fccbdce9d42c9b4a73c0d30b92727baa706cb1f77c3efa198`; `.scratch/T383/live/{0..7,trace.log,complete.json}` complete SHA-256 `947433c85dfb9caa61cd338dc994d31161e80737b54891c1e94973f2573b56b2`. [Table replay](../probes/bh_p150/table5.py). No network fetch or Phase 6 work.
