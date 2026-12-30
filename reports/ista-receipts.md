# T167 — paired CLI completion and exposure contract

**Synthetic only.** [Verifier](../probes/ista_receipts/receipts.py) and [mock producers/tests](../probes/ista_receipts/test_receipts.py) exercise the evidence side of [T164](ista-override-review.md), not a runner or model. `taskset -c 0 python3 -BS probes/ista_receipts/test_receipts.py -v` — [7 tests passed](../.scratch/T167/tests.txt). Standard library, one CPU, no engine/vendor execution, model inputs, devices or network. No answer scoring, latency, numerical, deadlock or memory-ordering result.

## Evidence and invariants

`paired(plan, children)` verifies an ordered, complete, nonempty schedule of adjacent pairs. One predeclared synthetic binding per cold child: unique nonce, pair, arm/build, manifest, pack, tokenizer/template, effective policy and prompt hash. Both sides share the prompt and controls, **not** output IDs, routes or lengths. Same-arm repeats allowed. No result returned on any failure. Inputs are in-memory records, not an untrusted JSON parser. Synthetic pins, deterministic nonces and hashes detect inconsistency, not fraud. Never construct live evidence from the plan or accept these fixture identities for real observations.

Each layer carries nonce, step sequence, global layer, router IDs and native owners in `r=t*6+k` order. Recompute key matches independently, require unique valid IDs per row, one owner per repeated group, and exact normalized bank **and destination** for all pointers. Distinguish selected slots, successfully computed provider rows, pointers actually substituted, and completed reference contributions. The last count is inferred only after checked join, enqueue, complete ordered 40-layer step, successful dependent sync and terminal reconciliation; it is not a device readback. Reject all partial work. One stale layer, sequence swap, wrong pointer at r=47, spoofed mask, missing release, late sum/sync failure, prefix-only cancellation or timeout invalidates the observation. Tests reseal changed ledgers to exercise semantic checks.

Fixture: 26 prompt IDs; 25 prefix rows (8/8/8/1), final prompt decode picks the first output, two generated inputs pick the second and EOS. Exactly 3 output IDs including EOS, **7 steps, 28 inputs, 280 layer visits, 6,720 assignments**. The terminal EOS is never fed back. Invented three-key selection varies across repeated widths, with multiple matches per row and repeated IDs across rows.

|Phase|Rows|Opportunities|Matched|Distinct groups summed over visits|Touched visits|Touched rows|
|---|---:|---:|---:|---:|---:|---:|
|Prefix|25|6,000|31|10|8|25|
|Last prompt|1|240|3|3|2|1|
|Generation|2|480|5|5|4|2|
|Total|28|6,720|39|18|14|28|

Per-key assignments 28/4/7, here also main/CPU/reading respectively. No router mass, draft or rejected-suffix estimates. Separate unequal-output/zero-hit test accepts a shorter valid answer; zero hits cannot discriminate weight effects.

|Arm|Matched|Computed|Applied|Completed reference|
|---|---:|---:|---:|---:|
|Step-stock|39|0|0|0|
|Shadow-I|39|39|0|0|
|I, F or MSE (each)|39|39|39|39|

Fixture pairs: step-stock repeat, step-stock/shadow-I, shadow-I/I, I/F and F/MSE. No ordinary bulk stock exposure claim. Unlike step-stock, normal stock would require separate bulk instrumentation or explicitly unavailable coverage. This is not the [T124](ista-quality.md) pilot or a replacement for its scoring plan.

## Trusted producer plan (not implemented)

Paths under [pinned T003](../.scratch/T003/basalt), DeepSeek files under `src/models/deepseek41/`.

1. **Parent and startup.** Generate independent unpredictable single-use nonces, persist consumed identities across batches, enforce one fresh process per observation, launch/exit deadlines and bounded private channels. Verify linked image and immutable opened sources independently. Have the reviewed child report actual effective controls after load/attach (`model.cpp:801–869`, `src/program/generate/adapter.cpp:527–538,582–594`), including text-only, zero reuse, no drafts, window cap one for generation, pinned EOS and sampler. Bind actual prompt IDs to independently rendered non-thinking input. No oracle, teacher, diagnostics or logits. [T163](ista-provider.md) is not live pack attestation. Add explicit control modes; no fallback on provider failure.
2. **Input and phase.** Tag the prefix and last prompt separately at `src/program/generate/adapter.cpp:125–195,250–260`; generation at `:286–331`. Record actual inputs/positions at `session_step.cpp:235–257,279–294`. Verify complete coverage rather than trusting `step_prompt_tokens` success (`:225–232` can break early). No callbacks or rewinds. Assign step identity before routing and propagate it into each layer receipt.
3. **Actual exposure.** At [T158 patch](../probes/ista_override_engine/engine.patch) lines 285–288,316–319 capture acquired IDs and independent key mask; set computed bits only after full row/receipt checks in [Boundary::run](../probes/ista_override_engine/t158.hpp#L94). At patch lines 298,329 after native classification and substitution, classify each actual pointer against known mapped host, device and reference bases plus exact offsets; never derive applied from intended mask. Record unique groups and native owner before discarding private details. Preallocate evidence; no logging, allocation or synchronization under a pending wait. Require the join-liveness fix from T164, then check actual drains, releases and sum launches (`ops_kernels_routed.cpp:294–336,605–647`, `ops.cu:167–170,223–226`). Commit only after the checked final sync (`session_step.cpp:480–483,510–525`) and successful boundary finish.
4. **Terminal.** Instrument actual `emit`, EOS decision and generation loop exit (`src/program/generate/adapter.cpp:275–286,375–399`). Reconcile exact picks, usage, ordered ledger digest, separate terminal record and independently parsed stdout IDs through EOF. Require first authorized EOS as last ID within cap, not cap alone, checked final drains, no cancellation and clean child exit. Parent strips only terminal EOS and verifies pinned decoding, nonempty visible output and no hidden reasoning before accepting `visible`; no text-as-evidence. The fixture models these checks as trusted observations. A real adapter still needs strict framing, authenticated channel binding, privacy review, negative integration tests and separate authorization.
