# T027 — incident-specific reconnect preflight (offline only)

**Verdict: the reconnect exception is verified offline, but the physical launch remains blocked.** T027 excuses only three exact journal records from the operator-confirmed December 25 USB4 reconnect. On the captured boot, the check still exits **1** on **56 historical faults**, including **20** hotplug timeouts on the target-side port `0000:18:00.0`. The three 10:58:28 resume-cluster timeouts are among those blockers; they were not part of the approved 11:07 incident. No mount check, physical invocation, device open, or recovery was attempted.

## Sealed incident and case boundaries

The separate [`scripts/run_gate_t027.sh`](../scripts/run_gate_t027.sh) and [`scripts/gate_reconnect_t027.py`](../scripts/gate_reconnect_t027.py) use a single [sealed incident case](../.scratch/T027/reconnect-case.json) for boot `da683e86-79ba-4b3e-8042-77ab483460b4`. This is not a timestamp allowlist or a “clean since” check. The shared path `00:02.2 → 15:00.0`, both downstream PCI paths, and the target's existing T026 node and lock identity snapshot must match the case. The target is still ASIC `8FB73AF33254E512` at `0000:19:00.0`, `/dev/tenstorrent/1` (`508:1`). No fallback to a different boot, route, inode, or PCIe index is allowed in T027. Image, kernel, and policy changes are not needed for the case; the physical ELF remains the original T025 build.

The case has 12 ordered landmarks. Key landmarks and exceptions are shown by cursor sequence component below; the case and [direct cursor re-seek log](../.scratch/T027/cursor-verification.log) retain full cursors, boot, monotonic timestamps, and exact messages. The common PCI functions did not need to emit a probe message during reconnect: their presence in both paths is corroborated by live sysfs, and both downstream link transitions and the endpoint probes are separately anchored in the journal.

| Cursor `i` (hex) | Monotonic µs | Record |
|---|---:|---|
| `6fd405` | 76603652042 | Start: first USB4 `0-3` enclosure appearance; the target's `0-1` appearance follows at `6fd40d`. |
| `6fd417` | 76605356422 | Target-side `16:00.0` link up; target PCI enumeration at `6fd469`. |
| `6fd48e` | 76605501612 | Tenstorrent binds the target (`19:00.0`); firmware forwarding follows at `6fd491`. |
| `6fd492` | 76606069013 | **Exception 1:** other branch `16:01.0` link down. |
| `6fd496` | 76606490015 | **Exception 2:** other branch `48:00.0` hotplug timeout, command `0x1038`, issued 1001 ms ago. |
| `6fd4a9` | 76607608018 | **Exception 3:** other branch `48:00.0` hotplug timeout, command `0x0000`, issued 1118 ms ago. |
| `6fd4f3` | 76617725325 | Other branch `16:01.0` link up again; other PCI endpoint enumerates at `6fd508` and driver binds it at `6fd52d`. |
| `6fd530` | 76618026049 | End: firmware forwarding enabled for the recovered other card (`49:00.0`). |

## Fail-closed checks

- Read current-boot kernel JSON with `MESSAGE` and a separate **all-transport metadata-only** journal index. Check the boot and cursor against journald's explicit sequence ID, sequence number, monotonic and real-time fields; require one contiguous index stream, ordered timestamps, a kernel boot-start record, and exact agreement between the index's kernel records and the kernel snapshot. Missing reads, capture races, journal loss markers, malformed records, or unreadable/absent evidence fail closed. A capture gap does not trigger retries.
- Pin both full capture prefixes from boot start through the final recovery record by SHA-256 and verify each landmark's full cursor, monotonic position, and exact message. Apply the inherited T026 whole-boot fault policy to every kernel entry. An exception is only valid if its full record matches one of the three sealed entries within the ordered incident and the entire evidence chain validates. An identical message at another cursor, an unexpected fault inside the event, or an older fault already present at sealing is not excused.
- After the final recovery cursor, also reject new suspend/resume, disconnect, USB4/Thunderbolt, relevant PCI topology/device activity, and any inherited fault even when it looks like a normal initial probe. The launcher checks the journal before the mount-check sandbox, again at authorized preflight, and at postflight. It still requires the full pre/post kernel snapshots to match exactly during the bounded workload. The quiet idle interval and sysfs findings in [link triage](gate-link-triage.md) do not override any boot-history fault.
- Retain the T026 mount helper, sole-node sandbox, four shared locks, KMD/fuser/lslocks holder checks, idle clock, overlap protection, ordered BF16/BFP2_B milestones, packed-oracle numerical limits and clean close, `115s TERM + 5s KILL` limit, and atomic one-shot directory. No hardware gate ran in this task.

## Verification and residual blockers

- `bash -n scripts/run_gate_t027.sh` passed. [`scripts/test_gate_reconnect_t027.py`](../scripts/test_gate_reconnect_t027.py) ran **11 offline tests** successfully: captured-case behavior, synthetic clean-history acceptance, unapproved historical faults and loss indicators, changed/missing recovery anchors, replayed exceptions, later faults/suspend/rediscovery, kernel/index disagreement, malformed or gapped records, boot mismatch, and hardware identity changes with mocked metadata. See [test log](../.scratch/T027/offline-tests.log).
- Captured [6,972 kernel records](../.scratch/T027/kernel-captured.jsonl) and [31,962 index records](../.scratch/T027/journal-index-captured.jsonl). The original T026 kernel text capture is an exact prefix of the new capture. Direct journal re-seeks returned the exact record for all **12 landmarks + 3 exceptions**; the [read-only identity check](../.scratch/T027/identity-only.log) matched. The [journal assessment](../.scratch/T027/journal-assessment.log) confirms that the exception changes **59** original rejections to **56**, all unapproved historical faults.
- `bash scripts/run_gate_t027.sh --verify-manifest-only` passed for [all 75 sealed entries](../.scratch/T027/manifest-verification.log); [manifest SHA-256](../.scratch/T027/authorized.sha256) is `90962a1b07c18d7c622620f9b52b91d5e52bdb16099f9d6ead80525829875954`. The [45 T025](../.scratch/T027/t025-preservation.log) and [65 T026](../.scratch/T027/t026-preservation.log) entries also verified without changes. Neither `.scratch/T027/mount-check.passed` nor `.scratch/T027/authorized-smoke/` exists.

**Do not run either hardware-facing T027 mode on this evidence.** Investigate the remaining faults separately; do not broaden the incident exception or discard the history. T027 deliberately has no standing exception for a new boot; a future clean boot could be reviewed under the unchanged whole-boot T026 policy, subject to all live guards and fresh operator approval. A quiet link snapshot and a reboot alone are not a safety or launch result.
