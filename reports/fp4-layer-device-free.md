# T212 · Private L0 MXFP4 derivative accepted, CPU only

**One authorized attempt succeeded.** The [T207 builder](fp4-layer-build.md) produced the full ISTA derivative with L0's 384 routed experts changed to type 39/39. No engine, inference, hardware discovery, download, retry or copy fallback. This is an integrity and packaging result only; loading, performance and quality are untested.

- Private path: `.scratch/T212/artifact/ISTA-1214-L0-MXFP4-e2d94b450bd6bba26f9242e5d8fa836e.basalt` — **245,614,625,131 B**. Mode 0600, one link, device 48 inode 10498874, UID/GID 1000, mtime_ns 1798211513901837473, ctime_ns 1798211762313005891. Both workspace and artifact directory mode 0700. Do not distribute.
- Whole artifact SHA-256 **`b555271bd70b12eae03f07bd5d712261ada6508b8258452a9656c51335af0279`**. [External receipt](../.scratch/T212/receipt.json) SHA-256 `b713b428acf31d702fd674e0485445c311f59a8f372a7fcd5c8cd5e2cff6f410` binds the unique run, stat, section hashes, service result and logs. This locally writable evidence is not a signature.

## What was verified

[Supervisor](../scripts/build_fp4_layer.py) SHA-256 `034c2e98acf36ecb9a5854c1e3db876940f7ad03226fc171e9aa7f7de0c570f9` enforced the [T210 review](fp4-layer-build-review.md) boundaries with a fresh empty workspace, parent-directory sync, exclusive T050 and T042 advisory locks through acceptance, no-follow read-only source FDs, source/path continuity and helper/archive pin checks. T207 unchanged `2ce9a776497f62d7d28d85d95b8b14ee00afa7459a0d60d91acc046f08474aac`; external T206 stream pin `6bd39357c43c70419cd1c2416066e0a8acd21addddeb896d187a2923315c1c15` matched the regenerated canonical receipt. Both full parent passes matched [T189](ista-rehash.md); T198 authenticated [T197](fp4-shard.md) and verified each emitted field. Reopened staged file passed full sequential verification, including all stored L0 plane digests, section hashes and EOF.

|Component|SHA-256|
|---|---|
|Repacked L0|`f9355f6754fbfb1000f575cfce97957cdfbe150cb432c051b4e72c72550590cb`|
|Experts|`f4cd1eca7702ffe4966ccc2a9aa7ac1ef0b8b00eef3cab743727e1727dabf0c8`|
|Layout|`e18997e6f42ecc8e5cb5eae72b2c9b1aaa7cf9ab0f46d0d7a2853d7d991a94cd`|
|Meta|`e263f1db816c85d3d0c24cb10671de71614043203d6e6d28c9c555ce6f947358`|
|Header|`4149d9e171fb4a62661ef65d2fc0667744dd45af367a7143f27b3b067e4f7370`|

The whole-file digest is a new measurement before exclusive atomic rename, **not** a separate post-publication full rehash. After successful service exit, the supervisor rechecked artifact stat and header, parent/shard paths and pins, then synced and published the external receipt without overwrite. The four bound log hashes were rechecked afterward. Advisory locks cannot exclude hostile writers; revalidate identities before any future use.

## Budget and exit

[Admission](../.scratch/T212/attempted.json): Btrfs available 319,794,233,344 B, above full logical size plus 60 GiB (310,039,134,571 B). Metadata single-profile usage 96.19% with 286,343,168 B allocated headroom and 183,283,740,672 B unallocated; global reserve unused. Unprivileged qgroup listing returned EPERM; no quota guarantee. All three reflink ranges reported matching FIEMAP shared coverage for **238,386,610,176 B** total. Volume available fell by 7,229,329,408 B to 312,564,903,936 B, not an exclusive allocation measurement.

[Service](../.scratch/T212/service.log) exited 0 after 719.198 s (2026-12-25 15:04–15:16 UTC). User service, 45-minute cap, CPUs 0–1, quota 150%, nice 10, idle I/O, no core dumps, no automatic restart. [145 monitor samples](../.scratch/T212/monitor.jsonl): disk minimum 312,564,903,936 B, host `MemAvailable` minimum 85,272,317,952 B, maximum host full-memory PSI avg10 0.00. Cgroup memory peaked at the full 8 GiB cap with 2,770,505 `max` events, **zero OOM/kill events and zero service swap**. Do not reuse this cap as an inference budget.
