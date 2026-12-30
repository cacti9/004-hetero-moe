# T012/A001 — one real 1214 STQ expert: extraction and CPU reference

## Finding and evidence limit

The pinned Basalt tree is commit `b9761d8d944888a0b8de5b568f7e4b24e1f1580d`. Its 1214 1.750-bpw pack is documented as 279.5 GiB on disk, with **mixed per-expert rates**, not uniformly 1.75 bits per weight ([docs/models/deepseek41.md:48–59](../.scratch/T003/basalt/docs/models/deepseek41.md)). A filesystem search within this lab for `*.basalt`, `*.safetensors`, and `*.gguf` found no 1214 STQ model or shard. The two GGUF matches under `.scratch/T003/Strata` are unrelated test/experimental files, not evidence of 1214 weights. No real blob, offset, rate, hash, or decoded tensor can be claimed here. No model was downloaded or decoded.

## Minimal material and address calculation

For a **finished Basalt pack**, retain the 64 KiB part-1 header/section table, `meta` (at least `arch`, `geometry`, and `stq`), `experts.layout`, and one contiguous expert blob from `experts`. Geometry supplies `embedding_length=E`, `expert_feed_forward_length=F`, `expert_count` and layer count; do not infer E/F from an unrelated model. Keep selected layer/expert IDs, the exact e-record, section's part index/offset/size and stored section SHA-256, source pack identity, and a freshly computed sample SHA-256. A multipart pack's section is wholly in one part; offsets are relative to that part. Section alignment is 2 MiB, not per-expert padding ([tools/model_file.py:27–36,331–405](../.scratch/T003/basalt/tools/model_file.py)). `ModelFile` requires all named parts to exist even if the selected section lies in one; a standalone minimal extractor can instead parse the first header and relevant part header while checking their pack IDs.

`experts.layout` v8 contains layer records `layer gu_type d_type offset max_blob_bytes up_type` followed by `e layer expert gu_type d_type up_type blob_bytes`. The layer offset is relative to `experts`; add the sizes of all earlier expert records **in that layer** to reach the selected blob. Do not multiply by `max_blob_bytes`: actual rates and byte lengths vary. Within the owning part, absolute byte offset is `experts_section_offset + layer_offset + prefix_sum`. Validate IDs/order, record counts, bounds, and blob size against the rate formula before reading ([tools/convert/stq_pack.py:389–480](../.scratch/T003/basalt/tools/convert/stq_pack.py)). The packer writes blobs in expert order ([stq_pack.py:600–618](../.scratch/T003/basalt/tools/convert/stq_pack.py)). `ModelFile.verify('experts')` hashes the **whole** section, potentially very large; a sample hash records extraction identity but cannot establish section integrity on its own ([model_file.py:407–420](../.scratch/T003/basalt/tools/model_file.py)).

For an **original STQ safetensors source** instead, one `model-layer-LL.safetensors` header and nine per-expert slices suffice; the header's little-endian uint64 length precedes JSON, and each `data_offsets` entry is relative to `8 + header_length`. The group key prefix is `model.layers.L.mlp.switch_mlp.{gate_proj,up_proj,down_proj}.gG`; select the three `trellis_pm` and six `suh`/`svh` slices by group and local expert. To identify the same expert as a base-model router index, additionally need that layer's base router and optional biases and `model-trunk-LL.safetensors` router/biases: the packer computes `perm[base_e]=stq_e` by maximum row cosine, requires bijection, minimum cosine ≥0.9999, and verifies present biases to 1e-5 ([stq_pack.py:105–110,157–216,254–375](../.scratch/T003/basalt/tools/convert/stq_pack.py)). The base index is already the layout expert index in a finished pack; no router data is needed merely to decode that blob. No router or activation is needed to decode weights, but they are needed for an end-to-end routed-output reference.

## Blob, rates, sizes and orientation

Write `K=E`, `M=F` for gate/up and `K=F`, `M=E` for down. All K and M must be divisible by 128. For each matrix with rate parameter `n`, trellis bytes are `K*M*n/128`; this is **n/16 bpw**, not n bpw. A selected expert blob is exactly:

1. gate trellis; 2. up trellis; 3. down trellis;
4. gate `suh[E]`, `svh[F]`; 5. up `suh[E]`, `svh[F]`; 6. down `suh[F]`, `svh[E]`.

Trellis words are little-endian U16, vectors little-endian F16. Total is `E*F*(2*ng+nd)/128 + 6*(E+F)` bytes. This includes six vectors and excludes section alignment. `ng` applies to both gate and up; down may differ. Safetensors group shapes are `[count,F/32,E/16,2,ng]` and `[count,E/32,F/16,2,nd]`; vector shapes and all lengths are validated by the packer ([stq_pack.py:62–103,254–343,353–375](../.scratch/T003/basalt/tools/convert/stq_pack.py)). For supported W16 even rates 16–64 and W18 even rates 44–64, a conservative format-level blob bound is `3*E*F/8 + 6*(E+F)` to `3*E*F/2 + 6*(E+F)` bytes. Actual 1214 allocation may have a narrower range. At a hypothetical uniform 1.75 bpw (`ng=nd=28`) it is `21*E*F/32 + 6*(E+F)` bytes; **this is not an observed sample**.

Type IDs: W16 n=24..64 is `192+(n-24)/2`, n=16..22 is `213+(n-16)/2`; W18 n=44..64 is `217+(n-44)/2`. Derive window from type, separately for gate/up and down; do not assume W16 from pack-average bpw. Mixed window source metadata chooses W18 for n≥48, but the final per-matrix type is authoritative ([stq_pack.py:42–87](../.scratch/T003/basalt/tools/convert/stq_pack.py)). Confirm `up_type==gu_type` and actual layout byte count before decode.

## CPU decode

The pinned `tools/convert/stq.py` provides the reference pieces. For each matrix reshape trellis to `[M/32,K/16,2,n]`, call `pair_major_to_pack(tiles,K//16,M//16,n)` to obtain `[K/16,M/16,n]`, then `weight(pack,suh,svh,n,window=window)` to get float64 `[K,M]`. This orientation is input-by-output: row-vector inference is `x @ W`; an HF-style output-by-input tensor is `W.T`. Down is therefore `[F,E]`, not `[E,F]` ([stq.py:163–244](../.scratch/T003/basalt/tools/convert/stq.py); [verify_museglimmer_stq.py:298–305](../.scratch/T003/basalt/tools/convert/verify_museglimmer_stq.py)). The dense verifier demonstrates orientation but its dense metadata format is **not** the routed v8 format.

Inside `weight`, each tile's 128 tail-biting windows end at `((2j+2)*n)>>4`, drawn MSB-first from little-endian 32-bit words. The codebook's integer multiply, rotate/masks, half additions and ×4096 have specified FP16 roundings; `tensor_core_perm` places the 256 decoded values into the 16×16 tile. After tiles are assembled, reconstruct `diag(suh) H_K inner H_M diag(svh)`, with normalized 128×128 Sylvester Hadamard blocks; the F16 vectors are values/scales in these input/output dimensions, not per-tile exponents ([stq.py:124–155,163–244](../.scratch/T003/basalt/tools/convert/stq.py); [exl3.py:172–181](../.scratch/T003/basalt/tools/convert/exl3.py)). Use the shipped codebook table and its digest, not a guessed lookup. `stq.py` performs transforms in float64; distinguish this reference from lower-precision runtime accumulation.

## Next executable step once authorized local pack is available

Run the following **read-only** command from the lab root with `PACK` set to the local first part (and all its other parts available). It selects layer 0, expert 0, validates layout/order, derives exact bytes and SHA-256, and exercises all three CPU matrix decodes. It does not persist the matrices; add output only under an authorized lab path in a later task. Requires Python and NumPy. Peak memory is substantially more than the blob: each output alone costs `8*E*F` bytes, plus temporaries; decode sequentially. This command has not been run here because the real pack is absent.

```sh
PACK=/path/to/authorized/DeepSeek-V4.1-Flash-1214-STQ-1.750bpw.basalt python3 - <<'PY'
import os, sys, json, hashlib
import numpy as np
sys.path[:0] = ['.scratch/T003/basalt/tools', '.scratch/T003/basalt/tools/convert']
from model_file import ModelFile
import stq
m = ModelFile(os.environ['PACK'])
meta = json.loads(m.read('meta')); assert meta['arch'] == 'deepseek41'
g = meta['geometry']; E = int(g['embedding_length']); F = int(g['expert_feed_forward_length']); N = int(g['expert_count'])
assert E % 128 == F % 128 == 0
L, X = 0, 0
lines = [s.split() for s in m.read('experts.layout').decode().splitlines() if s.strip() and not s.lstrip().startswith('#')]
layer = next(r for r in lines if r[0] != 'e' and int(r[0]) == L)
rows = [r for r in lines if r[0] == 'e' and int(r[1]) == L]
assert len(rows) == N and [int(r[2]) for r in rows] == list(range(N))
r = rows[X]; gt, dt, ut, size = map(int, r[3:7]); assert gt == ut

def rate(t):
    if 192 <= t <= 212: return 24 + 2*(t-192), 16
    if 213 <= t <= 216: return 16 + 2*(t-213), 16
    if 217 <= t <= 227: return 44 + 2*(t-217), 18
    raise ValueError(f'not PAIR1: {t}')
ng, wg = rate(gt); nd, wd = rate(dt)
G = E*F*ng//128; D = E*F*nd//128
assert size == 2*G+D+6*(E+F)
rel = int(layer[3]) + sum(int(q[6]) for q in rows[:X])
path, sec, length = m.at('experts'); assert 0 <= rel and rel+size <= length
with open(path, 'rb') as f:
    f.seek(sec+rel); blob = f.read(size)
assert len(blob) == size
print('pack_id', m.pack_id.hex(), 'section_sha256', m.sections['experts'][2].hex())
print('layer expert', L, X, 'part', path, 'offset', sec+rel, 'bytes', size, 'sha256', hashlib.sha256(blob).hexdigest(), 'types', gt, dt, ut)
p = 0
def take(n):
    global p
    v = memoryview(blob)[p:p+n]; assert len(v) == n; p += n; return v
tg, tu, td = take(G), take(G), take(D)
def vec(n): return np.frombuffer(take(2*n), dtype='<f2')
sg, vg, su, vu, sd, vd = vec(E), vec(F), vec(E), vec(F), vec(F), vec(E)
assert p == size
for name, raw, K, M, n, win, a, b in [('gate',tg,E,F,ng,wg,sg,vg),('up',tu,E,F,ng,wg,su,vu),('down',td,F,E,nd,wd,sd,vd)]:
    assert np.isfinite(a).all() and np.isfinite(b).all()
    pm = np.frombuffer(raw, dtype='<u2').reshape(M//32,K//16,2,n)
    W = stq.weight(stq.pair_major_to_pack(pm,K//16,M//16,n),a,b,n,window=win)
    assert W.shape == (K,M) and np.isfinite(W).all()
    print(name, 'shape', W.shape, 'n/window', n, win, 'float64_le_sha256', hashlib.sha256(W.astype('<f8',copy=False).tobytes()).hexdigest())
    del W
PY
```

Before treating output as ground truth: confirm source pack identity and intended 1214/1.750 provenance, validate `meta.stq` codebook/window/digest against the pinned table, verify full `experts` section hash when feasible, record sample hashes, then compare selected entries or matrix-vector products against an independent runtime/CPU implementation. Float64 output hashes can vary with numerical library/platform; use numerical tolerances for cross-platform comparisons. If available, compare against the corresponding authorized BF16 master for NMSE/cosine, but absence of that master does not invalidate decoding of the quantized weights.
