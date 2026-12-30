# T338 · Independent T334 result check

Against [the prospective plan](ista-cache-price-plan.md), the recorded AD and AF decisions both pass; the smaller passing cap is **189**. This is a check of recorded artifacts, not a rerun or a general treatment-effect claim.

| Comparison | PSS relief, first / mirrored half (GiB) | Logical submitted/ready bytes | File-active visits | Decision |
|---|---:|---:|---:|---|
| A vs D (198) | 1.675484 / 1.675653 | 27,355,392,000 → 22,706,012,160 (−17.00%) | 3,000 → 2,515 (−16.17%) | pass ≥1.50 GiB each half |
| A vs F (189) | 4.140512 / 4.142518 | 27,355,392,000 → 25,072,035,840 (−8.35%) | 3,000 → 2,746 (−8.47%) | pass ≥4.00 GiB each half |

**Checks.** Using Python standard library on `.scratch/T334/serial/{complete.json,candidate.json,*/receipt.json,*/stderr}`, `.scratch/T334/{postflight.json,launch.sha256}` and `.scratch/T318/serial/complete.json`:

- Re-binned each recorded PSS sample only when its entire byte interval lay within [40,200] or [210,375] × 517,120. Every start had 4–5 and 3–4 qualifying observations respectively; all recorded read brackets were ordered, within the child interval, and ≤0.211 s. Recomputed per-bin medians agree with receipts; recomputed matched-half median differences agree with AD/AF above. Whole child durations were 40.13–42.36 s, not prompt-only timing.
- All 14 receipt and stderr SHA-256 values match the complete record; candidate contents match complete apart from acceptance, and the recorded candidate and postflight hashes match. The manifest file's SHA-256 matches the launch pin. The lead observed launcher exit 0; the postflight independently records service exit 0, no failure/signals or errors, inactive teardown, 433 pressure samples, zero reported pressure/cgroup events and zero swap peak. These are recorded postflight results, not independent observation of the live system.
- Order is `SOABDCEFFECDBA`; all exits are 0. Every recorded full-logit digest and plan digest matches T318; S/O/A/B ledgers match T318, and repeated cells match their reported table. The active route digest is `b484a286c2369d39` for every active start. For every active stderr, the settled visit/active/blob/byte/route line agrees with its receipt. Recalculated all reported read reduction fractions from the table.
- Each of the 12 private starts has exactly layers 0–39, with 33 primary and 24 copy slots, the planned 204/198/189 RAM homes and corresponding file homes, and `registered = capacity ≥ raw`, `vmm=0` for each layer. This checks the reported registration records, not the underlying allocator independently.

**Limits.** The saved receipts do not by themselves independently prove the live PSS process/file identity, executable, cgroup membership, or that the reported counters fully capture all I/O; this verification relies on the recorded measurement and guard evidence. The two mirrored halves use the same fixed serial diagnostic stream, not independent prompts. PSS is proportional resident memory of the measured child during these brackets, subject to sharing, polling overhead, buffering and phase differences—not system-wide available RAM or a peak. Logical expert payload excludes startup loading and physical I/O overhead. Do not extrapolate these descriptive results to other streams, quality, throughput, production serving, GPU RAM, or a moving GPU cache.
