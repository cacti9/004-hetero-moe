# T105 — native BFP8_B M8 staged service and placement screen

[Offline protocol](expert-bfp8-launch.md). Fresh T104 seal `ddf86b8163dcca8a4e11314183390ac3dd2ad0e1813ba1db5b077631fc964dc8`; `exec bash -p scripts/run_expert_bfp8.sh --mount-check DIGEST`, then separate `--authorized-once DIGEST --attest-clean-entry` after T091 clean shutdown and fresh checks. Consumed. [Sequence](../.scratch/T104/authorized-expert-bfp8/sequence.log) passed all four cases, no device/holder/metadata/journal/log/artifact failures. See sibling `r*/device.log`, `paired-ns.csv` and raw validation outputs.

Single P150a 19:00.0, 800 MHz, ISTA L0 E0 converted from IQ1_S (35.86 MiB resident BFP8_B), synthetic BF16-safe inputs, rows in order 1/8/2/4. Host µs, 10 warmups and 200 alternating pairs per case after first use. Resident five workloads through Finish; staged also includes host FP32 gather/pack, padded M8 write and read (81,920 B each), unweighted FP32 scatter. All staged scatter checks and pre/post stage validations passed. Full output relative L2 vs packed CPU reference 0.228–0.240%, not original ISTA fidelity. Clamp saturation not covered. No CUDA mappings or engine joins.

|Active rows|Resident p50 / p95 / p99|Staged p50 / p95 / p99|
|---:|---:|---:|
|1|309.423 / 318.503 / 330.663|390.623 / 408.673 / 433.024|
|2|310.173 / 318.612 / 348.494|392.784 / 398.764 / 413.003|
|4|309.622 / 315.043 / 319.843|397.563 / 406.444 / 431.894|
|8|309.462 / 316.752 / 320.293|407.903 / 418.314 / 436.544|

R1 staging difference of medians 81.200 µs, close to T091's 80.731 µs. BFP8_B r1 staged is 1.44× the T091 BFP2_B time on a different fixture, not a matched format-only attribution. Weight residency keeps USB traffic unchanged.

## A02 + A03 six-layer sensitivity

`python3 -IBS scripts/ista_bfp8_budget.py` → `.scratch/T105/budget.json`. Reconciled both trace counter sets and reproduced [T103](ista-exclusive.md) counts at k=151,227,285. For each affected layer visit on held-out request two, serialize each selected expert's measured staged p50 by its actual rows rounded up to 1/2/4/8. Start at original lookup end. D/F = percent of active visits fitting through original CPU drain / file_done respectively. Excess is sum of positive overruns beyond F, without credit for early finishes. Repeating with the p95 charge per group is a sensitivity, not a tail estimate. No changes to observed windows, room for additional dispatch overhead, device queue competition, CUDA handoff or cache feedback modeled. Removing CPU jobs changes both intervals. Neither excess nor eligible time predicts decode change.

|Experts/layer|Padded GiB potentially released T099/T073|T099 D/F %|T073 D/F %|T099/T073 excess seconds at p50|
|---:|---:|---:|---:|---:|
|151|0.76/0.81|73.1/83.7|68.5/80.3|0.074/0.222|
|180|1.89/1.93|64.6/78.6|55.7/72.0|0.149/0.494|
|200|2.66/2.71|57.3/73.7|45.0/63.8|0.238/0.873|
|227|3.70/3.75|40.9/60.8|27.9/46.9|0.557/2.066|
|285|5.94/5.99|10.4/28.4|7.3/21.5|2.182/6.994|

First serial operating point to test: 180 cold TT homes, 31 main, 173 RAM per affected layer. Not an optimum. Use 151 as lower-load control, 227 as pressure case. Actual relief requires changing the allocator and preventing regrowth. A02 remains contingent on prefill and fallback, safe use of both cards, and inference quality. Consider spreading a fixed capacity over more eligible layers; compare against keeping more host homes, not just against the maximum number fitting on card.
