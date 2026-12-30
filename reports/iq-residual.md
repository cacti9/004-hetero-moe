# T117/A001 B02 — can low rank repair native BFP2_B?

**Reject as a near-decoded replacement on this fixture.** At rank 16 per matrix, RMS-1 full-expert relative L2 falls from 53.32% to 51.35%; rank 32 gets 49.59% and already costs more weight bytes than the [T106 exact representation](iq-factor-pack.md). Even rank 192, near the all-BFP4_B byte budget, leaves 40.24%. BF16 rounding of correction factors is not the bottleneck. This is an offline test against **decoded IQ1_S**, not against any earlier model or real routed activations.

## What was measured

[Probe](../probes/iq_residual/run.py) pins the private T106 manifest, checks all six payloads and three FP32 reconstruction hashes for L0/E0. Gate/up `[K,N]=[5120,2304]`, down `[2304,5120]`. The base Q is **not** T106's ternary stream: re-encode decoded W via [T054 hot](../probes/ista_qb2/formats.py), one dyadic magnitude per 16 output lanes per K, and unpack. All 12 TP4 strip descriptors including SHA-256 match [T054 results](../probes/ista_qb2/results.json); these are native representable values, not a claim of identical strip and tile byte order. No gain fitting or retraining.

For each residual E=W−Q independently, orient A=E or Eᵀ with 2304 columns. Diagonalize AᵀA in FP64, descending, take top r orthonormal vectors V, and use `(AV)Vᵀ` (transpose back as needed). Round both factors L,R via FP32 to BF16 RNE. The full spectrum gives the optimal rank-r squared Frobenius energy fraction; also measure `1−||E−LR||²/||E||²` directly with rounded factors and FP64 products. Check trace, nonnegative spectrum and agreement to 0.0001 fraction. Weight recovery below pools sums of squares across all three matrices. Native relative Frobenius errors gate/up/down: 29.66/29.44/34.60%; the ideal ranks for half their respective residual energies are 294/291/350.

Only after fitting, draw independent PCG64 seed 117001 Gaussian rows (64 per RMS, normalize each). Evaluate `XQ + (XL)R` in FP32 with BF16 factors widened, correction before clamp/SwiGLU and on the resulting hidden state for down; base down sums four partials then adds global correction. [T054 expert math](../probes/ista_qb2/run.py#L167-L192), limit 10, no activation rounding. Decoded zero-correction path matches T054 exactly on these inputs. Separate control rounds decoded weights once to BF16. Output entries are `100 ||candidate−decoded||₂/||decoded||₂` on each flattened set; cosine at RMS 1.

|rank each|weight B|extra MAC/row|weight SSE removed %|RMS .25|1|4|cosine|
|---:|---:|---:|---:|---:|---:|---:|---:|
|0|11,059,200|0|0|52.88|53.32|53.40|.86889|
|8|11,415,552|178,176|3.39|51.79|52.35|52.48|.87357|
|16|11,771,904|356,352|6.58|50.91|51.35|51.61|.87825|
|18|11,860,992|400,896|7.36|50.70|51.13|51.37|.87925|
|32|12,484,608|712,704|12.52|49.32|49.59|49.97|.88656|
|64|13,910,016|1,425,408|23.00|46.29|46.49|46.98|.90049|
|128|16,760,832|2,850,816|34.99|42.76|42.84|43.31|.91523|
|192|19,611,648|4,276,224|41.93|40.10|40.24|41.00|.92617|
|BF16 W|70,778,880|0|—|.264|.265|.281|.999996|

Rank 16/32 removes 7.25/13.50% of RMS-1 **output SSE**, not that many percentage points of relative L2. Ideal vs rounded pooled **weight** energy recovered: 6.58283 vs 6.58280% and 12.52102 vs 12.52095%. At rank 32 the respective gate/up/down rounded recoveries are 10.98/11.02/15.02%.

## Cost and rejection boundary

* Base 35,389,440 logical MAC/row; six extra thin products total `3r(5120+2304)` MAC plus 9,728 output additions per row. BF16 factors cost 44,544r B/expert, also additional weight reads for one streaming pass. Multiply arithmetic by row count. Lower bounds exclude launches, intermediate traffic, reductions, replication and padding. E.g. three FP32 intermediate vectors need 12r B/row total; full 32-wide tile padding lifts ranks 8–18 to the rank-32 weight and dense arithmetic charge. No latency inference.
* [T106](iq-factor-pack.md) exact storage 11,888,640 B vs raw IQ1_S 6,912,000 B; T106 needs group scaling and offset arithmetic, not ordinary native matmul. Its premium over Q buys only 55 unpadded rank units **total**. Even freely allocating units across roles by sorting all squared singular values (equal unit cost 14,848 B), the best possible recovery is **9.15%** at ranks 0/0/55. At [all-BFP4_B](formats.md) 19,906,560 B, the ceiling is **42.54%** at 172/166/257. These are bounds for fixed Q and dense BF16-sized factors allowing ideal real-valued coefficients, not nonlinear output bounds or measurements of BFP4 error.
* Reject for a ≥10% pooled weight SSE recovery requirement within T106 bytes or ≥50% within BFP4 bytes. None of the tested corrections offers even 10% relative output L2 or lower. Consider only for a modest improvement over native if extra products are cheap and exact grouped arithmetic unavailable. One expert, synthetic inputs; no quality, routing, hardware or transfer conclusion.

## Reproduce offline

From root with existing private T106 and NumPy: `mkdir -p .scratch/T117; (ulimit -v 3900000; python3 -B probes/iq_residual/run.py > .scratch/T117/results.json)`. Script sets nice +10 and one BLAS thread. [Aggregate results](../.scratch/T117/results.json) SHA-256 `ece87f4607a370fdcdcabc4cb1630e51ba1c98c19f99ec3565ed8f4bcd23feb2`, NumPy 2.5.5, peak RSS 669,464 KiB. Repeated weight and activation metrics matched exactly locally; RSS and eigensolver rounding may vary. No weight exports, original model access or device calls.
