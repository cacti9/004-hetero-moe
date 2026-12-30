# Nano N2 — keep stock for speed; dual saves host memory

**Hardware released; permission gate restored.** All eight matched pairs completed. For this 32-token code continuation, dual P150a reduced process PSS at READY by **44.75–46.36 GiB**. It lost both aggregate decode and wall throughput at every tested concurrency and speculation setting. At B=8 with MTP, stock reached 1,338.36 aggregate decode tok/s vs dual 242.58. Even if memory is the goal, budget for an 81–86 s dual start rather than 10–12 s stock. No deployment change.

**Greedy equivalence on these examples, not identical logits.** 960/960 generated picks agreed. First full-head cosine ranged from 0.997125 to 0.998238; logits differed, and the largest chosen-token log-probability gap was 0.05738 nats. Synthetic KAT error is not the end-to-end logit error. One short burst per cell, fixed order and repetitive prompts cannot certify answer quality, sustained throughput or a general crossover.

**Why batching didn't settle the question.** The isolated layer probe deliberately reuses experts. In the model the serial boundary alternates cards across layers rather than executing both on one layer. Every routed layer synchronizes the GPU and host, and wide windows span multiple firmware packets. At B=8, spec 4, dual accepted 185/227 drafts yet ran slower than dual spec 0. Draft acceptance alone doesn't show that verification paid. These observations don't isolate the cost of any individual transport or kernel.

## Completed pairs only

| Spec | B | Stock decode | Dual decode | Dual / stock | Stock wall | Dual wall | PSS saved (GiB) |
|---:|---:|---:|---:|---:|---:|---:|---:|
| 0 | 1 | 232.60 | 107.64 | 0.463× | 71.94 | 54.03 | 44.75 |
| 0 | 2 | 378.93 | 147.47 | 0.389× | 110.63 | 61.18 | 44.75 |
| 0 | 4 | 669.71 | 228.82 | 0.342× | 170.25 | 72.78 | 44.75 |
| 0 | 8 | 1101.72 | 322.16 | 0.292× | 250.15 | 79.20 | 44.76 |
| 4 | 1 | 411.81 | 139.14 | 0.338× | 81.37 | 59.32 | 46.35 |
| 4 | 2 | 653.47 | 194.91 | 0.298× | 102.94 | 68.56 | 46.36 |
| 4 | 4 | 1137.62 | 231.61 | 0.204× | 186.83 | 71.46 | 46.35 |
| 4 | 8 | 1338.36 | 242.58 | 0.181× | 228.42 | 75.53 | 46.35 |

Throughput in tok/s; higher is faster. Per-stream fields below follow slot order.

| Spec | B | Arm | Load s | RSS / PSS GiB | Accepted/offered | TTFT ms | Stream tok/s |
|---:|---:|---|---:|---:|---:|---|---|
| 0 | 1 | stock | 11.39 | 46.706 / 46.695 | 0/0 | 311.5 | 232.6 |
| 0 | 1 | dual | 81.19 | 1.955 / 1.941 | 0/0 | 304.3 | 107.6 |
| 0 | 2 | stock | 10.29 | 46.701 / 46.691 | 0/0 | 414.9 / 414.9 | 189.5 / 189.5 |
| 0 | 2 | dual | 82.95 | 1.953 / 1.938 | 0/0 | 625.8 / 625.8 | 73.7 / 73.7 |
| 0 | 4 | stock | 10.34 | 46.701 / 46.691 | 0/0 | 566.7 / 566.7 / 566.7 / 566.7 | 167.4 / 167.5 / 167.5 / 167.5 |
| 0 | 4 | dual | 83.56 | 1.950 / 1.936 | 0/0 | 1216.8 / 1216.9 / 1216.9 / 1216.9 | 57.2 / 57.2 / 57.2 / 57.2 |
| 0 | 8 | stock | 10.26 | 46.701 / 46.691 | 0/0 | 798.3 / 798.3 / 798.3 / 798.3 / 798.3 / 798.3 / 798.3 / 798.3 | 137.7 / 137.7 / 137.7 / 137.7 / 137.7 / 137.7 / 137.7 / 137.7 |
| 0 | 8 | dual | 83.95 | 1.950 / 1.935 | 0/0 | 2462.4 / 2462.4 / 2462.4 / 2462.4 / 2462.5 / 2462.5 / 2462.5 / 2462.5 | 40.3 / 40.3 / 40.3 / 40.3 / 40.3 / 40.3 / 40.3 / 40.3 |
| 4 | 1 | stock | 10.62 | 48.307 / 48.296 | 23/29 | 318.0 | 411.8 |
| 4 | 1 | dual | 84.51 | 1.958 / 1.944 | 23/29 | 316.7 | 139.1 |
| 4 | 2 | stock | 11.21 | 48.304 / 48.294 | 46/55 | 526.8 / 526.9 | 326.7 / 326.9 |
| 4 | 2 | dual | 85.50 | 1.953 / 1.939 | 47/57 | 615.4 / 615.4 | 97.5 / 104.2 |
| 4 | 4 | stock | 10.40 | 48.302 / 48.292 | 87/106 | 576.1 / 576.1 / 576.1 / 576.1 | 284.4 / 307.4 / 284.5 / 284.5 |
| 4 | 4 | dual | 85.76 | 1.953 / 1.938 | 88/106 | 1255.9 / 1255.9 / 1255.9 / 1255.9 | 57.9 / 61.1 / 57.9 / 57.9 |
| 4 | 8 | stock | 10.76 | 48.302 / 48.292 | 179/220 | 935.4 / 935.4 / 935.4 / 935.5 / 935.5 / 935.5 / 935.5 / 935.5 | 167.3 / 177.9 / 177.9 / 177.9 / 177.9 / 167.3 / 177.9 / 167.3 |
| 4 | 8 | dual | 85.19 | 1.953 / 1.939 | 185/227 | 2366.9 / 2366.9 / 2366.9 / 2366.9 / 2366.9 / 2366.9 / 2366.9 / 2366.9 | 30.3 / 32.1 / 32.1 / 32.1 / 30.3 / 30.3 / 32.1 / 30.3 |

| Spec | B | Same greedy | First relL2 | First cosine | Max abs Δ log p | Dual T×calls per ordinal (all 28 identical) |
|---:|---:|---:|---:|---:|---:|---|
| 0 | 1 | 32/32 | 0.06684 | 0.997809 | 0.01203 | 1×32, 9×1, 16×5 |
| 0 | 2 | 64/64 | 0.06591 | 0.997830 | 0.02710 | 1×6, 2×29, 9×1, 10×1, 16×10 |
| 0 | 4 | 128/128 | 0.07798 | 0.997125 | 0.04791 | 2×8, 4×28, 9×2, 10×2, 16×20 |
| 0 | 8 | 256/256 | 0.06556 | 0.997914 | 0.05738 | 2×1, 3×2, 4×6, 8×28, 9×3, 10×5, 16×40 |
| 4 | 1 | 32/32 | 0.06559 | 0.997897 | 0.02696 | 1×2, 3×1, 4×9, 9×1, 16×5 |
| 4 | 2 | 64/64 | 0.06222 | 0.998065 | 0.04219 | 2×1, 4×1, 6×2, 7×2, 8×6, 9×1, 10×1, 16×10 |
| 4 | 4 | 128/128 | 0.05935 | 0.998238 | 0.05485 | 4×1, 6×1, 7×1, 9×2, 10×2, 12×1, 13×1, 15×1, 16×26 |
| 4 | 8 | 256/256 | 0.06269 | 0.998049 | 0.03687 | 8×1, 15×1, 20×1, 24×1, 25×1, 26×1, 28×1, 29×2, 32×26 |

## M58 — both cards passed the synthetic silicon gate

Pinned [N1](p150-nano-n1.md) KAT, serial A then B under both locks. The prior Phase 21 canary passed on each (5,120 lanes; relL2 0.00531088). Both then passed the unchanged `nano_kat`: 61,440 finite lanes each, worst row relative L2 0.004532475 (limit 0.03) and peak absolute error / row RMS 0.02045228 (limit 0.15). The maxima occurred on different T=8 cases: 80 disjoint entries and 44 alternating grouped/singleton entries. Last slot 7167 and T=17 partial final wave included. All 120 workers including 72 without W2 join; both devices closed and idled. This checks dispatch and arithmetic on exactly representable sparse fixtures; it does not measure real-weight quantization drift.

Only then did a clock-instrumented companion measure the same embedded image and driver. Host `steady_clock` around synchronous `nano::run`, including packetization, DMA, all device waves and return, excluding upload, creating fixtures, worker reads and reference comparisons. One warm-up and 11 observations per width/card, each checked, 580,608 lanes/card including warm-ups. Ten routes per row, **high reuse** (10 unique at T=1; 13 per full eight-row window). Not a CUDA-to-CUDA measurement or a prediction for 80 unique experts. Median µs per one resident routed layer, per invocation, not per token:

| T | A | B |
|---:|---:|---:|
| 1 | 157.651 | 157.991 |
| 2 | 238.733 | 239.183 |
| 4 | 301.873 | 302.603 |
| 8 | 385.873 | 386.434 |
| 16 | 771.747 | 772.987 |
| 32 | 1544.015 | 1545.095 |

T=16/32 came close to two/four times the T=8 latency, consistent with independent waves of eight. Raw `nano_kat-{A,B}.{out,err}`, `timed-{A,B}.{out,err}`, `gate.log`, `time_build.py`, `pins.json` in `.scratch/T494`; `results.sha256` digest `1dd1f321d52e95d67857be0969e75d18a221a94fb841608575e1fd23716bb171`.

## M59 — what the paired test measures

- One process per cell and arm, stock then dual; one direct `--serve` engine, no HTTP wrapper, no serial `basalt-bench`. Same Basalt b9761d8d9, SM120, same source MXFP4 pack, 8,192 context, FP8 KV, 2,304 MiB VRAM reserve, 12,288 MiB RAM reserve. Automatic stock placement vs all 28 decoder routed layers on alternating serial cards; MTP experts remain on GPU for dual. The 4060 Ti is not visible to either engine. Private 82 GiB cgroup, no swap. Cache budgets zero, isolated homes, fresh slots, no prefix reuse. Kernel filesystem page cache was **not** purged; loads are observed process starts, not cold disk benchmarks.
- The original CLI table excludes Nano from `--suffix-draft` despite a default of 3. Both private N2 binaries expose the same flag and run with `--suffix-draft 0` (verify `INFO lookup=0`), same peak batch instrumentation and one raw head sample on first logprob call. No change to the stock model arithmetic. The private dual embeds the approved N2 boot policy in its pinned preflight. Build recipe `.scratch/T495/build.py`, binary SHA-256 stock `b00958601e2c9426aaae73506d1386f96106ed5c1af78f75dbd3a1f9e42abffc`, dual `6ec71c0fd4d68e08a7f4d8e0e5bd52da80ea9520005af86f6b9b92caffaad5c4`. N1 builds retained.
- `prompts.py` freezes eight distinct 90–91 token Python array-copy continuations; B takes the first B, raw token IDs, no chat template. One burst of B independently seeded `BGEN` slots, `more=1` except last, greedy temperature 0, 32 generated tokens each, top-five logprobs. This is a short, predictable code completion stressor, not an estimate for general chat or a quality benchmark. `spec=4` caps a window at one anchor and three proposals; offered/accepted are measured, not assumed. The probe requires all admissions and a common overlap interval; for B>1 it also requires a forward with B segments. Dual width counts include prefill, not a proxy for concurrency.
- Parity: every pick must be finite-probability, top-ranked and match stock at the same position. Any different greedy token stops the test, even at small margins. Measure rather than assume bitwise equality of raw logits: full first head (slot 0, 262,144 FP32 values) and chosen-token log probabilities throughout. There is no claim of full-vocabulary equality for later rows. No generated text or throughput extrapolation from an incomplete pair.
- End-to-end wall rate = 32B / time from burst submission to last token. Decode aggregate = 31B / (last token across slots − earliest first token); this includes remaining admissions. Per-stream decode = 31 / time between that stream's first and last tokens. TTFT from the common submission includes admission queueing, logprob instrumentation and first sample; excludes load. Host RSS/PSS are `smaps_rollup` of the direct child at READY, not peaks or filesystem cache size. First-use CUDA and graph costs are not amortized by repeated trials.
- A setup pilot checked the Phase 21 receipt on stderr alone. The child actually sends it on stdout. The supervisor issued QUIT at READY before any dual request (both bank hashes and canaries checked, both call counts zero, exit 0, clean park and idle). No hardware or parity failure; discarded the pilot including its unpaired control. The corrected supervisor checks both streams and requires all 28 matching width histograms, balanced per-card totals and exactly one clean park. All reported pairs use fresh processes after this correction.

## Custody and closeout

Authorization 4752348b, clarification 2ae9bb7c. The private N2 guard used the deployed `FAULT` pattern verbatim, from `@1798605993` only on boot `b4eaeb75-66c3-4106-a82b-ec5157849f65`, full boot otherwise. No fault exceptions. Normal hotplug enumeration is not an IOMMU fault. Source and both banks rehashed before the window; stamps rechecked under locks. Each dual child rechecked its canaries, loaded and hashed both banks, and verified NoC samples. Both locks inherited from the supervisor through QUIT, child exit and postflight. At `@1798608113.307` both cards were parked and idle (heartbeats advanced, no openers), GPU 0 had no compute PIDs and 29,741 MiB free, journal clean, cgroup OOM count zero. Both locks released. No 4060 Ti, ASR, STQ/v1 or deployed launcher changes. No restart or recovery performed.

Private evidence: `.scratch/T495/{supervisor.py,pairs.log,pairs/,audit.py,table.py}`. The supervisor ran in a transient user unit with 82 GiB memory, zero swap and zero core limit. No authorization to rerun. Offline `OPENBLAS_NUM_THREADS=1 python3 -IB .scratch/T495/audit.py final` checked protocol streams, 28 ordinals, paired inputs, first raw heads, offered/accepted counters, 960 picks, closure, and KAT/timing logs. `results.sha256` digest `2b16ec8bf9c54aa9e4626d168a1170ae1e92409eb9c0f666c9836d04b131a913`. Verify from T495 with `sha256sum -c results.sha256`. The pilot lives separately under `matrix/`.
