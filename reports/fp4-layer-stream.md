# T198 — streaming type 39 repack for L0

**Synthetic full-layer pass, real E0 byte agreement only.** [Implementation](../probes/fp4_layer_stream/repack.py) for step 2 of [T190](fp4-whole-layer.md). No real shard, engine, new payloads or destination artifact. Nothing establishes coordinate agreement for experts 1–383 or authorizes acquiring them.

## Interface

`stream(fd, write)` borrows a caller-verified, private read-only regular shard FD; uses positional reads without changing its cursor or closing it. Requires owner, single link, mode 0400/0600, exact length 7,415,462,408 and stable identity, size, mtime and ctime. Caller must maintain immutable source and exclusive, unpublished destination. No path opener, network or writer implementation.

- Independently pins 259,112-byte [T133 header](iq-source-fixture.md), rejects duplicate JSON keys, checks dtype, positive integer dimensions, exact lengths, contiguous nonoverlapping coverage to EOF of all 2,342 tensors. Exact 384 × 3 × 2 canonical keys under `layers.0.ffn.experts.`. Routed `I8 [N,K/2]` and `F8_E8M0 [N,K/32]` only. Adds 259,120 to data-relative source offsets. Numeric IDs **not** lexical or storage order.
- Before any callback, read all bytes in physical order (chunks ≤8 MiB) for pinned shard SHA-256 `d21bd1bb0ff01b653ff96d485b87cde9ad04d1d79dd9b601deb4a8c6ab3e9eab`, recording routed field digests from the same pass. Then re-read just the 7,219,445,760 routed bytes, verifying every field against that digest. Reject short reads or identity drift. This second pass avoids trusting replacement data without buffering the layer.
- Per projection use [T152](../probes/fp4_type39/witness.py#L52) adjacent-pair to split-half nibble permutation; no transpose or rescaling. Block byte 0 is unchanged E8M0; bytes 1–16 are low code j, high code j+16. Require 2≤e≤252 so half scale `2^(e−128)` stays normal and `6×2^(e−127)` stays finite in FP32. Conservative policy, not a claim about every shard scale. Verify inverse against **all** source bytes including signed zeros and scales; additionally pin all three E0 output SHA-256 values.
- Call `write(offset, immutable_bytes)` synchronously once per plane, in ID order 0…383, then w1 gate, w3 up, w2 down. **Offset is absolute within L0**, `id*18,800,640 + plane*6,266,880`, not file-relative, not a delta. First 0; last 7,213,178,880; end 7,219,445,760. Callback returns `None` for complete success or exact integer byte count. Any exception invalidates the whole operation; no retries, resume or rollback. Return metadata includes source and emitted hashes, scale extrema, IDs, roles and offsets. Emitted digest cannot prove sink correctness; independently reopen, hash and verify before any future publication.

## Evidence

[Tests](../probes/fp4_layer_stream/test.py), [aggregate log](../.scratch/T198/test.log). Only real reads were the pinned header and six private E0 tensors. T152 output compared byte-for-byte on E0; scales 119…123. No saved real arrays. Synthetic test uses an empty sparse temporary inode for FD checks, mocked positional reads and test-only synthetic digest substitutions. Original header offsets, distinct tagged blocks per ID/role repeated within planes, synthetic scales 2…252, zeros elsewhere. Independent scalar nibble oracle compared all **1,152** callback buffers and offsets, then discarded them. Synthetic L0 SHA-256 `c3136fcd11136394bd523bc9dacc4298105c91ae0f9c6380bf79f825f9ecf695`. **29** failures rejected including changed field on second pass, wrong shard/E0, short write, malformed metadata, scale and inverse corruption. No actual full-shard I/O measured. Wall 54.2 s, peak RSS 91,692 KiB for the test suite, not a conversion throughput estimate.

```bash
umask 077; ulimit -c 0; mkdir -p .scratch/T198
OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 nice -n 10 taskset -c 2 python3 -IB probes/fp4_layer_stream/test.py
```
