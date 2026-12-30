# T272 — Better arithmetic did not improve this answer panel

**Keep stock.** Mean answer loss was **1.941004 control vs 1.956494 K32**, +0.015490 nats per answer token with each case weighted equally. K32 was worse in five of eight cases, better in three. It changed 55/685 greedy picks, including 4/60 answer picks, **all wrong → different wrong**. Both arms matched 31/60 answer tokens, 7/8 EOS targets and 0/8 complete answers including EOS. These are gold-prefix predictions, not free generation. Do not widen this candidate under the [T261](ista-down32-plan.md) rule. This does not show that stock is generally better.

[Native replay](ista-down32-replay.md) had reduced mixed-sum median error from 1.5980% to 1.0207% on all 72 fixed-route anchors (lower error on each). That reference is decoded IQ arithmetic, **not** the training target. Smaller hidden-vector error need not increase the probability assigned to a particular answer relative to competitors; see [T276](ista-loss-geometry.md). Routes can also change after a numerical intervention.

## Pre-registered comparison and observations

The first attempt [T265](ista-down32-stop.md) stopped on its first observer check with no valid scores. T272 is a new full registration after [T273](ista-down32-mount-review.md); nothing imputed or reused. Same private [T266 binary](ista-down32-checked.md) in both arms, explicit control A executes stock CPU down, B uses per-32 activation scales only for eligible NT1 IQ1_S CPU down jobs. No weight or driver changes between arms. [T271](ista-down32-final-review.md) scope: process-wide total effect including later routing/ownership changes, not a fixed-job estimate. Frozen [T227](ista-panel-freeze.md) inputs, T050 ISTA, solo RTX 5090, 15 CPU workers, 57 slots and 33 primary homes per layer, all 960 copies filled; 5BA 3AB 7AB 4BA 1AB 2BA 6AB 8BA then exact reverse, all fresh processes.

Each arm's eight full-logit digests repeated identically across rounds. All 16 controls matched their corresponding T242 57-slot digests. Every between-arm case digest differed. Consequently **each row below applies identically to round 1 and round 2**. First miss is zero-based, same both arms. Jobs are eligible CPU jobs, not tokens. No EOS-only failures.

|Case|A loss|B loss|B−A|First miss|Changed picks all / answer|A / B jobs|
|---:|---:|---:|---:|---:|---:|---:|
|1|3.010196|2.997181|−.013015|0|8 / 1|6341 / 6323|
|2|2.899388|2.920290|+.020902|0|6 / 2|4619 / 4626|
|3|1.046093|1.062112|+.016019|0|5 / 0|5604 / 5618|
|4|1.537098|1.518277|−.018821|0|7 / 0|5890 / 5868|
|5|3.045575|3.095711|+.050135|0|9 / 0|5270 / 5270|
|6|1.716621|1.821027|+.104407|2|7 / 1|5779 / 5800|
|7|1.145211|1.164201|+.018991|3|7 / 0|5754 / 5746|
|8|1.127853|1.073156|−.054697|0|6 / 0|5581 / 5600|

Average the two contrasts within each case, then weight eight cases equally. No within-mode repeat drift on any metric. Mean Δ by first arm (A first / B first) was +.031600 / −.000620 in round 1 and −.000620 / +.031600 in round 2, reflecting which cases were assigned to each order. Both pooled orders therefore give +.015490. Excluding each case in turn (1…8) gives +.019562, +.014717, +.015414, +.020392, +.010541, **+.002788**, +.014990, **+.025517**. Case 6 drives most of the primary gap. Case 3 drives most of the EOS gap without changing its greedy EOS pick.

|Measure|A|B|Mean Δ|Mean abs Δ|Sample SD|Max abs Δ|Illustrative 95% interval|
|---|---:|---:|---:|---:|---:|---:|---|
|Answer|1.941004|1.956494|+.015490|.037123|.047905|.104407|−.024566 to +.055546|
|Alphanumeric-bearing|2.715209|2.738079|+.022870|.055681|.074766|.173997|−.039646 to +.085386|
|EOS|.219258|.251480|+.032222|.032470|.076054|.219203|−.031371 to +.095814|

Intervals use 2.365 × SD/√8 under independent approximately normal case effects, not established for this hand-authored panel. No equivalence, superiority or population claim. [Private analysis](../.scratch/T272/analysis.txt) includes secondary order and omission results.

## Exposure and integrity

Per round, each arm had 164,400 lookups, no drops, peer or bus fetch. A: 44,838 eligible plus 60,894 other CPU jobs, 229,570,560 eligible rows, **zero treated tasks/jobs/rows**. B: 44,851 eligible plus 60,885 other CPU jobs, **all 229,637,120 eligible rows treated**. CPU jobs thus differed by four overall, GPU by the opposite amount. Wide target jobs zero. Both rounds had one joined pool per process, expected = prepared = completed eligible jobs and exact row coverage, no detected fallback. Task partitioning varied. A/B eligible tasks: 1,067,189 / 1,067,718 then 1,066,623 / 1,066,132. Reads A/B: 13,216 / 13,294 then 13,210 / 13,247; promotions 2,062 / 2,044 each round. RAM homes ranged 205–209; slot count is not an identity map. See private per-child receipts for CPU-share and byte checks, executable mapping samples, profile observations, placement and task totals. Rounded aggregates do not prove phase identity. Local trust assumptions and caveats in T266/T271 apply.

`bash -p scripts/run_ista_panel.sh --down32-r1 PIN`, verify external exit zero, receipt binding and full round; only then `--down32-r2 PIN`. PIN `19e23aa90d36fff754790f2a624ae77141901c1ab890b805590ad130eedd5842`. Current-boot `findmnt` ID 64, Btrfs 0:47, inode 10511326, stat dev 48. [Offline mount probe](../probes/ista_panel/down32_mount.py) passed directly and under systemd (positive exe identity simulated, real read-only page and 28 library mappings); [mock cohorts](../probes/ista_panel/down32_test.py) passed. All 32 live starts passed sampled same-file/exe, profile, lease, engine, geometry, ledger, finite logits, pick and framing gates. Both launchers exited 0; ASR active, independent teardown empty, zero max/OOM/swap, 338 / 339 pressure samples, slice peaks 80,358,801,408 / 80,304,238,592 B. 478.93 / 478.73 s include starts and scoring; **no performance claim**.

Recheck via `.scratch/T042/venv/bin/python -IB probes/ista_panel/down32_result.py PIN` from lab root. [Helper](../probes/ista_panel/down32_result.py) checks private `.scratch/T272/r{1,2}/exit-zero`, postflight, child receipts, score summaries and first misses. Helper manifest `9c9a16ec67a3ed75d60680dc58552be7e3063dcfc85ed5e0027f23a7736c5460`; accepted report SHA-256 `4f7af459881ff64923e3dd551d3a1a36f0b210a8c24a646bd9b203b940861412` / `ba5049332bd94cc4b71d262467a1978ab8d8b457c3b49905b04608a65ed0671b`. Sealed source snapshots in `.scratch/T272/sealed`. No raw logits retained; no independent reconstruction of the normalizer or individual logit changes.
