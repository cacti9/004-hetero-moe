# Phase 9 · Serial binding and dual P150a serving

**Two cards reached 100.31 tok/s vs 81.33 on one** for warm IQ1_M coding. The second card added 43 s of startup and did not beat the one-card answer score (21 vs 25 of 48). Keep `speed` for general use; choose `speed2` for sustained throughput or `ram2` for 92.03 tok/s with 5.85 GiB less process memory. [Operator guide](p150-final.md) · [Directive §0G](../ADVICE.md). No default change.

## 9A · T398

The operator's PCIe rescan reversed the device nodes. The logical order is A = `0000040331924050` (currently node 1, `49:00.0`), B = `000004033192413D` (node 0, `19:00.0`). Slot numbers in `GRID` and peer stats are not Linux minors. No further rescan or reset was issued.

[Resolver](../scripts/p150_binding.py) and [device transport](../probes/bh_p150/serial9.hpp) require unique requested serials, type `p150a`, real character nodes, matching sysfs major/minor and `/sys/dev/char` identity. The driver open uses an O_PATH anchor and revalidates the set before and after open, including `fstat` and KMD PCI identity before any power changes. The supervisor checks the engine's exact device FD set, mapping stability and hardware state. No fallback to a different card. Do not unplug or rescan during use. The one-card ELFs only authorize A; the stock mode still bypasses all TT selection.

`python3 -IB probes/bh_p150/serial9.py` reproduced T388, T392 and T394 byte-for-byte as controls, then relinked the same objects with just the device transport changed. `python3 -IB scripts/install_p150.py --serial-upgrade` checked the existing runtime trees and atomically replaced each peer ELF with its [pinned version](../scripts/install_p150.py). No change to model, bank, frontend, or v1 manifest. All four preflights and six offline guard tests passed. The C++ resolver-only check returned the expected A,B node order and rejected empty, duplicate, unknown and reversed lists.

[Speed smoke](../probes/bh_p150/smoke9.py): authenticated HTTP 200, correct `19`, ready 68.89 s, no drops, SIGTERM park, exit 0. Inotify across both nodes observed only **A on `/dev/tenstorrent/1`**. `.scratch/T398/speed.json` SHA-256 `5978f6a7e7a830ea0343fe44a40c4f8f613fc92339adca7b77c1e3de528ce4c7`.

## 9B · T399 — PASS after rescan

[Preparation](../probes/bh_p150/prepare9.py) rehashed T384 and selected its first two real experts per layer, using 796,262,400 B per card. [One-shot supervisor](../probes/bh_p150/qualify9.py) and [test](../probes/bh_p150/qualify9.inc) ran B solo, then A+B alternating even/odd layers in a single process after the solo gate passed. **The one-shot is consumed; do not rerun.** One credit per command with serial, thermal, IOMMU, heartbeat, AER and journal checks. Clean idle before and after each stage. Both KMD first-input readbacks matched all 61,440 B. No new fault or thermal trip; endpoint AER totals zero. Peak cgroup 203.1 MiB without swap, ASR active.

| Stage | T=6 decode | T=512 prefill | Worst relative L2 vs CPU, either path | Max °C among active cards | Park |
|---|---:|---:|---:|---:|---|
| B only | 128 | 20 | 1.0964% | 57.07 | yes |
| A+B alternating | 128 each | 20 each | 1.0964% | 60.66 | both |

Every returned row was checked against the full-width packed CPU proxy (inactive rows required exact zeros), below the strict 2% threshold. Synthetic input windows repeat with two decode coefficient scales. This qualifies the reset state for the next experiment; it does not establish the cause of T374 or prove reliability across resets. No large-bank, throughput or answer claims from this test. Logs `.scratch/T399/{solo,dual}.log` SHA-256 `d8a82c82754168877c9aba8a032cc2a9b89c08679ee8d4d9bd5898f9af4f26d9` and `2924610564ee20c4a51f2398153a122203e3fb1cc5f3e22826c0741b9b17c69e`.

## 9C · T400–401 — 75 exclusive experts per layer

[Bank assembly](../probes/bh_p150/bank9.py) reused T384's 1,500 records, pinned index, headers and local L0. Only the complementary ranks (93–129 even, 92–129 odd, inclusive) were added: 2,710 range jobs, 27,505,336,320 B remote payload. An early seal refused the incomplete download; after completion the ledger and source passed verification. Four sampled expert outputs had cosine 0.992884–0.993589 against the official FP4 CPU proxy. The 12 sampled projection alignments with the local IQ pack were 0.822–0.984 vs ≤0.00224 absolute for adjacent-ID controls. These are packing checks, not answer scores.

The combined layer-major bank covers profile ranks 55–129 on all 40 layers. `.scratch/T400/dual_hot/` contains 3,000 GSQ BFP4 experts, **59,719,680,000 bytes** (55.62 GiB), SHA-256 `b6f947c3ef5b0e2290ed45860e366a30e83e97e1ed9d874583e0625ad7595c64`; IDs `64ae1059b4850b9db416cfa8897518a6f61454b0736cffc719918928941e221d`; manifest `a4aa62eb79fc1b0c1535f5cfd96543cb61bd69b7ac3833c44e6d273ae1967bd0`. No prior banks retired. 194 GiB free after deployment.

[Dual build](../probes/bh_p150/dual9.py) keeps one card per layer: **A even, B odd**, 20 layers and 29,859,840,000 B each. This avoids concurrent same-layer peer traffic; no claim of invariant USB4 latency. Each start checked serial bindings, device opens, all 40 parity and home records, GPU attachment counts and card shutdown. Duplicate-first stays on. Exclusive homes (GPU primary / RAM / card / file) were **30 / 213 / 75 / 66** for `speed2`, **30 / 192 / 75 / 87** for `ram2`, **16 / 156 / 75 / 137** for `iq2-dual`. Dynamic GPU copies are not extra homes. A file home does not imply a read on every hit.

T401 `speed2` with `BH_VERIFY` passed five dev streams. At L0/19/20/39, 91 sampled reductions covered 64,428 route-mask entries and **1,669,120 bit-exact output floats** vs host merge, including mixed decode, eligible prefill and the 2,288-token fallback (zero peer hits). This tests the weighted merge, not equality to single-card or original model logits. Both peers parked. Receipt `.scratch/T401/audit/complete.json`: `fc7979aff070830845bf4d8c33b154663979daad7ebbb4bd8537c069e2b294e4`.

## T402 · Matched warm serving

[Driver](../probes/bh_p150/matched9.py) ran one server at a time, single → dual → dual → single per budget. Each arm had one forward and one reverse T389 start (17 streams each; fixed warm-up and two 1,536-token coding streams first). **12 starts, 204 validated streams**. No audit instrumentation during timing. Warm rate pools generated tokens over engine decode time. TTFT is client time to first token; short is the mean of per-start medians, 2k and 8k each have two observations per arm. Other time, memory and I/O columns are means. These are descriptive measurements, not precision estimates.

| Pack / budget | Cards | Warm tok/s (change) | Short / 2k / 8k TTFT s | Ready s | Client sum s | Full session s | Final PSS GiB |
|---|---:|---:|---:|---:|---:|---:|---:|
| IQ1_M 59.5 | 1 | 81.33 | 0.86 / 10.94 / 14.57 | 69.37 | 105.42 | 180.10 | 63.57 |
| IQ1_M 59.5 | 2 | **100.31 (+23.34%)** | 0.62 / 7.35 / 15.36 | 112.24 | 85.31 | 203.18 | 63.56 |
| IQ1_M 53.5 | 1 | 74.41 | 0.98 / 13.12 / 16.08 | 67.13 | 119.35 | 191.46 | 57.71 |
| IQ1_M 53.5 | 2 | **92.03 (+23.67%)** | 0.73 / 8.71 / 16.59 | 110.19 | 94.47 | 209.84 | 57.71 |
| IQ2 59.5 | 1 | 47.72 | 1.94 / 17.91 / 15.30 | 57.52 | 168.82 | 232.07 | 64.32 |
| IQ2 59.5 | 2 | **63.25 (+32.54%)** | 1.31 / 14.33 / 15.55 | 101.62 | 132.83 | 240.23 | 64.32 |

Both dual starts beat both matched single starts in warm decode at each budget. The extra 43–44 s of startup outweighed the 20–36 s client savings on **every** 17-request session comparison. Short and 2k TTFT improved, but 8k TTFT rose 1.6–5.4%. Chunks over 2,048 tokens bypass the cards. At fixed budget, adding a card did not materially reduce final process-tree PSS. Reducing the dual RAM budget saved 5.85 GiB and still beat one card at 59.5 GiB on warm decode.

| Mode | RAM refills | Request reads GiB | Warm reads GiB | Decode A / B % | Decode total % | Eligible prefill % | All routed % |
|---|---:|---:|---:|---:|---:|---:|---:|
| speed | 8,799.5 | 161.46 | 33.93 | 15.96 / — | 15.96 | 14.71 | 9.11 |
| speed2 | 3,955 | 99.24 | 13.29 | 14.01 / 14.35 | 28.36 | 26.92 | 16.52 |
| ram | 13,016.5 | 211.96 | 50.29 | 15.89 / — | 15.89 | 14.73 | 9.13 |
| ram2 | 6,294.5 | 130.89 | 22.37 | 14.05 / 14.26 | 28.30 | 26.92 | 16.55 |
| iq2 | 34,339.5 | 535.21 | 202.33 | 15.65 / — | 15.65 | 14.43 | 9.10 |
| iq2-dual | 19,906 | 342.26 | 107.39 | 13.80 / 14.26 | 28.06 | 26.56 | 16.44 |

Refills are the tier's unbuffered expert counts. Reads are Linux engine `read_bytes` deltas ready→last and post-S0→post-S2, not drive telemetry or startup. Exposure counts logical routed pairs, not tokens or kernel calls; a wide decode can use the prefill kernel. Denominators pool both starts. Eligible prefill excludes above-cutoff assignments; all-routed includes them. Per-card pairs reconciled with physical totals. 1,479 telemetry samples, max 79.47 GiB cgroup including cache, maximum observed card temperature 68.48°C, no drops, swap or limit events.

## T403 · Frozen answers and deployment

One `speed2` run used exactly the T391 payloads and caps (digest `6acd85df36831554edfd89298e60e0b2a11f5e8bdc0c3634604db1b88e9f6500`). The frozen grader ran only after clean exit, using [sandbox6](../probes/bh_p150/sandbox6.py) for generated Python. Comparison is paired by task against the **prior T391** one-card run, not a contemporaneous randomized trial.

| IQ1_M 59.5 | Python /20 | Math /14 | API /14 | Passed /48 | Hit cap |
|---|---:|---:|---:|---:|---:|
| Single T391 | 11 | 8 | 6 | **25** | 15 |
| Dual T403 | 8 | 6 | 7 | **21** | 18 |

Dual won 5, lost 9 and tied 34 (two-sided exact paired sign test p=0.424). Five losses hit the cap (P03, M00, M07, M11, D08); four ended normally. No rescoring. The extra coverage **did not improve observed passes** and this sample establishes neither equivalence nor a general degradation. Decode exposure A/B 13.05/13.66%, combined 26.71%, overall 26.54%. No answer suite on `ram2` or `iq2-dual`. The run passed 48 streams, 522 telemetry samples, 65.31 GiB peak, max 69.25°C, both parked.

**Replay without serving:** `python3 -IB probes/bh_p150/table9.py LABEL` for `audit`, `speed`, `ram`, `iq2`, `quality`. The four result tables reproduced byte-for-byte. SHA-256 of `complete.json` under `.scratch/`:

- `T402/speed`: `d8123a1f12ae93fba6a092a0b75c4b5b69286c1a6bc61616b2b6add61caab247`
- `T402/ram`: `0b2a70bb0c8c3b197c5d751962a773b86cf09d88427813d8640600f952250bb2`
- `T402/iq2`: `2d159c27584050b8af75abd87836466dce50171225ed6e7c8148c1da65d1602e`
- `T403/quality`: `ad4b69f340ea8cb4d2c858bdbc5e4041122fded2241819b2d60af8307f86ee5e`

All seven launcher preflights and six offline tests passed. Each dual mode returned authenticated HTTP 200 with `19`, then parked both cards on SIGTERM, removed its session key and exited 0. Inotify observed exactly A and B. [Launcher timings and commands](p150-final.md). ASR remained active; no 4060 Ti work, no server left running. **Stopped for Control Tower review.**
