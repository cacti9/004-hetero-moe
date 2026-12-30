# T014/A001 — One real 1214 STQ routed expert

**Success.** Extracted exactly one routed expert (layer **0**, expert **0**) from the public [1.750-bpw-v2 pack at Hugging Face revision `7d64e929da707bb2a2e4a06135e9c7aa5522d295`](https://huggingface.co/florian862-art/DeepSeek-V4.1-Flash-1214-STQ-Basalt/blob/7d64e929da707bb2a2e4a06135e9c7aa5522d295/DeepSeek-V4.1-Flash-1214-STQ-1.750bpw-v2.basalt). The **8,523,264-byte** blob is at [`.scratch/T014/expert-L000-E000.bin`](../.scratch/T014/expert-L000-E000.bin), SHA-256 `91ac7ef7dd4686ffe9af2efe393f16db8a9d4ea0b5d9f1877162fdbb3fb60c`. All three matrices decoded to finite float64 weights using the pinned CPU reference. No full model or other expert was downloaded.

## Source, addressing and integrity

The [Hub catalog and source pin](../.scratch/T014/source.json) name `DeepSeek-V4.1-Flash-1214-STQ-1.750bpw-v2.basalt`, not the unsuffixed filename in [T012](stq-sample.md). This is a single-file Basalt format v2 pack, size **300,093,740,257** bytes (279.484 GiB); part index 0, no multipart pack ID (header field zero). Pinned local Basalt tools: `b9761d8d944888a0b8de5b568f7e4b24e1f1580d` ([container parser](../.scratch/T003/basalt/tools/model_file.py), [CPU reference](../.scratch/T003/basalt/tools/convert/stq.py)). The local tool sources were matched byte-for-byte to that commit before use.

| Artifact | Inclusive part-byte range | Bytes | SHA-256 |
|---|---:|---:|---|
| `header-01.bin` | 0–65,535 | 65,536 | `5d5a8d2e589445617e65b107bf990362279d5ad055d6ad976b6ed58497d3eebb` |
| `meta.json` | 300,085,673,984–300,093,740,256 | 8,066,273 | `74ccb124f701d5a7f4e1e8974c04def8c8decaa637c20e067a00e9af957484d2` |
| `experts.layout` | 119,608,967,168–119,609,406,322 | 439,155 | `8104f13dbdfbaed710bb4e5b9cfe2079c22f56a354bfaea39aad3ccde826c471` |
| `expert-L000-E000.bin` | 14,680,064–23,203,327 | 8,523,264 | `91ac7ef7dd4686ffe9af2efe393f16db8a9d4ea0b5d9f1877162fdbb3fb60c` |

`meta` and `experts.layout` match their hashes in the header. The v2 pack identifies the format in `meta.checkpoint.experts` (not `meta.stq`): `stq_pair1_v8`, `pair1-w16-v1`, `pair_major`, average **1.750 bpw**. The parser checked all 40 × 384 expert rows for order, layer offsets/maxima, type-derived lengths, and total coverage of the 119,592,714,240-byte `experts` section; the computed trellis average is **1.750 bpw**. The selected layout record is `e 0 0 195 196 195 8523264` (types in gate, down, up order). Layer offset and expert prefix are both zero, so the range starts at the `experts` section offset. Geometry: embedding **5120**, expert feed-forward **2304**.

## CPU reference

| Matrix | Type | n / window | Trellis bpw | Trellis bytes | Decoded `[input, output]` | Float64 little-endian SHA-256 |
|---|---:|---:|---:|---:|---|---|
| Gate | 195 | 30 / 16 | 1.875 | 2,764,800 | `[5120, 2304]` | `69a0293f7e213723afa03dd59adc7d5a5f89bd9c0fa51c8ac6f1da0702081f15` |
| Up | 195 | 30 / 16 | 1.875 | 2,764,800 | `[5120, 2304]` | `7d4a6def76003c79cf89ec9a9db6d52f04413337e298d7a682d4bf6da21c3420` |
| Down | 196 | 32 / 16 | 2.000 | 2,949,120 | `[2304, 5120]` | `4868af59ed44cc2e056c9174f7a02fa024cfe497fe8908640702045d0b3897d3` |

The blob adds 44,544 bytes of six finite FP16 scale vectors. Its average is **1.9167 trellis bpw**, or **1.9267 bpw including scales**—not the pack average. Recomputed the pinned local codebook digest `c089b4eb`, decoded with NumPy 2.5.5 and `OPENBLAS_NUM_THREADS=1`, and reproduced all three hashes on a second, local-only decode. [Sample metadata](../.scratch/T014/sample.json) records checks and matrix min/max/L2 norms; dense matrices were not saved.

## Download budget and verification

[`scripts/stq_fetch.py`](../scripts/stq_fetch.py) was built before any network request. It requests identity encoding, handles redirects manually over allowlisted HTTPS endpoints, uses anonymous access, and accepts pack bodies only after an exact `206 Content-Range` and matching unencoded length. No redirect body was read at the HTTP layer. The only non-range fetch was the bounded public Hub API catalog (1,667 HTTP body bytes; SHA-256 `bd90e062e866925ebe8b17ff7cbf23de1ae8be450cc0af097b69053066bd99a7`) used to resolve the immutable revision before pack requests.

The same [persistent ledger](../.scratch/T014/budget.json) covered every invocation: **17,457,858 download bytes (16.649 MiB) of 33,554,432**, leaving **16,096,574** bytes under the cap. It records 17 HTTPS requests: one catalog response, nine redirects, and seven accepted ranges (four header reads, one meta, one layout, one expert). Accepted pack-range bodies total **17,290,836 bytes**, including repeated headers. Early invocations found the `-v2` filename, discovered the CDN host and allowed container section names with `/`, then found the alternate metadata schema. Their traffic stayed on the same ledger; the final invocation reused hash-verified local meta/layout. No second expert fetch was attempted.

The budget measures inbound TCP bytes returned to the TLS reader, including handshakes, HTTP headers, redirects and failed reads; filesystem locking and durable pre-reservations cover process loss and concurrent invocations. It is not a packet-capture count of Ethernet/IP/DNS overhead or packets never delivered to the process. [Offline verification](../.scratch/T014/verification.log) covered 200/416 refusals, mismatched ranges, wrong encodings, valid 206 acceptance, durable cumulative accounting, artifact/section hashes and duplicate-sample refusal.

**Limits:** the `experts` section digest from the header (`1aa077f99d27906818faa0f0472d4614040c375486d753a8186c15337ddbc135`) was not verified; the blob hash identifies the downloaded sample but is not an upstream per-expert integrity proof. This edition does not declare a codebook digest or router-order assertion in its expert metadata. The expert ID is the pack layout index; router tensors, BF16 masters, and an independent runtime were not used. CPU hashes are repeatable here but are not a cross-platform bitwise contract. No installs, remote code execution, or accelerator runs.
