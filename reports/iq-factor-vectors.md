# T111/A001 — one-owner M8 × K512 × N32 correction vectors

**Both direct and sign-folded paths match every integer-reference K32 partial and FP32 prefix exactly on CPU.** All 23 injected faults change final BF16 words (109–256 of 256 lanes). The real [T106](iq-factor-pack.md) fixture independently confirms [T109's sign fold](iq-factor-alt.md) preserves all **35,389,440** decoded FP32 weights bitwise. No device, SDK execution or model reread. This is a diagnostic for a prospective kernel, not evidence of hardware precision, scheduling or speed.

## Reproduce and pin

From lab root, `python3 -IB probes/iq_factor_vectors/vectors.py --real` (one BLAS thread) creates or checks `.scratch/T111/verified/`. [Generator](../probes/iq_factor_vectors/vectors.py) and [manifest](../probes/iq_factor_vectors/manifest.json), SHA-256 of manifest `1a3098f5d4f5086edfe15161fb9931c83aa905fb5f6e89720a1677061067ee4a`. Compare that digest and all file lengths/hashes before use. Repeated run matched. Without `--real`, writes identical synthetic vectors to `.scratch/T111/synthetic/` with no real-fixture section in its manifest.

`--real` pins the [T106 packing helper](../probes/iq_factor_pack/pack.py) and reads only `.scratch/T106/manifest.json` (SHA-256 `da6bdf9f05d973edf02990fe9377601b178a82b8d93d12c0d7fa4ae9a43f69fa`) and its six digest-checked factor streams for weights. All folded ternary pages were packed then unpacked; FP32 `C*(unpacked + 1/8)` matched T106 reconstruction and saved FP32 `[K,N]` hashes for gate/up/down. Real signed C tables had 184,042 / 184,225 / 184,210 negative entries respectively. Only hashes and counts retained, no new real model bytes. This checks weights, not real projection accumulation.

## Exact contract

There are 16 consecutive K32 groups `g`, split into two K256 slabs `b=g//8`. All eight rows active. Per output column, `t` is the metadata nibble, `s=-1 if t&8 else 1`, `a=2*(t&7)+1`, `d=D/2048` is an exact binary16 scale. `R=sum_k X`, `P=dot(X,V)` within each group. Inputs X and V are integers in {-1,0,1}; V is synthetic at the factor level, not claimed to comprise legal IQ codebook octets.

* Direct contribution: `d*a*(P+s*R/8)`. Folded: store `Q=s*V`, signed FP32 `C=d*a*s`, and evaluate `C*(dot(X,Q)+R/8)`. Broadcast the shared R/8 by row and C by column. Do **not** apply s again to the folded offset.
* Reset the temporary dot **every** K32. Start the output accumulator at zero once, preserve it through group 7→8, switch scale slabs there, and accumulate all 16 corrected terms before BF16 conversion. Inspect each prefix, not only the last tile. No modulo-eight reuse of C or R.
* Integer numerator per term = `D*a*(8*P+s*R)`, denominator `16384`. With D≤239, every absolute sum ≤`16*239*15*9*32 = 16,519,680 < 2^24`. FP32 ordinary products and sums here are exact dyadic values. Checked group arithmetic and final dense ungrouped int64 dot, then direct and folded FP32 from decoded pages. BF16 output is software round-to-nearest-even, cross-checked by two bit formulas; six exact halfway cases. Hardware pack policy, reduced coefficient precision and math fidelity must be checked separately.

## Files in `.scratch/T111/verified/`

Little endian, no headers. M8 tiles store two contiguous 8×16 row-major faces (left then right); scalar index `128*(column//16)+16*row+column%16` per tile. No padding implied beyond the listed bytes. Check NoC alignment before using a 32 B subrange as an independent transfer.

|File|Format and order|
|---|---|
|`x.bf16`|16 × 512 B M8 activation tiles, ascending g|
|`direct.bfp2`, `folded.bfp2`|Each 16 × 320 B standard BFP2_B 32×32 pages, V or Q respectively, T106 face order|
|`direct.meta`|2 × 192 B T106 slabs: 32 half d then 8 × 16 bytes t, even columns low|
|`c.f32`, `r8.f32`|Row-major `[16,32]` signed coefficients, `[16,8]` shared R/8; 128 B and 32 B per group respectively|
|`r.i32`, `p.i32`, `folded_p.i32`|Integer R `[16,8]`, P and sP `[16,8,32]`, **logical row-major**, not tiled|
|`corr8.i32`, `term16384.i32`, `acc16384.i32`|Logical `[16,8,32]`: `8*P+s*R`, term numerator, inclusive prefix numerator|
|`prefix.f32`, `expected.f32`, `expected.bf16`|16 × 1,024 B M8 FP32 prefixes, final M8 FP32 tile, final M8 BF16 tile (512 B)|

## Diagnostic features

Every group contains all 16 sign/odd nibbles and every column changes d at the slab crossing. Rows 0/1 isolate constant versus zero-sum input, row 2 probes lanes 0/15/16/31, rows 3/4 isolate slabs, rows 5/6 mix signs, row 7 is active only at groups 0 and 8. Column 31 has V identically zero: output is correction only. Row 7 columns 0/1 both have prefix numerator 103,275 at group 7; final numerators are **0 and 918** (exact versus near cancellation). Specifically `135*5 = 225*3`, but `135*5 != 223*3`.

Selected fault counts (changed final BF16 lanes): never reset temporary 247, stale temporary only at slab crossing 151, clear accumulator at crossing 222, omit offset 222, sign offset twice 214, repeat first slab row sums 128, switch d one group early/late 163/192, swap B pages 7 and 8 237, incorrect X face layout 256, BF16-rounded C 109, BF16-rounded running accumulator 129. [Full fault list](../probes/iq_factor_vectors/manifest.json). These checks show sensitivity to the specified mistakes, not coverage of every possible error.
