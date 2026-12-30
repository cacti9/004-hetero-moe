# T318 — evict redundant RAM copies first on a frozen 5090 tier

**Advance duplicate-first to a smaller-RAM trial. Do not advance the per-layer vector by itself.** On one fixed 415-token stream, at unchanged uniform RAM allocation, the private engine requested **6.263 GB fewer logical expert bytes** and 650 fewer layer visits needed a file read. All ten full-logit SHA-256 digests agreed with the stock executable. No P150a required. This is a strong *no-card control* for any subsequent offload proposal; RAM was not actually returned in this test.

## Result

Each measured cell was started twice in a fresh process. Counts below are **per start**, identical on repetition. Each start had 16,600 ordered layer visits × six routed IDs. Decimal GB; bytes count expert blobs submitted and reconciled Ready, not physical storage traffic. Active = visits with ≥1 such file read. The 960 GPU extension copies are in addition to the primary 33 homes/layer; evicting a RAM duplicate leaves the fixed GPU copy intact.

| Cell | RAM plan | Eviction | Logical bytes | Blobs | Active | GPU copies still also in RAM at end | Prompt ms, in run order |
|---|---|---|---:|---:|---:|---:|---:|
| A | 204/layer | stock | 27,355,392,000 | 3,691 | 3,000 | 863 | 18,569 / 18,527 |
| B | 204/layer | duplicate first | 21,092,567,040 | 2,850 | 2,350 | 0 | 16,823 / 16,792 |
| C | T298 | stock | 26,299,791,360 | 3,529 | 2,903 | 855 | 18,178 / 18,260 |
| D | T298 | duplicate first | 20,551,587,840 | 2,757 | 2,293 | 0 | 16,685 / 16,732 |

Prespecified threshold: ≥5% lower **both** logical bytes and active visits, on this stream. A→B **22.89% / 21.67%**, C→D **21.86% / 21.01%** pass. A→C **3.86% / 3.23%**, B→D **2.56% / 2.43%** fail. A→D **24.87% / 23.57%** passes, largely due to the eviction rule. B and D changed 960 victim choices each. No promotions/drops, peer or GPU-bus copies reported during lookups. Prompt times are secondary engine diagnostics with expensive serial logit output, not decode throughput, time-to-first-token or a controlled speed estimate. Repeated starts are not new prompts.

## Method and checks

- T208 fixed IDs, T050 ISTA, greedy direct CLI, `--diag-serial-prompt --expert-cache 2280 --diag-tier-frozen --resident-budget-gib 57`, one process/session and one caller per start. No server or draft. Profile and 33+24 GPU homes fixed; stock and switches-off controls both read 3,691 blobs, matching A. All instrumented runs passed 40-layer rank/seed, spare, allocation, registration, owner, read and final return checks. Both RAM plans have 61,350,084,608 B padded; raw includes one spare/layer. Route digest `b484a286c2369d39` matched across instrumented cells. S/O do not expose that digest.
- Preregistered C007 T318/A001 `S O A B D C C D B A`, no retry. S = T041 stock, O = [T315](ista-variable-build.md) switches unset. [T313](ista-duplicate-selector.md), [T316](ista-variable-final.md) and [T317](ista-variable-receipt.md) define the private implementation and constraints. [T319](ista-cache-launch-review.md) blocked the first manifest before launch; [T320](ista-cache-reseal.md) verified the single final-sample fix. `bash scripts/run_ista_cache.sh --cache318 9dac0499e9ab4dd4bb44ce13bb5d5c5e391caa4314d70f9fce06b870e0075fcf` was run once under the standing hardware authorization. Launcher and service exited 0. 421.95 s total envelope; 290 pressure samples; peak slice 82,565,931,008 B, no cgroup memory-limit events, swap peak zero, empty slice after, ASR active. [Postflight](../.scratch/T318/postflight.json) and [accepted cohort](../.scratch/T318/serial/complete.json), latter SHA-256 `5030307f6958b65fefe0e82cb5145d0d9f090c292b68298e97334f16e2844e58`.
- Archived [supervisor](../.scratch/T318/sealed/scripts/serial_envelope.py), [guard](../.scratch/T318/sealed/scripts/ista_cache_guard.py), [identity](../.scratch/T318/sealed/scripts/ista_cache_identity.py) checked local build hashes, pack continuity, leases, sampled mappings, profile reads, binary/CLI identity and bounded output. Each 415 × 129,280 FP32 array passed size, finiteness, printed argmax and score checks; common digest `2205a3a60a5588bb9a3c6b6485129a1195b0c170b5b630d8e8313d66697ecafe`. Raw logits not retained. Local checks are not immutability or complete image attestation.

[T321](ista-cache-verify.md) independently reconciled the local evidence. The launcher exit was observed directly, not recoverable from the marker alone. The one-shot launcher was subsequently retargeted for T326; use the T318 sealed archive for this result.

## Boundary

This deliberately freezes GPU promotion. The 24.0% VRAM lookup share is not representative of a warmed adaptive cache. Even identical logits here do not prove equivalence with moving GPU homes, speculative serving or unseen histories. Do not project these savings into production latency or measured freed RAM. Test [T314](ista-duplicate-price.md)'s 198-home prediction and a more aggressive capacity cut with the same stock-logit, read and matched process-memory checks. Keep the moving-GPU path separate.
