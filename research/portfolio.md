# C007 · Research portfolio

**[Engine A, M11 → M12](inference.md): retain stock.** [T367](../reports/engine-a-decision.md) found no repeatable answer improvement from Q6_K Engram at comparable speed. The older research priorities below are not the current task queue.

**Start here for open questions.** This file owns direction IDs, priority, state and the next decision. The campaign owns work in progress, not the backlog. See [architecture detail](../architecture-search.md), [constraint-breaking hypotheses](constraint-breaking.md) and [experiment log](experiments.md). Nothing here schedules an agent or authorizes a device run.

**Two independent objectives ([M08 / T147](../reports/architecture-decision-t147.md)).** For single-user DeepSeek V4.1 Flash on a 5090 and two P150a cards, either reduce actual host RAM while preserving useful inference, **or** improve measured quality with only a modest speed loss, even when RAM does not fall. IQ1_M is the comparison baseline, not the quality ceiling. Keep the 4060 Ti available. Record throughput-only opportunities separately. Compare against same-run ISTA controls, not the [historical 60.03 tok/s](../reports/ista-peer-device.md) alone. Charge copies, fallbacks, cache regrowth, warmup and synchronization. Report TTFT, decode, tails, quality and memory separately. The 15–20 GiB and 80 tok/s aspirations are not acceptance thresholds.

## Current map

**Deferred — GSQ-RCO, M10 B01/B03.** [Real activation experiments](gsq-rco.md) now favor testing learned gate/up pairs, not extrapolating isolated tensor loss or selecting solely by frequency. [T347](../reports/gsq-replicate.md) found a four-bit up-only regression but a joint improvement at equal page size. [T343](../reports/gsq-capture-plan.md) identifies the current bottleneck: independent contexts with verified observer parity. [T354 stopped](../reports/gsq-cross-stop.md) without an accepted capture. Neither further calibration nor another cache sweep is scheduled.

**Run stock ISTA on the 5090; keep the 4060 Ti for ASR.** [Historical solo decode](../reports/architecture-decision-t147.md) was ~60 tok/s. [Peer decode](../reports/ista-peer-device.md) reached 76.67 with ASR paused. Neither is a contemporaneous comparator for new runs.

| Track | What works | What would change the decision |
|---|---|---|
| RAM, M08 | [Shrinking stock cache](../reports/ista-budget-device.md) saved 4.07 GiB mean service PSS; pooled decode 62.01→57.82 tok/s with differing outputs. | Beat a duplicate-aware RAM-only control. [T309](../reports/ista-frozen-ram.md) frozen 33+24 GPU copies: evicting duplicate RAM slots first cuts modeled file payload 13–19%; [T314](../reports/ista-duplicate-price.md) estimates 1.68–2.22 GiB equivalent relief. [T334](../reports/ista-cache-price-device.md) measured 4.14 GiB lower child PSS and 8.35% fewer logical file bytes, identical logits at 189 vs 204, one fixed 415-token stream. Start longer tests at 198. [64-entry mirror](../reports/ista-bank-coverage.md) and [serial BFP8 layer ownership](../reports/ista-layer-homes.md) failed their screens. |
| Quality, M08 | [Real L0 MXFP4 pack](../reports/fp4-layer-device-free.md) loads; [easy answers](../reports/fp4-serial-device.md) all matched but hybrid loss worsened. | [T231](../reports/ista-panel-l0.md): harder panel favored stock on 6/8; no expansion yet. [T242](../reports/ista-slot-device.md) confirmed GPU-slot sensitivity with unchanged weights. [T272](../reports/ista-down32-device.md) pinned K32 treatment lowered replay error but worsened panel NLL by 0.01549. Keep stock. |
| Expert execution, M10 | [BFP2_B](../reports/expert-staged-device.md) 272–288 µs and [BFP8_B](../reports/expert-bfp8-device.md) 391–408 µs staged single-expert medians. BFP2_B conversion has [large errors](../reports/ista-real-fidelity.md). | [T284](../reports/ista-pool-device.md) CPU 6→5 saves ~106 µs rotating. [T293](../reports/ista-pool-mixed-device.md) synthetic split covered a 400 µs caller delay in most cases. Test actual handoff. No end-to-end P150a win yet. Dual-card lifecycle unresolved. |
| Exact weights, M09 | Compact factorized IQ on host. | [Independent build-once design](../reports/iq-build-once.md) needs producer and installed-image proof; no admission. |

## How to work

- **Direction** = durable hypothesis. Add a row and a short testable description, not a campaign task. Stable IDs are never reused. P0 = decision-critical, P1 = follow-up, P2 = exploratory. Priority is not permission to run.
- **Milestone** = a decision to make. M08 chooses a system design, M09 decides whether corrected ternary execution warrants integration, M10 compares ways to relax existing constraints. A milestone can finish without exhausting every idea; record the decision and links first. Earlier milestones retain their own evidence.
- **Task** = one bounded experiment, audit or implementation with deliverable, scope, stopping condition and review. Create only near execution, up to 20 unfinished / 10 concurrent. Cite one or more direction IDs. Use one experiment for shared evidence. Hardware work remains separately guarded and serialized. Do not change limits to store ideas.
- **After review**, append the outcome (including failure or inconclusive evidence) to the [log](experiments.md); update only the affected rows here, including the next discriminating test. Completed tasks never auto-promote a direction. No registration, administrative closure or denominator based on task counts.
- **States:** Backlog = untested proposal; Investigating = evidence gathering, not necessarily a running worker; Promising = documented positive signal with an unresolved decisive test; Validating = testing a candidate against its scoped criteria; Validated = those criteria met with linked evidence; Rejected = decisive negative evidence for stated scope; Parked = explicit dependency or reason to defer. Record scope and reopen condition for decisions and deferrals. A host proof is not silicon validation. A kernel result is not a model result.

## Earlier decision points · deferred comparisons

Use these campaign anchors to resume work. They identify the last relevant evidence or a bounded experiment, not live permissions.

| Question | Campaign anchors | Decision it enables |
|---|---|---|
| Would shrinking the stock cache be enough? | M08 · T195/T318/T331/T334 | [Stock measured](../reports/ista-budget-device.md) ≈4 GiB PSS relief with more reads. [One-card price](../reports/ista-bank-price.md): modeled 3.33 GiB vs LRU204, only 1.65 GiB increment beyond duplicate-first. [No-card baseline](../reports/ista-cache-price-device.md) passed on one frozen stream; test longer and moving-copy cases separately. |
| Is direct FP4 an upgrade over stock? | M08 · T147/T156; M10 · T172/T173/T178 | Separate matched expert fidelity from an actual quality comparison. Real provider trust, repeat variance and successful substitutions matter. |
| Which native quantizer should we test? | M10 · T339–T347 | Test the half-isotropic GSQ-inspired gate/up pair on independent inputs. Compare hard RCO-style pair allocation to separable, weight-MSE and intact stock controls. No fitting to validation. |
| Is the split fast enough? | M08 · T162/T174; M10 · T134/T140 | Distinguish representative mixed GPU visits from diagnostic timing. Require real staged wall time, overlap and clean handoffs on TT. |
| Can exact-weight corrections run on a card? | M09 · T120/T125 | Parked until independently authenticated loaded-image evidence exists. Do not bypass this gate. |

**Integration order:** compare each change separately with its matched baseline. Favor the smallest guarded experiment that could rule out a design. For a combined candidate, require measured staged service including merge and transfer, then replay on held-out routing before changing Basalt ownership. Keep physical tests serialized and record failed gates.

## M08 · Architecture

T076–T085 are historical filings, not experiments. All ten directions below remain unresolved. [Designs, evidence and trade-offs](../architecture-search.md#architecture-records).

| ID | Direction | Priority | State | Evidence or dependency → next decision |
|---|---|---|---|---|
| A01 | Mirrored refill accelerator | P0 | Promising | [T196](../reports/ista-bank-coverage.md) rejects the 64-pair singleton shadow (45/113 visits, ~0.41% wait ceiling). Any broader design must handle admission and reuse, not just count covered waits. |
| A02 | Exclusive ownership | P0 | Promising | [T334](../reports/ista-cache-price-device.md): 189 homes + duplicate-first clears the 4 GiB read-neutral screen on one frozen stream without TT. [T331](../reports/ista-bank-price.md) models only 1.65 GiB additional bank value on longer histories. Validate 198 and moving-copy eligibility; no live TT win. T175 matches a 4.9375 GiB planned cut on one P150a or no TT. T177 blocks stock replay. [T318](../reports/ista-cache-device.md) copy-first alone clears both read gates with fixed GPU copies; [T298](../reports/ista-profile-ram.md) variable RAM alone misses both live. [T324](../reports/ista-cache-dynamic.md) calls for a passive dynamic shadow before active use. T195 stock 62 vs 57 GiB yielded 217/220→204 homes and 4.068 GiB mean PSS relief. Uniform is not selective placement. [T279](../reports/ista-compression-device-free.md) rejects raw and byte-shuffled Zstd: at most 1.69% sample savings vs 6.73% needed for 217 homes. [T280](../reports/ista-field-code.md) field conditioning projected 2.69 GiB, still short. [T192](../reports/ista-shadow-bridge.md) proposes nonblocking deadline shadow; T196 failed its small-bank coverage test. |
| A03 | Layer-partitioned experts | P0 | Investigating | [T202](../reports/ista-layer-homes.md) rejects serial two-layer BFP8_B ownership under T105 service assumptions. [T284](../reports/ista-pool-device.md): synthetic CPU 6→5 rotating left 540 µs for concurrent work but saved just 106 µs. [T285](../reports/ista-one-job.md) capped one-job tail clears ~22% of modeled file visits. [T293](../reports/ista-pool-mixed-device.md) 94–97% of sampled RAM batches lasted ≥400 µs, no card involved. Test dynamic cache and independent dispatch before grouping. |
| A04 | Concurrent dual-card experts | P1 | Parked | T092 lifecycle unresolved → require clean isolated dual teardown and link contention gates before comparison with A03. |
| A05 | Whole transformer stages | P2 | Backlog | Need per-stage KV, attention and Engram budgets → compare single-stream idle costs vs fewer transfers. |
| A06 | Predictive scheduling | P1 | Parked | [T282](../reports/ista-forecast.md) prior-layer association top-two recall ~2.6%, overwhelming wrong work. [T283](../reports/ista-forecast-oracle.md) even ideal 3 GB/s lead covers ~17–20%. Reopen for a stronger low-waste signal. |
| A07 | Prefill offload | P1 | Investigating | T130: decode traces are insufficient → obtain prompt group sizes and test TTFT separately (B14). |
| A08 | External expert cache | P2 | Parked | MiB per miss vs KiB per activation → reconsider with large-transfer tails and SSD overlap evidence, not T040 small echoes. |
| A09 | Tensor parallel experts | P2 | Parked | Depends on A04 → reopen with dual lifecycle and measured reduction costs; QB2 TP4 is not a two-card result. |
| A10 | Adaptive placement | P1 | Parked | T129: retain static mirrors; reopen on lower-churn policies or workload shifts with evidence that migration pays. |

## M09 · Exact-weight alternative

| ID | Direction | Priority | State | Evidence or dependency → next decision |
|---|---|---|---|---|
| F01 | Native ternary products + IQ1_S group correction | P0 | Parked | [T125](../reports/iq-factor-binding.md) stopped T112 dispatch: pinned runtime lacks independent original ELF, XIP and background evidence required by T120. Host math remains promising. [T217](../reports/iq-pch-repro.md) raw PCH differed in identical-path builds. Reopen with a reviewed trusted build-once architecture, not post-hoc file scans. |

Keep the compact 2.6875 bpw witness, the 4.5 bpw diagnostic with expanded coefficients, and BFP8_B service controls distinct. [Budget](../reports/iq-factor-budget.md) · [precision](../reports/iq-factor-fidelity.md) · [diagnostic](../reports/iq-factor-diag.md).

## M10 · Constraints to challenge

[Hypotheses and tests](constraint-breaking.md). B05/B06 share one audit, B10/B14 extend A06/A07, and B17 is a cross-cutting quality gate. These are not separate copies of the same experiment.

| ID | Direction | Priority | State | Evidence or dependency → next decision |
|---|---|---|---|---|
| B01 | Native quantization from higher precision | P0 | Promising | [T345–347](../reports/gsq-replicate.md): nonlinear BFP2 gain across two screens, BFP4 mixed, all on the same trajectory. [T344](../reports/gsq-sphere.md) down did not consistently benefit. Test with disjoint requests. T142 KN MSE is the no-gain control. [T169/T170/T176](gsq-rco.md) reject treating synthetic AR gains as a prior. T179 preserves per-lane SSE; T180 gains little at full-expert scale and loses cosine. T182 energy ordering helped a little on both metrics. [T184](../reports/fp4-transpose.md) passed CPU-only NK transpose witnesses. [T185](../reports/fp4-routed-layout.md) NK helped pooled error slightly but worsened p95 on T156’s 25 observed rows; no holdout. Physical exponent behavior remains unverified. T143 exact split parked. |
| B02 | Residual correction | P1 | Parked | [T117](../reports/iq-residual.md) rejects low rank on L0/E0 for near-decoded fidelity. Reopen for sparse or jointly optimized residuals with evidence of error concentration. |
| B03 | Adaptive precision | P0 | Investigating | [T342](../reports/gsq-alloc.md) exhaustive allocation beat frequency but covered one later slot; [T347](../reports/gsq-replicate.md) identifies nonadditivity within gate/up. Compare discrete pairs on new requests. [T123](../reports/iq-precision-policy.md) frequency-only deployment remains parked for coverage. |
| B04 | Quantization-aware adaptation | P2 | Backlog | Needs B17 and disjoint training/evaluation data. |
| B05 | QB2 runtime dependencies | P0 | Investigating | [T114](../reports/qb2-runtime.md) maps fused contribution lists and chip joins → isolate stock reuse before attributing gains to firmware. |
| B06 | Persistent Tensix workers | P0 | Investigating | T136: paired cleanup closes the modeled FP32 handoff. Review both matched workloads for a one-card trial. Require parity, paired median gain and no p95 regression. |
| B07 | Custom dispatch or firmware | P1 | Parked | No demonstrated need beyond B06. Reopen only with a specific bottleneck, isolation and separate authorization. |
| B08 | LUT-based IQ execution | P1 | Parked | [T115](../reports/iq-lut.md): 4+4 lookup is correct but scalar gather cost looks prohibitive. Reopen with efficient indexed access and a credible M1 test under 330 cycles/step including setup. |
| B09 | Fused multi-expert execution | P0 | Investigating | T134: stock-order pair factory passed offline. Target ≤700 µs staged at k=180 for repeat pairs per T132. Separately [T220](../reports/ista-layer-traffic.md) shows compact host transfers alone leave substantial internal DRAM rereads. [T233](../reports/pair-overlap.md): simulated tree cuts 11-wide atomic increments from 11,984 to 2,200. [T234](../reports/pair-tree.md) implemented a CPU-mocked X-row reader. [T245](../reports/pair-tree-economics.md): defer exchange until [local-only controls](../reports/pair-local.md) show exposed savings justify synchronization. |
| B10 | Asynchronous scheduling | P1 | Investigating | [T286](../reports/ista-one-job-path.md) split is real but caller queues GPU work. [T294](../reports/ista-pool-ipc.md) CPU sidecar visible by join on 94–97% of weighted cases. Need realistic busy/late fallback and GPU contention. |
| B11 | Alternative physical interconnect | P1 | Backlog | T040/T091 → estimate benefit from measured exposed link time before any topology change. |
| B12 | Engram acceleration | P1 | Parked | [T116](../reports/engram-placement.md): direct lookup table is file-backed. [T367](../reports/engine-a-decision.md): no useful quality signal for Q6_K; scored prefill GPU wait rounded to 0 ms throughout, not a decode measurement. Reopen for speed only if a measured ideal bypass supports ≥484 µs/window net savings at T073 rates (+1%) without worse tails. |
| B13 | Shared expert offload | P1 | Parked | T127: no direct RAM relief. Reopen if identical precomputed shared output advances the join vs stock. |
| B14 | Draft, verification or prefill engine | P1 | Parked | T130: no broad offload at current costs. Reopen on measured draft slack or prompt histograms; verification widths are not prefill. |
| B15 | Independent MoE scheduler | P1 | Investigating | T141: v5 layout reconciled; T144 compares nonuniform static caps against 8/8 × 200. Verify pinning, fallback and runtime allocations before crediting RAM. |
| B16 | Adaptive top-k or modified model | P2 | Backlog | Requires B17 and an explicit changed-model comparison. |
| B17 | Model-level quality controls | P0 | Investigating | T172/T173 synthetic only. [T178](../reports/ista-provider-provenance.md): private keys and metadata reconcile. Selected-byte revalidation cannot certify the entire active model. T187/T189 confirmed local continuity, not a common immutable object. [T201](../reports/ista-pilot-device.md) stock CLI pilot passed; [T211](../reports/ista-loss-device.md) repeated the same 415 logits rows bit-for-bit. [T214](../reports/fp4-serial-device.md): L0 MXFP4 worsened easy answer NLL by 0.005208; [T229](../reports/fp4-serial-verify.md) found stock-repeat drift. [T228](../reports/ista-panel-device.md): harder stock repeats matched byte-for-byte, exact 0/8. [T231](../reports/ista-panel-l0.md) paired L0 MXFP4 increased answer NLL by 0.026105. Across cohorts, all five stock slot changes coincided with logit drift; three unchanged matched. [T242](../reports/ista-slot-device.md): 53 vs 57 GPU slots changed 48/685 picks at fixed stock weights; same-setting repeats were bit-identical. Require slot and backend controls before crediting FP4. [T258](../reports/ista-down32-replay.md) CPU down scaling every 32 reduced mixed-sum median error 1.5980%→1.0207%; [NT1 fixture](../reports/ista-down32.md) +5% cost, not inference. [T272](../reports/ista-down32-device.md) pinned 57-slot comparison: 44,851 jobs treated per round, 1.941004→1.956494 answer loss, 5/8 worse, no correctness gain. Keep stock; no widening on vector accuracy alone. |

## Expansion rule

New ideas get the next stable ID in the relevant family or a new family when needed. Split long notes into linked files without moving the state table. If the table becomes unwieldy, split by family and retain this entry point. Record tests that would change the decision; avoid placeholder task IDs. A negative result for one implementation does not retire a whole family.
