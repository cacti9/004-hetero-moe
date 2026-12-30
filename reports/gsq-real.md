# T340: GSQ-inspired native-page transfer to real gate/up tiles

**Result.** On these matched, later rows, the fixed-seed T170 hard-page fit reduced pooled BFP2 tile output MSE by 11.59% (10/12 tile wins), but increased BFP4 MSE by 37.25% (5/12 wins). Both strongly improved training error and worsened weight SSE on all 12 tiles. This is a small, retrospective single-trajectory arithmetic experiment, not evidence of independent model quality or a GSQ implementation.

## Design

The executable [probe](../probes/gsq_real/run.py) uses the three T155 keys matched to T097 on-route rows, strict [T156 reader](../probes/fp4_routed/routed.py) and its T152 tensor validation; no fetch, engine, GPU or new source. T097's strict capture decoder validates the complete file. For each key, rows are in strictly increasing capture-window order, all relevant slots must be GPU-routed, and the last three observed rows are test. Earlier rows only are fit: respective train/test counts are 7/3, 5/3, and 4/3. There are three experts, two matrices (w1 gate and w3 up), first N tile and first two K tiles: 12 distinct 32x32 tiles per bit width. Each test evaluates the same rows and tile for both methods. This is a temporal split within each expert, not a new trajectory or independent expert holdout.

The reference is the decoded T155 source tile; loss is squared error in its linear contribution x_tile @ W_tile, not full expert, routed sum, or model output. Native baseline is T170 exhaustive exponent-search groupwise weight-MSE quantization. T170's Gumbel relaxation fits the train Gram matrix, seed 170, 220 steps; its checkpoint is the best *training* hard-page loss, with no test selection. Exponents are limited to the three choices around native; rounding choices are adjacent codes. T170's serializer/deserializer checks legal sign-magnitude codes, exponent ranges, page size and exact hard-page round trip for each checkpoint. The final-step result is a prespecified overfit/checkpoint control. Native weight MSE is another control. This is GSQ-inspired rather than a reproduction of GSQ; see [T170](native-gumbel.md) for the original synthetic protocol.

## Matched pooled output MSE

MSE divides pooled output SSE by all scalar tile outputs (2,048 train; 1,152 later). Tiles share activation rows and are not independent samples. Wins compare each tile's aggregate SSE, strictly; there were no ties.

| Bits | Split | Native | Gumbel best train checkpoint | Final step | Best wins/losses |
|---|---|---:|---:|---:|---:|
| 2 | Train | 0.000587175 | 0.000042157 | 0.000047240 | 12/0 |
| 2 | Later | 0.000595286 | 0.000526309 | 0.000537901 | 10/2 |
| 4 | Train | 0.000013933 | 0.000005096 | 0.000006263 | 12/0 |
| 4 | Later | 0.000014319 | 0.000019653 | 0.000021852 | 5/7 |

Final-step later wins were 9/12 (BFP2) and 3/12 (BFP4). Native versus fitted pooled weight SSE was 1.181625 vs 1.567062 (BFP2), and 0.026993 vs 0.045784 (BFP4); fitted weight SSE lost all 12 tiles at both widths. These negative cases and the large train-to-later degradation are consistent with overfitting, not a universally better quantizer. Aggregate tile SSEs and counts are in [.scratch/T340/results.json](../.scratch/T340/results.json); no raw IDs or payloads are output.

## Limits and reproduction

Run from repository root with existing authorized private fixtures only:

```sh
timeout 350s nice -n 19 bash -c 'ulimit -v 3145728; OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 python probes/gsq_real/run.py'
```

The CPU-only run uses one BLAS thread and a 3 GiB virtual-memory limit. Fewer than ten training rows per expert imply rank-deficient 32-dimensional calibration; test consists of only three later observations per expert. This first-N, first-two-K slice is not representative of the full matrices. The same seed is used for every fit, and no seed sweep or evaluation tuning was done. Selection of these matched keys follows existing T155 design; prior trajectory knowledge makes the split retrospective. No claim about full-precision inference, generation quality, system speed, hardware format compatibility beyond the tested logical page, or generalization is justified.
