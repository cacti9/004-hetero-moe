# T215 — What would grouped two-layer service have to sustain?

**Moving only non-GPU groups and reusing activations matters more than batching launches alone.** On fixed layers 0 + 4, to fit 90% of historical file-finish intervals, one read of the weights alone requires **303 / 326 GB/s** for BFP8_B, **160 / 173** for BFP4_B or **96 / 103** for compact factorized IQ (T099 / T073). With the illustrative 200 GB/s model below, BFP4_B fits every non-GPU visit only in the optimistic compact example; retaining M8 logical traffic and padded outputs cuts that to **38% / 36%**. These are conditional resource screens, not measurements of a grouped kernel or a throughput forecast.

## Data and contract

[Script](../scripts/ista_layer_bounds.py) · [aggregate output](../.scratch/T215/aggregate.json). `umask 077; ulimit -c 0; ulimit -v 2300000; nice -n 10 python3 -IBS scripts/ista_layer_bounds.py > .scratch/T215/aggregate.json`. One CPU. Reused [T202](ista-layer-homes.md) strict readers, timing reconciliation, T099 preview checks and second-request split. Reproduced all four reference group/assignment totals. No model, runtime or device work. Evaluate all 120 pairs of pure 19/19 layers; keep T202's **0 + 4** example, not a validation optimum. One P150a holds 768 experts. All = every routed group on these layers; non-GPU = exclude historical main hits only. Include rejected verification work, not prompt processing. A visit is one layer in one window; only visits with work enter fit denominators.

**Observed** F = stock `lookup_end → file_done`, including CPU and read work, not idle time. Reference visits all active: T099 1,246, F sum 2.953 s; T073 2,880, F sum 6.838 s. T202 charging [T105](expert-bfp8-device.md) serial staged medians fit only 3.21/1.74% all or 15.17/13.92% non-GPU. Those timings used one resident expert and synthetic inputs, not these grouped schedules.

**Counterfactual resource contract.** For g distinct groups with r total assigned rows at window width w, start at lookup end. No weight prefetch before that point or cross-visit L1 hits. One dense pass through each selected resident weight; ideal sharing across all its rows. The device receives the whole normalized BF16 X once and uses it for all experts, returning unweighted BF16 expert rows. No other-card parallelism, on-card weighted reduction or PCIe weight transfers. No routing metadata, CUDA leg, host conversion, queue, synchronization, nonlinear work, contention or faults priced unless specified.

|Device representation|Weight bytes/group W|768 experts GiB|What the size means|
|---|---:|---:|---|
|BFP8_B|37,601,280|26.895|34,560 × 1,088 B, T105 reference|
|BFP4_B|19,906,560|14.238|34,560 × 576 B native pages, **not** official FP4 or evidence of native 4-bit arithmetic|
|Factor|11,888,640|8.503|34,560 × 320 B + 4,320 × 192 B sidecars, [T106](iq-factor-pack.md)|

The [T110](iq-factor-budget.md) expanded FP32 coefficient layout costs **19,906,560 B**, so use the BFP4 footprint there, not compact-factor numbers. Factor assumes on-chip metadata use without spill or reread; correction, scale, reduction and decode costs are omitted. [T100](ista-precision.md) warns BFP4 conversion changes fidelity. Neither a new grouped execution path nor numerical suitability follows from page size.

- Dense gate/up/down work `C = 2 × 3 × 5120 × 2304 = 70,778,880` FLOPs per assigned row (FMA=2). Useful `Cr`, M8 padded `8Cg`. These count conventional dense projection work, not an algorithm-independent minimum.
- One BF16 vector `b=10,240 B`. Payloads X=`bw` (shared even for non-GPU), Y=`br` compact or `8bg` padded. Actual selected token union isn't known. Compact assumes new gather/pack and scatter, padded assumes one full M8 output per group. Reference aggregate decimal MB:

|Trace / mode|Groups / rows|Shared X|Compact Y|Padded Y|
|---|---:|---:|---:|---:|
|T099 all|23208 / 28524|48.68|292.09|1901.20|
|T099 non-GPU|12735 / 14550|48.68|148.99|1043.25|
|T073 all|58317 / 70356|120.07|720.45|4777.33|
|T073 non-GPU|30401 / 34308|120.07|351.31|2490.45|

## Independent thresholds

Nearest-rank p90 over visits of **demand divided by that visit's F**. Each column is a separate necessary rate to fit 90% under its contract. Separate quantiles do not guarantee simultaneous fit. Decimal GB/s, TFLOP/s. No summing intervals to subsidize late visits.

|Trace / mode|Weights 8 / 4 / factor GB/s|X / compact Y / padded Y GB/s|Useful / M8 TFLOP/s|
|---|---:|---:|---:|
|T099 all|758 / 401 / 240|0.04 / 0.26 / 1.65|1.83 / 11.42|
|T099 non-GPU|303 / 160 / 96|0.04 / 0.10 / 0.66|0.68 / 4.56|
|T073 all|854 / 452 / 270|0.05 / 0.30 / 1.86|2.06 / 12.85|
|T073 non-GPU|326 / 173 / 103|0.05 / 0.11 / 0.71|0.74 / 4.92|

## Conditional floors and fit ceilings

For **assumed upper rates** B DRAM, P projection compute and L per link direction, ideal time floor `max(gW/B, Cr/P, X/L, Ycompact/L)`. This even allows perfect full-duplex streaming despite dependencies. A visit where the floor exceeds F cannot fit under that contract; otherwise fit is merely possible. The numerical scenarios are hypothetical, **not validated upper rates**. Change memory reuse, representation, reduction placement or compute schedule and the bounds change.

For staged service require X finished before compute, Y sent after compute: `X/L + max(gW/B, 8Cg/P) + Y/L`. This is conditional on stage serialization and padded compute. **Requests** additionally charges [T093](iq-native.md)'s 17,960,960 logical nonweight bytes/group against B, including activation rereads, with padded Y. This is a sensitivity to retaining M8 traffic, **not compulsory DRAM traffic**. Shared host X need not mean shared device reads. No additional DMA traffic is charged against DRAM. Use P=40 TFLOP/s, L=3 GB/s; B=200 GB/s except where varied. Reference fit %, ordered T099 / T073:

|Mode / format|Ideal B=100|Ideal B=200|Ideal B=400|Staged compact|Staged padded Y|Requests|
|---|---:|---:|---:|---:|---:|---:|
|All 8|3.8 / 2.2|23.5 / 17.8|50.8 / 45.4|22.3 / 16.9|16.7 / 13.5|7.0 / 5.2|
|All 4|20.9 / 15.7|46.8 / 42.6|89.9 / 84.7|44.5 / 40.7|37.9 / 32.9|16.4 / 13.3|
|All factor|40.5 / 35.4|81.5 / 74.0|98.4 / 98.0|76.6 / 68.2|54.7 / 48.5|26.4 / 20.0|
|Non-GPU 8|16.1 / 15.4|42.8 / 40.6|100 / 100|42.0 / 40.1|38.9 / 36.6|24.4 / 23.7|
|Non-GPU 4|41.3 / 39.3|100 / 100|100 / 100|100 / 100|79.0 / 57.4|38.4 / 36.4|
|Non-GPU factor|99.4 / 78.6|100 / 100|100 / 100|100 / 100|100 / 100|44.9 / 42.9|

Across all pairs, non-GPU Requests fits **9.1–28.2 / 7.4–30.7%** for 8, **11.3–43.0 / 9.3–44.7%** for 4, **12.2–50.3 / 10.0–51.5%** for factor. Reference positive excess `Σmax(0,time−F)` is 1.390 / 3.487 s, 0.592 / 1.576 s and 0.296 / 0.844 s respectively. Not an estimate of decode penalty.

**Sensitivity.** At B=200, compact staged non-GPU BFP4 and factor both fall to 99.6 / 78.8% at 5 TFLOP/s and 26.6 / 25.5% at 2 TFLOP/s. At P=40, cutting L to 1 GB/s takes non-GPU BFP4 to 99.6 / 87.9%; padding X as well as Y at L=3 leaves 73.0 / 55.7%. [Hardware](hardware.md) reports ~3.94 GB/s per direction shared line-code ceiling, not sustained payload. [T040](tt-echo-device.md) measured 77.012 µs paired median at 8 rows each way and 829.115 µs at 128, not simultaneous compute or a fit model. Adding a hypothetical 50 µs/visit to Requests reduces non-GPU factor to 44.2 / 42.3%. Exact counters, 3.93 GB/s sensitivity, totals and excess ranges are in the aggregate.

**Decision:** require evidence for eliminating repeated activation traffic, compact output and adequate sustained projection rates before pricing a new grouped path. The most attractive storage model has unpriced IQ correction work; T105 does not demonstrate it. Even perfect fit against old F ignores loss of the CPU/file interval itself after reassignment, altered GPU homes, backlog and downstream joins. No speed, quality or RAM benefit established.
