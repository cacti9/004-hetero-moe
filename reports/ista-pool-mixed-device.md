# T293 — Can the CPU pool cover a 400 µs delay?

**Yes in this synthetic split test.** The remaining RAM batch lasted ≥400 µs in 94.01% / 96.68% of weighted shapes, above the predeclared 80% screen on both histories. Inserting that delay between CPU start and finish cost a median 2.04 / 2.54 µs at the join. This supports testing one independent service, **not** a 2 µs TT dispatch cost. No P150a, GPU, disk read, engine or IPC was active in the test. The real caller already has GPU work to queue. Do not block it for TT.

## Experiment

[Shapes](ista-one-shapes.md), [split path](ista-one-job-path.md), [timer](ista-pool-mixed.md). A: `start_split_multi_native` then immediate `finish_split_multi_native`. B: same, except caller spins reading the clock for ≥400 µs before finish. 15 CPU workers plus caller, IQ1_S 5120→2304→5120, synthetic prequantized activations reused within a width, 96 rotating weight blobs. No file or card jobs executed, just the RAM batch left beside a hypothetical [T285](ista-one-job.md) tail admission. 16 warmups then 512 shapes per pass, blocked ABBA in one process. Average both A observations per shape and both B observations, then compute B−A, **not** difference of medians. Each history has 128 sole-file and 128 other-file observations, weighted by their original stratum populations. Quantiles use first cumulative weight at threshold. Results in µs, p5 / p50 / p95 for differences. All negative deltas retained.

|History / file status after admission|A ≥400|A median|B median|B−A p5 / p50 / p95|Mean B−A|B−A <100|
|---|---:|---:|---:|---:|---:|---:|
|099 other files|93.75%|1019.93|1012.94|−53.48 / 1.85 / 74.82|14.04|96.88%|
|099 cleared|94.53%|870.33|855.91|−38.55 / 2.33 / 51.52|−6.13|98.44%|
|099 combined|94.01%|987.50|982.86|−48.28 / 2.04 / 71.35|7.33|97.39%|
|073 other files|97.66%|1226.60|1226.24|−52.93 / 1.20 / 65.94|1.10|99.22%|
|073 cleared|94.53%|986.58|987.36|−62.89 / 3.04 / 70.84|6.13|96.88%|
|073 combined|96.68%|1142.99|1143.64|−52.93 / 2.54 / 68.09|2.67|98.49%|

All 1,024 measured B delays 400.023–401.264 µs. Excluding `start` from A leaves threshold shares unchanged. Repeat A3−A0 p5/median/p95 −84.91/−3.78/62.52 and −84.56/−7.68/72.24; B2−B1 −70.59/−2.03/72.81 and −67.26/−4.89/60.09. Repeat drift exceeds median differences. 45.05% / 47.22% of paired deltas negative; don't infer that waiting helps. Not IID trials, and not a tail guarantee. The 13 unsampled empty-RAM cases would have no such overlap. The 400 µs is a proxy near [T105](expert-bfp8-device.md) staged medians, **not** the sum of GPU work and card service, nor an independent worker competing for memory. Next measure real handoff costs and verify demand under dynamic admission before any physical shadow. No substitution, correctness or adoption claim.

## Reproduction

`bash -p probes/ista_pool_mixed/measure.sh` once, reusing [T288 binary](../probes/ista_pool_mixed/timer.cpp) without rebuilding. [Wrapper](../probes/ista_pool_mixed/measure.sh) pins binary, source, archives, T281 reference check, T287 fixture and totals, enforces row cap not enforced by timer parser alone. Build manifest SHA-256 `e5517a88e62f2aded2bd8092fea52aa0a17a4f7c7552952d3c949460508bb578`. Ryzen 9 9950X, CPU 0–15, one caller 0–15, seven task masks 0–7 and eight 8–15. Systemd exit 0 in 4.871 s, 743,026,688 B peak, zero swap or memory pressure events; 2 GiB cap, 180 s, nice 10. Desktop not isolated. k10temp temp1 snapshots 59.625→85.625°C. CPU timing run serialized. `python3 -IBS probes/ista_pool_mixed/analyze.py` verifies raw manifest `992fb328d981617a202f78acbf5f3c890411a543443532a962c7f4a85fc95b9c`, shape order, offsets, all 2,112 rows and output hashes across passes. [Full summaries](../.scratch/T293/summary.txt). Consistency is not a scalar accuracy check of these synthetic outputs.
