# T181 — Stock uniform RAM-budget control, source only

**Use `--resident-budget-gib 62.00` vs `--resident-budget-gib 57.00` as the first candidate pair** if 222/204 RAM homes actually load. This changes planned padded expert spans by **5.01953125 GiB**, 84 MiB above [T175](ista-keep-spill.md). It removes 18 homes on **all 40** layers, not 48 on 16. This tests the cost of smaller stock RAM alone; it cannot measure TT benefit or reproduce T175 geometry. No engine, flag invocation, device, payload or model read.

### Source path (T003)

- Common engine flag, separate value (not `=`): [table](../.scratch/T003/basalt/include/basalt/model/flag_table.inc#L120), [fields](../.scratch/T003/basalt/include/basalt/model/flag_table.hpp#L34). `serve` [splits CLI extras](../.scratch/T003/basalt/serve/config.py#L442), [checks and appends after file words](../.scratch/T003/basalt/serve/server.py#L241), [constructs args](../.scratch/T003/basalt/serve/engine/modelfile.py#L101) for [the --serve child](../.scratch/T003/basalt/serve/engine/process.py#L408).
- [Parser](../.scratch/T003/basalt/src/program/cli/arguments.cpp#L279): positive finite in-range `strtod`, multiply by 2³⁰ and truncate to bytes. [LoadRequest](../.scratch/T003/basalt/src/program/generate/adapter.cpp#L431) → [adapter start](../.scratch/T003/basalt/src/program/generate/adapter.cpp#L524) → [model plan](../.scratch/T003/basalt/src/model/start.cpp#L37) → [DeepSeek41 set_tiers](../.scratch/T003/basalt/src/models/deepseek41/model.cpp#L772) → [tier_spec](../.scratch/T003/basalt/src/models/deepseek41/model.cpp#L271) → [ExpertTier::open](../.scratch/T003/basalt/src/models/deepseek41/ops_kernels_attn.cpp#L319). This is not Qwen's resident mode or a memory-plan estimate.
- [Stock sizing](../.scratch/T003/basalt/src/core/expert_tier.cpp#L313), discrete single GPU, ordinary v5, no diagnostics: `H=min(room slots after spare, floor(bytes / 299151360))` here. Explicit budget sets machine-choice `ram_cap=-1` under the tested defaults; insufficient slots for copies-only, so 31 primary remain. Spill re-sizes after ring/cache allowance and reapplies cap. Less available room can **lower** H; more cannot raise it past cap. [Allocation](../.scratch/T003/basalt/src/core/expert_tier_ram.cpp#L181) includes one spare per layer, then rounds each `(H+1) × blob` up to 2 MiB for planned capacity. Neither spare nor padding is deducted from the flag. No post-load RAM top-up found on this branch; [attach/growth](../.scratch/T003/basalt/src/core/expert_tier_plan.cpp#L914) concerns GPU copies. Cache growth, pin tracking and other allocations are outside the budget.

### Verified bounds

`nice -n 10 taskset -c 6 bash probes/ista_budget_control/run.sh` — [runner](../probes/ista_budget_control/run.sh), [checks](../probes/ista_budget_control/control.cpp), [results](../.scratch/T181/results.txt). Reused [T141](ista-plan-caps.md) hash-checked source slices and T049 layout, intercepted dry stock allocations, UBSan/assertions. Exact cap boundary and one byte below, synthetic room threshold and one byte below, 80/100 GiB usable passed. Usable thresholds below are illustrative after reserve/prior charges, equal physical and pinnable readings before/after ring, 8 GiB reserve. Initial constant-4-GiB cache-keep assertion failed at surplus room: [keep is limited by shortfall](../.scratch/T003/basalt/include/basalt/core/ram_load.hpp#L176); verified 4 GiB at threshold and less at 100 GiB. Not a real startup guarantee.

|N GiB|Requested bytes|H / file|Raw MiB floor incl. spare|Padded GiB|Min usable GiB ≈|
|---:|---:|---:|---:|---:|---:|
|62.00|66571993088|222 / 131|63620|62.156250|69.855|
|62.25|66840428544|223 / 130|63905|62.462891|70.141|
|57.00|61203283968|204 / 149|58485|57.136719|64.701|
|57.25|61471719424|205 / 148|58770|57.421875|64.987|
|57.50|61740154880|206 / 147|59055|57.728516|65.274|

Brackets around 4.9375 GiB: **222→205 / 204** saves 4.734375 / 5.01953125 GiB (−208 / +84 MiB); **223→206 / 205** saves 4.734375 / 5.041015625 GiB (−208 / +106 MiB). Not RSS or guaranteed available system memory.

### Smallest future discrimination

Two isolated fresh starts, both explicitly capped; one identical synthetic warmup then one held request each. Match binary, model, sampling, draft settings, context, workers, CPU affinity, cache state and load. [T099](../scripts/basalt_shadow.py#L18) and [T073](../scripts/basalt_trace_v2.py#L18) used GPU 0, one slot, vision off, context 8192, FP8 KV, direct PLE, RAM/VRAM reserve 8192/2304 MiB. Their token limits differed; don't compare runs directly. [T099](../.scratch/T099/on/.cache/basalt/8a03640ef3154ea5/engine.log#L9) / [T073](../.scratch/T073/on/.cache/basalt/8a03640ef3154ea5/engine.log#L9) logged 78.0/78.2 GiB free and 15.7 GiB floor, not usable inputs.

Require [requested bytes](../.scratch/T003/basalt/src/program/serve/session_engine.cpp#L147), [raw ram_experts_mib](../.scratch/T003/basalt/src/core/tier_reports.cpp#L53), home counts, zero peers, 15 workers, 55 attached GPU slots/layer (31 primary + 24 seeded copies), unbuffered refills, no swap or pressure drift. Reject mismatches. Compare actual memory and I/O counters, refill/promotions through drain, prompt and decode separately; verify matched outputs, accepted drafts and windows. Repeat reversed order before attribution. No dynamic counterfactual from [incomplete trace coverage](ista-spill-dynamic.md).
