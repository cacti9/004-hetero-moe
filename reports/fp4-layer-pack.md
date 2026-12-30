# T200 · Synthetic v2/v5 layer publication

**Shifted Btrfs reflinks worked under `.scratch/T200`.** The CPU writer produced exactly the bytes of an independently assembled small reference, without modifying or replacing an existing file. Real model binding remains disabled. No loader, actual model, physical-capacity or quality test.

## Evidence

```sh
umask 077; ulimit -c 0
python3 -IBS probes/fp4_layer_pack/test.py
```

Two consecutive runs gave identical [logs](../.scratch/T200/test.log). The [filesystem check](../probes/fp4_layer_pack/test.py#L48) used only private synthetic files. `fstatfs` reported Btrfs and 4096 B block size. Linux `FICLONERANGE` cloned `[4096,12288)` into another inode at 16384; synchronized FIEMAP showed `SHARED` coverage of both logical ranges. Surrounding destination bytes survived. Writes to each file separately left the counterpart's original bytes intact. Misaligned and zero-length requests were rejected. No fallback to copying. This does not guarantee cloning across subvolumes, quotas, incompatible compression/NOCOW settings or all extents of a large pack. [T190](fp4-whole-layer.md)'s physical-space budget remains conditional.

[Fixture](../probes/fp4_layer_pack/test.py#L90): two layers × 16 experts, 256→256→256. First layer 19/19 (38,400 B/expert) → 39/39 (104,448 B/expert), second 19/16 (42,496 B/expert) unchanged. Experts section 1,294,336 → 2,351,104 B crosses a 2 MiB boundary; later sections shift by 2 MiB rather than the 1,056,768 B payload growth. Tokenizer/dense/other sections are inert placeholders, not a runnable model. [Independent byte oracle](../probes/fp4_layer_pack/test.py#L75) appends synthetic sections and patches fixed header fields, without reflinks or the writer's section table serializer.

|Toy file|Bytes|SHA-256|
|---|---:|---|
|Base|29,360,362|`5dc1aab00de8afc4c1eb00608c38b5f625d0e07d19e50700a6e92107270716e6`|
|Overlay|31,457,789|`40a2bde92dffdfc9e27364b7327363efd7f031c665e0b0491cb0410dab12b2b5`|

## Implementation and limits

- [Builder](../probes/fp4_layer_pack/layer_pack.py#L176): only these two digest pins, fixed toy geometry and filenames, 32 MiB ceiling, no model CLI. Assumes a trusted private 0700 directory and exclusive builder; 0600 regular single-link files with `O_NOFOLLOW`. Stages a fresh exclusive inode. Clones the prefix, remaining experts and unchanged sections from gguf through DSpark. Emits revised contiguous v5 offsets, changes the name, retains original metadata fields and binds parent, synthetic source and receipt hashes. Writes 64 KiB single-part `BASALTMF` v2 header last, with 14 128-byte entries and SHA-256 over each unpadded section.
- [Streaming boundary](../probes/fp4_layer_pack/layer_pack.py#L131): `fill(writer)` calls `writer(L0_relative_byte_offset, bytes)` synchronously, returning the exact byte count to the producer. Accepts disjoint out-of-order fragments (48 planes in reverse in this test). Rejects noninteger/negative offsets, empties, overflow, overlaps, gaps, suppressed failures and retained writers. `fill` must return a dict containing `size`, `type39_sha256`, `shard_sha256`; canonical sorted compact JSON hash binds the complete receipt including plane records. Independently rehashes disk L0. Compatible in shape with T198's `stream(fd,write)` interface, **not connected**. Real use would need a separately reviewed geometry and provenance policy, trustworthy source verification and digest generation, not just larger constants.
- [Integrity](../probes/fp4_layer_pack/layer_pack.py#L97): verify before cloning and after fsync/reopen, including exact EOF, section order, reserved bytes, alignment, zero padding, payload hashes, layout, metadata and full-file pin. Check unchanged suffix and unaffected sections and recheck parent inode/hash. Sync directory, [publish](../probes/fp4_layer_pack/layer_pack.py#L169) via Linux `renameat2(RENAME_NOREPLACE)`, then sync directory again. Before publication remove only the private staging entry on failure; after rename, a failed directory sync reports uncertain durability and requires quarantine, never automatic replacement or retry.
- [Fault tests](../probes/fp4_layer_pack/test.py#L116): corrupt header, digest, padding, payload, metadata, fragment and receipt; bad pins, hard-linked parent, missing clone support, zero write, pre/post-commit sync errors, occupied name created during fill, symlink and repeat publication. No overwritten target or altered parent. Temporary synthetic files removed after tests. No model payload, hardware probes, network or vendor execution.
