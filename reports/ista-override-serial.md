# T166 — serial quality-only routed merge

**Offline variant, not ready to score.** [serial.patch](../probes/ista_override_serial/serial.patch) is relative to unmodified Basalt `b9761d8d944888a0b8de5b568f7e4b24e1f1580d`, **not** stacked on T158. It borrows [T158's unchanged Provider and Boundary](../probes/ista_override_engine/t158.hpp). No key, pack, weight, receipt protocol, engine binary or live result is included. Both the existing provider binding and the new keys-only binding return empty; all enabled starts must fail until independently verified. No native fallback on failure.

## Controls and scope

Use one clean consistent build, one cold process/session, one serialized request. `BASALT_T166` undefined is native, including its original scheduling. 1/2/3 are I/F/MSE; 4 is step-stock, **not** an absent provider in an override arm; 5 is shadow-I. Step-stock requires an authenticated, ordered three-key selection but no weight provider. Shadow calls the I provider including finite and receipt checks, discards its result and uses every native pointer. Bind after process claim; reject fast math, simultaneous T158, bad geometry, adapters, lossy routing, multiple cards/sessions, peer/direct SSD, non-file-backed or frozen tier, per-expert layouts, diagnostic dumps, drafting and `max_window()!=1`. Selected layers require IQ1_S 19/19, 6,912,000-byte blobs and clamp 10. This deliberately narrows T158, not a general server or speculative path.

Only one nonempty complete prefix from position zero, no stop/yield or continuation metadata, no images, restore or batch path. Process the entire prefix as no-head steps of up to eight; require history and KV positions equal the full request. Decode is a contiguous single with next-token output, no row array, draft tree, logits, redraw or logprob API. First decode consumes the last prompt token. No diagnostic single-row prompt substitute. A caller falsely declaring a shorter prefix is not detectable without an outside input commitment.

## Ordering and checks

- Both routed paths reject peer before arm. A checked main-stream synchronization replaces ID polling after head/row publication. `prepare` validates actual layer/width/IDs and a registered fresh 491,520-float mapped allocation (+983,040 bytes). Native host rows use bank zero. Input is row `r/6`; reference host row `245760+r*5120` is addressed in the sum through the **device alias** at the same offset. Row 47 ends at 491,520 exclusive. `choose` rejects unexpected original main or mapped addresses, computes matched separately from actual applied masks and keeps original router weights. No extra pointer memory in reduction kernels.
- Native lookup, CSR, dispatch and CPU work still happen. [serial](../probes/ista_override_serial/serial.hpp) runs any deferred Engram callback, joins ready CPU work, runs and joins reading CPU batches (`expert_tier_lookup.cpp:527–565`), waits for file completion, checks launch status and device completion. Failure suppresses the sum. No routed join word, GPU host-dependent wait or ID spin. Host writes finish before launching the unchanged `weighted_sum_window` / `weighted_sum_row_ptrs` with shared output. Check completion **before** promotion, gap and ordinary pump (`2+T` or `3`), then drain again. This sacrifices overlap and may shift residency relative to stock; it is not a latency experiment.
- On dispatch failure `CpuJoin` unwinds. Step checks residual CPU, reads, Engram tickets, device completion, tier health and positions before committing all 40 layers. Tier land/settle synchronization, read and gap-record errors latch tier failure. Session teardown waits readers/tier, checks stream/device drains and finalizes negatively on missing decode or failure. Failed observations must be discarded even if stdout already contains tokens. `run.last()` is only the last completed step until next begin, not a log. Copy it at commit (including inside prefix loops) for future T167 integration; its prompt flag denotes **no-head** steps, not semantic phase. `finished()` is local state, not attestation or child exit enforcement.

## Reproduction and evidence

From repository root, without editing the checkout:

```sh
taskset -c 0 bash probes/ista_override_serial/offline.sh host
taskset -c 0,1 bash probes/ista_override_serial/offline.sh objects
```

Host C++20 UBSan mock passed all five modes. Synthetic prefix 8/8/8/1 then three singles = 28 rows, 6,720 opportunities per mode. Replayed width eight changes mask to zero then back; 60 assignments matched. I/F/MSE computed and applied 60, stock 0/0, shadow 60/0. Separate fake alias bases, maximum slot, repeated expert IDs across tokens, guard bands, exact pointer choice and callback order checked. Injected provider, bank, pointer, missing layer, discontinuity, cancellation/partial request, logits, deferred, reader, pre/post-sum, post-pump and final drain failures. These tests exercise the helper and predicates, **not** compiled engine execution or GPU memory coherence.

Nine patched C++ units compiled in mode 4; disabled preprocessed units matched pinned source ignoring blank lines. Other mode bindings passed syntax checks. Preprocessed routed bodies contained two serial calls and no wait-word/join-word/ID-spin path. Unmodified `ops.cu` compiled `sm_120` in isolation. Artifacts `.scratch/T166/out/{host.txt,objects.log,objects.sha256,routed.i}`. No engine link, model read, device access or inference.

**Remaining gates:** trusted key/weight provenance and numerical validation; consistent whole-build identity and capacity, provider memory before planning; independent review of retained native asynchronous error handling and mapped-memory publication (not every vendor call propagates errors); authorized cold/replay oracle tests with external timeout; parent-owned transcript, controls, EOS, per-step reconciliation and terminal drain/exit acceptance per [T164](ista-override-review.md). No RAM relief, quality or runtime safety claim.
