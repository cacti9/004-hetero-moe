# DeepSeek V4.1 Flash 1214 on RTX 5090 + two P150a cards

The headings below are provisional phases, not campaign IDs. Start with campaign M01 (hardware, formats and capacity), M02 (engine and baseline), then M03 (communication). Record commands, results and decisions against each milestone before moving on.

## Objective

Reduce host RAM use on Arch Linux (96 GB DDR5, 32 GB RTX 5090, two 32 GB P150a cards). Prioritize correct coding inference without expert reads from SSD after warmup. Test single-stream and small-batch decode (1/2/4/8 independent requests where supported). Distinguish actual batched rows from queued requests, speculative verification and prefill. Report aggregate throughput and per-request latency. Track Engram reads separately. Aim for 262,144 tokens of context. Treat 1.75 bpw and stretch 2.25 bpw as capacity hypotheses.

## Starting design

Keep attention, KV, routing and shared experts on the 5090. Assign selected routed experts by (layer, expert ID) exclusively to a P150. Send activations, IDs and routing weights via pinned host buffers. Return one weighted sum per row while CPU and CUDA execute remaining experts. Start with one P150 per layer range. No direct GPU peer DMA or QSFP-DD dependency.

## M1 — Establish the baseline

- [ ] Inventory links, usable memory and working driver/runtime versions. Pin reproducible revisions.
- [ ] Inspect [Basalt peer mode](https://github.com/jesdga95/basalt/blob/main/docs/models/deepseek41.md), [Strata](https://github.com/Niko1221/Strata) and [TT expert code](https://github.com/tenstorrent/tt-metal/blob/main/models/demos/deepseek_v3/tt/experts.py). Choose the simplest integration point covering decode and prefill.
- [ ] Benchmark fixed coding prompts with drafting off. Capture routing traces, layer timings, throughput, peak memory and storage reads. If the target pack cannot fit, document the gap and use a smaller baseline.

## M2 — Measure the communication budget

- [ ] Time the full CUDA → host → P150 → host → CUDA echo on each link for 1, 2, 4 and 6 rows (10 KiB per BF16 row each way).
- [ ] Compare p50/p95/p99 against measured CPU and GPU expert times. Calculate how much remote compute can overlap.

## M3 — Validate one P150

- [ ] Implement a 5120 → 2304 → 5120 gated expert in TTNN. Compare BF16, BFP4_B and, if supported, BFP2_B against reference outputs with explicit error tolerances. Verify storage and matmul support separately.
- [ ] Replay 0–6 selected experts per row from a resident pool. Check weighted sums, latency and actual bytes per expert including padding.

## M4 — Choose placement and storage

- [ ] Replay M1 traces with one peer per layer range versus both peers per layer. Compare critical-path latency, load balance and RAM displaced.
- [ ] Calculate fit using measured allocation sizes. If BFP4_B expansion misses the goal, prototype packed storage with local unpacking before committing to custom kernels.

## M5 — Integrate end to end

- [ ] Add an optional asynchronous backend. Validate one layer, then all layers. Ensure each contribution is counted once.
- [ ] Support prompt processing for P150-owned weights before releasing host copies. Verify memory savings and correct prefill-to-decode transitions.

## M6 — Verify and decide

- [ ] Repeat M1 with matched prompts and quantization. Compare logits, coding results, time to first token, decode speed, RAM, device memory and disk reads. Test drafting separately.
- [ ] Increase context toward 262,144. Report largest stable configuration, remaining bottleneck and whether the measured gains justify further kernel work.
