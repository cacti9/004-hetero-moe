# T106/A001 — exact IQ1_S factor storage, CPU witness

**35,389,440/35,389,440 FP32 weights reproduced bit-for-bit.** Store only the original codebook lanes `V∈{-1,0,+1}` in native BFP2_B pages, *not* the decoded weights. Store the original binary16 scales and remaining group metadata separately. The 11,888,640 B representation is 2.6875 bits/weight: 72% larger than raw IQ1_S, 7.5% above stand-alone BFP2_B. Unlike [T054's requantization](ista-qb2-fidelity.md), the representation has no weight error; unlike [T093](iq-native.md), reconstruction here does not even round to BF16. This is a storage result, not an implementation of scaled matmul on Blackhole.

## T106-v1 contract

[Host implementation](../probes/iq_factor_pack/pack.py). Files are separate per role, little endian, no headers, full slabs only. Gate/up `B[K,N]=[5120,2304]`, down `[2304,5120]`. Transpose the original `[N,K]` layout. Let `kt=k//32`, `nt=n//32`, `Nt=N//32`, `c=n%32`, `g=kt%8`, using global coordinates (including down wave two).

* `{role}.bfp2`: page `kt*Nt+nt`, 320 B. Four 16×16 faces TL/TR/BL/BR; rows in face order. First 64 bytes are exponents, 127 on rows with any nonzero V, 0 on all-zero rows. Remaining 256 bytes are four bytes per face row, four consecutive lanes per byte, low lane first; `0,+1,-1` encode to `0,1,3`, never `2`. Original low index bytes + header low 12 bits select four IQ1_S octets per group via the [T054 grid](../probes/ista_qb2/formats.py#L19-L62); no amplitude quantizer. This promises exact decoded values, not recovery of the original compressed index stream.
* `{role}.meta`: slab `(kt//8)*Nt+nt`, 192 B (3×64). Relative bytes `2*c:2*c+2` are unmodified IEEE binary16 `d` shared over 256 K values. At byte `64+16*g+c//2`, take the low nibble if `c` is even, high if odd. This nibble `t=h>>12` comes from the original LE16 header for the 32-K group. No other padding or conversion. The eight corresponding B pages are **strided by Nt** pages, not consecutive in the file.
* Reconstruct `B[k,n] = d * (2*(t & 7)+1) * (8*V[k,n] + s)/8`, `s = -1 if t & 8 else +1`. The offset is scaled too; a zero V is not necessarily a zero weight. Integer eighths times an exact dyadic scale fit FP32 for all finite half scales. The checker compares raw FP32 bits including signed zero. For matmul in real arithmetic each 32-K partial must be `d*odd*(dot(A,V) + (s/8)*sum(A))` per column **before** summing across groups. A standard full-K V-only projection and one final scale cannot generally reproduce B. Finite-precision partials, accumulation and device costs remain untested.

## Verification and private fixture

[Witness](../probes/iq_factor_pack/witness.py) used one [T054 loader](../probes/ista_qb2/run.py#L35-L73) read-only `pread` of 6,912,000 B at 459,276,288 in T050 L0 E0, type 19, SHA-256 `f1c58137cd7d577e5941808cc3e6d0180284758fa0ef990138328ab1fd8bb6b9`. No other pack reads. Per role: 11,520 B pages (3,686,400 B) + 1,440 metadata slabs (276,480 B). Private `.scratch/T106/` directory mode 0700; six payloads and [manifest](../.scratch/T106/manifest.json) mode 0600. Keep local, out of version control. Manifest includes per-file hashes, FP32 little-endian `[K,N]` hashes, shape, source and nibble histograms. Trusted manifest SHA-256 below.

* Derived independent V with T054's decoder on a copy set to `d=1`, `t=0`, then subtracted 1/8. Checked the grid against the compact literal. Checked **every** V page byte against [T030 pack](../probes/full_expert/oracle.py#L20-L29), every T030 unpacked value against V and six selected tiles per role against [T007 scalar reference](../probes/bfp2_host/run.py#L78-L109). Gate/up/down contained 28/23/9 all-zero face rows. No SDK build or execution. Checked d bits and high nibbles directly from raw bytes, and every reconstructed FP32 weight against unchanged T054 decode.
* 1,024 synthetic blocks exercise every grid index under all 16 header nibbles, signed zero, subnormal, normal, negative and extremal finite scales. Hand-authored face offsets and bit/sign fixtures, all-zero pages and a direct metadata byte walk. 13 negative tests cover invalid ternary values, lengths, shape, nonfinite scales, noncanonical exponents, code 2, payload or nibble corruption and swapped slabs. Structural checks cannot detect every valid substitution: pin the manifest digest and verify both streams before use.

From repo root, no T050 access for either command:

```sh
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 MKL_NUM_THREADS=1
python3 -B probes/iq_factor_pack/witness.py
python3 -B probes/iq_factor_pack/witness.py --verify da6bdf9f05d973edf02990fe9377601b178a82b8d93d12c0d7fa4ae9a43f69fa
```

The original `--real` build requires an absent `.scratch/T106`, writes exclusively and re-verifies the persisted payloads; reuse `--verify` instead. For downstream host use, `factors(pages,meta,k,n,(page_sha,meta_sha))` returns int8 `V[K,N]`, FP32 `D[K/256,N]` and uint8 `T[K/32,N]`; `reconstruct(*factors(...))` yields FP32 `B[K,N]`. No model-quality, device parity or performance claims.
