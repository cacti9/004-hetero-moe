# T242 — Same model, different GPU slot policy, different predictions

**GPU cache sizing is a numerical control.** All 16 same-policy repeats produced bit-identical full logits. All eight stock contexts changed logits between policies. Of the 685 printed greedy picks, 48 changed, including 4 of 60 answer picks and 0 of 8 EOS picks. This is a controlled change to one CLI setting, not identification of which individual expert computations caused it. Keep slot counts fixed for future comparisons, and report actual backend assignments where possible. Do not choose a cache size for quality from this tiny panel.

## Design

Campaign note `bfeea66c-3194-49b0-9cee-e91c7c0c19c0` before launch. [T239 audit](ista-slot-pin.md), [T240 design](ista-placement-math.md), [T227 frozen plan](ista-panel-freeze.md). Same stock T041/T050, sole 5090, two pinned profiles, greedy seed 12417, serial singleton rows and all other [T228 controls](ista-panel-device.md). Only treatment: `--expert-cache 2280` (A=57 GPU slots per layer) vs `2120` (B=53). Both had 33 primary homes/layer, all 960 vs 800 copies seeded, no peer, 15 CPU workers, zero drops. Each of 32 fresh processes computes one context. Random adjacent pairs 5BA 3AB 7AB 4BA 1AB 2BA 6AB 8BA then reverse all 16 starts. The two repeats aren't independent contexts. No case omitted.

## Results

Answer NLL in nats, lower better; Δ is B minus A. Each row's losses and printed pick differences apply to **both** rounds. RAM homes A/B by round; file homes = 351 minus RAM. Pick counts include one unused next-token prediction after terminal EOS per case; answer counts use the preceding row for each gold answer token. Full-logit digest agreement checked, not just argmax.

|Case|57|53|Δ|All picks changed|Answer picks changed|RAM r1|RAM r2|
|---:|---:|---:|---:|---:|---:|---:|---:|
|1|3.010196|2.989704|−.020493|7|2|211/211|210/211|
|2|2.899388|2.896890|−.002498|4|1|211/211|210/210|
|3|1.046093|1.039525|−.006568|4|0|209/209|208/211|
|4|1.537098|1.485522|−.051575|7|0|210/210|211/211|
|5|3.045575|2.867672|−.177903|6|0|206/207|209/209|
|6|1.716621|1.865349|+.148728|6|1|210/211|210/210|
|7|1.145211|1.102815|−.042395|10|0|208/210|210/211|
|8|1.127853|1.093052|−.034801|4|0|211/211|210/210|

|Equal-context metric|57|53|Δ|Mean abs Δ|SD|Max abs Δ|First A / first B, round 1|
|---|---:|---:|---:|---:|---:|---:|---:|
|Answer|1.941004|1.917566|−.023438|.060620|.089053|.177903|+.019818 / −.066695|
|Alnum|2.715209|2.694607|−.020602|.082565|.121775|.247855|+.038667 / −.079870|
|EOS|.219258|.228386|+.009127|.010518|.022862|.064789|+.017299 / +.000955|

Round 2 first-arm means exactly swap; each context goes first once at each setting. All per-condition repeat differences zero. Excluding case 8 only as predeclared sensitivity: Δ −.021815. Exact counts both 0, A only 0, B only 0, neither 8; same zero-based first miss on each arm `0,0,0,0,0,2,3,0`. [T246 independent audit](ista-slot-verify.md) found all four changed answer picks went from wrong to a different wrong pick. No answer token changed correctness. Each 57-slot digest also matched T228. File reads A/B were 13,065/13,009 then 13,035/12,963 per 164,400 lookups/arm/round, not physical byte totals. RAM movement alone does not explain the result: cases 2,4,8 matched RAM counts within pairs in both rounds, and several same-setting repeats matched logits despite different RAM counts.

**Implication.** Mean absolute slot-policy shift 0.06062 exceeds [T231](ista-panel-l0.md)'s mean absolute combined shift 0.04285. The signed changes run opposite ways. Do not subtract these as independent effects: T231 stock used 57 or 58 slots, hybrid used 53 with only 24 primary, and expert identities and CPU/GPU arithmetic may interact. Teacher forcing is not free generation. No TT performance or accuracy inference.

## Execution and evidence

`bash -p scripts/run_ista_panel.sh --slots-r1 PIN`, then `--slots-r2` only after r1 status 0 and receipt recheck. PIN `4f40b3292bca3da3d4c49a32e871554fa6be89ad6aa499b67f5cec8b64f40f47`. 25 offline unit tests plus mock argv, reversed pairing and wrong-slot rejection before entry. Both launches exited 0; independent pre/postflight, cgroup tree empty, 339/340 pressure samples, peak 82,875,236,352 / 82,583,764,992 B, zero max/OOM/swap; ASR active. Total times 481.15 / 482.15 s include starts, teardown and scoring, not inference rates. Private `.scratch/T242/{r1,r2}/exit-zero` bind complete and postflight hashes; sealed sources under `.scratch/T242/sealed`. Recheck via `python -IBS probes/ista_panel/slots.py` against pinned receipts and T228. No raw logits retained.
