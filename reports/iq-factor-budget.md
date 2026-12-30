# T110 · M09 factorized IQ1_S contract and go/no-go screen

`python3 -IBS scripts/iq_factor_budget.py` → `.scratch/T110/budget.json`. Offline sizing and historical service screens only. No factorized latency or RAM release measured.

## Shared representation

For each output column n and group g of 32 reduction lanes, use the [T093](iq-native.md) codebook values `v ∈ {−1,0,1}`. Let `d` be the original binary16 scale for that column and 256-lane K block, `u=(h>>12)&7`, `sign=−1 if h&0x8000 else +1`. Then

```
S[m,g] = sum_k X[m,k]                         # 32 lanes, shared across n
P[m,n,g] = sum_k X[m,k] * v[k,n]             # native BFP2_B ternary product
Y[m,n] = sum_g (P[m,n,g] + sign[g,n]*S[m,g]/8) * d[g//8,n]*(2*u[g,n]+1)
```

Gate, up and down each have their own metadata. `d` is shared across eight groups, **not** across columns. A single scale after the whole reduction is invalid. Gate/up may reuse S; down requires new sums after the activation. The identity is exact in real arithmetic, not a promise of stock IQ dot parity. Compare decoded FP32 and BF16 boundary controls and the [T096 native owner replay](ista-capture-device.md) separately. The earlier lossy BFP2_B results are NOT a test of this representation.

T106 common format: `B[K,N]` in 32×32 pages `k_tile*Nt+n_tile`, native packed values exactly ±1 and 0, face order preserved. Separate sidecar `slab=(k_tile//8)*Nt+n_tile` contains 32 little-endian binary16 d values (64 B), then eight 16 B rows of high nibbles `h>>12`, even columns low. A slab covers 8,192 weights. The 320-byte pages already include exponent bytes. Store the 192-byte sidecar once per eight tiles, not one padded 24-byte read per tile. All three projections have 11,520 tiles each; 4,320 slabs/expert total. Verify both K=5120 and K=2304 and at least one case with distinct signs and scales across n and successive groups.

## Footprint

[Same 32,207,408,128 B/card allowance as T101](ista-precision-capacity.md). Round each slab to 64 B. No extra allowance for allocator granularity or new workspace beyond prior reserves. Requested bytes assume the T086 M8 pattern, one metadata read, no scratch spills, activation sums produced locally. Not physical bus or USB traffic.

|Storage|bpw|MiB/expert|Experts/card|Logical bytes/expert invocation|
|---|---:|---:|---:|---:|
|Original IQ1_S (not executable directly)|1.5625|6.592|4,659|24,872,960|
|Ternary codes + sidecar, synthesize exponent plane locally (untested)|2.1875|9.229|3,328|27,637,760|
|T106 native pages + sidecar|2.6875|11.338|2,709|29,849,600|
|Native pages + FP32 scale and packed sign bits|3.5625|15.029|2,043|33,720,320|
|Native pages + FP32 scale and FP32 scaled offset|4.5|18.984|1,617|37,867,520|
|T105 BFP8_B|8.5|35.859|856|55,562,240|

T106 saves 68.4% of T105 resident weight bytes, but only 46.3% of modeled total requests before extra correction traffic. It still takes 1.72× original IQ1_S storage. A codes-only variant must prove correct handling of zero blocks, unpack, initialization and CB reuse; it is not T106. FP32 metadata is an easier initial arithmetic experiment before committing to a packed decoder.

## Time gate

[T086](expert-m8-device.md) vs [T105](expert-bfp8-device.md): 191.331 vs 309.423 µs resident r1; [T091](expert-staged-device.md) vs T105: 271.583 vs 390.623 µs staged. Different weights; use as budgeting references only. With gate/up 160 K32 steps each and two serial down waves of 72, the critical worker path has 464 steps, not 34,560. At 800 MHz the r1 resident gap is **~204 incremental wall-clock cycles/step** for all added synchronization, decoding, correction, sums and spills combined to match T105. This is an average target, not an instruction or throughput limit. Extra fixed overhead reduces it; overlap may hide work. Compare resident and staged independently; do not claim fast execution from storage alone.

## Capacity is not the operating point

Only 16 of 40 layers use IQ1_S throughout. Keep the [T103](ista-exclusive.md) 31 main experts, put the k least frequent IDs per eligible layer on TT using request one, keep 353−k RAM homes and no file homes there. Other layers unchanged. Card split 9/7 eligible layers; k≤301 fits nominally, k=338 needs 8/8 reassignment. Strict T099 and T073 validation; each evaluated on its own second request. Illustrative serial service 350 µs/group (not a prediction); fit = fraction of TT-active layer visits where serialized group time fits original `lookup_end → file_done`. No credit for changed execution elsewhere. Padded span differences assume per-layer allocator, one spare, no regrowth, no fallback copies; stock exclusion alone frees zero.

|k|Potential GiB T099/T073|Median historical budget µs/group T099/T073|Fits at 350 µs T099/T073|
|---:|---:|---:|---:|
|151|2.03 / 2.16|934 / 757|90.3% / 85.2%|
|180|5.03 / 5.16|752 / 586|85.9% / 75.9%|
|200|7.09 / 7.22|642 / 488|80.9% / 68.1%|
|227|9.88 / 10.00|492 / 370|68.9% / 53.8%|
|285|15.84 / 15.97|255 / 198|32.7% / 24.9%|
|301|17.50 / 17.62|206 / 166|24.6% / 18.6%|
|338|21.31 / 21.44|129 / 105|11.9% / 8.4%|

At 285 even charging T091's uncorrected r1 median only fits 45.3% / 34.1% of active visits. Factorization alone is not a credible guarantee of 15+ GiB relief without a slowdown; multi-expert execution, skew or a different schedule deserves separate measurement. Start at 180–200 for serial evaluation. No decode, quality or simultaneous dual-card claim.

## Next gates

1. T106 bit-exact decoded weights; T107 alignment and sensitivity to intermediate rounding; T108 source-backed register/sync path; T109 alternatives. Do not discard the correction, or conflate code equality with inference parity.
2. Only after review, test a one-core, two-or-more K-group known-answer probe exercising distinct column signs/scales and prior partial sums. Then test the group-of-eight transition between two `d` blocks, full reductions and matched timing. Preserve one-shot hardware guards.
3. Use measured cost to rerun placement before any integration. Keep BFP8_B as a measured fallback. A slower path can still be evaluated for a specific RAM objective, but is not a throughput win.
