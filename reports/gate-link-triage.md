# T026 — read-only PCIe / USB4 link triage

**Assessment, 2026-12-25 11:20 +09:00:** The target `0000:19:00.0` did re-enumerate during the operator-confirmed USB4 reconnect at **11:07:36**, not during the **11:07:49** retry of the other card. The target and shared PCIe path showed no ongoing fault in the observed idle interval. The frozen launcher still requires a clean current-boot journal; it will not pass on this boot. These findings do not establish a hardware need to reboot or authorize any action.

## Power and PCIe timeline (UTC+09:00)

| Time | Evidence and interpretation |
|---|---|
| 00:43:07–00:43:21 | Target downstream port `0000:18:00.0` logged hotplug-command timeouts before and during the deep-suspend transition (`PM: suspend entry` at 00:43:16.242). Not every timeout can be attributed exclusively to resume. |
| 10:58:28.988–10:58:33.592 | Three `18:00.0` hotplug-command timeouts appear in the same resume log cluster as bridge reconfiguration on both branches (`17:00.0` and `47:00.0`), low-level ACPI resume at 10:58:28.990, and kernel `PM: suspend exit` at 10:58:33.592. systemd recorded return from suspend at 10:58:33.788. These are real historical PCI hotplug-control timeouts; the journal shows no target PCI enumeration or Tenstorrent probe in that resume cluster and no recurrence between that cluster and reconnect. Kernel message order at resume does not identify precisely when the hardware failure started. |
| 11:07:34–11:07:36 | USB4/Thunderbolt enclosures `0-3` and `0-1` appeared. Both downstream branches `16:01.0` and `16:00.0` reported `Link Up`. The kernel read the target `19:00.0` endpoint at **11:07:36.697857**, enrolled it in IOMMU group 25, and assigned its BARs. The Tenstorrent driver found/re-enabled it at **11:07:36.701225**. The present `/dev/tenstorrent/1` node has a matching birth time of **11:07:36.698489**. This is affirmative evidence of target re-enumeration. The other card `49:00.0` also enumerated at 11:07:36. |
| 11:07:37–11:07:49 | **Other branch only:** `16:01.0` link-down/card-not-present and USB4 `0-3` disconnect at 11:07:37, followed by `48:00.0` hotplug timeouts and USB4 tunnel activation retries. At 11:07:48.924 the other branch came up; on the retry `49:00.0` enumerated and was probed at 11:07:49. No second `19:00.0` enumeration, probe, or target-branch link-down appears in this interval. |
| 11:07:50–11:20:11 | Readable kernel journal through 11:20:11 contained no matching target/branch/shared-path activity, Thunderbolt/USB4 events, AER, PCIe bus errors, IOMMU faults, link-downs, or suspend events in the later filter. This is an idle observation window, not a workload test. |

Evidence: [power log](../.scratch/T026/link-triage/power.log), [resume-to-reconnect log](../.scratch/T026/link-triage/resume-to-reconnect.log), [reconnect log](../.scratch/T026/link-triage/reconnect.log), [later journal check](../.scratch/T026/link-triage/later.log).

## Current link metadata

The branches share `0000:00:02.2 → 0000:15:00.0`, then diverge: `16:00.0 → 17:00.0 → 18:00.0 → 19:00.0` for the target and `16:01.0 → 47:00.0 → 48:00.0 → 49:00.0` for the other card. Sysfs samples at **11:19:23** and **11:20:13** were identical apart from sample timestamps:

- Shared `00:02.2` / `15:00.0`: **16.0 GT/s ×2**; target tunnel-side `16:00.0` / `17:00.0`: **2.5 GT/s ×1**, equal to the maxima advertised by those functions. Target `18:00.0` / `19:00.0`: **16.0 GT/s ×4**, equal to the downstream port's maximum (the endpoint advertises up to 32.0 GT/s ×16). The journal's 2.000 Gb/s bottleneck report refers to the `16:00.0` hop, not the endpoint link or a measured end-to-end transfer rate. The other branch showed the same negotiated link classes.
- All sampled functions were `D0` / `active`. All exposed per-function AER totals (correctable, nonfatal, fatal) were **0** on the shared `15:00.0` function and both branches. The host upstream `00:02.2` function did not expose AER sysfs counters, and root-port aggregate counters were unavailable. Current counters and a quiet idle window cannot rule out pre-enumeration errors or faults under future load.
- The reserved ASIC by-id link still points to `/dev/tenstorrent/1` (`508:1`), with the matching target reverse sysfs mapping.

Evidence: [first sysfs sample](../.scratch/T026/link-triage/sysfs-a.log), [second sysfs sample](../.scratch/T026/link-triage/sysfs-b.log), [sample diff excluding timestamps](../.scratch/T026/link-triage/sysfs.diff).

## Clean-boot decision

- **Hardware:** No evidence from this read-only check requires a reboot or recovery to restore the target; it is present and the observed metadata is stable after reconnect. That is not a powered workload or a clean-close result.
- **Frozen T026 guard:** A clean **current boot** is necessary to run under the unchanged policy. The guard scans the full current boot and rejects the historic target-port timeouts and other-branch hotplug faults irrespective of the intentional reconnect or subsequent quiet interval. A new boot would be a distinct journal boundary; it is not sufficient by itself if faults recur or other preflight gates fail. Do not clear the journal, reinterpret a tail as a full-boot pass, or change the guard. Any host action or launch requires separate operator authorization.

Only kernel/service journal and sysfs link/AER metadata were read; no accelerator node was opened, no mount check or physical run was performed, and no recovery or reset occurred. The [T026 manifest still verifies](../.scratch/T026/link-triage/manifest-unchanged.log); launcher, policy, and manifests are unchanged.
