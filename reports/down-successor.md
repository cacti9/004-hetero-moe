# T252 · successor proposal (offline only)

**Blocked, not launch-ready.** Blackhole's wrapper executes `zeroacc()` before the kernel ([T136 object](../.scratch/T136/trisc1.txt#L630)): `CLR_ALL`, precision bit 0 ([audit](fp4-transpose-safety.md)). Its FP32 validity effect is unproven; it may mask dirty predecessor state. Normal startup alone cannot establish a discriminating handoff witness.

Separately review an ordered same-core successor: acquire without clear, add a known nonzero FP32 matmul in each consecutive SyncHalf section, pack separately, no-clear release. Compare both BF16 outputs to independently calculated, rounding-sensitive expectations after nonzero T136 one- and two-job owners. Require separately authorized negative controls leaving each half independently valid with distinguishable nonzero residuals; each corresponding output must fail. Inspect actual successor startup/instructions. If either control is masked, this design is non-discriminating. Do not bypass startup or weaken gates without independent safety review.

Quarantine on mismatch/interruption; supervised drain/close, no retry or cleanup submission. Recovery requires separately approved reinitialization and qualification. No physical work performed.
