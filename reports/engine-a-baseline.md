# T365 · Live IQ1_M baseline — GO to compatibility check

**The two stock starts agreed on pass/fail for 94/96 prompts.** 46/96 then 48/96, two gains and no losses when the order reversed. 19 answer texts differed (2 coding, 4 reasoning, 9 instruction, 4 retrieval), so text equality would be a poor readiness test. Warm long coding decode was **58.90 tok/s** pooled. This clears the [frozen M11 readiness rule](engine-a-protocol.md), not a quality improvement. Nothing about Q6_K has been measured here.

| Synthetic generated-answer category | Forward | Reverse | Length stops per start |
|---|---:|---:|---:|
| Programming expressions | 24/24 | 24/24 | 0 |
| Reasoning | 3/24 | 3/24 | 7 |
| Instruction following | 2/24 | 3/24 | 1 |
| Catalog retrieval | 17/24 | 18/24 | 0 |
| Total | 46/96 | 48/96 | 8 |

Each category comprises eight related families. These are deliberately short non-thinking answers (cap 96), not open-ended reasoning or a score on public leaderboards. The coding **expression** subset is at ceiling; it cannot measure improvements here. Verbatim transformation and numeric tasks penalize extra prose; 9 of the 14 *completed but incorrect* reasoning answers each start were single integer strings, so format/length alone does not explain the low scores. No rescoring. Two starts do not estimate long-run variance or guarantee sensitivity to a small effect. Startup and question order vary together.

| Live metric | Forward | Reverse |
|---|---:|---:|
| Warm queue/scheduler coding: 4,096 tokens per start | 59.21 tok/s | 58.59 tok/s |
| Draft tokens accepted/offered on these streams | 2,745/3,373 | 2,598/3,137 |
| Generated tokens on the 96 scored cases | 1,818 | 1,824 |
| Pooled decode on those cases, excluding prompt time | 48.54 tok/s | 49.72 tok/s |
| Pooled prompt processing on those cases | 214.76 tok/s | 213.10 tok/s |
| End-to-end median / p95 on scored cases | 2.49 / 6.70 s | 2.40 / 6.94 s |
| Service PSS after S2 / after final question | 63.458 / 63.574 GiB | 63.460 / 63.576 GiB |
| Engine process read_bytes delta from ready through final | 1,019.50 GiB | 1,029.80 GiB |
| Expert reads into RAM, final cumulative count | 25,380 | 25,209 |

Pooled client TTFT median/p95: **1.80/2.65 s** short, **6.33/7.00 s** on ~2.28k-token retrieval, **2.66/2.76 s** on the four speed streams. Long retrieval dominates aggregate prompt tokens. Read bytes cover all sources, including prompt work; they do not measure Engram I/O alone. No cached prompt tokens, out-of-scope requests or placement differences were detected: both launches and all 24 extension reattachments each showed 31 primary / 55 total GPU, 213 RAM, 140 file; identical counts don't imply identical dynamic ownership. T041 stock, T050 ISTA IQ1_M + IQ4_NL, 59.50 GiB resident ceiling, unchanged speculation, direct PLE, FP8 KV, RTX 5090 only, ASR active.

**Evidence:** `bash scripts/run_engine_a.sh --serve365 fd0adad7070fe4a3385eb429c6238fb76c43cd6e7cca0e36afc2be7de8ce39cc`, one launch, same 497-source seal as [T364](engine-a-smoke.md), exit 0, 897.20 seconds including load, warmup, both fresh starts and postflight. `.scratch/T365/live/complete.json` SHA-256 `59f2723b1bf286d1336f79b44ff005eb5328ae75d3dc23fe8ce749ea093bedc6`, postflight `f2525bd2ccd41e38b12d165cf219f03614b458f53789b7b5a671702914e5d45b`. Rechecked exit marker, seals and full local replay via `engine_a_guard.verify`. 670 pressure samples, 76.974 GiB aggregate slice peak, zero service swap/max/OOM, minimum sampled host available 17,279 MiB and GPU free 3,275 MiB, max GPU 59.24°C, clean teardown. This does not establish immunity to unsampled events.

**Decision:** proceed only to T366 verification. T367 needs *fresh* paired controls; cannot claim that beating 46 or 48 individually, or beating this historical speed alone, is sufficient. No change to the suite or thresholds.