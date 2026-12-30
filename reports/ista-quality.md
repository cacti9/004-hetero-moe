# T124 / B17 — stock-repeat quality control (offline only)

**No model observations.** [T097](ista-capture-device.md) saw different greedy text in a single off/on pair with different speculative windows; [T096](ista-alignment.md) checks local arithmetic, not downstream answers. Neither estimates stock repeatability. First measure stock/off against itself, *without* changing capture or introducing a candidate. This fixture tests that analysis path, not Basalt or its settings.

## Reproduce

Repository root, Python 3.10+ standard library, one sequential process at a time. No clients or servers. Use CPU 0 if allowed, otherwise substitute one permitted CPU.

```sh
set -eu
mkdir -p .scratch/T124
q=probes/ista_quality/quality.py
taskset -c 0 python3 -B probes/ista_quality/test_quality.py -v
taskset -c 0 python3 -B "$q" plan > .scratch/T124/plan.jsonl
taskset -c 0 python3 -B "$q" mock > .scratch/T124/mock.jsonl
taskset -c 0 python3 -B "$q" score < .scratch/T124/mock.jsonl > .scratch/T124/score.json
```

Seven tests passed, including malformed, duplicated, incomplete, reordered, cached, truncated, errored, over-budget, mismatched and reasoning-bearing records. Empty stdin returned 1 and no scores. **Injected** fixture: 192 records, 96 pairs, 40 exactly equal texts, 60 both pass, 10 both fail, 14 A-only and 12 B-only. Thus 56 text changes but only 26 outcome flips; paired B−A pass change −2/96. Artificial completion counts A/B 443/463 (+20/96 per pair), not tokenizer measurements. These figures are regression checks only.

## Frozen protocol

- [Holdout v1](../probes/ista_quality/tasks.py): 12 Python output predictions and 12 constrained logic transformations written for this check. Suite SHA-256 `415639f1fdee63fbadf93ee684cd9c2335f115e7e748506581f1ae04c751501e` binds prompts and literal keys. Keep out of calibration, ranking, prompt tuning and retries. Public synthetic examples, not proof of uncontaminated training data. Never run answers. Exact text compares decoded content verbatim; pass requires the entire literal key after stripping only outer ASCII spaces, tabs, CR and LF. Explanations and fences fail. Empty/whitespace-only output is invalid.
- [Plan and scorer](../probes/ista_quality/quality.py): four rounds of adjacent matched stock A/B pairs. SHA-256 shuffle with fixed design seed 12417; first-arm allocation balanced 6/6 per family per round and 2/2 per task across rounds. IDs outside prompts; per-task decoding seed and request fixed across all eight observations. Greedy, top-p 1, one slot/choice, 64-token cap, no thinking, capture, speculation, suffix or cache. Arms are exchangeable labels, not first/second or two different configurations.
- `plan` emits expected JSONL. `mock` emits normalized responses containing that exact plan; `score` accepts only this version's strict schema/order, not raw bench logs. One newline-terminated record per request. Require complete successful stop (not `length`), visible content, no reasoning, positive bounded counts, matching totals and within-task prompt counts, zero cache in both usage and timing. Reject missing/extra data, duplicate keys, metadata drift or any failed check with nonzero exit and no partial estimate. No dropping or imputing. Metadata assertions cannot authenticate actual execution.
- Aggregate each paired difference or disagreement over rounds **within task**, then weight the 24 tasks equally. Signed pass differences can cancel: inspect both discordant counts and unsigned flips. Cost is completion tokens, not wall time. `hoeffding95` is a conservative pointwise bound for the mean under independent task clusters, clipped to the metric range, radius `(high-low) sqrt(log(40)/(2·24))`. No independence assumed inside a task. Fixed examples, common engine state and simulated data do not establish those sampling assumptions. No population coverage claim, multiplicity adjustment, equivalence decision or quality gate from these numbers.

## Proposed minimum before candidate testing (separate approval)

1. Freeze and independently review keys, reserve disjoint pilots, pin model/build/template/tokenizer/engine flags and verify actual seed and thinking support. Under the existing privacy, monitoring and stop rules, validate a **new versioned** adapter against [bench SSE and usage checks](../probes/basalt_client/bench.py) and [non-thinking requests](../probes/basalt_client/long_code.py). Retain ordered observed requests and final content locally; verify terminal usage, `[DONE]`, IDs, no hidden reasoning, cold resets, independent equivalent launches, disabled speculation/suffix and identical warm-up. Never synthesize missing evidence from the plan. No live adapter here.
2. Run at least the complete four-round stock/off pilot across fresh starts, with full coverage and zero protocol failures. Investigate drift by task, order and launch. A failure invalidates the run; revise and re-freeze rather than selectively retry. Separately measure on/on if studying capture. This small panel screens plumbing, not rare regressions.
3. Before comparing a candidate, predeclare practical pass-loss, disagreement and cost margins; size a fresh representative independent-task panel using stock discordance, launch clustering and target precision. For scale, even zero flips in **300 independent tasks** gives a one-sided 95% binomial upper limit of `1−0.05^(1/300) ≈ 0.99%` on any flip per task under iid sampling. Repeats are not new tasks. Require adequate precision and stable stock controls first. Later randomize matched stock/candidate blocks with contemporaneous same-arm repeats, changing only the declared factor. Inconclusive intervals are not parity; this narrow panel cannot establish general coding quality.
