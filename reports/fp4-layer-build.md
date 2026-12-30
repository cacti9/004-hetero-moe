# T207 · Fixed 1214 L0 reflink builder, offline qualification

**Library implemented; no real build or publication performed.** [Source](../probes/fp4_layer_build/build.py#L279) SHA-256 `2ce9a776497f62d7d28d85d95b8b14ee00afa7459a0d60d91acc046f08474aac` ([pins](../.scratch/T207/code.sha256)). No CLI, discovery, downloads or engine. [T200](fp4-layer-pack.md)'s synthetic-only gate remains intact. Source-pinned T200 low-level helpers and [T198](fp4-layer-stream.md) stream code are loaded separately; no runtime patching of either.

## Interface and authorization boundary

`build(parent_fd, shard_fd, out_dir_fd, expected_stream_sha256)` borrows all three descriptors; the caller owns closing, admission, locks, monitoring and durable receipt storage. Only after explicit authorization, supply two read-only private regular single-link FDs and a new, empty, trusted 0700 directory FD on the parent's 4 KiB Btrfs filesystem. Parent stat fields must match [T189](ista-rehash.md) exactly, including device, inode, timestamps, mode, UID/GID; shard must satisfy T198 identity, length, permissions and whole-file hash. No write, truncation or deletion of either input. The caller must enforce exclusive workspace and source stability, no-follow path/FD continuity, T050/T042 locks, permissions, quotas, operation budget, resource caps and no retries. Stat checks cannot exclude all concurrent changes.

The lead supplies a separate pin for canonical compact sorted JSON `.scratch/T206/stream.json` — **not** a digest inferred from whatever file is present. The [T206 report](fp4-layer-real.md) gives `6bd39357c43c70419cd1c2416066e0a8acd21addddeb896d187a2923315c1c15`. [Validation](../probes/fp4_layer_build/build.py#L55) binds 1,152 ordered planes, roles, offsets, E0 pins, legal scale bounds, field digests, header, shard and L0. Newly generated stream receipt must equal the pinned receipt, not just have the same length.

## Exact layout from private metadata

[T049/T189 planner](../probes/fp4_layer_build/build.py#L92) retains the 14-section single-part BASALTMF v2 envelope. Experts at 459,276,288 grow to 119,439,360,000 B. Updated contiguous v5 layout at 119,900,471,296, length 1,233, SHA-256 `e18997e6f42ecc8e5cb5eae72b2c9b1aaa7cf9ab0f46d0d7a2853d7d991a94cd`. Preserve metadata JSON tokens except the top-level display name and added `l0_overlay` provenance (parent, official revision, shard, stream, type39 and layout identities); verify tensor bounds. With the T206 pin, metadata at 245,610,053,632 is 4,571,499 B, SHA-256 `e263f1db816c85d3d0c24cb10671de71614043203d6e6d28c9c555ce6f947358`. **Expected exact EOF 245,614,625,131 B**. No whole-derivative digest predicted.

|Kernel FICLONERANGE|Parent, half-open|Destination start|
|---|---|---:|
|Prefix after header|[65,536, 459,276,288)|65,536|
|Experts L1–39|[3,113,484,288, 115,333,398,528)|7,678,722,048|
|GGUF through DSpark|[115,337,068,544, 241,044,553,728)|119,902,568,448|

No copy fallback. [Synchronized FIEMAP](../probes/fp4_layer_build/build.py#L181) requires nonempty shared, resolved written extents for each range, matching logical coverage on source and destination, accounting for holes. 238,386,610,176 logical cloned bytes is not guaranteed physical savings. Unsupported extents, CoW edge behavior, quotas or nonzero padding can stop this build. [T190](fp4-whole-layer.md)'s space projection remains conditional.

## I/O and publication protocol

1. One sequential parent pass verifies the exact archived header and EOF, all gaps, all section digests and full SHA-256. Allocate a distinct exclusive 0600 stage; clone the three disjoint ranges. T198 independently authenticates shard and rereads fields. [Sink](../probes/fp4_layer_build/build.py#L249) checks each exact 6,266,880-byte plane before writing at `459276288 + L0_relative_offset`, hashing in order.
2. Second sequential parent SHA-256 pass feeds the unchanged suffix into the live new-experts hash. Write layout and metadata, then header last. Sync and close. Reopen staged inode read-only, check clone coverage and [read derivative exactly once](../probes/fp4_layer_build/build.py#L221), including per-plane and combined L0, section hashes, padding, header, EOF and full SHA-256. This is two parent passes, one derivative pass, plus T198 shard reads and filesystem metadata operations.
3. Recheck identities, sync directory, use `renameat2(RENAME_NOREPLACE)` to a fresh `ISTA-1214-L0-MXFP4-<128 random bits>.basalt`, sync directory again. Never overwrite. Clean only the matching staged inode on precommit failure. Postcommit uncertainty requires quarantine, not retry. On success return `name`, `bytes`, `sha256`, `layout_sha256`, `meta_sha256`, header/experts, source and stream digests, and clone coverage. A crash or missing external receipt invalidates acceptance.

## Offline checks only

[Tests](../probes/fp4_layer_build/test.py) passed against archived metadata and in-memory mocks ([log](../.scratch/T207/test.log)). No call to `build`, real payload access, filesystem clone or publication. Checks covered incorrect pins, noncanonical receipts, role/order/scale/E0 corruption, bad source descriptors, nonshared/unknown extents, incomplete/misordered writes, sequential coverage, altered header, padding, L0, suffix and metadata. T200 tested publication on small synthetic files, not this production-sized transaction. Separate review and authorization remain required.

```sh
OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 python3 -IB probes/fp4_layer_build/test.py 6bd39357c43c70419cd1c2416066e0a8acd21addddeb896d187a2923315c1c15
```
