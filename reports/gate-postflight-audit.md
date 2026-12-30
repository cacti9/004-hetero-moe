# T028 — retrospective postflight audit

**The original guarded result remains FAIL (launcher exit `1`).** The later, read-only journal audit fills the exit-coverage gap retrospectively and the original log validator passes on the saved log. Neither replaces the contemporaneous holder checks that were not reached.

## Journal coverage and faults

The original workload exited `0` at **2026-12-25 11:44:27.667 +09:00** with exit marker `78816463672` monotonic µs. At the time, the captured journal ended **13.736172 s before** that marker; the frozen launcher correctly refused postflight. See the [original smoke report](gate-smoke-t028.md) and [sequence log](../.scratch/T028/authorized-smoke/sequence.log#L93).

The read-only capture at **11:46:13.863 +09:00** used the same boot (`da683e86-79ba-4b3e-8042-77ab483460b4`) and the same independent whole-boot kernel JSON and all-transport metadata-only index. Verification with the original T028 parser, recovery checks, coverage gate, and classifier found:

- Both saved preflight and immediate-postflight captures are exact decoded prefixes of the later captures: **7,038 → 7,044 kernel records** and **32,171 → 32,184 index records**. The all-transport sequence is contiguous, and the indexed kernel records match the independently captured kernel stream; the sealed recovery prefix also verifies.
- The first entry beyond process exit was a kernel `UFW BLOCK` at **11:44:43.937**, **16.273901 s after** exit. Both streams now extend to **11:45:53.450**, **85.786771 s after** exit, with tail age **45.870 s** at validation (under the original 60 s bound).
- There were **no new kernel records during the bounded workload**. The six appended kernel records were all `UFW BLOCK` messages after exit. The original classifier reported **zero blockers**, with the prior 884 historical diagnostics still present. No new PCIe/AER/IOMMU, target, topology, or power fault was recorded during the workload or in those first 85.787 s afterward. This is a statement about the covered journal, not proof that an unlogged event was impossible.

Evidence: [audit log](../.scratch/T028-audit/journal-audit.log), [kernel capture](../.scratch/T028-audit/kernel.jsonl), [metadata-only journal index](../.scratch/T028-audit/journal-index.jsonl), [appended kernel records](../.scratch/T028-audit/kernel-after-original-snapshot.jsonl).

## Original validator replay

Extracted the unchanged [`pass_log` function](../scripts/run_gate_t028.sh#L203) into an [offline copy](../.scratch/T028-audit/pass_log-original.bash) and invoked that function alone under Bash with `errexit`, `nounset`, and `pipefail`, with `pci_id=1` and the original T026 log policy. The launcher itself was not executed. [Replay exit: **0**](../.scratch/T028-audit/pass-log-strict-replay.log). It accepted the reserved physical/logical opening, ordered stage and close milestones, warning policy, and both sets of packed-oracle metrics (relative L2 `0.0016669`, max absolute `0.0151`, zero nonfinite and nonzero padding). The workload's original bounded exit and explicit mesh close remain separate device-log evidence.

The frozen launcher never reached its final postflight KMD/fuser/lslocks holder checks. This audit did not run replacement holder checks, read device metadata, or access any accelerator node. No mount, launch, recovery, or frozen-file modification occurred; the [T028 manifest still verifies](../.scratch/T028-audit/t028-preservation.log). Audit outputs are separate from the original one-shot evidence.

## Proposed fix for future runs — not implemented

- Keep the workload's existing 120 s maximum and one-shot behavior unchanged. Mark monotonic exit once. Take and preserve immediate post-exit metadata and holder evidence under the original checks, without letting an otherwise clean snapshot stand in for journal coverage.
- Add a **passive, bounded journal wait** outside the workload timeout: for example, allow up to **30 s after exit** for the first all-transport metadata-only record at or beyond the exit marker, starting from the exact verified preflight cursor without skipping records. Require the same boot/sequence and monotonic continuity. Do not issue a synthetic `logger` marker, force a journal flush, reopen a device, or retry the workload. This run's first qualifying record arrived after 16.274 s.
- With a single overall postflight deadline (for example, **45 s after exit**, including the wait), perform the final original-style capture, verify both independent streams against preflight, run the unchanged classifier and log validator, and enforce holder and metadata gates. If coverage never arrives, access changes, the journal has a gap, or a new fault appears, report a failed postflight. Add fixtures for delayed natural coverage, no coverage, sequence gaps, and late faults before approving a revised launcher.
