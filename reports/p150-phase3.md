# P150a Phase 3 — real ISTA banks and BhP150Peer

**GO for warm decode on card 0; PIVOT for long prefill.** The [matched serving test](#t378--matched-serving-m18) measured **56.54 → 69.95 tok/s (+23.7%)** and **41.8% fewer logical expert refills**, but slower 8k TTFT, longer startup and no host RAM relief. No deployment default changed.

**Hardware limit — card 0 only.** Card 1 (`19:00.0`) logged an AMD-Vi I/O page fault and failed a merge check. It also failed with DMA allocation disabled. Keep it quarantined. Card 0 (`49:00.0`) independently passed the full 1,500-expert load and boundary checks. Stock ISTA remains unchanged.

## T373 — CPU bank complete

From the repo root (commands recorded for provenance, outputs already exist):

```sh
systemd-run --user --wait --pipe --collect --working-directory="$PWD" -p MemoryMax=6G -p MemorySwapMax=0 -p LimitCORE=0 -p Nice=10 python3 probes/bh_p150/bank.py 2 .scratch/T373/mini
umask 077
systemd-run --user --unit=p150-bank373 --collect --working-directory="$PWD" -p MemoryMax=6G -p MemorySwapMax=0 -p LimitCORE=0 -p Nice=10 -p RuntimeMaxSec=900 -p UMask=0077 -p StandardOutput=file:"$PWD/.scratch/T373/full.log" -p StandardError=inherit /usr/bin/python3 -B probes/bh_p150/bank.py 75 .scratch/T373/full
```

[Builder](../probes/bh_p150/bank.py) and [bridge](../probes/bh_p150/bank.cpp): local T050 IQ1_M pack, all 40 layers, five IQ source types, T003 profile ranks 245–319 inclusive (zero-based) selected to target the file tier, not guaranteed file misses after migration. T003 GGML decode → archive BFP4 `gsq_opt=true` strips → [four quarters at load](../probes/bh_p150/quarter.hpp). Native router, shared experts, and other weights not touched. Private bank, not a distributable model. Full build 125.227 s, systemd peak 6G including file cache. Separate 36.263 s readback under 3G confirmed all 3,000 profile IDs, full payload SHA and byte equality to the mini bank for both initial slots at every layer. Not an independent quantizer or signed provenance check.

| Bank | Bytes | SHA-256 bank.bin |
|---|---:|---|
| 80, mini | 1,592,524,800 | `231bcce28960347ff2c3383e4a3118b05c55c8192a4fe4fa14d7b1250de49e11` |
| 3,000, full | 59,719,680,000 | `08789c67f0febc66a0a592141e47b65575b66957e6572fe40ccc0fb92b279ee2` |

## T374 — single failed device attempt

Historical commands: `bash probes/bh_p150/build.sh`, `python3 -B probes/bh_p150/run.py peer`. Firmware `e3f8cdd5…`, host `1712ac44…`. [Backend](../probes/bh_p150/bh_peer.cpp) owns snapshots and a single worker, dispatches by layer 0–19 / 20–39, and returns one weighted vector per token. [Check](../probes/bh_p150/peer_test.cpp) uses the **mini bank only**, deterministic synthetic activations, empty and overlapping routes across six rows, quarter-weight replication, and T512 prefill. Comparison target: <5% relative L2 per nonempty row vs a CPU full-width packed proxy at layer boundaries, otherwise independently dispatched singletons; zero on empty rows. This does not test Basalt Tier merge or end-to-end quality.

- Both endpoints Gen4 ×4 over shared USB4; 120 workers and 120 NCRISCs each, KMD NoC DMA 1 MiB per device. 800→1350→800 MHz observed, peak 57.327 / 55.148 °C, no thermal trips. Each initialized 160 quarter slots at 622,080 B per channel, capacity 6,337 quarters vs planned 6,000. Mini loaded in 1.883 s. **Full bank never loaded on hardware.**
- Card 0 reached layer 19 (128 decode calls incl. singleton controls, 20 prefill calls). Worst boundary CPU-proxy discrepancy 1.024%. Diagnostic only; the trial as a whole failed. Card 1 completed one reported decode call (6 logical hits), **zero** prefill calls. Layer 20 failed `merge mismatch` before the checker printed a residual. Failure was not a timeout. Both devices reported parked; service exited **1** after 3.885 s, 299.9M peak, 0 swap. Endpoint AER remained zero, heartbeats advanced, no holders after close, ASR active. These observations do not clear the fault.

```text
Dec 26 10:53:15.919659 kernel: tenstorrent 0000:19:00.0: AMD-Vi: Event logged [IO_PAGE_FAULT domain=0x001b address=0x3e5d2c0 flags=0x0000]
Dec 26 10:53:16.477313 systemd: p150-phase1.service: Main process exited, code=exited, status=1/FAILURE
```

Evidence: `.scratch/T368/peer-1798249991867179113.log` SHA-256 `e05c4f01556cd21b83371b87aea76336b69d4e8e89cdf5d88be43ad8b7286800`. `journalctl -k -b --since '@1798249990' -g 'IO_PAGE_FAULT' --no-pager -o short-precise`. The event preceded process exit; no per-command kernel timestamp or IOVA base was captured, so neither exact transaction nor causality is established. Phase 1 dual echo was not a dual compute test.

## T374/A002 — isolation and card 0 release (M15)

KMD 2.12.0 uses top-down DMA allocation. Neither this nor the original fault address identifies the failing transaction. [Transport changes](../probes/bh_p150/transport.patch) add a true no-allocation mode, DMA range and base checks, command diagnostics and first-input readback. `bash probes/bh_p150/build.sh` produced host `b4d656308672cdd4f9ee1d71774bf7118c1f81def5d694207b1434e82c560819`. Historical commands: `python3 -B probes/bh_p150/run.py bar1`, then `dma0`, then `fulldma0`. The [launcher](../probes/bh_p150/run.py) no longer admits card 1. Raw logs in `.scratch/T374/{bar1,dma0,fulldma0}.log`.

- Card 1 alone, BAR only: L20/T6, 6 hits; expected first values `0.0196623, 0.0842674, -0.0303547, 0.0269592`, observed zeros, row 0 relative L2 **0.999079**. Exit 1, no new kernel event. Not a valid latency measurement. DMA isn't necessary to reproduce a bad result. Stopped before solo DMA or another dual attempt; neither the underlying issue nor the earlier fault is resolved.
- Card 0 alone: mini and full trials each saw IOVA `0xffe00000`, NoC `0x13fffffffff00000`, 1 MiB allocation, exact 61,440-byte first input. **29,859,840,000 B in 33.681 s** for the full half-bank (6,000/6,337 quarter slots). Full run: 128 decode calls / 228 pairs and 20 prefill calls / 10,240 pairs. Max boundary relative L2 vs packed CPU proxy 0.948% L0 and 1.024% L19, both paths. A sampled dispatch test, not verification of all 1,500 outputs. 692 samples, peak 1,350 MHz, 65.017 °C, 64 W, no trips. Both trials closed cleanly with no new kernel entries. IOMMU remained enabled, ASR active, no card reset or 4060 Ti intervention.

## T375–T376 — first live 5090 + P150a Basalt smoke (M16)

**GO to matched testing, not deployment.** [Private overlay](../probes/bh_p150/overlay.py) on T003 `b9761d8d944888a0b8de5b568f7e4b24e1f1580d`, [prefill patch](../probes/bh_p150/prefill.patch), [build](../probes/bh_p150/link.sh), [runner](../probes/bh_p150/serve.py). From the repo root after T374:

```sh
python3 -B probes/bh_p150/overlay.py
systemd-run --user --unit=p150-link376 --collect --working-directory="$PWD" -p MemoryMax=20G -p MemorySwapMax=0 -p LimitCORE=0 -p Nice=10 -p RuntimeMaxSec=1500 -p UMask=0077 -p StandardOutput=file:"$PWD/.scratch/T376/link.log" -p StandardError=inherit /usr/bin/bash probes/bh_p150/link.sh
# After link and copying the matching runtime tree:
.scratch/T042/venv/bin/python -IB probes/bh_p150/serve.py --dev
```

The private ELF SHA-256 is `67098178ebaa7d4563b42003ae166ab8705e03aa3c662910a4393fe187654c73`. Its version string (`920573d662-dirty`) comes from the enclosing lab Git checkout, not the Basalt source revision. Two initial launch attempts stopped in frontend doctor before engine startup: missing `data/flags.toml`, then `tools/model_file.py`. Copied runtime files from T003; build script now includes them. No stock files changed.

The private ExpertTier verifies 40×75 profile IDs and opens only card 0. On a hit the host snapshots router weights and activations, submits one job before local lookup, excludes selected routes from reads and CPU/CUDA computation, and joins the peer's weighted sum via mapped staging before the CUDA reduction. Prefill is synchronous: remove selected groups, mark their slots skipped and seed the final reduction with the returned sum. Prefetch can still read unused bytes. Chunks above 2,048 fall back to stock, as do unowned layers. The existing `second card` statistic is for CUDA peers, **not** the P150a.

Evidence: `.scratch/T376/smoke-1798252138160283763/{trace.log,dev,complete.json}`; receipt SHA-256 `3d42721ff3d2377a1425b9720a20b6308bf56d2cd40a0acfeb7d593d8d10b927`. Five authenticated development streams, T050, DSpark on, FP8 KV, direct PLE, 8,192 context, 59.50 GiB resident budget; 30 primary / 55 attached GPU, 213 RAM, 141 file per layer. Bank load 38.033 s. Peak cgroup 70.46 GiB of 82, no max/OOM/swap, card 0 sampled peak 68.99 °C, unchanged fault history, clean park and server exit 0. ASR remained active.

| P150a work | Calls | Routed pairs | Worker µs | Join µs |
|---|---:|---:|---:|---:|
| Decode | 2,583 | 5,367 | 508,167 | 64,113 |
| Prefill | 80 | 4,599 | 276,849 | 311,789 |

Worker and join times overlap. The first 512 generated tokens ran at 46.4 tok/s; **not warm throughput**. The 2,288-token prefill chunk used stock fallback, not P150a. 2,683 logical expert reads remained. This smoke verifies serving and dispatch, not exact merge parity, RAM relief, quality, or a speed comparison.

## T377 — live merge check and split prefill (M17)

**GO to comparison.** After `overlay.py`, run `python3 -B probes/bh_p150/extend.py`, then the same guarded link (unit `p150-link377`, log `.scratch/T377/link.log`) and `serve.py --dev` with the new build pin. T376 ELF saved in `.scratch/T377/bin/`; updated private engine at `.scratch/T376/bin/basalt`, SHA-256 `599aafb2b04ab842a7486099884bc2e4322b75b794bb291b5112eee92161527b`. [Extension](../probes/bh_p150/extend.py) splits each eligible prefill into at most 2,048-token spans; a no-hit span contributes zeros rather than stale activations. [Audit](../probes/bh_p150/merge_check.hpp) enabled only with `BH_VERIFY`, not during measurement.

- Live host FMA reconstruction from CUDA row values, router weights, P150a weighted return and shared output (decode), in kernel order. Compared all 5,120 floats per sampled row bit for bit. Checked bank membership against local exclusions, prefill row uniqueness and decode weight staging. This establishes **reduction parity on sampled calls**, not BFP4 equality to original IQ weights, independently regenerated expert outputs or quality neutrality.
- Decode: 24 checked calls, T=1 through 6 with hits and unowned L20 controls, 504 assignments / 38 offloaded, 84 exact rows. Prefill: 15 checked calls L0/19/20, T=62,65,92,113,2288; 47,160 assignments / 4,610 offloaded; 51 exact rows including both sides of the 2,048 boundary. Total: **691,200 floats, zero mismatches**. The 2,288-token case now uses both spans. Longer 8k service still needs measurement.
- Five streams completed, 2,679 peer decode calls / 5,289 pairs, 120 prefill calls / 63,209 pairs. 70.95 GiB peak, 69.119 °C sampled peak, no pressure, new kernel fault or shutdown failure. Evidence `.scratch/T377/audit-1798252494027879888/complete.json`, SHA-256 `62058af8fa8691937f41d2e94bd8c4f29076b16bf744ede53b858bd773d55254`. Diagnostic timings include host checks; do not compare them with stock.

## T378 — matched serving (M18)

**GO for sustained single-user decode.** Both matched pairs gained speed (+22.65%, +24.82%). **PIVOT for long prefill:** the 8k regression and startup cost make this a workload choice, not an unconditional replacement. Keep stock for cold starts and long-prompt-first workloads. A next test should compare stock prefill on large chunks with the accelerated decode path, not assume the 8k cost is necessary. No dual-card or larger-pack inference was tested.

```sh
umask 077
.scratch/T042/venv/bin/python -IB probes/bh_p150/workload.py --freeze
# Pin emitted workload SHA in workload.py before launch. Files are exclusive-create.
sha256sum probes/bh_p150/{serve,workload,paired}.py .scratch/T378/prompts.json >.scratch/T378/start.sha256
.scratch/T042/venv/bin/python -IB probes/bh_p150/paired.py --pair
# After PASS T378:
.scratch/T042/venv/bin/python -IB probes/bh_p150/summarize.py --answers
# Record rubric decisions by content hash in review.json, then:
.scratch/T042/venv/bin/python -IB probes/bh_p150/summarize.py
```

[Workload](../probes/bh_p150/workload.py) `d5bd4643655c765fb76d79e32e37a2b04976875ea76ccf1da186496ba17ddaa0` · [runner](../probes/bh_p150/paired.py) · [replay](../probes/bh_p150/summarize.py) · [ratings](../probes/bh_p150/review.json). Evidence `.scratch/T378/live/{0,1,2,3,trace.log,complete.json}`; complete SHA-256 `36142f13ba75b1fc40a310e3df36d547720617747037afef732327b812bff245`. Four fresh servers, one at a time: **A** T041 stock vs **B** T377 card 0 (`BH_VERIFY` off), same T050 stock pack and T376 settings. 5090 + Ryzen 9950X, DSpark enabled; 30 primary / 55 attached, 213 RAM and 141 file in every start and reattachment. No cache shrink or alternate eviction. 68 authenticated greedy non-thinking requests, zero prompt reuse. Each start: 512-token warm-up, 1,536 tokens Python async merge and 1,536 Rust B-tree, then 14 questions in matched forward or reverse order. Pooled warm rate is 6,144 generated tokens per arm divided by total engine decode seconds, excluding warm-up. Long generations are speed samples, not code quality grades.

| Start | Warm tok/s (Python / Rust) | 2,047 TTFT s / prompt tok/s | 8,000 TTFT s / prompt tok/s | Expert refills | Request reads GiB | PSS after warm / final GiB |
|---|---:|---:|---:|---:|---:|---:|
| A forward | 56.03 (55.58 / 56.48) | 17.54 / 117.4 | 14.10 / 569.5 | 23,100 | 347.36 | 63.453 / 63.500 |
| B forward | 68.72 (67.96 / 69.50) | 13.67 / 150.7 | 16.64 / 481.9 | 13,146 | 217.55 | 63.458 / 63.579 |
| B reverse | 71.22 (71.21 / 71.22) | 15.01 / 136.6 | 16.91 / 474.1 | 13,427 | 233.79 | 63.468 / 63.618 |
| A reverse | 57.06 (59.28 / 55.00) | 18.59 / 110.3 | 14.75 / 544.3 | 22,568 | 356.82 | 63.455 / 63.509 |

- Mean TTFT **18.07 → 14.34 s** at 2k, **14.43 → 16.78 s** at 8k. These are different code reviews and different engine plans: two chunks (1,024 + 1,022) vs one 7,999-token chunk with 5,331 to layer 20. Compare arms **within** each prompt. Mean of per-start short-question medians 1.98 → 1.29 s. Warm draft acceptance averaged 83.0 → 86.1%; generated paths differ, so these are whole-service effects, not an isolated kernel speedup.
- Mean unbuffered expert refills **22,834 → 13,286.5**, not zero. Engine `/proc` read_bytes from ready to last request **352.09 → 225.67 GiB (−35.9%)**, warm pair alone **97.28 → 57.51 GiB**. These include nonexpert reads and OS caching effects, not device-level NAND counts. Startup reads separately **79.18 → 106.64 GiB**; mean time to ready **27.57 → 65.01 s**, including 38.13/37.96 s to load the bank. Summed request wall times averaged 158.00 → 129.29 s; with startup and shutdown the full 17-request sessions actually averaged **190.55 → 199.61 s**. Process-tree PSS at final +0.094 GiB. No memory saving claimed.
- **14/14 on all four starts**, using the frozen content criteria for six debugging, six factual and two repo-reading questions. Reviewed 30 distinct answer texts by hash without arm labels. Both C++ variants say to reserve before taking the pointer, but also add an imprecise “or before the push”; only reserving before taking the pointer is safe in general. The rubric credited the explicit correct recommendation. Only 7/14 and 8/14 matched verbatim across the pairs. This small, saturated screen does **not** establish quality equivalence or improvement. No generated code executed.
- B forward/reverse: 21,618/21,225 peer decode calls (44,226/44,718 pairs), 420/420 prefill calls (149,779/149,895 pairs). Card 0, 120 workers, Gen4 ×4 endpoint over shared ASM4242 Gen4 ×2 USB4 uplink, KMD NoC DMA 1 MiB. Sampled 800→1,350→800 MHz, peak 69.119 °C, 74 W. 504 pressure samples, 74.17 GiB peak, minimum host available 16,951 MiB; zero swap/max/OOM, no AER, new IOMMU or Xid events. All servers exited 0, both peer runs parked, no remaining holders. Card 1 never opened; ASR active throughout.
