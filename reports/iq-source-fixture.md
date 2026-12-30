# T133/A001 B01 — official L0 E0 fixture

**Acquired the six requested native FP4 tensors, not BF16.** Official side geometry and mapping confirmed. **ISTA coordinate alignment remains untested.** No other model reads, upstream execution, installs or device work. Private directory `.scratch/T133/` mode 0700, files 0600; do not publish or redownload. [T126 provenance](iq-source.md) and [pinned upstream](https://huggingface.co/deepseek-ai/DeepSeek-V4.1-Flash-1214/tree/1589ebaad349c28fa53ee02584ff0b48c1728522) `1589ebaad349c28fa53ee02584ff0b48c1728522`, shard `model-00003-of-00048.safetensors`, 7,415,462,408 B, published LFS SHA-256 `d21bd1bb0ff01b653ff96d485b87cde9ad04d1d79dd9b601deb4a8c6ab3e9eab` (metadata identity, **not** full-object rehash).

## Receipt and boundaries

[Stdlib getter](../probes/iq_source/get_fixture.py), one CPU. 8-byte LE length + **259,112 B** JSON header + **18,800,640 B** tensor payload = **19,059,760 B** shard bodies, below 19,849,224 B. Verified pinned Hub commit, linked LFS digest/size, final HTTPS 206, identity encoding, exact Content-Range/total, response framing and ETag against linked object metadata before streaming. One initial Hub redirect stopped at the hostname guard **before any CDN request or body read**; marked zero consumed, allowed HTTPS HF subdomains and proceeded. Eight successful ranges, none consumed twice. The append-only [receipt ledger](../.scratch/T133/ranges.jsonl) records exact starts, counts, per-range SHA-256 and common ETag. Ledger SHA-256 `2951973f9fee149c5d7db2499535383fa12fd535f2254dfaabec20be43453efd`. A pending range blocks automatic retry. Offline verification passed: `python3 -IBS probes/iq_source/get_fixture.py` (no arguments). No further network authorization implied.

Header SHA-256 `e5a97e1f5b744cbe4fa4f640947e22dafe2ffcfc21a2de6e8792f6503cddf3f4`; 2,342 entries, no holes/overlap. Before any payload requests checked all six shapes, dtypes and lengths. Prefix `layers.0.ffn.experts.0.`; local filenames are suffixes. Weight starts and scale starts are absolute bytes; each `.weight` 5,898,240 B, each `.scale` 368,640 B.

|suffix stem|role|I8 shape; start|F8_E8M0 shape; start|scale byte min…max|
|---|---|---|---|---|
|w1|gate|2304×2560; 620689928|2304×160; 33977096|119…122|
|w3|up|2304×2560; 632486408|2304×160; 34714376|119…122|
|w2|down|5120×1152; 626588168|5120×72; 34345736|119…123|

## Decode and comparison contract

[Four pinned official text files and hashes](../.scratch/T133/docs.log), 96,946 B separately, matched T126 Git blob IDs. Saved as inert `.txt`; not imported.

- [convert.py:13–34](../.scratch/T133/convert.py.txt#L13) and [174–181](../.scratch/T133/convert.py.txt#L174): reinterpret I8 as raw unsigned bytes, not signed coefficients. For logical row `r`, input `k`, `code = (weight[r,k//2] >> (4*(k%2))) & 15` (low first). Magnitudes `[0,.5,1,1.5,2,3,4,6][code&7]`, negate for bit 3; both zero codes numerically zero. Native path views E2M1×2, not the optional FP8 conversion.
- [model.py:219–224](../.scratch/T133/model.py.txt#L219), [kernel.py:486–498](../.scratch/T133/kernel.py.txt#L486) and [542–553](../.scratch/T133/kernel.py.txt#L542): multiply by `2**(int(scale[r,k//32])-127)` using unsigned E8M0 convention; reject 255 (NaN). The official kernel delegates E8M0 decoding to the dtype cast, explicitly multiplies, never inverts. All observed scales finite, 1/256…1/16 overall. One scale per **row × 32 K**, not FP8 32×32. Logical matrices `[out,in]`, `x @ W.T`.
- [convert.py:129–146](../.scratch/T133/convert.py.txt#L129) partitions by global ID; [model.py:836–905](../.scratch/T133/model.py.txt#L836) confirms slot indexing, gate/up order and `w2(route × SiLU(min(w1(x),10)) × clip(w3(x),−10,10))` with [configured limit](../.scratch/T126/official-inference-config.json#L19), hidden cast before down. For a weight-only test use unit route, no shared branch and matched FP32 arithmetic, not a claim of native FP8 activation parity.
- Later, verify scalar/vector decoders independently over all codes, boundaries and real rows, and recheck T054's IQ1_S slice digest and decoder. Require predeclared same-coordinate evidence per projection (signed cosine, norm ratios, row/column consistency, impulses and seeded output agreement vs swapped gate/up and shuffled controls). Official sources do **not** establish that ISTA preserved slot, permutations, gains or basis. Stop causal attribution on ambiguity; no fitting transforms or claiming BF16 fidelity. Use [T126's four-arm protocol](iq-source.md#equivalence-gates-before-attributing-loss) only after alignment passes.
