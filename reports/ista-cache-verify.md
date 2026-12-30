# T318 independent offline cache verification

## Verdict

**Confirm the recorded per-arm results, not a general performance or correctness claim.** The two A, B, C and D runs reproduce their respective ledgers exactly, and all ten receipts report successful child exits and the same logits digest and score. S and O each have only one run and record 3,691 blobs. The evidence supports the reported factorial contrasts as ledger reductions on this fixed workload; it does not independently validate the ledger's meaning against raw payloads, establish runtime speedup or prove production quality. No arm is vetoed on the allowed evidence. In particular, the variable-capacity-only contrasts AC and BD are recorded as failures, so they should not be promoted as passing improvements.

## Evidence and checks

Read only `.scratch/T318/serial/{complete.json,candidate.json,*/receipt.json,*/stderr}`, `.scratch/T318/{postflight.json,launch.sha256}`; used Python standard library, no T318 code imports and no stdout, payload, model, engine, device or network access. SHA-256 was recomputed over the allowed files. All ten receipt hashes match the ordered list in `complete.json`; each receipt's stderr digest matches its own stderr. `candidate.json` hashes to `6a9d529666292497425340f6f2fb44b392d282a835424e5f9bdf7359a33d7bec`, `postflight.json` to `9b0ccdaa7cdb73b464807b983f7ce0f2e19fce4b7cbbb06cf12ed0899076885e`, and `launch.sha256` to `9dac0499e9ab4dd4bb44ce13bb5d5c5e391caa4314d70f9fce06b870e0075fcf`, matching acceptance and postflight references. Candidate's fields exactly equal the corresponding complete fields. The manifest hash binds the manifest text, not an independent verification of its listed files or execution identity.

Order is `S O A B D C C D B A`; all recorded start/end intervals are strictly non-overlapping in that order. A/B/C/D each occur twice, S/O once. All exits are 0 and all `profile_read` fields true. All ten receipts have identical logits digest `2205a3a60a5588bb9a3c6b6485129a1195b0c170b5b630d8e8313d66697ecafe` and identical score objects: 18 turns, 29 answer tokens, mean answer NLL 0.07807985208456797 nats. This is reported digest equality, not a recalculation from logits or evidence of equal generated text. The receipts report two engine digests across the ten runs; equality of results does not establish identical binaries.

| Arm | Configuration recorded | Active | Blobs | Logical bytes | Evicted / changed / retained | Finding |
|---|---|---:|---:|---:|---:|---|
| S | control, one run | not reported | 3,691 | not reported | not reported | Confirm reported blob count only |
| O | control, one run | not reported | 3,691 | not reported | not reported | Confirm reported blob count only |
| A | uniform / stock | 3,000 | 3,691 | 27,355,392,000 | 97 / 0 / 863 | Confirm both repetitions |
| B | uniform / duplicate | 2,350 | 2,850 | 21,092,567,040 | 960 / 960 / 0 | Confirm both repetitions |
| C | variable / stock | 2,903 | 3,529 | 26,299,791,360 | 105 / 0 / 855 | Confirm both repetitions |
| D | variable / duplicate | 2,293 | 2,757 | 20,551,587,840 | 960 / 960 / 0 | Confirm both repetitions |

A–D all report 16,600 visits and route digest `b484a286c2369d39`. Evicted plus retained is 960 in each; changed counts match the corresponding `LAB313` stderr summaries and environments. This checks internal consistency, not the semantic correctness of the eviction decisions. S/O stderr separately reports 33 primary, 204 RAM, 147 file homes per layer and 960 of 960 copy slots seeded; their receipts do not supply the detailed A–D ledgers.

## Geometry and registration

Each A–D stderr has exactly one `LAB302` line for each layer 0–39. Every line has primary 33 and copy 24; primary + RAM + file = 384; spare equals RAM; VMM is 0. Uniform A/B use RAM/spare 204 and file 147 on every layer, total RAM slots 8,160. Variable C/D use RAM/spare 153–222, file 129–198, total RAM slots 8,187. Copies total 960 per run. Each line reports raw ≤ capacity = registered. Summed raw spans are 61,326,028,800 bytes for uniform and 61,319,854,080 for variable; both report summed registered capacity 61,350,084,608 bytes. These are reported registration lengths, not proof of actual pinned mappings, independent allocation boundaries, non-overlap, or physical traffic.

## Reduction arithmetic

Recomputed `(first − second) / first` from the table; values below are logical bytes / active / blobs, respectively. Recorded pass flags are reproduced as recorded, not independently justified against an unavailable threshold specification.

| Contrast | Reduction (%) | Recorded pass |
|---|---|---|
| A→B | 22.8943 / 21.6667 / 22.7852 | yes |
| A→C | 3.8588 / 3.2333 / 4.3891 | no |
| B→D | 2.5648 / 2.4255 / 3.2632 | no |
| C→D | 21.8565 / 21.0127 / 21.8759 | yes |
| A→D | 24.8719 / 23.5667 / 25.3048 | yes |

The duplicate-policy contrasts are substantially larger than variable-capacity-only contrasts on these counters. Logical bytes and blobs are ledger quantities, not measured physical I/O, bandwidth, latency, or cost. Repetition gives deterministic consistency here, not statistical generalization.

## Pressure, exit and limits

Postflight reports service exit 0, no failure or signals, 290 pressure samples, zero recorded high/max/OOM/OOM-kill events, pressure peak 82,565,853,184 bytes, cumulative peak 82,565,931,008 bytes, and swap peak 0. Teardown reports inactive/not-found and cgroup unpopulated; ASR is active. Health, journal, pack, recent and sources are null, so they cannot independently establish system health or rule out unobserved pressure. Sampling and event counts are bounded to their reported collection scope.

`complete.json` requires launcher exit 0 but does not itself record that outer exit. The lead separately observed outer launcher exit 0; this is external testimony, not independently recoverable from these files. Postflight's service exit and child exits are distinct from outer launcher exit. No direct validation of launch-manifest targets, process binaries, stdout, model outputs, raw payload, device state, or network was performed. Hashes establish consistency within this evidence bundle, not provenance against an adversarial producer.
