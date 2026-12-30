# M08 · Heterogeneous MoE architecture search

**Design notes and evidence, not a worker queue.** The [research portfolio](research/portfolio.md) owns open questions, priorities and state. Record new hypotheses there without creating tasks. Keep M08 open until a system decision is documented; link bounded experiments, including negative results, in the [evidence log](research/experiments.md). See also [M10 constraint-breaking hypotheses](research/constraint-breaking.md).

## Decision frame

Primary goal: reduce host RAM for single-user DeepSeek V4.1 Flash on the 5090 + two P150a cards without unacceptable decode or quality loss. Distinguish freed RAM, displaced file homes, reduced I/O, and faster inference. Preserve the 4060 Ti for other workloads in the target configuration.

- [T055 matched ISTA control](reports/ista-peer-device.md): 60.03 tok/s solo, 76.67 with 4060 Ti expert peer. Historical references, not hard thresholds. Use same-run controls, repeated prompts and seeds; distinguish server decode from TTFT and end-to-end throughput.
- [T073 trace](reports/ista-trace-v2-device.md): 87.1% of CPU expert groups had one row. Host refill waits summed to 44.54 s in 168.20 s of decode; overlap means this is not recoverable time. [T075 replay](reports/ista-refill-replay.md) tests one held-out request, not live scheduling.
- [T040 link](reports/tt-echo-device.md): one compact 5,120-wide BF16 row is 10 KiB each way; 32.73 µs median locked-host round trip. Not CUDA-to-TT, dual-card contention, or dispatch latency. Budget shared PCIe 4.0 ×2 traffic and synchronization separately.
- [T052 placement](reports/ista-placement.md): 145 BFP2_B experts/layer across two cards split by layer is a model. Native packed IQ capacity is not a working kernel. [T066 fidelity](reports/ista-encoder.md) is synthetic expert-level evidence, not model quality. Require end-to-end quality tests for changed weights.

## Architecture records

Campaign C007 / M08: T076–T085 were historical filings for A01–A10, not completed investigations. Their closed task states have no bearing on the directions below.

Combine choices across ownership, device partition, scheduling and workload. First comparison: **A01 vs A02**, both using **A03**, then compare A10 against the best static policy. Qualitative labels below describe the original rationale. Use the portfolio for current priorities, not dispatch order.

### A01 · Mirrored expert refill accelerator

**Very high · promising in replay.** Duplicate a refill-prone subset on TT; keep CPU/GPU homes and fallback. Intercept before file reads. Send compact activations and return a local weighted sum on covered misses only. Does not itself release host RAM. [T075](reports/ista-refill-replay.md): 145 slots covered all refills on 5,404/11,128 held-out refill visits, containing 8.381 s of 20.446 s wait. Require live net decode or tail gains after transfer, cache-state changes and fallback; reject if file traffic merely moves later.

### A02 · Exclusive expert ownership

**Very high · capacity plausible, execution unproven.** Permanently replace file homes first, then RAM homes. T073's 31 main + 223 RAM + 130 TT = 384 per layer leaves no routed file homes on paper, not zero Engram I/O. Requires resident allocation, pre-read routing, correct output merge and no duplicate host payload. T075 cold-130 static placement dispatches 33,261 groups vs 5,707 mirrored. Require measured host displacement or eliminated expert I/O at acceptable quality and decode; compare with A01.

### A03 · Layer-partitioned expert parallelism

**Very high · preferred starting partition.** One TT destination per layer (initially 20 layers/card); 5090 retains attention and routing. Reuse each input across assigned experts, reduce locally. Requires multi-expert execution and load-balanced footprints. Compare one-link tail latency and idle time against A04 under the same ownership. [T072 gate](reports/gate-overlap-device.md) and [T074 offline full expert](reports/expert-m8-launch.md) do not measure this schedule.

### A04 · Dual-card concurrent expert parallelism

**High · blocked on safe dual operation.** Split distinct experts from a layer across both cards. Pay for two dispatches, potentially duplicated inputs, two partial sums and a join; gain parallel compute and load balancing. Requires clean simultaneous lifecycle and M03 contention measurements. Prefer only if the slower branch plus merge beats A03 at matched coverage and p95.

### A05 · Complete transformer-stage pipeline parallelism

**Medium · unproven.** Assign consecutive whole blocks, including local attention, KV, shared and routed experts; transfer hidden states at stage boundaries. Requires full block support, feasible memory and a KV/Engram plan. Model sequential single-stream idle time separately from pipeline throughput. Reject for decode if additional compute time dominates avoided transfers. [QB2 audit](reports/qb2-audit.md) is not a local benchmark.

### A06 · Predictive expert prefetch and speculative execution

**Medium · unproven.** Predict IDs to prepare schedules or move resident weights to L1 before real activations arrive. Charge speculative traffic, wasted work and buffer occupancy. Exact mode waits for real inputs and verifies routes; approximate execution is a separate quality experiment. Require held-out net critical-path reduction versus a persistent nonpredictive schedule.

### A07 · Prefill-specialized acceleration

**Medium · unproven.** Batch prompt rows by expert, compact selected inputs and reduce before return. Keep decode on the best independent path; account for any duplicate RAM placement. Requires prefill routing histograms, chunking and transfer measurements. Compare TTFT and prefill tok/s across prompt lengths at fixed cache state. [T039](reports/expert-bench-device.md) timed resident rows, not prompt throughput.

### A08 · External expert weight cache without computation

**Low · disfavored for synchronous use.** Store original packed IQ in TT DRAM, fetch whole weights into a host staging pool instead of reading SSD. Preserves quantization but moves MiB rather than KiB per miss. T040 small transfers cannot settle large-read tails. Reconsider if measured async prefetch, reuse or SSD tail avoidance beats Basalt refill with bounded staging RAM.

### A09 · Tensor parallelism across P150a cards

**Low · unproven.** Split one expert's intermediate channels; keep aligned gate/up shards and corresponding down slices local. Replicate inputs, reduce partial outputs across the shared link or host. Requires safe dual lifecycle, verified reduction numerics and a collective timing budget. Compare single-expert latency including synchronization with A03/A04. Do not extrapolate four-ASIC [QB2](reports/qb2-audit.md) results.

### A10 · Dynamic hybrid placement and adaptive scheduling

**High · replay motivates testing.** Allocate fixed homes plus a bounded adaptive subset using past refill frequency, locality, predicted queue time and link cost. Track migration bytes, stale mappings, duplicate memory and fallback. T075 favors previous refill frequency over hot placement on one test; no online policy validated. Require gains over fixed A01/A02 across workload shifts after charging migrations and warmup.

## Cross-cutting axes

| Axis | Compare independently |
|---|---|
| Representation | Original IQ storage vs executable IQ, BFP2_B, BFP4_B, TQ1_75, mixed, calibration |
| Placement | Hot, cold, refill frequency, exclusive, mirrored, adaptive |
| Device assignment | Per-layer, per-expert, per-stage, within-expert sharding |
| Communication | Locked host staging, compact vs padded rows, persistent buffers, local reduction |
| Execution | Synchronous, overlapped, persistent, predictive |
| Kernel geometry | M1, M8, M16, M32; distinguish active rows from hardware tile geometry and verified support |
| Workload | Single decode, concurrent decode, prefill; cold vs warm, context length |
| Topology | Current shared USB4 uplink, native PCIe alternatives if available |
| Objective | Host RAM, throughput, p50/p95/p99, TTFT, fidelity, energy per token |

## Evidence updates

- [T086 device](reports/expert-m8-device.md) · A01–A03: 191.331 µs resident r1 median on one P150a, 2.70× vs paired M32. Full STQ-derived packed expert only. M03/T087 isolates actual FP32 host staging before integration; route weights currently remain on the 5090.
- [T088 held-out screen](reports/ista-service-budget.md) · A01/A02/A03/A10: prioritize complete-refill coverage for a mirrored lane; 23.4% fewer groups than dispatching partial matches too. Prefer cold rather than refill-ranked IDs for exclusive homes. Modeled, cache changes unresolved. A01 does not itself satisfy the host RAM objective.

- [T089 source audit and host model](reports/ista-preread.md) · A01/A10: predict the complete refill set after `await_reads` and before `read_misses`; reject mapped spills. Skips can delay I/O and prevent promotions. Next gate: shadow the selector against stock lookup without diverting work, count mismatches and later reuse before claiming benefit.

- [T091 staged device](reports/expert-staged-device.md) · A01–A03: 271.583–288.373 µs p50 including padded transfers and software staging for one expert. The frozen A01 refill-145 replay charges 1.677–1.781 s vs A02 cold-130 9.033–9.592 s serialized. No CUDA, cache feedback or concurrent cards.

- [T099 live shadow](reports/ista-shadow-device.md) · A01/A10: pre-read comparisons passed for 13,896 stock refills; no mapped or vacant cases observed. One-group admission covers 1,961 of 2,230 fully mirrored visits, two cover 2,200. Test serial TT execution before [paired fusion](reports/expert-pair.md). Immediate reuse favors arrivals over victims, so explicitly model cache divergence.
- [T097 capture and T096 alignment](reports/ista-capture-device.md) · all 432 captured rows replayed numerically, but capture off/on response mismatch unresolved. [T093](reports/iq-native.md) tests BF16 expansion without demonstrating viable on-device decoding; [T092](reports/dual-lifecycle.md) documents remaining dual isolation risks.

- [T098 real-anchor sensitivity](reports/ista-real-fidelity.md) · A01/A02: one CPU substitution changed the six-expert routed sum by median/p95 9.36/29.00% with gain-tuned BFP2_B vs 0.46/1.54% with BF16-expanded IQ. Do not proceed to live BFP2_B diversion on speed evidence alone. Keep as performance control and evaluate BFP4_B, BFP8_B and mixed precision against both fidelity and refill coverage. One captured trajectory with fixed routes; no inference-quality verdict.

- [T101 capacity replay](reports/ista-precision-capacity.md) · A01/A03: across the six sampled IQ1_S layers (three/card), one BFP8_B and two BFP4_B projections per expert fit all 384 experts/layer at 27.686 GiB/card. This saturates ≤2-group coverage on those layers (14.4% / 13.6% of total T099 / T073 observed wait). Lower precision cannot increase that coverage; first test mixed-format fidelity and service time. Mirroring is not RAM displacement.

- [T102 cache histories](reports/ista-reuse.md) · A01/A02/A10: ~71% of candidate arrivals were later RAM hits. In the 145/2 missing-arrival sensitivity, 2,274 initial TT groups plus 3,197 repeats; background fills can instead block the next lookup. Compare against exclusive cold placement on a subset of layers, accounting for actual host allocation rather than payload only. Do not treat a skipped read as permanently eliminated.

- [T100 precision](reports/ista-precision.md) · A01/A02/A03: prioritize uniform BFP8_B for a staged hardware test. One CPU substitution median/p95 0.513/1.634% vs 0.463/1.540% BF16 and 3.121/9.640% for 448 (gate/up/down). Six-layer BFP8_B capacity is 285 experts/layer, not 384. Test a smaller layer subset or partial placement; arithmetic proxy only. No live diversion.

- [T103 exclusive homes](reports/ista-exclusive.md) · A02/A03: 6 × 285 BFP8_B targets 5.94–5.99 GiB **only** with per-layer allocations and no regrowth. Stock exclusion alone frees zero span. Median historical drain budgets 163–198 µs/group are below even T091 staged BFP2_B. Screen 151 and 227 per layer against actual BFP8_B times first; do not treat capacity as the operating point. Compare exposure per visit, not just totals.

- [T105 hardware and frozen replay](reports/expert-bfp8-device.md) · A02/A03: BFP8_B staged medians 390.623–407.903 µs. First serial candidate 180 cold TT homes/layer on six layers (1.89–1.93 GiB potential, 72–79% active visits inside historical file_done interval). 285 fits memory but only 22–28% of visits fit the same interval. No live engine timing or host relief yet.

- [M09 / T110 factorized IQ1_S](reports/iq-factor-budget.md) · A02/A03: exact ternary symbols in BFP2_B plus scale/offset sidecar cost 2.6875 bpw. With all 16 uniform IQ1_S layers, 180–200 exclusive homes/layer could displace ~5–7 GiB of host spans before regrowth. More ambitious placements are compute constrained even at uncorrected T091 speed. This is distinct from T098 lossy BFP2_B. Await storage, rounding and kernel evidence before physical work.

### Decision order

1. **Service boundary (M03)** — measure gathered FP32 input through unweighted FP32 scatter including both TT transfers. No dual-card experiments before safe lifecycle evidence.
2. **Routing boundary (M06)** — confirm pre-read eligibility, cache effects and fail-safe bypass. Compare complete-only mirror and static ownership under the same workload.
3. **Fidelity (M07)** — require real ISTA activation and routed-sum comparisons before an inference trial. Keep original IQ output as control, distinguish packing from device arithmetic.
4. **Integration decision** — advance only after service, correctness and placement gates. Keep 5090-only control and report RAM change separately from throughput. A04/A09 need additional dual-device evidence; do not assume both cards help.

For each new experiment append task/report, affected A-IDs, workload, measured vs modeled scope, decision change and remaining blocker. Distinguish promising, unproven, blocked, disfavored, rejected and validated on a specified workload. Record a final choice against matched controls and alternatives before closing M08.
