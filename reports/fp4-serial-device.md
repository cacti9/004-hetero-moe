# T214 — A full FP4 routed layer loads; the easy conversation does not improve

**Stock remains the control.** On the identical [T208](ista-loss-plan.md) input path, replacing L0's 384 ISTA routed experts with the [official MXFP4 derivative](fp4-layer-device-free.md) increased mean answer-token negative log likelihood by **0.005208 nats**, from 0.084605 to 0.089813 (lower is better). Both matched pairs gave the same direction. This is one short, correlated context, not an estimate of overall model quality. The model path and placement both changed. No P150a used.

## Preregistered ABBA contrast

Campaign note `61fc85a9-798f-4ec7-b7ca-24d48b509208`, before derivative admission. Stock A1, hybrid B1, hybrid B2, stock A2; fresh stock T041 CLI process per cell on one desktop-active 5090, ASR left running. Same T211 flags except pack and private outputs. 415×129,280 finite FP32 logits per run, 99,600 lookups each, zero drops and no peer. Teacher-forced, no feedback: score the ID at position i on row i−1. The 18 EOS boundaries are inputs but not loss targets.

|Run|29 answer tokens|18 turns equally weighted|Primary / slots|RAM / file homes|Reads / promotions|
|---|---:|---:|---:|---:|---:|
|A1|0.08559576|0.08889228|33 / 57|208 / 143|3491 / 898|
|B1|0.08981282|0.09176548|24 / 53|184 / 176|4813 / 912|
|B2|0.08981282|0.09176548|24 / 53|184 / 176|4813 / 912|
|A2|0.08361410|0.08408872|33 / 58|210 / 141|3448 / 883|

- Primary B1−A1 +0.00421706, B2−A2 +0.00619872; mean +0.00520789. A2−A1 −0.00198165. Equal-turn mean B−A +0.00527498; A2−A1 −0.00480356. Both B files bit-identical; A1 equals [T211](ista-loss-device.md) but A2 differs. A repeat can differ even when averaged errors appear small.
- Mean B minus mean A per turn (nats, ordered 1…18): `+0.002609, −0.000410, +0.069795, +0.000062, −0.008782, +0.043256, +0.000001, −0.000391, +0.000003, −0.000348, −0.028824, +0.000552, +0.000379, +0.003474, −0.000015, +0.000007, +0.013197, +0.000385`. 12 positive. Turn 3 alone contributes +0.00481 to the primary; its stock values span 0.34233–0.49504. Do not drop turns or treat them as independent.
- Post-hoc ceiling check using digest-verified stdout argmax rows: **all four** runs agree with all 29 reference answer IDs and all 18 following EOS IDs. This is conditional on the supplied history, not four generations or general instruction accuracy. Use the separate [eight-context panel](ista-panel-freeze.md) for sensitivity, with independent same-stock controls first.
- Type 39 changes placement and CPU/GPU math (Q8_0 vs Q8_1). The file-read counters are not physical bytes, internal success or per-ID GPU coverage. No inference about hardware throughput, pure FP4 weight effect or IQ1_M optimality.

## Supervision and evidence

[Admission](fp4-serial-admission.md), [first review](fp4-serial-review.md), [recheck](fp4-serial-recheck.md). Both supervisor vetoes addressed **before** entry. [External owner](../scripts/serial_envelope.py) seals 21 sources, owns exclusive lab T042 lock, shared T050 downloader exclusion (compatible with nested codec reads), both exclusive inode flocks and writer-blocking Linux read leases through service teardown, independent postflight and publication. Preliminary synthetic writer collision vetoed; real preflight checked both leases, receipts, identity, header, layout, metadata, geometry, head, codec, flags and health. T212 and T189 full hashes rely on prior verified reads and stable identities on this trusted host, not cryptographic attestations against a hostile writer. [Service](../scripts/fp4_serial_pair.py) checks parent and locks each sample, private 214,604,800-byte exact logit file per process then removal. No widening to batched prompt or speculation. Tests: 11 framing/contrast, 4 spill, dedicated user-service lease and retained-slice dry runs. Raw-logit digests preserved, not the logits.

One launch, `bash -p scripts/run_fp4_serial_pair.sh --compare-l0 617c848b5888ab953feea44021ce914e92ecde91437f3e1818d40af05323f586`. Service exit 0, 167.79 s external envelope including startup/validation (not benchmark latency), no restart. Dedicated slice held through teardown: 72,310,505,472 B peak, zero max/OOM events or swap, no remaining processes. 114 service pressure samples. Clean postflight; ASR active. Private `.scratch/T214/` `postflight.json` SHA-256 `efcf34b4503bac5244bd87205241dcc81f1ac9b060143b036d9f8df084256f64`; `abba/complete.json` `a00fc4f96cd18a110a0335c891b90a93888d1c1e1bd663ef8d59055ff23991d0`. Retain `launch.sha256`, `abba/{a1,b1,b2,a2}/receipt.json`, stdout and stderr. Use a new reviewed workspace for future runs.
