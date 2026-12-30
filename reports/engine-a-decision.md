# T367 · Keep stock IQ1_M + IQ4_NL Engram

**M12 decision: inconclusive on quality; do not deploy Q6_K.** The [higher-fidelity Engram table](engine-a-pack.md) kept the speed but did not produce a repeatable answer gain. On 96 distinct prompts in two orders, stock answered **94/192** correctly and Q6_K **93/192**. The only repeatable pass/fail change was a retrieval miss with Q6_K. There is insufficient evidence for either a useful gain or a clear loss under the [frozen rule](engine-a-protocol.md). This is not an equivalence result.

## Paired answers

Four fresh Basalt starts on one RTX 5090, ASR active on the 4060 Ti. A = stock, B = Q6_K. Launch order **A forward, B forward, B reverse, A reverse**. Each start had 3 coding streams and 96 scored requests. All 396 requests completed without retries. The fixed grader received the case, text and stop reason, not pack labels. No rescoring or selection. Each category has 24 prompts per start, grouped in eight families.

| Correct | Stock forward | Q6_K forward | Stock reverse | Q6_K reverse | Net Q6_K |
|---|---:|---:|---:|---:|---:|
| Programming expressions | 24 | 24 | 24 | 24 | 0 |
| Reasoning | 3 | 3 | 3 | 3 | 0 |
| Instruction following | 2 | 3 | 2 | 2 | +1 |
| Catalog retrieval | 18 | 17 | 18 | 17 | −2 |
| **Total** | **47** | **47** | **47** | **46** | **−1** |
| Length stops, counted wrong | 8 | 8 | 7 | 7 | 0 |

- Forward: 21 text changes, one gain (I21) and one loss (L62). Reverse: 18 text changes, no gain and one loss (L62). Of 192 matched outcomes, 189 had the same correctness. Stock repeated all 96 correctness bits despite 14 text changes. Q6_K repeated 95/96 with 14 text changes. Stock warm rates were also within the repeatability limit.
- **Effect −0.52 percentage points**, 90% stratified family bootstrap **[−2.60, +1.04] pp**, exact one-sided family sign-flip **p = 0.75**. Only two of the 32 families had nonzero contrasts. The two orders are not independent samples. The rule required ≥8 net gains, positive in each order, no category below −2, p ≤ 0.05 and a positive interval lower bound. Only the category floor passed. Reversing the arms also failed the clear-loss test.
- The programming expression subset was at ceiling. Of 48 reasoning responses per model, 13 hit the 96-token cap; both also had two instruction length stops. Greedy, thinking off, short exact answers and synthetic retrieval are not a general-purpose quality evaluation. The result says nothing definitive about BF16 Engram. T366's sampled row error reduction (7.63% → 1.72%) was real but not a substitute for improved answers.

## Live serving

| Metric | Stock | Q6_K |
|---|---:|---:|
| Warm 2,048-token coding decode, pooled | **58.99 tok/s** | **59.47 tok/s** |
| Warm rates, forward / reverse | 57.77 / 60.26 | 59.45 / 59.49 |
| Draft accepted / offered, warm streams | 5,512 / 6,580 (83.8%) | 5,386 / 6,482 (83.1%) |
| TTFT short, median / p95 | 2.54 / 3.21 s | 1.90 / 2.78 s |
| TTFT retrieval, median / p95 | 6.78 / 7.32 s | 6.19 / 7.06 s |
| TTFT warm coding, median / max | 3.11 / 3.73 s | 2.69 / 2.90 s |
| End-to-end scored, median / p95 | 3.09 / 7.15 s | 2.51 / 6.75 s |
| End-to-end warm coding, median / max | 37.88 / 39.88 s | 37.14 / 38.40 s |
| Scored prefill / decode (tok/s) | 178.71 / 50.45 | 208.96 / 51.58 |
| Scored completion tokens / client elapsed sum | 3,472 / 744.09 s | 3,526 / 646.46 s |

Warm rates exclude S0 and prompt time: 8,192 tokens per arm divided by summed engine decode seconds. Q6_K reached **100.81%** of paired stock, exceeding both 54 tok/s and 90%. All six TTFT limits passed. These two starts per arm do not establish a durable speedup. The candidate had both middle starts; filesystem history, dynamic placement and generated paths were not independently randomized.

| Resource metric (forward / reverse) | Stock | Q6_K |
|---|---:|---:|
| Service PSS after S2, GiB | 63.456 / 63.460 | 63.565 / 63.565 |
| Service PSS after final, GiB | 63.575 / 63.577 | 63.734 / 63.735 |
| Engine process read_bytes since ready, GiB | 1,310.77 / 1,175.60 | 1,052.66 / 1,079.35 |
| Final expert reads into RAM | 26,296 / 24,686 | 25,036 / 25,083 |

Mean PSS delta **+0.107 / +0.158 GiB** at the two checkpoints, within the 1 GiB limit. All starts and their 24 extension reattachments per start matched: 30 primary / 55 total GPU slots, 213 RAM / 141 file homes per layer, 15 CPU workers. No peer or reported tier drops. This matches counts, not expert identities. Process I/O includes prefill and all sources; it is not an Engram byte counter.

**Where the latency differed.** Across the 192 scored prompts per arm, the engine's rounded prefill FFN spans summed to 647.66 s stock vs 550.20 s Q6_K. The separate Engram counters were 1.50 vs 1.78 s, with the GPU wait component rounding to 0 ms on every scored prefill. These are best-effort, overlapping measurements (`deepseek41/prefill.cpp:886–925`), not a decomposition of client time or proof of zero stalls. The lower observed TTFT is not evidence of a faster Engram lookup. If investigating latency, isolate prefill expert traffic before moving the lookup table.

## Configuration, evidence and rollback

- Unmodified T041 Basalt (`b9761d8d944888a0b8de5b568f7e4b24e1f1580d`), [T050 ISTA](basalt-ista-warm.md) vs [T366 private derivative](engine-a-pack.md). Only pack and private paths differed. Authenticated loopback, one slot, context 8192, vision off, DSpark active, FP8 KV, direct PLE, RAM/VRAM reserves 8192/2304 MiB, resident budget 59.50 GiB. No prompt reuse. Only contemporaneous controls, not the [M11 qualification](engine-a-baseline.md), entered this decision.
- Recorded one-shot invocation: `bash scripts/run_engine_a.sh --serve367 99cbfef80d1cc327f822f017387ba7aa5a76159f2553c43b5419ba1b352426a9`. Exit 0 in 1,909.70 s. Private `.scratch/T367/live/complete.json` SHA-256 `6d980a152e73d70372818e086252c44bda4bf178a4677a2302afa808c46ff2cf`, `postflight.json` `47a80ff722574a630f83688fb84aa8ba902d238a0aa7dca132e858df6772c1ee`. 1,400 pressure samples, slice peak 78.728 GiB, zero swap/max/OOM, sampled host available ≥17,178 MiB, GPU free ≥3,272 MiB and temperature ≤59.09°C. Clean teardown, no detected driver/AER fault, ASR active.
- **Offline replay, not a relaunch:** `.scratch/T042/venv/bin/python -IB probes/engine_a/result.py`. [Replay helper](../probes/engine_a/result.py) checked the exit marker, source seal and stored [guard](../scripts/engine_a_guard.py) replay against all four local receipts, including [decision logic](../scripts/engine_a_treatment.py). Descriptive JSON SHA-256 `6e2fd2d6a2b7610159e1c16b8f7feff26c579c0fbc57cabd49ee3048c5e9488c`. Both six-test suites passed. Local evidence is not a second live measurement.
- **Rollback:** none required. No serving default or original pack was changed; all four test servers exited. Keep `.scratch/T050/DeepSeek-V4.1-Flash-1214-GSQ-RCO-IQ1_M.basalt` as the serving pack. Do not substitute the private T366 derivative. Close this intervention without another sweep.
