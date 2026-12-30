# Phase 6 · Direct official FP4 hot experts on card 0

[Directive §0D](../ADVICE.md) · [Phase 5](p150-phase5.md). **GO for warm speed, promising but inconclusive for quality.** Direct official FP4 hot experts on one P150a reached **81.33 tok/s** vs **55.68 stock** and **76.43 cold**. The hot arm passed **25/48** real tasks vs **20/48** stock and **22/48** cold. The paired differences are too small to establish a general quality gain. Keep 19:00.0 quarantined; no change to ASR or defaults. **Paused before Phase 7.**

## 6a · Direct hot bank (M23, T384/385)

Btrfs free before work: 249,430,282,240 B. Reserve 60 GiB. Pinned [range planner](../probes/bh_p150/hot_source.py) selected zero-based profile ranks 55–92 on even layers and 55–91 on odd layers. It checked the historical cold-ID ordering as a control. T126 official `deepseek-ai/DeepSeek-V4.1-Flash-1214` revision `1589ebaad349c28fa53ee02584ff0b48c1728522`, index SHA-256 `defec104573adef334cdd62afa003f4b939dbfdd5b027c1b429b040a6972e05e`. Verified T197 whole shard 3 locally; no remote full shards. Checked all 40 headers, no overlapping or missing data spans, all key sets, exact shapes, offsets and types. Only exactly adjacent selected fields coalesced. Reused T133's 206/commit/LFS- or Xet-tag/Content-Range gate. 2,732 remote ranges including the separate 8-byte shard 4 length preflight. **27,486,535,680 tensor + 10,173,128 header bytes**, no failed requests. This checks linked objects and local receipts, not independently hashed full remote objects.

```sh
umask 077; ulimit -c 0
probes/bh_p150/hot_pack.sh
python3 -IB probes/bh_p150/hot_source.py --selected  # fresh private stage only; --verify for offline replay after acquisition
OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=12 python3 -uB probes/bh_p150/hot_gate.py
```

Run from lab root with user-service memory limits 6/7 GiB, no swap for download/verification respectively. `--selected` also handles a fresh first header. [Gate](../probes/bh_p150/hot_gate.py) replayed 2,720 coalesced payload jobs, including local, against readback and transfer receipts. Ordered compact source `.scratch/T384/source.bin` 28,200,960,000 B SHA-256 `61aa9c139d2e72bc1a860b726e85678ba6d2702843a89e4f97b3509f526b2dc1`. Row-major official w1/w3/w2, each weight then scale. [Converter](../probes/bh_p150/hot_pack.cpp) decodes adjacent low/high E2M1 × E8M0 per 32 inputs directly to full-width strips via `pack_strip_bfp4(..., true)`. No intermediate IQ conversion. Four rank-55 experts checked against the local IQ pack: all 12 corresponding matrix cosines 0.8618–0.9811; absolute cosines against the adjacent rank's ID ≤0.00241. These are mixed IQ types, **not** uniformly IQ1_S. This supports role, ID and orientation, not exact source ancestry.

| Rank 55 layer / ID | Packed vs official expert relative L2 | Cosine |
|---|---:|---:|
| 0 / 238 | 11.71% | 0.99346 |
| 19 / 222 | 12.39% | 0.99271 |
| 20 / 135 | 11.98% | 0.99321 |
| 39 / 361 | 12.76% | 0.99308 |

Seed 385 synthetic BF16 input and hidden boundary, CPU output proxies, not routed sums or model quality. `.scratch/T384/fp4_hot` contains `ids.bin` 6,000 B `9fd134de5687205139b18d497f2c80d9d954dbb650724662b66089c191089b00`, `bank.bin` 29,859,840,000 B `2829a3b9f5f4c816c87910b788ef13ca23b4b63bf1d18702b8769f394c559cc3`, manifest `fb58cfa3f8557ab386cdc868680a85b85491db1d32f648827d0167dd72d6a674`. Private, not distributed. 178 GiB free after conversion and build.

## 6b · Exclusive home and live reduction (M24, T388)

[Hot placement](../probes/bh_p150/hot.py) on a private T003 source copy keeps card 0 `49:00.0` serial `0000040331924050` as sole owner of its experts for decode and prompt chunks ≤2,048. It skips those IDs in RAM and GPU seed placement, rejects accidental decode lookup before refill or promotion, and skips eligible file read-ahead. For bigger chunks the IQ weights may be temporarily staged from disk, without making them resident. The cold B control retains Phase 5 fallback and non-exclusive placement.

The first audit (`.scratch/T388/narrow/`) stopped on the old six-row decode limit, clean park. [Wide fix](../probes/bh_p150/wide6.py) extends host buffers to the 64-row engine bound; E uses the shared prefill command for wide verification windows, B keeps its original local execution for those windows. Thus physical command counts need not match logical stage counts. [Audit wrapper](../probes/bh_p150/phase6.py), ELF `9ec73f278c7d29522f1ad94815cc108de8233eb17eca24e5e1664ed3613c0791`:

```sh
python3 -B probes/bh_p150/hot.py
(cd .scratch/T388 && bash link.sh)  # initial narrow build
# wide6.py also archives the existing first failed audit by its exact name on this host.
python3 -B probes/bh_p150/wide6.py
(cd .scratch/T388 && bash link.sh)
python3 -B probes/bh_p150/phase6.py fb58cfa3f8557ab386cdc868680a85b85491db1d32f648827d0167dd72d6a674
python3 -B .scratch/T388/serve.py --dev
```

**Live placement:** 30 primary GPU homes (ranks 0–29), **not 55**. The 55 attached slots include copies, not 55 exclusive homes. At 59.50 GiB, all 40 initial mappings checked by ID:

| Layer parity | Card 0 | RAM (213) | File only |
|---|---|---|---|
| Even | 55–92 (38) | 30–54, 93–280 | 281–383 (103) |
| Odd | 55–91 (37) | 30–54, 92–279 | 280–383 (104) |

The inherited three-tier planner reports 141 file including the card bank; `BH homes` reports the disjoint counts above. 42.653 s bank load. Five authenticated dev streams finished with clean park. At L0/19/20/39, 79 decode and 20 prompt checks (T=1–6,8 and 62/65/92/113/2288); 64,488 assignments and **1,720,320 sampled floats** matched the independent host weighted reduction exactly, including the long bypass. This checks reduction not quantization. Receipt `.scratch/T388/audit-1798263396971988581/complete.json` `93461f85aa542a33eff914f680f69a9ac28d8babd46ad8b23bb377d5f6a23457`.

## 6c · Answer protocol (M25, T386/387/390)

Frozen before quality runs, prompts digest `6acd85df36831554edfd89298e60e0b2a11f5e8bdc0c3634604db1b88e9f6500`, `.scratch/T390/freeze.sha256` digest `ea89f9da130fc361a837971d1195dfb6ee1595991548eea83d1102f3467ba3df`. Original local benchmark, not a published leaderboard. Same seeded shuffle for every arm. Greedy, visible explanations requested in chat mode (not hidden thinking). No retries, hints or partial credit. [20 Python problems](../probes/bh_p150/coding6.py) at 2,560 tokens each, one fenced solution, **162 hidden cases**, all tests must pass per problem. [14 practical math and 14 API debugging problems](../probes/bh_p150/reason6.py) at 2,048 tokens, exact `FINAL:` JSON array. [Grader](../probes/bh_p150/quality6.py) passed 48 positive and 48 negative controls. [Sandbox](../probes/bh_p150/sandbox6.py) uses a fresh bwrap process per solution, isolated network, no project or home mounts, read-only Python runtime, seccomp syscall allowlist, 384 MiB address space, 3 CPU/6 wall seconds, 1 MiB output, no forks. Only test inputs sent, expected outputs compared outside. No model code runs in the server or the lab process.

## 6d · Matched performance (M26, T389)

Six serial starts, A B E then E B A with reversed review order. Each uses the same 17 [T378 requests](../probes/bh_p150/workload.py), one user, greedy, same DSpark, 8,192 context, 59.50 GiB resident budget and T050 ISTA pack. **A** T041 stock 5090, **B** T388 + T373 original cold 245–282/281, **E** T388 + T384 official hot 55–92/91. Both card arms use the same binary, 1,500 resident experts on one P150a and duplicate-first. E changes placement, weight source, exclusivity and wide-window eligibility together; the effects cannot be isolated from this comparison.

| Metric | A stock | B cold | E hot | E vs A | E vs B |
|---|---:|---:|---:|---:|---:|
| Warm coding tok/s | 55.68 | 76.43 | **81.33** | +46.1% | +6.4% |
| Short TTFT s | 1.591 | **0.889** | 0.898 | −43.5% | +1.1% |
| 2,047 TTFT s | 17.891 | **10.793** | 11.015 | −38.4% | +2.1% |
| 8,000 TTFT s | **14.253** | 14.576 | 14.759 | +3.6% | +1.3% |
| Logical refills | 23,309 | 9,856 | **8,894** | −61.8% | −9.8% |
| Request reads GiB | 338.44 | 171.38 | **163.70** | −51.6% | −4.5% |
| Warm pair reads GiB | 99.56 | 37.75 | **33.97** | −65.9% | −10.0% |
| Final process tree PSS GiB | 63.50 | 63.56 | 63.56 | +0.05 GiB | ≈0 |
| Startup s | **27.68** | 69.31 | 69.32 | +41.64 s | +0.01 s |
| Sum of request latencies s | 153.73 | 111.17 | **106.91** | −30.5% | −3.8% |
| Session incl. startup/teardown s | 186.30 | 185.65 | **181.11** | −2.8% | −2.5% |

| Run | tok/s (Python, Rust) | 2k / 8k TTFT s | Refills | Request reads GiB | Logical decode hits / assignments | Eligible prompt hits / assignments |
|---|---:|---:|---:|---:|---:|---:|
| A fwd | 54.50 (55.07, 53.93) | 17.02 / 13.92 | 23,181 | 327.32 | — | — |
| B fwd | 76.14 (74.04, 78.37) | 8.97 / 14.49 | 9,722 | 162.80 | 55,431 / 1,230,960 | 45,641 / 669,120 |
| E fwd | 81.54 (82.34, 80.75) | 8.94 / 14.66 | 8,639 | 152.83 | 188,114 / 1,169,280 | 98,502 / 669,120 |
| E rev | 81.12 (83.01, 79.31) | 13.09 / 14.86 | 9,149 | 174.57 | 189,250 / 1,181,520 | 98,438 / 669,120 |
| B rev | 76.72 (77.74, 75.73) | 12.61 / 14.66 | 9,990 | 179.95 | 52,834 / 1,194,000 | 45,556 / 669,120 |
| A rev | 56.91 (58.27, 55.61) | 18.76 / 14.59 | 23,437 | 349.55 | — | — |

Warm rate pools two 1,536-token streams per start, after a 512-token warmup. Other metrics are two-start means; short TTFT uses the 12 short prompts' median per start. Read volumes are engine `read_bytes` deltas, not physical NAND bytes. Draft acceptance A/B/E 81.21/83.55/86.15%. The warm advantage repeats in both orders, but this is not fixed-output execution, and the ~5 s cold session margin is small next to the startup penalty. No RAM reduction or elimination of file refills at this budget.

**Exposure.** All executed main-model routed assignments (including speculative verification, zero coefficients, no shared expert), counted before masking, **not** accepted output tokens. B/E **4.46/16.05%** decode, **6.81/14.72%** eligible prefill, **2.34/5.05%** all prefill, **3.15/9.19% overall**. Stage totals equal physical dispatch pairs, counting each expert once rather than four quarters. The 2k prompt runs chunks 1,024 + 1,022. The 8k input runs 7,999 prefill positions, 5,331 only up to layer 20 and 2,668 continuing; both layer lengths exceed the cutoff, bypassing 1,280,040 assignments per start. The initial analysis expected all prompt tokens to run 40 layers; [replay](../probes/bh_p150/table6.py) instead reconstructs actual layer work from the log and checks exact totals. No rerun.

102 validated streams, six exits, four clean parks, zero drops; 708 telemetry samples, peak 79.07 GiB of 82, no swap or memory limit events, card 0 sampled 70.4 °C / 72 W / 1,350 MHz. `.scratch/T389/live/complete.json` `d7dab271cf76462e3f27c8b3e3adbb334478760aa58fdbd132eba75b4176a583`.

```sh
# [paired6.py] derives guarded runners from the accepted audit. Each stage uses a fresh directory.
audit=93461f85aa542a33eff914f680f69a9ac28d8babd46ad8b23bb377d5f6a23457
python3 -B probes/bh_p150/paired6.py T389 "$audit"
python3 -B .scratch/T389/paired.py --pair
# Once the service exits and logs PASS:
python3 -IB probes/bh_p150/table6.py T389
python3 -IB probes/bh_p150/sandbox6.py
python3 -IB probes/bh_p150/quality6.py test
.scratch/T042/venv/bin/python -IB probes/bh_p150/quality6.py freeze
python3 -B probes/bh_p150/paired6.py T391 "$audit" quality
python3 -B .scratch/T391/paired.py --pair
# Once the service exits and logs PASS:
python3 -IB probes/bh_p150/table6.py T391
```

## 6e · Answer results (M27, T391)

One new start per arm, A → B → E. All 144 authenticated streams validated. No answer was graded until all three servers exited. Exact counts, not a human impression of generated prose:

| Task | A stock | B cold | E hot |
|---|---:|---:|---:|
| Python sandbox tests | 7/20 (35.0%) | 10/20 (50.0%) | **11/20 (55.0%)** |
| Applied math | 8/14 (57.1%) | 6/14 (42.9%) | 8/14 (57.1%) |
| Factual/API debugging | 5/14 (35.7%) | 6/14 (42.9%) | 6/14 (42.9%) |
| **Overall** | **20/48 (41.7%)** | **22/48 (45.8%)** | **25/48 (52.1%)** |
| Hit output cap (Python/math/API) | 15 (3/5/7) | 17 (2/8/7) | 15 (3/6/6) |
| Generated tokens | 65,962 | 67,004 | 62,067 |

| First vs second, wins/losses/ties | Python | Math | API | Overall | Exact two-sided paired p |
|---|---:|---:|---:|---:|---:|
| B vs A | 5/2/13 | 1/3/10 | 2/1/11 | 8/6/34 | 0.791 |
| E vs A | 6/2/12 | 1/1/12 | 1/0/13 | **8/3/37** | 0.227 |
| E vs B | 2/1/17 | 2/0/12 | 2/2/10 | **6/3/39** | 0.508 |

The paired test uses the binomial distribution over discordant tasks only, unadjusted and descriptive on this fixed local set. Four of E's five net extra passes vs stock were Python. E beat stock on P00, P02, P05, P14, P15, P18, M05 and D08; lost P11, P13 and M12. E beat B on P02, P15, M00, M11, D08 and D11; lost P08, D00 and D13. A task pass is all hidden tests or the exact answer key, not evidence the solution works universally.

**Length caveat.** Despite allowing 2,048–2,560 tokens, roughly a third hit the cap. All capped math/API streams lacked the requested final marker; B and E each supplied a passing fenced solution on P18 before hitting the cap. No responses were discarded or repaired. Post hoc, on the 28 tasks that ended naturally on all three arms, A/B/E scored 16/20/20 out of 28 respectively. This selected subset is not an unbiased alternative score. Completion within the budget matters, particularly for the apparent gain over B. One start per arm, possible trajectory effects, and a local rather than standardized test set limit inference.

| Routed exposure, quality run | B cold | E hot |
|---|---:|---:|
| Decode | 901,094 / 18,179,040 (4.96%) | 2,481,979 / 16,778,400 (14.79%) |
| Prompt | 186,514 / 2,849,760 (6.54%) | 409,010 / 2,849,760 (14.35%) |
| **All** | **1,087,608 / 21,028,800 (5.17%)** | **2,890,989 / 19,628,160 (14.73%)** |

All quality prompts fit the cutoff. Only E's hits are upgraded direct-official weights; A has no card assignments. 2,083 telemetry samples, 79.24 GiB peak, no swap/limit events, card 0 ≤70.657 °C sampled, 72 W, 1,350 MHz. Two clean parks, no new monitored kernel faults; ASR active and neither device held afterward. [Paired driver](../probes/bh_p150/paired6.py) and [scoring replay](../probes/bh_p150/table6.py). `.scratch/T391/live/complete.json` SHA-256 `b3385a53f5d16810ecd042e921602cfcaf100f81720e0b6fefd84cf928f64e37`; `.scratch/T391/results.log` (including all task scores) `ec67795e3ef247bc6f747bc6b01ac99499b4810dc0611c94f337b2e9730b6341`.

**Decision:** prefer E among the tested opt-in warm configurations when decode throughput is the priority. B remains competitive on prompt latency; stock starts much faster and wins 8k TTFT. No evidence of RAM savings at this budget. Do not claim a reliable quality improvement or attribute the gain solely to FP4. Pause for review before any larger base-pack download or daily-driver changes.
