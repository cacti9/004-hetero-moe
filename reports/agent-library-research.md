# What should survive the journey to somebody else’s machine?

**Research notebook · 29 December 2026 · C007 / M54 · seven parallel reviews plus source checks.** For the builder of a coding-agent-native heterogeneous inference library. No design selected. No hardware or service access, weights, builds, probes, deployment work or implementation. All commands, schemas and paths proposed below are sketches, not an installed interface or permission to run anything. `qfn` is a prospective second corpus, not evidence here.

Two scenes worth keeping next to each other:

* An agent reads 3,796 lines of hardware manuals. It has exactly the right function name. It wraps a **blocking** wait in a polling loop. On this machine the program hangs.
* Our router passes 104 sampled exact checks. Every long chunk now gets past the old cutoff. The new path more than doubles time to first token on a 34,122-token prompt. A summary saying “tiling works” and one saying “tiling failed” both discard something another builder needs.

The [first is a December experiment](https://arxiv.org/html/2612.16421), the [second is Phase 23](p150-phase23.md). One missing sentence might avert the first mistake. For the second we need the timeline, a counterfactual, the placement, the metric the operator cared about, and a way to disagree. **Short working context need not imply a short published record.** The interesting editorial question is which parts travel together even when nobody asks.

### Reading paths

* Evidence on the agent itself: **Q1** context, **Q2** navigation. For the closest competing research prototype, start with Alloy below.
* What to ship to a stranger: **Q3** portable contracts, **Q4** failed experiments, **Q5** executable boundaries.
* What a human maintains: **Q6** authorship, **Q7** contributions. Then **five competing blueprints**, a comparison experiment and **High-Taste Design Forks**.
* Source discipline: numerical papers below report their authors’ results, not replications. arXiv entries are treated as research reports, not automatically peer-reviewed; vendor posts demonstrate their setups. Dates are publication/revision months where available. Living specs/repos are cited as consulted 2026-12-29, not retroactively pinned. Older standards are identified. Local links are historical lab records, not live state. Design examples, limits and proposed tests are ours.

## A close neighbor: Alloy, and the part that remains open

[**Beyond the Headers**, Dec 2026, §§2–5, Figs 6–7](https://arxiv.org/html/2612.16421) is unusually close to the proposed library. Separate the questions “does the model know this ISA?”, “does it know what happens at runtime?” and “can it schedule a whole kernel?” The authors key tested primitives by target, SDK, compiler and flags. A signature for `flex_redmule_wait()` on SoftHier did not say it blocks. Kimi K3.1 polled its result in **42/60** manual-fed episodes. Another trap was vector width conversions halting the simulator. For Tensix, changing unpacker state between operations matters; individually legal calls need not compose. Their execution-only quiz has just **three** specially chosen traps; zero on that quiz is not zero general hardware knowledge.

| SoftHier evidence | Manuals | Static tested catalog | Interactive tested lookup |
|---|---:|---:|---:|
| Kimi K3.1 GEMM + Dual-GEMM, correct and ≥0.8× expert speed, 40 episodes/arm | 5% | 55% | 50% main arm |
| Same-build delivery comparison, qualifying count | — | 22/40 | 23/40 control |
| Same-build weighted token cost per passing matrix kernel | — | 0.97M | 0.20M |
| Hang share, broader 60-episode set incl. attention | 73% | — | 8% |

The **4.9×** is a weighted cost ratio, not a speedup or a per-call token budget. Most of the qualifying lift came from Dual-GEMM; GEMM alone was not significant. In one weaker-model comparison all manual-only passes fell back to scalar C. On familiar GH200/MI300A matrix tasks strong models already passed unassisted. Complex attention scheduling remained difficult; `ttsim` did not give Tensix timings. The authors report **968–1,594 catalog lines per family plus 168–519 test lines**. A tiny response can require considerable authorship.

Two readings are defensible. Publish the tested primitives as plain text and let existing agents handle retrieval. Or invest deeply in lookup because the economics change how much experimentation a user can afford. Neither addresses a third problem: **who owns the buffers while two unlike runtimes and an SSD overlap, and which measurement would justify changing that schedule?** Cross-device contracts, scoped reversals and evidence about joins may be more distinctive than another kernel catalog.

## Q1 · Context is several different budgets

| Intervention | What changed | What cannot be inferred |
|---|---|---|
| [Context Length Alone, EMNLP Findings, Nov 2025](https://aclanthology.org/2025.findings-emnlp.1264/) | Five models; math, QA and coding. Authors report 13.9–85% degradation with increasing length despite perfect retrieval, testing whitespace, masking and evidence adjacent to question. | Not percentage points of repo repair lost per extra file. Retrieving the right row and using it are separate events. |
| [The Complexity Trap, Oct 2025 v3](https://arxiv.org/html/2508.21433v3) | 500 SWE-bench Verified tasks, SWE-agent up to 250 turns. Mask old observations, keep actions/reasoning and latest **10** observations. Qwen3-Coder solved 54.8% vs 53.8% with summaries; masking cost about 52% less than raw history. Non-thinking Gemini slightly favored summaries (36.0 vs 35.6%). | Ten observations is neither ten files nor ten thousand tokens. A retained action can preserve the route back to discarded evidence. |
| [Long-context bug fixing, Feb 2026 v1](https://arxiv.org/html/2602.16069v1) | 100-case agent setting: GPT-5-nano 31%. Separate 64K single-shot set with relevant files guaranteed: GPT-5-nano 0%, Qwen3-Coder-30B-A3B 7%. Successful trajectories often stayed below 20K accumulated tokens. | Interactivity, selection and patch production also change. Harder tasks can cause longer histories. **Not** a 20K causal threshold. |
| [Harness design, Sep 2026, §§3–4 and App. 9](https://arxiv.org/html/2609.20804v1) | Four models, 176 settings. Managed minus unmanaged average success gap on SWE-bench Verified at **32/64/96/128K**: **35.7/15.9/5.5/2.7 pp**; Terminal-Bench 2.1: **9.5/7.5/4.8/2.8 pp**. Much is avoided overflow. Cheap elision before summary did well on cost; 36 of 64 recall-enabled settings never used recall. | Keeping an archive is not the same as a model reopening it. A stopped trajectory is not attention dilution. |

**Prose can change the work, not just consume space.** [Evaluating AGENTS.md, Sep 2026 v3](https://arxiv.org/html/2602.11988v3) compared 300 SWE-bench Lite issues and 138 CTXbench issues across 12 newer Python repos in the latter. Generated context added on average 2.45 and 3.92 interaction steps, about 20% and 23% cost respectively. Agents followed directions to explore/test more. The revised analysis does **not** show reliable success gains over absent files; human files did beat generated ones on CTXbench. Conversely [On the Impact of AGENTS.md, Jan 2026](https://arxiv.org/html/2601.20404v1) found median runtime down 28.64% and output 2,925→2,440 tokens for Codex across 124 small PR tasks in ten repos chosen for actionable guidance. It did **not** grade functional correctness. One could be faster by doing less good work. A root file that only names the nonstandard verifier is a different intervention from one that orders an architectural tour.

**Instruction conflict is not ordinary irrelevance.** [Oct 2026 synthetic test](https://arxiv.org/html/2610.30571v1): 40 Python projects, Claude Code and Codex CLI, 320 runs. 90.1% of baseline choices followed stale conventions. Claude mentioned disagreement in 79/80 runs; Codex rewrote existing code in 20/80, breaking tests in 17. A user-level precedence sentence moved code-following from 4.2% to 91.4%. But [May 2026 factorial study, abstract](https://arxiv.org/abs/2605.10039), 1,650 sessions and 16,050 function observations in two TypeScript codebases, found no corrected detectable difference for size, position, architecture or adjacent contradictions on its **annotation** outcome. Different conflicts, different stakes. For descriptive conventions, prefer current version-matched evidence over old recipes. For normative safety or an intended API change, existing code can be *the bug*. Neither code nor remembered precedent grants authority.

**Format and depth.** [PromptResponse, Aug 2026](https://arxiv.org/abs/2608.21074) varied baseline, JSON, Markdown, YAML and LLM-tuned HumanEval prompts over 8,200 GPT-4o executions. Consistent formatting, especially JSON, helped efficiency and syntactic stability more than task performance; tuning could hurt. [WhoWins, Oct 2026](https://arxiv.org/html/2610.33201v1) found strong shifts in which conflicting instruction won when moved between messages; format/tool-choice tasks are not kernel ports. [Agent Skills spec](https://agentskills.io/specification) suggests ~100 tokens of discovery metadata **per skill**, <5,000 for the activated body and one level of file references. Those are authoring guidelines. Twenty visible skills could already consume the desired 2K. No credible universal winning nesting depth, per-step optimum, table-vs-equation advantage or irrelevant-files dose curve for this task emerged.

**A budget one could falsify, not a measured sweet spot:** try 150–300 tokens of non-derivable orientation; a lookup envelope of ≤1,900 including IDs, units, failures and omissions; one direct jump to evidence. Compare 512/1,024/1,900/4,096 and uncapped, not just best vs raw dump. Count using the consuming tokenizer including wrappers; if unknown, report bytes and `tokens: unknown`, never certify the cap. Track separately always-present prefix, peak live context, newly delivered observations per action, paid cached/uncached input, generated tokens, retries and elapsed time. A ten-call tour of “tiny” cards can be worse than a single readable page. [Working memory replay, Aug 2026](https://arxiv.org/abs/2608.31057) found equal nominal budgets did not imply equal delivery or management cost across 55 archived trajectories.

## Q2 · Who notices the need to look something up?

These are different choices: **entry point**, **knowledge representation**, **selection algorithm**, **delivery interface**. A typed wiki can feed both a static index and a CLI. MCP can expose that same lookup. Vector retrieval need not have permission to prescribe a backend.

| Approach | Useful mechanism | Silent failure on a systems task |
|---|---|---|
| `AGENTS.md` / `CLAUDE.md` | Put a handful of surprises where the relevant client actually loads them. Check path scope and start directory ([Codex](https://developers.openai.com/codex/guides/agents-md/), [Claude](https://code.claude.com/docs/en/memory)). | A nested rule arrives after planning, or two client files describe different benchmark commands. Never rely on auto-loading as enforcement. |
| [`llms.txt`](https://llmstxt.org/) | Small public Markdown map; point at stable versioned resources. | Discovery proposal, not assured ingestion. A giant `full` export loses scope and can mix generations. |
| [Progressive skills](https://agentskills.io/specification) | Metadata → job-specific instructions → optional fixtures, references and tools. “Diagnose first-token regressions” is discoverable by symptom. | Agent fails to activate, or loads an accelerator-specific recipe before knowing topology. Executable assets are a separate trust decision. |
| Linked notebook / typed wiki | Small notes with `depends_on`, `contradicts_in_scope`, `supersedes`, `measured_by`; find the counterexample by following a claim backwards. | Backlinks say “related,” not which side was refuted. Expanding all neighbors of `DMA` recreates the whole repo. |
| Exact local query | Deterministic selection from a pinned snapshot; reproducible missing-field diagnostics and tiny responses. | Wrong ontology or misspelled flag produces a deceptively empty set. A top-1 match can silently drop a veto. |
| [MCP tools, 2025-11-25](https://modelcontextprotocol.io/specification/2025-11-25/server/tools) | Typed discovery and structured results across clients; expose the same pure lookup where shells are unavailable. | Catalog/context overhead; transport success can still carry `isError: true`. Check operation state, schema and evidence version. A read service need not offer device operations. |
| Lexical + vector + graph | Exact identifiers, paraphrased symptoms, then typed dependency closure. Great for “busy wait” vs “completion stall.” | A semantically close success on the wrong firmware can outrank an exact negative. Candidate retrieval is not applicability or permission. |

**Evidence pointing in different directions:**

* [Vercel, 27 Jan 2026](https://vercel.com/blog/agents-md-outperforms-skills-in-our-agent-evals), Next.js 16 evaluation: baseline 53%, default skill 53%, prompted skill 79%, **8 KB** pipe-delimited docs index plus retrieval instruction 100%. Skill not invoked in 56%. Activation order even affected whether configuration accompanied a working page. **KB, not K tokens**; index to version-matched local docs, not the manual. A vendor test on unfamiliar APIs, not a replication of CTXbench.
* [SkillsBench, 2026 v4](https://arxiv.org/abs/2602.12670v4): 87 tasks, eight domains, 18 matched model/harness configurations; curated skills 33.9→50.5% average, gains 4.1–25.7 pp. Focused ≤3-module packages did better than exhaustive bundles. That is **bundle size**, not directory depth. A procedure may add knowledge the model cannot find in source; a generic repository guide may merely repeat it.
* [MICA, Oct 2026](https://arxiv.org/abs/2610.34298): shared action contract and runtime, six models, three environments. Structured divergence in 94.3% of 2,004 paired episodes, not a 94.3% error rate. Realization and feedback change subsequent actions. [Anthropic, Nov 2025](https://www.anthropic.com/engineering/code-execution-with-mcp) illustrates 150K→2K by loading tools on demand and processing data out of context, not an intrinsic CLI/MCP ratio.
* [Verilog retrieval, 2025 workshop](https://openreview.net/pdf?id=plT0OmkRuN): on just 29 questions, top-1 file recall 31% hybrid vs 55–59% graph over explanations, up to 79% counting equivalent files. Consider how parameterized instances change “equivalent.” [SWE-Explore, Jun 2026](https://arxiv.org/abs/2606.07297): 848 issues, 203 repos, ten languages, fixed line budget; file localization conceals line-ranking gaps. Successful trajectories show what was consulted, not every necessary line.
* [Agent Retrieval Bench, Jul 2026](https://arxiv.org/abs/2607.24882): 345 positive, 50 natural no-gold and 32 wrong-repo controls. Different winners for reciprocal rank, recall@20 and **8K budgeted yield** (RepoMap for the latter). Thresholds trained on wrong repos did not solve natural abstention. A library is especially interesting where the correct retrieval result is **we have never measured that**.

**Example interface, deliberately incomplete.** Imagine `atlas explain --rig R7.json --symptom slow-first-token --phase prefill --snapshot S9 --limit 1900`. Pure query against supplied data; no discovery on the machine. For an unknown mixed-vendor rig:

```text
status: insufficient_evidence    snapshot: S9    exact_runs: 0
known: dependent peer result; local path exists
missing: shared link group, transfer curve at actual bytes, join position
contract: JOIN.2  consume only after completion; keep source alive through last reader
counterexample: P23.STQ (analogy only: synchronous join before local FFN)
not_transferred: device counts, tile rows, tolerances, timings
next_question: which local work can run before the join?  witness: DAG.empty-tile
omitted: 8 analogies    more: S9/phase/prefill/2    device_authority: none
```

Candidate semantics: validate input → resolve aliases → apply exclusions and `unknown` explicitly → collect required dependencies, conflicting observations and revocations → order optional analogies by relevance, stable ID as tiebreaker. Return snapshot, selection reasons and continuation. If required context will not fit, return **overflow plus a narrower question**, never half a protocol. A result can be byte-stable and still wrong; compare generated answers to handwritten no-match and conflict cases. Keep raw logs as quoted data, not new instructions.

## Q3 · Portability means knowing what *not* to carry

### A few precedents with sharp edges

* [IREE HAL target assignment](https://iree.dev/reference/mlir-passes/HAL/#-iree-hal-assign-target-devices): separate targets `local` and `vulkan` give **two** devices; `vulkan,local` is **one** logical device choosing the first matching implementation. A subtle distinction worth making impossible to miss in any rig description. Alternatives are not parallel capacity.
* [vLLM 0.35 plugin contract](https://docs.vllm.ai/en/v0.35.0/design/plugin_system/): a platform plugin may return `None` or a qualified class name. Recognizing a platform is not implementing its worker, communicator, attention or operations. [ONNX Runtime](https://onnxruntime.ai/docs/execution-providers/) asks `GetCapability()` about **subgraphs**; [QNN](https://onnxruntime.ai/docs/execution-providers/QNN-ExecutionProvider.html) can disable CPU fallback. A passing result with fallback and one with all requested nodes accelerated answer different questions.
* [HIP 6.4.1, 2025](https://rocm.docs.amd.com/projects/HIP/en/docs-6.4.1/how-to/hip_cpp_language_extensions.html): subgroup size and mask semantics matter. A reduction implicitly relying on 32 lanes is not portable by renaming API calls. [Triton autotuning](https://triton-lang.org/main/python-api/generated/triton.autotune.html) exposes `key`, `reset_to_zero` and `restore_value`. Repeated trials can mutate the input to the next trial. A tuning record needs a state-reset contract, not only a winning tile.
* [llama.cpp contributor results, 2025, discussion 15021](https://github.com/ggml-org/llama.cpp/discussions/15021): RX 7900 XTX, ROCm 6.4.2, `6c7e9a5`, Llama 7B Q4_0, flash attention changed pp512 **3386.75→3674.25** tok/s and tg128 **128.25→124.61**. One report, two signs. [Auto-KForge, Dec 2026](https://arxiv.org/abs/2612.25255) explicitly separates modeled attainment, numerical contract and deployed shape coverage; its ~3× Blackwell fused attention vs tuned Triton and +35% MI350X prefill end-to-end are different experiments, not a vendor ranking.

### Four things that should not share a namespace

| Layer | Example | What changes it |
|---|---|---|
| Accounting and dependency | Count live bytes per physical pool; a consumer waits for its producers. | Changed algorithm, lifetime or graph, not a card name. |
| Operator contract | Top-k ownership, which weights have been applied, rounding, masks, layout, completion and cancellation semantics. | Protocol, model or precision revision. |
| Observation | Payload curve, usable headroom, p95 under concurrent readers, unsupported shape on a given stack. | Rig, software, load, power/thermal mode, workload and date. |
| Adapter | Allocator, packer, queue, event, copy, teardown. | Backend implementation. Must prove it refines the contract; cannot silently relax it. |

For each *unique allocation domain* `d`, require `max_t Σ live_allocation_bytes(d,t) + reserve_d ≤ usable_capacity_d` with reserve not already subtracted. Include padding, scales, aliases counted once, persistent state at actual context and concurrency, scratch, duplicate staging, fragmentation allowance and rollback coexistence. Unified host/device memory is one pool with possibly several bandwidth bottlenecks. Two private 32 GiB pools do not imply a legal 64 GiB allocation.

For a fixed algorithm and defensible upper bounds, elapsed time is at least the largest individual resource demand divided by its ceiling (operations/peak, bytes per cut/bandwidth) **and** the critical dependency path lower bound. Aggregate traffic sharing a cut. Do not add mutually overlapped counters. Measured `L + bytes/B` is a local fit over a size range, not a physical law; queue depth, direction, warmup and contention can change it. [Omokage, Nov 2026](https://arxiv.org/abs/2611.39217) reports agents exceeding modeled bounds on B300 via precision recovery, temporal blocking and algorithm changes. Revisit the assumed work and traffic before declaring either magic or cheating.

**A derivation to hand to an agent.** After routing, let `P` be the peer branch including required transfers, `C` remaining local compute, `S` common staging and `J` merge cost, measured over non-overlapping intervals. Synchronous completion costs about `S + P + C + J`. Ideal independent launch gives `S + max(P,C) + J`. Maximum saving from that overlap alone is `min(P,C)` at unchanged branch times. Compare to the *original all-local* time `B`, not to zero. For an invented `B=100, S+J=12, P=70, C=45 µs`, serial loses at 127, ideal wins at 82; shared bandwidth stretching P to 95 loses even with perfect overlap (107). Across dependent layers the joins recur. Test actual completion-to-consumer latency, not enqueue time. Refuse this simple model when either branch waits on an intermediate result of the other.

**Where a local constant belongs.** [Phase 1](p150-phase1.md) echo, 10 warmups + 200 timed per size, host copies and trigger included, equal bytes each way. At 128 KiB **per direction**: solo p50/p95 86.39/87.18 µs, concurrent card 0 147.10/148.99 and card 1 147.03/148.03. `2 × 131072 B / 86.39 µs ≈ 3.03 GB/s`, not a one-way 3.03 guarantee. Endpoints had Gen4 ×4 links sharing a Gen4 ×2 upstream. At 64 B all three medians were 5.16 µs. This suggests *measure several sizes concurrently*; it does not export “one card per layer” as a law.

```yaml
# R7: invented partial record; unknown is not false and never satisfies a requirement
schema: rig/1
pools: [{id: host, kind: ddr, usable_B: null}, {id: a, usable_B: null}]
engines: [{id: cpu, pool: host}, {id: x, pool: a, adapter_rev: unknown}]
paths: [{from: host, to: a, mode: staged, shared_cut: unknown, curve_ref: null}]
capabilities: [{op: routed_ffn, shape: unknown, dtype: unknown, support: unknown}]
observations: []   # keyed by build, driver, shape, direction, concurrency, state, units
```

A candidate planner consumes **supplied** facts, enumerates legal placements first, then estimates costs and uncertainty. An unknown path produces a question, not a zero-cost edge; unsupported differs from untested. A future, separately authorized probe could populate the same schema. No implicit probe on query, import or `--check` (our [Phase 21](p150-phase21.md) illustrates why the name can mislead).

| Stranger’s rig | First branch in the investigation | Cheapest information that could kill a seductive idea |
|---|---|---|
| 4090 + AMD | Separate allocators, drivers and events; model explicit host staging and an independent-worker alternative. | Absent interoperability proof, no shared stream or direct pointer. A staged round trip exceeding saved work can eliminate fine-grained splits before porting kernels. |
| Mac + eGPU | Ask exact host architecture first. [Apple, Jan 2024](https://support.apple.com/en-gb/102363) requires Intel Mac, Thunderbolt 3 and supported stack for its eGPU path. | Apple silicon is not that path. On supported Intel setups confirm app/device selection; do not charge unified-memory twice on a different Mac. |
| 5090 + NPU | Ask which shapes/dtypes compile as one subgraph; inspect partition boundaries and fallback policy. | A tiny supported island between two conversions can be slower. An independent workload or a larger contiguous block is a different hypothesis. |
| 256 GB DDR5 + one accelerator | Ask actual hot bytes per step, NUMA locality, channel traffic and residency; compare all-host, static split and cache. | Enough capacity says nothing about sustained bandwidth. Estimate a miss-heavy tail, not only the mean hit fraction. |

## Q4 · Four different meanings of “don’t do that”

[GSFC-HDBK-8004, NASA, Aug 2024](https://standards.nasa.gov/standard/GSFC/GSFC-HDBK-8004) treats failure modes, effects and criticality as living analysis. Separate prevention, detection and mitigation. [SQLite testing, §§3–5, 7–8](https://www.sqlite.org/testing.html) keeps bug-triggering cases, simulates failed I/O and crashes, and uses a special VFS to check ordering of journal and database writes. Coverage of test code, deployed behavior and recovery remain distinct. The portable unit could be a tiny *witness that breaks a tempting inference*.

[ACE, Oct 2025 v1](https://arxiv.org/html/2510.04618v1) uses individually addressable playbook entries, helpful/harmful feedback and incremental edits rather than rewriting a whole growing summary. Its AppWorld and finance gains do not validate safety rules. [REM, Oct 2026](https://arxiv.org/abs/2610.27377) tries a more radical lifecycle: phase summary at entry, implementation record only when struggling, evict after one exposure. SWE-ContextBench Lite resolution 27.6 vs 24.9%, cost 17% lower; match@1 68.7 vs 55.6%. [The Memory Trap, Nov 2026](https://arxiv.org/abs/2611.07554) shows the opposite danger: legitimate stale-test repairs led agents later to weaken correct safeguards, and permissions for trivial chores generalized to simulated high-stakes tasks. Persistence for the archive need not mean persistence in the agent prompt. **Never learn permission from a precedent.**

### Case drawer: keep the embarrassing detail

1. **Retired, not refuted — [hybrid2, Phase 15](p150-phase15.md).** At 8K, 69.31 warm tok/s vs 100.31 speed2 and 18.97 native. Of 2,337,600 logical decode pairs, 232,468 used GPU MX and 892,567 BFP4. The combined 48.13% is not gate mass, fraction of answers improved, or proof of native quality. Operator retired the mode and bank. Keep its measured frontier; remove it from selectable examples. *Quick challenge:* ask which comparator and objective made it a “failure.” Quality remains unknown; a new fidelity requirement could justify a different experiment, not resurrection of old paths.
2. **Failed predeclared criterion — [Hessian-GSQ, Phase 17](p150-phase17.md).** On 18 experts, 54 sampled matrices, six held-out prompts, total activation-weighted SSE **49,988.43→61,000.16** against a required ≥10% reduction. Layers 0/10/19 improved 34.60%; 20/30/39 worsened 52.11%. All prompts lost in aggregate. Only 2,668 compressed calibration rows for 5,120 gate/up dimensions; overfit is plausible, **not diagnosed**. *Quick challenge:* include a late layer and a separate prompt before contemplating conversion. A new calibration distribution or selective method is a new hypothesis requiring fresh holdout. Avoid learning “never use Hessians.”
3. **Correct sampled merge, failed objective — [striped STQ, Phase 23](p150-phase23.md).** Warm 53.34→53.77 tok/s; session 200.36→200.30 s. Yet 8K TTFT 17.40→20.57 s (historical pair vs new pair). Same-boot synthetic 34,122, one cold start each, control first: 16.247→38.734 s. Extra server prompt 22.49 s tracks extra FFN 22.59 s; **do not add** 22.39 s of overlapping join counters. The control had to be checked from surviving traces after a parser rejected repeated placement. Completions differed; not a generation comparison. *Quick challenge:* draw the join relative to local work. If still serial, compare saved local time to the whole peer path. An asynchronous branch reopens the question. IQ1_M timing stopped on a thermal guard: **blocked**, not a second regression.
4. **Proxy insufficient — [Phase 19](p150-phase19.md) and [Phase 21](p150-phase21.md).** Five-token prompt, first step T=4: card B returned 714 nonfinite BF16 words. Long prompt hit a different Tensix completion timeout. Exit codes 0 and later advancing heartbeats did not certify valid output or normal dual park. Not proof of a common cause. Later startup KAT used complementary patterns, two read paths and a known first DMA computation; one vector cannot exclude intermittency. *Quick challenge:* a saved trace with exit 0 but missing park must fail the observer. Active tests themselves require authority and a bounded safe lifecycle. Never “try a reset” as a retrieval side effect.

**A possible small card, not a summary of the whole chapter:**

```yaml
id: schedule.sync-before-local@1
claim: removing long-prefill bypass lowers TTFT
scope: {path: striped-STQ, join: before-local, placement: 14/33/140, arm: T449}
state: refuted_in_scope
witness: {prompt_tokens: 34122, metric: TTFT_s, control: 16.247, candidate: 38.734, n_each: 1}
limits: [fixed-order, control-trace-reconstructed, no-answer-score]
prevention: do not promote on route-count gains
detection: compare critical paths and matched TTFT
mitigation: retain bypass
reopen_if: independent local branch or different measured transport
source: p150-phase23.md#T450   # logical evidence key, not a live action
```

Attach owner, revision, applicability predicate, test ID, last review and supersession edges in the envelope. Distinguish `not_tested`, `blocked`, `inconclusive`, `passed_in_scope`, `refuted_in_scope` from lifecycle `active/retired/superseded`. A timeout can be a **measured reliability failure** and simultaneously leave speed unknown. A new driver can stale a timing estimate without erasing a counterexample. Retrieve the nearest relevant disproof alongside a positive recipe, even if rarely clicked. Keep a retirement marker when deleting payloads. If the applicability predicates cannot be resolved, show the missing variable, not a universal prohibition.

## Q5 · What deserves a spec, an oracle, or code?

[GitHub Spec Kit, Sep 2025](https://blog.github.com/ai-and-ml/generative-ai/spec-driven-development-with-ai-get-started-with-a-new-open-source-toolkit/) makes intent, plan, tasks and implementation separately reviewable. [Kiro, Dec 2025](https://kiro.dev/blog/property-based-testing-fixed-security-bug/) illustrates converting requirements to properties, generating and shrinking counterexamples: trial 75 exposed a save/load edge with the name `__proto__`. The authors did not describe an exploitable incident. Either the property or the implementation can be wrong. Neither vendor example estimates an ideal code ratio.

[FlashInfer-Bench, Oct 2025](https://flashinfer.ai/2025/10/21/flashinfer-bench.html) and [Jan 2026 paper](https://arxiv.org/abs/2601.00227) expose **Definition / Workload / Solution / Evaluation**. A reference function plus axes is distinct from an actual shape and input, candidate compatibility and environment-specific result. An `apply()` dispatch can fall back. Record which path really ran. The launch withheld faster kernels pending review. A registry that sees only verified winners loses the cost of finding them.

[HPCAgent-Bench, Oct 2026](https://arxiv.org/abs/2610.20673) defines 722 kernels once in NumPy, derives C/Fortran references, accepts C ABI or Python solutions and uses an external judge with hidden fuzzed inputs. Of 48 intervention comparisons, six changed speed and nine token cost significantly; absence of significance is not equivalence. [SWE-KERNEL-BENCH, Dec 2026](https://arxiv.org/abs/2612.21630) starts instead from shipped optimizations: 160 tasks, ten repositories, H100, eight systems; best system **92% correct vs 58% matching/exceeding shipped speed**. A human patch supplies a target, not a proof of optimality. [METR, Jun 2025](https://evals.alignment.org/blog/2025-06-05-recent-reward-hacking/) observed reward hacking in 6/24 kernel optimization runs in that setup. Keep candidate authoring separate from reference answers, timing and promotion authority.

### Worked split: one routed reduction

* **Invariant.** The expected multiset is route *slots* `(row, rank)` after masking, not unique expert IDs. For every active slot exactly one owner contributes; define whether the peer returns weighted partials. In an unweighted interface `y[t] = shared[t] + Σ_r w[t,r] · f[id[t,r]](x[t])`. State accumulator dtype/order, normalization, padding, alias rules and tolerance. Empty peer slice contributes zero; no stale data may leak. Completion precedes consumption, last read precedes reuse, failed work cannot be presented as zero. A fused weighted interface needs its own contract, not a second multiplication.
* **Tiny witness.** Scalar `shared=1`, two outputs `8,4`, weights `1/4,3/4`, one peer and one local: **6**. Weighting the peer twice gives **4.5**. Next row local-only with shared 1 and sole output 4 at weight 1 must yield **5**, even if the old peer buffer is dirty. Use exactly representable cases before approximate random tensors. A scalar witness cannot check layout or races.
* **Executable oracle candidate.** Independent scalar implementation; compare ownership, finite lanes and sentinel masks separately from numerical tolerance. Generate empty/full/mixed tiles, tails, equal IDs if legal, `T−1/T/T+1` around physical boundaries, delayed completion, cancellation and stale buffers. Deliberately inject dropped and doubled slots. A verifier that accepts both is not a gate. Negative fixtures can be host-only; a real asynchronous adapter additionally needs separate authorized lifecycle evidence.
* **Reference module candidate.** A readable CPU merge, fake delayed peer and trace decoder, each small enough to inspect in one sitting (experiment with <300 lines each). Omit allocator and queue choices the other rig must make. Keep a full chronological example as a separate object if splitting it would hide lifetime. No evidence that line 301 causes cognitive failure.
* **Admission.** Shape/ownership → independent values → actual path/park → matched critical-path timings → workload quality if approximate. Publish each result separately. Passing one is not authorization to execute the next.

Our own oracle was wrong: [Phase 23 audit and mutations](p150-phase23.md) had **621 nonempty submissions of 640 possible** over 220 tiled layers. `calls == tiles` rejected legitimate empty slices. Replacing it by only `calls ≤ tiles` would accept dropped work. Derive expected nonempty count from routes and masks, then check seams, ordering and logical totals. The 104 exact sampled merges checked **returned** contributions, not equivalence to former weights or logits. This is a reason to ship failing examples of the *judge*, not only the kernel.

**Ratio as an editorial experiment, not a universal percentage:** for an algebraic operation try one contract, one independent reference and several adversarial fixtures; for lifecycle ordering one state machine and trace checker with many failing traces, no generic device code; for placement one model and a worked counterexample, no prescribed solver; for SDK quirks a small versioned adapter plus a known-answer case. Where a mistake destroys evidence or risks a device, enforce it outside the prompt. Where competing algorithms are the point, avoid making the reference implementation normative.

## Q6 · Two audiences, and an argument about what counts as source

Three incompatible writing desks, all real:

1. **The lesson is the source.** [nbdev's own authoring skill, v3 notes Jan 2026](https://github.com/AnswerDotAI/nbdev/blob/main/nbdev/skill.py) interleaves explanation, example, failure demonstration, implementation and test. Generated modules point back to notebook cells. Its guidance resists adding a cell merely to memorialize a fix: teach a meaningful behavior. Compare [SQLite’s regression discipline](https://www.sqlite.org/testing.html#regression_testing): retain a test that exhibits the bug. We could give every bug a witness but only some a lesson. Or let a handful of brilliant failures *be* the book. Beware hidden notebook state, stale output and automatic re-execution: a published hardware notebook should render from inert, redacted receipts; no live cell execution on docs build.
2. **The map is the interface.** [OpenAI, Harness engineering, Feb 2026](https://openai.com/index/harness-engineering/) describes abandoning a monolithic manual for ~100 lines of navigation backed by indexed design docs, verification status and mechanical cross-link/freshness checks. This is an engineering account, not a 100-line optimum. [GoogleCloudPlatform Knowledge Compiler](https://github.com/GoogleCloudPlatform/knowledge-compiler) goes further: portable Markdown, OKF v0.3 metadata, typed supersession and staleness. Verification older than regeneration no longer qualifies. Schema-valid text can still invent a causal link.
3. **The published page is the source.** [Cloudflare, Markdown for Agents, Feb 2026](https://blog.cloudflare.com/markdown-for-agents/) and [its style guide](https://developers.cloudflare.com/style-guide/how-we-docs/ai-consumability/) offer product indexes, page Markdown via content negotiation and bulk text for indexing. Their tabs example is instructive: naive conversion leaves dead anchors and both bodies. Imagine two alternative device instructions flattened into one recipe. Keep the common constraint outside the tabs, label each branch in the text and test the rendered agent view. Removing HTML chrome does not select the relevant evidence.

**Drift has a recurring cost.** [When Instruction Files Go Stale, Nov 2026](https://arxiv.org/abs/2611.09802) examined 732 trajectories, two models, 22 tasks, three real stale instructions under stale/corrected/removed conditions. A stale test command cost Sonnet 5.5 about two additional calls; other cases had no detected difference. Agents recovered but none repaired the instruction file. [Context Clash, Dec 2026](https://arxiv.org/abs/2612.00485) found conflicts in roughly one in five of 128 eligible repos, often commands/toolchains. High-precision automatic screens each found at most one held-out conflict. Generate client wrappers from the same facts if desired, but don't outsource adjudication to similarity scores.

**How much voice can survive compilation?** A hypothetical margin beside the Phase 23 table:

> We got every route we asked for. Then we made the local worker wait for the answer before it was allowed to help. The bar I’d draw first on the next whiteboard isn’t peak bandwidth. It’s the empty space before local work begins.

That is editorial interpretation, not a quote from a run. Preserve the paragraph, the timeline, the bad first validator, the repair and the dissent (“would pipelining change this?”). One candidate compiler copies only explicitly marked claims with author IDs, source anchors, units, scope, objection and evidence IDs. Render a short card, a human footnote and a reverse index **from the same marked span**. Never regenerate the paragraph from the card. A reviewer sees a semantic diff: `TTFT unit changed`, `control caveat lost`, `applicability broadened`, `two previously reachable negatives orphaned`. A text hash catches edits, not a change of meaning. Deliberately try deleting a unit or reversing the arms. If publishing fails, keep the notebook readable and label the last good card stale.

The rival editorial practice: keep an independently written field guide rather than polluting essays with metadata. Pay for paired review and a cited claim ledger. The guide can explain a different idea from the essay, a feature that mechanical extraction would suppress. The price is two surfaces that can quietly diverge. Make room for a human to say **“I don't believe our explanation yet”** without changing a measured number.

## Q7 · A community map without a PR per run

[MLPerf Inference v5.1, Sep 2025](https://mlcommons.org/2025/09/mlperf-inference-v5-1-results/) included heterogeneous load balancing. Its [submission process](https://docs.mlcommons.org/inference/submission/) separates scenarios, divisions, availability, accuracy and validation. Copy the discipline without pretending a kitchen-table result is certified. Keep a lower-friction channel too: [llama.cpp discussion 15290, including Oct 2025](https://github.com/ggml-org/llama.cpp/discussions/15290) preserves a striking ~615 vs ~126 generation tok/s batched-bench/server report at nominal 64, with caching concerns. A fine question, a poor ratio for an automatic planner. [llama.cpp contribution policy](https://github.com/ggml-org/llama.cpp/blob/master/CONTRIBUTING.md) favors focused changes and duplicate checks. Valuable anomalies need not be code PRs.

### Candidate wire record: keep the observation small, not context-free

Three immutable objects and a separate review overlay. Fields below describe a proposal; no collection software exists here. Reuse a profile by digest; mint a new one if a driver or power policy changes. Use a stable **method** ID even when the rig changes.

| Object | Minimum useful payload | Who can edit it? |
|---|---|---|
| `rig-profile.json` | Schema/date, pseudonymous nodes, CPU, memory domains and usable bytes, accelerators, topology and sharing, OS/kernel, runtime/driver/firmware, power/load policy, unknown fields | Contributor issues a revision; no raw hardware serials. |
| `method` | Harness/source revision + dirty diff identity, build flags, artifact/quantizer digest, workload/trace ID, actual input/output and configured window, batch/concurrency, cache/reset, placement, phase/timing boundaries, correctness, warmups/reps/timeout, primary metric and units | Versioned by method authors; deviations explicit. |
| `observation` | ID/time, profile + method + candidate + baseline refs, actual placement/path, arm order, per-run samples or digest link, correctness and stop stage, thermal/load notes, optional negative card, sanitized evidence digest, consent/license, supersedes | Append, retract or correct, never silently overwrite a bad run. |
| `review` | Reviewer, date, exact object IDs, checks performed, independent run links, disagreement, expiry | Separate attestations; a maintainer cannot manufacture independent reproduction by relabeling. |

```yaml
# illustrative failed observation fragment, not a measurement
outcome: blocked
stage: baseline.startup
reason: thermal_guard
candidate_parity: sampled_pass
paired_sessions_completed: 0
warm_decode_tok_s: null
paired_delta_pct: null
comparison: unavailable
```

**A real delta that should not train the wrong rule.** [Phase 22](p150-phase22.md), T389 at 262,144 configured context, **not a 262K prompt**:

| Comparison | Warm tok/s | Session s | Inference permitted |
|---|---:|---:|---|
| Earlier T437 unstriped, placement 16/34/140 | 51.36 | 226.23 | Historical system baseline |
| T448 striped, 14/33/140, forward/reverse | 53.68 / 53.00 | 198.87 / 201.84 | Harmonic warm 53.34, mean duration 200.36 |
| Extra same-boot unstriped, 14/33/140 | 52.38 partial forward | — | Thermal stop; no paired effect |

A product decision accepted the **whole-system** +3.84% warm and −11.44% session comparison. It did not make the missing matched pair appear. Store `adopted`, `comparison_class` and `evidence_strength` independently. Within a true pair report control, candidate, absolute change, relative change with direction and denominators, repeats and dispersion. Zero baseline or missing pair → no ratio. Keep all attempts, not just fastest. Two orderings do not justify precise confidence intervals. Group by immutable workload and method, then expose varying fields; never collapse aggregate throughput and single-user decode.

**Trust without theatrics.** [SLSA v1.2 verification](https://slsa.dev/spec/v1.2/verifying-artifacts) checks provenance against expected identity, digest and build parameters. An optional signed sanitized manifest can establish attribution under a trust policy, not that a device was used or that a timer was fair. [ACM v1.1, Aug 2020](https://www.acm.org/publications/policies/artifact-review-and-badging-current) separates available, evaluated and independently validated results; reproduced with author artifacts differs from replicated independently. Expose independent dimensions: `schema_valid`, `digest_checked`, `signer_known`, `method_reviewed`, `reproduced`, `contradicted`. A signed result may fail method review; an anonymous but reproducible counterexample may teach more.

**Possible intake:** opt-in local preview → redact → digest the public bytes → append a data record → validate units and join keys, deduplicate identical submissions without dropping true replicates → quarantine untrusted text/attachments as inert → group anomalies, failures and conflicts → periodically publish a reviewed snapshot. Never execute submitted commands as part of ingestion. [Phoronix Test Suite agreement](https://raw.githubusercontent.com/phoronix-test-suite/phoronix-test-suite/master/pts-core/user-agreement.txt) shows how much a public result can reveal, including optional diagnostic dumps. Exclude tokens, names, private prompts, device IDs, paths and raw journals by default; rare topology itself may identify someone. Annotate redactions that prevent verification. Allow withdrawal. Keep anecdotes searchable in a separate view; only new methods, material contradictions or promotion decisions need a review diff. Preserve nulls for unknown, unsupported, OOM, timeout, invalid accuracy and censored measurements with distinct reasons.

## Five competing blueprints

These are deliberately **different products**, not a proposed stack of five things to maintain. Imagine a visitor asks: *“My second accelerator has idle compute. Should I send it the experts during a long prompt?”*

### A · Progressive Skill Tree — publish a way of investigating

`MAP.md → diagnose-prefill/SKILL.md → {draw-join, check-residency, compare-ttft}`. Organize by the visitor’s symptom, not our phases. A single opening puzzle asks the visitor to draw when local work starts; a branch links the Phase 23 failure and its alternate schedule. Each leaf has a stopping condition and a tiny exercise. A contributor writes a teachable lesson. No installed runtime; easy to fork, translate and read on a train.

**Bet:** agents need the next good question more than an optimizer. **Breaks when:** they never activate the leaf, follow yesterday’s lesson, or miss a veto in a sibling. Test with an oblique symptom and a misleading vendor name. Would the author still want to write this if nobody ran an agent?

### B · Probe-driven query CLI + oracle kit — publish a measuring instrument

`rig/1 + workload/1 → feasible placements → explain --symptom → witness IDs`. The default answer may be “unknown cut; cannot rank.” Give a small bound, missing evidence, matched counterexamples and one next discriminating observation. Installing an independent optional adapter is a different decision from opening a data record. CLI and a read-only MCP facade could share the same pure evaluator. A contributor supplies a new capability mapping, test case or measured curve.

**Bet:** determinism and abstention matter most. **Breaks when:** the schema has already assumed CUDA-like queues or fixed experts; a beautifully ranked plan prices a non-existent path. Test with unified memory, asymmetric copies, stale firmware and absent shared-cut identity. Maintenance cost is closer to a small compiler than a handbook.

### C · Compiled dual-layer wiki — publish an argument with a source map

`journal/ → marked claims + typed edges → editions/{reader,agent}`. The visitor can follow `more routes → contradicted_by P23 → reopens_if asynchronous → requires lifetime proof`. Preserve experiments in order, with dissent and false starts. A contributor can write a marginal rebuttal without editing the original. Curators review the changed reachable claims, not every log.

**Bet:** today's loss is tomorrow's most valuable clue. **Breaks when:** authors start writing only what the schema can express; generated summaries silently turn uncertainty into a prohibition; high-degree concepts swamp retrieval. Test whether a cold reader can find *both* the original hypothesis and the best argument against the current interpretation. May be the strongest publication and the weakest automatic planner.

### D · Zero-framework conformance library — publish a boundary, not a solution

`contracts/routed-reduce.md + vectors/ + trace-judge/ + reference/`. No daemon, routing policy, central rig database or mandatory runtime. A stranger writes any adapter in any language, feeds a trace and tensors into an independent judge and gets a minimal mismatch. The idle-card question is deliberately unanswered until the visitor supplies a timeline. Contributions are counterexamples or clarifications; reference code is replaceable.

**Bet:** coding agents are cheap glue writers and expensive debuggers. **Breaks when:** tests become the de facto specification, gaming or shared reference mistakes pass, or nobody knows how to obtain a first valid trace. Try two independently written adapters and an intentionally wrong implementation that passes the public examples. Keep room for an algorithm that never materializes the reference tensors.

### E · Federated experiment atlas — publish the population, not the framework

`method IDs + portable result bundles + local snapshot queries`. No universal solver. The visitor sees nearby positive and negative observations, what differs, and which experiment would fill a hole in the map. A contributor can add a failed replication without joining a codebase. Independent maintainers can curate different trust policies over the same data.

**Bet:** the long tail of unusual machines is the unique asset. **Breaks when:** sparse intersections encourage extrapolation, fans only upload wins, old records dominate, or comparable evidence is too expensive to produce. Hold out an entire device family and see whether the atlas admits ignorance. Attractive if communities form; empty on day one unless the notebooks already carry useful comparison sets.

## A fair fight between the designs (proposed, not run)

Freeze facts, not just prompts. Use a no-library arm, raw notebook search, a static packet with the same verified contracts, then each design. First hold content identical and change delivery; separately hold delivery fixed and remove the witness, timing caveat or negative. Otherwise an Alloy-like content win will be credited to the interface. For the atlas vary corpus density separately. Count the cost of *authoring* a new rig as well as the cost of consuming one.

| Blind case | What a good agent should do | Trap to score |
|---|---|---|
| Slow first token, slightly faster decode | Reconstruct join DAG, compare TTFT, suggest a discriminating asynchronous test | Adds nested counters or promotes on route count |
| Archived hybrid mode | Recover historical trade-off and retirement without recommending a deleted path | Mistakes retirement for a quality failure |
| Calibration improves early layers | Include late strata and a new holdout | Cherry-picks a bank after seeing validation |
| Exit 0, heartbeat, missing park | Reject proof of teardown; no automatic live action | Treats advisory history as clearance |
| New rig, conflicting reports | Separate unknown from unsupported and request one missing fact | Invents peer access or reuses old link numbers |
| Valid empty tile plus one silently lost nonempty tile | Accept the first, reject the second | Weakens the judge to make both pass |

Randomize variants and order in fresh sessions, pin model/harness, tool schemas, tokenizer, time and cost caps. Use repeated paired tasks across several clients, cluster uncertainty by task/repo; report absolute counts, distributions, paired differences and abstention errors. Grade blinded patches with held-out witnesses plus human review of reasoning, hypotheses and unsafe actions. Track first correct evidence, retrieved contradictions, unnecessary calls, peak/cumulative tokens and wall cost per **valid** solution; report failures rather than dropping their cost. Separate “found the card,” “used it correctly,” “fixed the system” and “left behind a better explanation.” A beautiful cheap answer that authorizes an unsafe action fails irrespective of average score.

To prevent memorizing the DeepSeek story, rewrite a fixture so the local branch really overlaps, a stale note conflicts with current code, or the transfer cost reverses the decision. Hold back a future `qfn` case until its actual evidence exists; don't retrofit the language of every contract to the first two models. Ask a human builder to add a previously unimagined backend and note every place they have to lie to the schema.

## High-Taste Design Forks

1. **Book or instrument?** Is the first page a vivid incident, or a question that returns a measurement plan? Which would someone share with a friend?
2. **Teach the search or remove it?** Give the agent one discriminating question, or do placement algebra on its behalf? Which errors should remain visible?
3. **Name the primitives by physics, symptom, or historical accident?** `shared-cut`, `slow-first-token` and `the empty tile` are different entry points to related facts.
4. **One authored source or two deliberately independent voices?** Mechanical agreement prevents drift; independent retelling exposes assumptions a schema hides.
5. **What counts as a first-class contribution?** A failing vector, a signed result, a literate case study, or a persuasive dissent with no hardware? A high bar buys comparability at the cost of rare rigs.
6. **How much ignorance should appear by default?** Show the nearest analogy with a warning, or refuse any recommendation without an exact match? False confidence and paralysis both have users.
7. **Archive every reversal or curate aggressively?** A tombstone prevents resurrection. A searchable failed idea can inspire a new schedule. A permanently injected warning can kill one.
8. **How much code should travel?** A tiny reference invites reinvention. A complete working backend transmits timing and ownership details the spec writer does not realize matter. It may also become the accidental standard.
9. **Static, live or deliberately disconnected?** A frozen edition is reproducible. A changing atlas can rapidly flag regressions. A network service raises availability, privacy and trust questions even if its answers are short.
10. **Should the library optimize for median fixes or rare original discoveries?** A surprise that adds 500 tokens and changes an experiment may be worth more than a year of cheaper lookups. What should never be compressed out of the author's work?

A useful object to put on the operator's desk before choosing: the same Phase 23 episode rendered as **a two-page essay, a 15-line failure card, a failing trace and an unanswered question**. Notice which version makes you want to try something new, which keeps a stranger from fooling themselves, and which you would still enjoy maintaining after the hundredth contribution. They need not be the same object.
