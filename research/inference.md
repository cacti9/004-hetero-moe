# Engine A · Live inference decision

**[Keep stock Basalt + ISTA IQ1_M + IQ4_NL](../reports/engine-a-decision.md).** Q6_K Engram maintained throughput but did not improve generated answers. Use the RTX 5090 alone for Basalt. Leave the desktop unchanged and ASR active on the 4060 Ti. No extra RAM.

| Milestone | Tasks in order | Exit |
|---|---|---|
| **M11 · Live stock baseline** | [T363 freeze](../reports/engine-a-protocol.md) → [T364 smoke](../reports/engine-a-smoke.md) → [T365 stock repeat](../reports/engine-a-baseline.md) | GO: 46/96 then 48/96, 94/96 pass/fail agreement, 58.90 warm coding tok/s. |
| **M12 · Q6_K Engram decision** | [T366 verify and build](../reports/engine-a-pack.md) → [T367 paired comparison](../reports/engine-a-decision.md) | Inconclusive on quality; retain stock. Q6_K 93/192 vs stock 94/192, warm coding 59.47 vs 58.99 tok/s. |

**Stop this intervention.** Across two orders of 96 distinct prompts, the lone instruction gain did not repeat; the same retrieval loss did. No clear loss or useful gain. Matched placement, speed, latency, memory and reliability checks passed. No default was changed. A different intervention requires a new decision and fresh held-out cases, not another arm in M12.

## Decision criteria

- Generated answers, not forced-token agreement or local tensor error. Freeze coding, reasoning, instruction-following and retrieval tests before scoring. Specify useful effect, grading, uncertainty, category regressions and failure handling in T363.
- Compare fresh stock and candidate runs with the same server, speculation, placement policy, KV, direct PLE, prompts and settings. Report actual placement, TTFT, tail latency, prefill, decode, memory, disk activity, draft acceptance and reliability. Historical [~60 tok/s](../reports/basalt-ista-warm.md) is context, not the control.
- Adoption requires a credible useful quality gain, **both ≥54 warm decode tok/s and ≥90% of paired stock**, plus the frozen latency, memory and reliability limits. Do not tune on the scored cases.
- [ISTA's benchmark](https://huggingface.co/ISTA-DASLab/DeepSeek-V4.1-Flash-1214-GSQ-RCO-GGUF) used BF16 Engram, not the distributed IQ4_NL table. That leaves an unanswered question, not proof of a loss. Q6_K from T042 is a candidate, not a BF16 reproduction. Reject uncertain 1214 identity, row semantics or pack compatibility. Check peak disk before building; no second fallback format in this milestone.

## Prior phase decisions

M01–M03 and M05–M07 are historical feasibility and control work. M04 BFP2_B remains deferred, not disproven. M08 decision: **retain stock; defer heterogeneous deployment**. [Cache savings](../reports/ista-cache-price-device.md) were confined to frozen placement; no measured serving advantage yet from P150a. M09 exact IQ execution is [blocked on provenance](../reports/iq-build-once.md). M10 local quantization improvements did not establish better answers; the [fresh capture failed](../reports/gsq-cross-stop.md). T362 is an unexecuted draft. Closing these investigations as phases does not validate their hypotheses.

Keep [the portfolio](portfolio.md) for evidence and open questions. T367's prefill time varied mostly in the feed-forward spans, not in measured Engram wait. This suggests where to measure if targeting latency; it does not establish a cache or P150a win. No further intervention is queued.
