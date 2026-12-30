# C007 T017/A001 — long-K BF16 × BFP2_B on P150a

**Pass at K=2304 and K=5120.** Each BF16 control and each BF16 × packed BFP2_B run matched all 1,024 CPU reference values exactly. Both bounded processes exited 0, with explicit mesh close, wrapper release, UMD close, and clean postflight. Only P150a `0000:19:00.0` was opened, once per K. K=5120 launched only after the full K=2304 pass.

| K (32-wide K tiles) | BF16 control, mismatches / max abs | Packed BFP2_B, mismatches / max abs | Bounded process | Close |
|---:|---:|---:|---|---|
| 2304 (72) | 0/1024 / 0 | 0/1024 / 0 | exit 0, ~3.70 s | explicit true; wrapper and UMD released |
| 5120 (160) | 0/1024 / 0 | 0/1024 / 0 | exit 0, ~3.70 s | explicit true; wrapper and UMD released |

Wall time includes sandbox, open, JIT, both stages, and close. It is not a kernel performance measurement. The [T015 fixtures and design](bfp2-long.md) use sparse, signed integer inputs, one core and one BF16 output tile, HiFi4, and FP32 destination accumulation disabled. Both stages use the same independently computed reference; the BF16 control weights are the exact decoded BFP2_B weights. Signed zeros compare equal. These passes validate the tested long-K packed-weight path, not general BFP2 accuracy, other exponent regimes or shapes, native packed arithmetic, throughput, or TTNN support.

## Offline validation and guarded commands

From the lab root, the commands were:

```bash
for s in scripts/{run_bfp2_t017,validate_bfp2_t017,check_bfp2_mount_t017}.sh; do bash -n "$s" || exit; done
bash scripts/validate_bfp2_t017.sh
bash scripts/run_bfp2_t017.sh --mount-check > .scratch/T017/mount-check.log 2>&1
# Offline mount-check diagnostic/correction described below; no device opened.
bash scripts/run_bfp2_t017.sh --mount-check > .scratch/T017/mount-check-verified.log 2>&1
bash scripts/run_bfp2_t017.sh --authorized-once  # executed once; not authorization to repeat
```

- The [synthetic-device build](../.scratch/T017/build.log) linked a separate `.scratch/T017/bfp2_long_physical` with `-DT015_ENABLE_PHYSICAL=1` against the existing `build-arch` at Metalium `cbd2992f8c73d2f440aa67626cb841eb1510b814`. The [runtime identity](../.scratch/T017/runtime-identity.log) matched the T015 build database, Metalium library and saved descriptor; [loader evidence](../.scratch/T017/ldd.log) resolves Metalium and UMD to the expected existing build. The [offline checks](../.scratch/T017/offline.log) passed both fixture/face-order/path and saved-descriptor checks; wrong/missing visibility and mock/simulator/emulation inputs were refused before discovery. T015's host-only executable was not replaced.
- The initial [mount-only check](../.scratch/T017/mount-check.log) stopped before any device open. Its [shell trace](../.scratch/T017/mount-diagnostic.log) showed that `findmnt -T` printed both the hidden read-only `/tmp` mount and the effective writable lab mount. The helper was changed to use `statvfs()` on each effective mount, with device/inode comparisons retained. The original manifest is preserved as [pre-mount-diagnostic.sha256](../.scratch/T017/pre-mount-diagnostic.sha256); all entries except the two edited shell scripts checked unchanged before the [final launch manifest](../.scratch/T017/authorized.sha256) was sealed. The [corrected mount-only check](../.scratch/T017/mount-check-verified.log) passed with the exact P150a node, unchanged writable UMD lock inodes, read-only host root, and `tmpfile()` succeeding on lab-backed `/tmp`. The same checks ran inside each bounded namespace immediately before executing the probe.
- The [T011 guards](bfp2-reduce.md) were adapted in [`scripts/run_bfp2_t017.sh`](../scripts/run_bfp2_t017.sh): new atomic one-shot directory; fresh manifest and idle checks for each K; target node, ASIC and 800 MHz verification; deadline of 115 seconds to TERM and 5 seconds to KILL; BF16 control before packed; and gating the second K on successful first-K comparison, close, process exit and postflight. The runtime had no second accelerator node, used the four original writable UMD lock files, and wrote caches/home/temp/logs under `.scratch/T017`. Probe logs verify `RLIMIT_CORE=0/0 PR_GET_DUMPABLE=0`. No hardware retry, reset, recovery, other device open, installs, sibling access, or TT checkout edits. The one-shot directory remains in place.

## Device and postflight evidence

- [Sequence log, including exact Bubblewrap/timeout commands](../.scratch/T017/authorized-sequence/sequence.log): fresh preflights at **19:05:25.319** and **19:05:29.353** on 2026-12-24 (+09:00). Each found `/dev/tenstorrent/0`, `0000:19:00.0`, ASIC `8FB73AF33254E512`, 800 MHz, `fuser` exit 1 with empty output, no matching locks and no visible overlapping campaign. K=2304 exited at **19:05:29.177**, cleared postflight at **19:05:29.301**, and K=5120 launched at **19:05:29.486**, exited at **19:05:33.189**, and cleared postflight at **19:05:33.311**. Both postflights found no holders or matching locks; the four pre/post kernel-journal snapshots were byte-identical and contained no matching faults. These checks are point-in-time observations backed by the operator reservation, not proof of exclusive ownership on their own.
- [K=2304 device log](../.scratch/T017/authorized-sequence/k2304/device.log) and [K=5120 device log](../.scratch/T017/authorized-sequence/k5120/device.log): Blackhole, firmware bundle `19.17.1`, KMD `2.12.0`, local chip/PCIe IDs `{0}/[0]`, no remote chips. Each live descriptor mapped logical `0` to the full reserved BDF. Lines 54–64 record the ordered control and packed comparisons, drain and close; lines 67–71 record UMD shutdown. The only runtime warning classes were the same as T011: regular-page sysmem, motherboard tray-ID fallback, and absent physical grouping descriptor.
- Both fresh caches recorded **0/18 JIT hits**. Generated compute descriptors show BF16 CB0/CB16 and distinct CB1 variants: control code `5` / 2,048 bytes versus mixed `Bfp2_b` code `15` / 320 bytes. Both variants show HiFi4. The [K=2304 inspector](../.scratch/T017/authorized-sequence/k2304/generated/inspector/programs_log.yaml) points to compute variants `15399131899321867178` (BF16) and `15185061355167746117` (mixed); the [K=5120 inspector](../.scratch/T017/authorized-sequence/k5120/generated/inspector/programs_log.yaml) points to `9025954131884332901` (BF16) and `12666708090679555023` (mixed). Their generated headers and TRISC ELFs remain under the per-run caches.
- The [device-evidence manifest](../.scratch/T017/device-evidence.sha256), authorized manifest, and [T015](../.scratch/T017/t015-postflight-preservation.log) and [T011](../.scratch/T017/t011-postflight-preservation.log) preservation hashes passed after the sequence. Campaign tracking is left to the lead.
