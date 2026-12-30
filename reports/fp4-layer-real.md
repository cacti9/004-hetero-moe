# T206 — official L0 type 39 discard pass

**All 384 experts passed.** [Driver](../probes/fp4_layer_stream/real.py) ran unchanged [T198](fp4-layer-stream.md) `stream()` on the [T197](fp4-shard.md) local shard, SHA-256 `d21bd1bb0ff01b653ff96d485b87cde9ad04d1d79dd9b601deb4a8c6ab3e9eab`. No output weights persisted. No T050, engine, network or device access.

## T207 pins

|Object|Bytes|SHA-256|
|---|---:|---|
|[Private receipt](../.scratch/T206/stream.json)|347,668|`6bd39357c43c70419cd1c2416066e0a8acd21addddeb896d187a2923315c1c15`|
|L0 type 39 stream only|7,219,445,760|`f9355f6754fbfb1000f575cfce97957cdfbe150cb432c051b4e72c72550590cb`|

Receipt is the exact return value, UTF-8 JSON with `sort_keys=True, separators=(',',':'), allow_nan=False`, **no newline**. Offsets are absolute within L0, not within the enclosing pack. The stream digest covers exactly `[0,7219445760)`, no padding or suffix. Neither hash authenticates a future sink: verify after writing.

## Checks

[Discard callback](../probes/fp4_layer_stream/real.py#L50) derived ID and role by callback ordinal, enforced contiguous offsets `id*18800640+slot*6266880`, independently parsed the pinned header and reread all 2,304 named source fields. Reconstructed adjacent low-first bytes from concatenated split-half nibbles and compared all original codes and scales bytewise. Also checked FP32 bits (including zero signs) at first/last blocks of first/middle/last rows for every plane: 221,184 scalar lanes. Recomputed every receipt field, including all input/output digests and aggregate hash. 384 planes each of w1/gate, w3/up, w2/down; E8M0 byte ranges 119–123, 119–123, 119–125 respectively. This verifies storage, not coordinate alignment to another model or inference quality.

[Run log](../.scratch/T206/check.log): single CPU 2, nice 10, 54.755 s wall, 87,080 KiB peak RSS. Private directory 0700, files 0600. Driver rejects an existing receipt.
