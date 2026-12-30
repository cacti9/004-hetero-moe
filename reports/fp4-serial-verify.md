# T229 — independent T214 receipt audit

**The published arithmetic, placement table and answer/EOS top-1 claims check out.** The two stock starts changed 10/415 printed predictions, all outside the score and EOS masks. The two hybrid starts changed none. The primary increase is real in these recorded scores, not evidence of a general quality regression.

[Independent checker](../probes/fp4_serial_verify/check.py) · [aggregate output](../.scratch/T229/result) · [T214 report](fp4-serial-device.md). Reproduce from lab root with `taskset -c 0 python3 -IBS probes/fp4_serial_verify/check.py`. Standard library only; no production scorer/validator imports, model, engine, hardware or network. No individual predictions or token IDs emitted.

## Evidence boundary

Checked T208 plan, T214 complete and postflight digests against published pins, launch manifest digest and count, private receipt snapshots, SHA-256 of each stdout/stderr against its receipt, original CLI argument digest reconstructed from the complete plan and archived path strings, ABBA process identities and interval separation, exits, greedy sampling, 99,600 lookups each, zero drops and reported zero second-card use. All four homes, slots, read and promotion counts agree with the table. Promotions are added from stderr to the cohort summary, not stored in individual receipts. Postflight records agree on elapsed time, pressure samples, peak memory, empty teardown cgroup, no swap/max/OOM events and active ASR. These are archived claims, not a live attestation.

Raw logits were removed. Their **recorded** hashes match for B1/B2, differ for A1/A2, and A1 matches T211's published digest. Cannot independently recompute log-sum-exp, validate finite values or tie-breaking, count changed logit rows, or prove a printed pick was the actual maximum. The checker verifies the printed top-1 stream against the supplied history. Individual receipt hashes are review-time pins, not prior independent signatures. Nothing here establishes causality, per-expert routing or identical execution conditions.

## Loss reconstruction

Using the plan's 18 contiguous answer spans followed by EOS, recomputed `sum(turn_mean × span_length)/29` and `sum(turn_mean)/18` in decimal arithmetic from receipt turn means. All receipt/cohort means, deltas, repeat differences and per-turn contrasts agree within 1e−14 nats. All T214 printed turn deltas agree at six decimals, 12 positive.

|Nats|Stock mean|Hybrid mean|B1−A1|B2−A2|Mean B−A|A2−A1|
|---|---:|---:|---:|---:|---:|---:|
|Answer-token weighted|0.08460493|0.08981282|+0.00421706|+0.00619872|+0.00520789|−0.00198165|
|Equal turn|0.08649050|0.09176548|+0.00287320|+0.00767676|+0.00527498|−0.00480356|

All 18 stock turn means moved (13 up, five down), mean absolute change **0.02235892**, maximum **0.15270962**. Turn 3 alone moved from 0.34232692 to 0.49503654 between stock starts and contributes **+0.00481347** of the +0.00520789 primary contrast. Hybrid repeat changes were zero throughout. A small signed stock difference masks cancellation; do not subtract it as known noise.

## Printed top-1 drift

Parsed exactly 414 consecutive indexed prediction records and one final emission per run. Row i predicts input i+1; the last emission has no supplied target. All four match **29/29 answers and 18/18 EOS**. On all 414 supplied next-token targets, hits in ABBA order are **224, 223, 223, 221**; these include user and framing material, not generation accuracy.

|Comparison|All 415 picks changed|Answers /29|EOS /18|Other labeled /367|Final /1|
|---|---:|---:|---:|---:|---:|
|A1 vs A2|10 (2.41%)|0|0|10|0|
|B1 vs B2|0|0|0|0|0|
|A1 vs either B|21 (5.06%)|0|0|21|0|
|A2 vs either B|19 (4.58%)|0|0|19|0|

Across the four streams 25 rows changed at least once, none with three different picks. Thus on 15 rows both stock starts agreed and both hybrid starts agreed but the groups differed; on the other 10 the stocks disagreed. Of those 10, three went from matching the supplied next token to missing it and seven changed between misses. The answer mask stayed at ceiling while its losses moved. This is a teacher-forced comparison of one correlated context, not four independent generations.
