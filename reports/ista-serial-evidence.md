# T172 — Serial step evidence into T167

**The frozen T166 interface works for a synthetic producer, but `Run::last()` alone is insufficient.** [Mock CLI](../probes/ista_serial_evidence/mock.cpp) exercises the actual T166 `Run` and `serial` plus T158 `Boundary` on CPU. [Bridge](../probes/ista_serial_evidence/bridge.py) translates its frames to the unchanged [T167 verifier](../probes/ista_receipts/receipts.py), including `paired`, not a rewritten acceptance check. No engine patch, adapter change, real binding, capture or model input.

## What was observed

- The CLI owns sequence, position, phase, input IDs and picks. Prefix windows are 8/8/8/1. First single is the last prompt token, **not** generation. Feed back only nonterminal picks. Each prompt window commits inside the step, not again at prefill return.
- [Route and prepare](../probes/ista_serial_evidence/mock.cpp#L68): copy IDs and native owner from synthetic lookup in `r=t*6+k` order. T166 records the main mask but cannot distinguish CPU from reading. Observe actual provider destinations in `Toy::compute`, rejecting duplicates. Preserve their mask only after successful `prepare` (T158 checks identity, receipt and every output value); do not synthesize it from mode or hits. Matched comes from the T166 committed routed mask. T167 recomputes matches from IDs.
- [Choice through consumption](../probes/ista_serial_evidence/mock.cpp#L87): take the final pointers after `choose`, classify each against distinct simulated main, mapped and reference addresses with exact destination, and reconcile with `Layer.main/applied`. Mock consumer reads the first scalar of each chosen row. This is neither numerical validation nor a GPU sum. The actual T166 callback order requires deferred, CPU and reader success before the mock enqueue; check consumption and drain before advancement. Require one drain per layer plus one dependent tail/head drain per step.
- [Commit](../probes/ista_serial_evidence/mock.cpp#L145): only after `finish(synced)` copy `last()` once before another begin or finalize. No independent cumulative exposure counter. One frame per step, 40 visits each. `applied` is submitted pointer identity. **Only T167** credits completed reference assignments from synced steps, with no batch result on any rejection. A failed final drain still invalidates all earlier frames and token output.
- A cold process emits `T` IDs on stdout; stderr carries a nonce-scoped mock binding, steps, layers and independent terminal usage/IDs after `finalize`. [Decoder](../probes/ista_serial_evidence/bridge.py#L51) reads through EOF and seals the decoded records, without passing the plan to `unpack`. T167 compares actual token chains, usage, first EOS and adjacency against the predeclared plan. Mock names expand via `pin`, not measured image/pack identity. Visibility is only a toy vocabulary check.

## Results

`taskset -c 0 bash probes/ista_serial_evidence/run.sh` — C++20 UBSan on one CPU, [five bridge tests and seven original verifier tests passed](../.scratch/T172/tests.txt). [Source digests](../.scratch/T172/source.sha256). Five adjacent synthetic pairs: step-stock repeat, stock/shadow-I, shadow-I/I, I/F, F/MSE (stock here means step-stock). Per child: 26 prompt IDs, three output IDs including EOS, seven steps, 28 input rows, 280 visits, 6,720 opportunities. The 39 matches split 31/3/5 by prefix/last prompt/generation; 18 visit-local groups, 14 touched visits, 28 touched rows. No double counting overlapping groups or terminal EOS.

|Mode|Matched|Computed|Applied|Completed reference|
|---|---:|---:|---:|---:|
|Step-stock|39|0|0|0|
|Shadow-I|39|39|0|0|
|I, F, MSE each|39|39|39|39|

[Negative checks](../probes/ista_serial_evidence/test_bridge.py): cancellation after eight rows, bad provider receipt, deferred/join/reader failure, redirected pointer, launch, consumption drain and final dependent sync leave only one committed step. Failed terminal drain leaves seven steps but no completion. All ten reject even with forged zero exit. Resealed corruptions include sequence, masks, slot 47, split group, duplicate ID, join/enqueue, sync, cap and drain; separate tests cover replay, duplicate step, ledger, cancellation, timeout status, malformed framing and changed/truncated stdout.

## Remaining gates

This is not authenticated transport. Hashing after decoding cannot detect arbitrary internally consistent rewrites. T166 does not expose native read classification, independent compute callbacks or actual consumer status through `last()`; those observations need instrumentation at the corresponding real boundaries, not guesses from mode. A separate reviewed adapter must bind actual controls, immutable sources, effective sampler and tokenization, enforce nonce freshness, bounded private framing and deadlines, and observe real exit/drains. Require independently verified weights and provider arithmetic, linked-build review and separately authorized runtime ordering tests before scoring. All real bindings remain inert.
