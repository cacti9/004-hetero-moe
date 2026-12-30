# T142/A001 B01 — direct E2M1 → optimized BFP4_B

**Use normal `[K,N]` MSE packing as the no-kernel-change candidate.** At RMS 1 it reduces full-expert relative L2 from 16.74% to 11.94%, with no extra coefficients. If transpose-B and output scaling prove practical, `[N,K]` MSE plus one gain per projection reaches 10.23%. Merely transposing the stock encoding makes it worse. No variant here meets a 10% error ceiling across all three tests. For exact numeric weight preservation on this expert, see [T139 BFP8_B](fp4-expand.md).

## Test

[CPU probe](../probes/fp4_opt/run.py), one [T133](iq-source-fixture.md) official L0 E0 expert. **F** is decoded E2M1 with unsigned E8M0 per 32 K, not pre-quantization weights. Only the six pinned payloads: verified SHA-256, sizes, scales 119–123 and every decoded value against an independent bit-field decoder on even/odd K. No IQ intermediates. PCG64 seed 54001, 32 independent Gaussian rows normalized to each RMS, same input hash as [T138](fp4-direct.md). No activation fitting. Unit route, FP32 CPU matmuls, `SiLU(min(gate,10)) × clip(up,−10,10)` then down. Each candidate uses one matmul per projection; one full down product instead of T138's four summed partials. No activation rounding. KN-stock weight and expert errors reproduce T138 to its displayed precision.

Relative L2 (%) vs F, pooling each matrix or flattening each set of full outputs. Last column is full-output cosine at RMS 1. All three projections replaced together.

|physical / encoder|gate W|up W|down W|RMS .25|1|4|cosine|
|---|---:|---:|---:|---:|---:|---:|---:|
|KN stock|10.636|10.578|10.400|16.574|16.740|17.167|.987295|
|KN MSE|7.430|7.410|7.255|11.784|11.935|11.949|.993458|
|KN MSE + gain|7.213|7.195|7.055|11.044|11.178|11.637|.993846|
|NK stock|11.156|11.111|10.930|17.221|17.504|17.937|.985757|
|NK MSE|6.809|6.806|6.682|11.046|11.214|11.173|.994546|
|NK MSE + gain|6.562|6.562|6.452|10.120|10.226|10.610|.994865|

RMS-1 isolated projection output errors gate/up/down (down uses **F hidden**): KN stock 10.618/10.555/10.638%, KN MSE 7.399/7.405/7.345%, NK MSE + gain 6.549/6.527/6.446%. [Aggregate JSON](../.scratch/T142/results.json) has all projection, hidden and full metrics, page hashes, gains and exponent ranges.

## Representation and optimization

* Gate/up logical `[K,N]=[5120,2304]`, down `[2304,5120]`. Page `kt*Nt+nt`, 32×32 four 16×16 faces TL/TR/BL/BR. KN groups 16 adjacent N; NK transposes **within each tile**, grouping 16 K under the same original scale. Each page has 64 face-row bytes `E+127`, then 512 bytes of low-first signed-magnitude nibbles `sign:1, q:3`; numeric `±q·2^(E−2)`, canonical zero. [4.5 bpw](formats.md): 11,520 × 576 = 6,635,520 B per matrix, **19,906,560 B** per expert (+1,105,920 vs F). No padding or runtime buffers included. All pages independently decoded with explicit face scatter, exponent and negative-zero checks, and exact comparison to encoder values. Observed unbiased E −7…−2. No vendor packer or hardware execution.
* Stock emulation: peak power `P=2^floor(log2(max abs))`, step `P/4`, nearest-even clipped magnitude 0…7. Source dyadics align exactly here. MSE chooses the best shared exponent per face row by squared error with nearest-even clipped codes. Gain mode jointly re-encodes for each positive BF16 `g=j/128`, j=128…255, selecting minimum total weight SSE per projection. Powers of two fold into E. All six fitted gains were **1.015625**, stored independently: +6 B nominal and 9,728 scalar multiplies per row after matmuls, before clamps or routing; possible extra SFPU passes, synchronization and rounding not priced. No inner-loop correction.
* For a fixed g, evaluate effective steps `gP × {1/16,1/8,1/4,1/2}`; ties prefer smaller steps. Larger steps are subsets over the relevant range. In units of gP the peak `p` lies in `[.5,2)`. Steps ≤1/32 incur absolute peak error ≥`p−7/32`. For `p≤.875`, step 1/8 has group L2 ≤.25. Above .875, step 1/4 has L2 ≤.5 because E2M1 peaks normalize to 1 or 1.5 before dividing by g, so p≤1.5 and no clipping is needed. Thus smaller steps cannot improve SSE. Search merges identical sorted absolute rows normalized by P, weighting by summed P²; recompute global SSE on original groups. Independently checked 64 evenly spaced groups per matrix/orientation and selected MSE mode over E=−124…127 and all eight magnitudes.

NK assumes correct transpose during native unpack, including face/exponent placement and M8 support; [T139](fp4-expand.md) discusses the unverified mapping. A conventional repack after transpose may change exponent groups. Results do not establish native accumulation fidelity, device speed, model quality, other experts or production activation behavior.

Reproduce from root: `mkdir -p .scratch/T142; (ulimit -c 0; ulimit -v 3000000; python3 -B probes/fp4_opt/run.py > .scratch/T142/results.json)`. Nice +10, single BLAS thread, NumPy 2.5.5, peak 766,056 KiB. Aggregate SHA-256 `7cf902dc882f0b8919b1cff8a2fa57046fe86095f824e02c710a994e348adc4f` (RSS may vary); repeated metrics and page hashes identical. No raw arrays retained.
