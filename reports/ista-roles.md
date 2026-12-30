# T130 · P150a roles for ISTA

**No-go for a live offload on this evidence.** Broad verification exceeds the observed decode time at the available serial group rate. A conditional refill-only verifier has a smaller service bill, but neither a demonstrated critical-path saving nor validated native ISTA execution. There is no measured neural-draft time to recover, and no prompt routing sample. Do not substitute a long-prompt throughput claim for a decode result.

## Control and acceptance budget

[T055](ista-peer-device.md) is the practical control: 60.03 solo vs 76.67 tok/s with a 4060 Ti expert peer (23 homes/layer, ASR paused), two 5,120-output requests per arm. Different allocations and sampled sequences; not a paired kernel delta. [T073 on](ista-trace-v2-device.md) is **solo**, 168.199 s decode. Its [reconciled aggregate](../.scratch/T073/summary.json) gives 3,438 windows, 8,423 offers, 6,804 accepted (80.78%, pooled; individually 78.05/83.25%), four clipped and two admission tokens. Thus 11,861 verified input rows → 10,238 window outputs (2.978/window; 1.159 rows/output). The 2,846,640 routed assignments equal rows × 40 layers × top-6, not successful tokens × 240.

For fixed offer density, clips and mean cost before changes, required **net ms removed/window** at acceptance `a` and goal `r` is `168199/3438 − 1000*(3438+a*8423−4)/(3438*r)`. A negative result permits added cost. Ignores two admission tokens vs published rates. This is a sensitivity, not a model of the adaptive width policy.

|Accepted/offered|60.88 tok/s|76.67 tok/s|
|---:|---:|---:|
|65%|6.36|15.13|
|75%|2.33|11.93|
|80.78%|0.01|10.08|
|90%|−3.70|7.14|

## Drafter: a serial dependency, not a second independent stream

Source references here are under [T003 deepseek41](../.scratch/T003/basalt/src/models/deepseek41/). [Defaults](../.scratch/T003/basalt/include/basalt/model/flag_defaults.hpp#L47) and `adapter.cpp:120–128`, `session_internal.hpp:143–144` distinguish a six-row **neural** maximum (anchor plus five offers) from the wider copy-enabled path. The [serve runtime](../.scratch/T003/basalt/src/program/serve/session_runtime.hpp#L288) can skip a launch after suffix lookup or extend neural offers with copied tokens; [selection](../.scratch/T003/basalt/src/program/serve/session_request.cpp#L50) can also prefer lookup after drafting. The 45 T7 and 53 T8 windows have **151 offer positions beyond neural capacity**, not 98 proven suffix-only windows. Lookup uses host history, not another neural network. Neither neural launch fraction nor acceptance by source follows from the histogram.

`session_step.cpp:407–420,258–274`, `session_prompt.cpp:462–529`, `session_decode.cpp:6–35` and `dspark.cpp:236–330`: stage projections of target features while verification finishes, then resolve accepted prefix, commit only valid state and choose the next anchor. Launch the block if needed, obtain IDs/confidence and optional proposal support, then verify the selected rows. Compressor commit and anchor/Engram preparation can overlap drafting; the dependent verification cannot simply hide the block. Even a skipped launch may need feature upkeep for future drafts. For one slot compare **exposed** old vs new `max(draft chain, independent prep)` after accounting for already-hidden projection, fences, routing changes and changed verification cost. Don't add full CUDA block time to expected savings. If launches/window `f=0.5`, unchanged acceptance and no other gain, beating the peer requires >20.16 ms *net saved per launch*; at `f=1`, >10.08 ms. An illustrative new 2 ms block costs 3.438/6.876 s serial respectively before transfers. No such block timing is measured here.

- `dspark_internal.hpp:39–49`, `dspark_run.cpp:9–95`: three stages × five rows × top-3 = 45 routed assignments (~1.593 G MAC/block for three projections, excluding shared FFN, attention, projection, output and Markov/confidence heads). These are **MXFP4**, not target IQ or T091 weights. Preserve proposal probabilities and rejection/resampling, not just top-1 agreement (`session_decode.cpp:254–286`).
- Host-staged port: `H` target taps × 5,120 FP32 values/row → **242,913,280 H bytes** for eager staging of every verified row. Emitted-equivalent volume 209,674,240 H B is a scale reference, not an observed commit count. Add `20480 H * min(chunk_rows,128)` B per prompt chunk if exporting its tail. H comes from the inner GGUF, absent from [T049 metadata](../.scratch/T049/meta); no inner model read. Per neural launch add 20,480 B anchor embedding in and up to 2,600 B out (five IDs/confidences plus 64 ID/probability pairs each; 40 B without support), excluding metadata. [T040](tt-echo-device.md) host-write p50, padding each window bundle to next measured size: H=1/4/8 costs 0.173/0.643/1.135 s serial, plus 34.72 µs/launch for anchor write and one-row padded reply. No CUDA legs, contention, conversion or synchronization included. Not a latency prediction.

## KV and competing placements

`context_policy.hpp:39–54,97–112`, [attn_index.hpp:21–45](../.scratch/T003/basalt/include/basalt/models/deepseek41/attn_index.hpp#L21), `ops_kernels.cpp:46–56`, `dspark_load.cpp:241,297–301`: at 8,192 positions, target FP8-policy rings cost `40*136*528` = 2,872,320 B. Only sources 2/8/14/20 own compressed caches; ratios 2/2/2/1 give `(3*4097+8193)*(288+80)` = 7,538,112 B plus 589,896 B index workspace. Not a total allocation (compressor state, pool rounding, other scratch excluded). Target KV stays CUDA for **all three expert/draft splits**; whole-model TT prompt execution would instead require compatible state export including partial groups and rings before CUDA decoding. DSpark's separate live FP16 rings cost `3*136*512*2` = 417,792 B; multiple windows add a backing ring set per window. Sessions need separate histories, not duplicated model weights.

T049's 7,976,914,912 B dflash section ≠ freed CUDA memory. Approximate kept payload by removing `3*(128−kept)` copies of `3*5120*2304*17/32 + 4*(5120+1)` B including router/bias (`dspark_load.cpp:115–127,192–241`). Add copied Q5_K output 455,065,600 B normally shared on CUDA (`:263–284`) and live ring; keep embedding lookup on host. Before port-specific packing/scratch, section overhead retained:

|On card A|Draft proxy B|Native target slots/layer A|BFP222 slots/layer A|
|---|---:|---:|---:|
|No draft|0|218|145|
|32 kept/stage with ranking|3,011,914,592|198|131|
|128 if no ranking|8,432,398,304|161|107|

[T052](ista-placement.md) budget 32,207,408,128 B/card, A layers 0–19, B unchanged 212 native/145 BFP222. At 131, only one spare slot over T073's 130 file homes/layer and below T050's 140; 107 misses both. Do not credit any CUDA homes freed without replanning. Draft and expert roles on A also share execution queues and link. Whole verification on two cards fails even the 114.87 GB native routed payload alone, before dense weights and Engram. Expert-only mirrors need CUDA/host fallback for unsupported paths and do not release backing storage.

## Verification and prefill: same expert shapes, different demand

Simple host-staged unweighted returns: one serial lane per layer, 163,840 B per padded M8 group round trip, [T091](expert-staged-device.md) 271.583–288.373 µs staged median scenarios, **STQ-derived**, not IQ feasibility or bounds. Layer dependencies prevent simply dividing by two cards. CUDA joins, queueing, contention and fidelity not priced.

|T073 verification demand|Groups|Round trip GB|Serial seconds|
|---|---:|---:|---:|
|All routed|2,066,020|338.50|561–596|
|CPU-classified|720,297|118.01|196–208|
|Refill pending + ready only|30,907|5.06|8.39–8.91|

CPU groups average 1.156 rows. These sets are demand scales, not feasible static assignments. Selective refills require pre-read eligibility, resident hits and unchanged future cache behavior to match that accounting. T073's 44.538 s in wait calls is not exposed savings. Even subtracting the low refill cost from that entire amount leaves only ~36.1 s against ~34.7 s needed to match the peer at fixed acceptance, an optimistic stress case, not a forecast.

**Prompt model is independent.** `session_prompt.cpp:19–85,265–322`, `prefill_plan.hpp:14–33`, `prefill_ffn.cpp:47–85,255–278`: very short reads (≤12) can step, larger prompts use fitted chunks, MMQ/staging and read-ahead; lending/retention and tails matter. For a hypothetical single unskipped chunk of n rows, independent uniform top-6 sets over 384 experts per layer, 145 TT homes, `X~Binomial(n,6/384)` per expert. Jobs = `40*145*E[ceil(X/8)]`; fill = `E[X]/(8*E[ceil(X/8)])`. Sum per chunk, not across barriers. Real hot/cold correlations and placement can invalidate this prior.

|n|Mean active TT experts/layer|M8 fill|Padded GB / fused GB|Serial staged s|
|---:|---:|---:|---:|---:|
|114|120.9|26.7%|0.793 / 0.093|1.31–1.39|
|112|120.1|26.4%|0.787 / 0.092|1.31–1.39|
|512|145.0|70.9%|1.34 / 0.42|2.22–2.36|
|2048|145.0|90.1%|4.22 / 1.68|6.99–7.42|
|4096|145.0|94.8%|8.02 / 3.36|13.29–14.11|

Fused alternative sends each 10,240 B BF16 row once each way per layer with TT weighting, excluding route metadata; no staged timing applies to it. T055's 114/112-token pair spends only 4.74% solo / 4.03% peer wall time in TTFT, **including non-prefill work**. [T051](ista-concurrency.md) 4→8 clients yields 62.75→66.20 aggregate completion tok/s including prompts while median first text rises 6.70→12.53 s. Neither concurrency nor verification widths measure prompt occupancy.

**Reopen only with aggregate observability:** launch/skip and suffix-only/hybrid/neural counts, per-source offers/accepts and clipping, kept experts/taps, exposed projection/block/head and overlap timelines; per-chunk prompt routes, groups, tier traffic, phase timings and TTFT; pre-read resident coverage, critical waits and promotion changes; then matched placement, staged CUDA↔host↔TT cost, quality and KV rollback parity. No request content needed.

Reproduce `python3 -IBS scripts/ista_role_budget.py > .scratch/T130/budget.json` (create directory first). [Calculator](../scripts/ista_role_budget.py) checks accounting, malformed aggregates, KV, slot boundaries and exact small binomial cases on every run. [Output](../.scratch/T130/budget.json) reproduced byte-identically. Offline single-process; only T049 metadata and T073 summary are runtime inputs.
