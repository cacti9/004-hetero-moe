# T294 — One-credit CPU sidecar under mixed ExpertPool work

**Handoff passes the CPU screen; no TT speedup measured.** With a second process returning compact synthetic rows after 400 µs of work, matching results were visible at CPU join on 94.01% and 96.68% of weighted observations. Charging both late waits and the final copy raised weighted mean batch time 1.05% / 2.25%. Both passed the preregistered ≥80% visibility and ≤1.05 C/A ratio-of-means gates. Small batches still pay a large tail. This is a reason to test the next dependency, not to replace an expert.

## What was actually timed

[T287](ista-one-shapes.md) 512 fixed synthetic shape cases from two histories, 128 per file stratum; [T293](ista-pool-mixed-device.md) CPU split stock archives, 15 workers plus caller CPU 0–15. Fork one CPU-only child **before** pool construction, fixed CPU 31 (SMT sibling of 15), Linux shared anonymous memory, one generation-checked lock-free release/acquire slot. Never fork a live accelerator runtime. ABCCBA, 16 warmups and 512 measurements each pass. A child sleeps in 1 ms checks, B polls without work, C polls and consumes exactly one request per visit. Distinct synthetic FP32 rows prepared before clock, not actual model data. Start clock before C's contiguous input copy (20,480 B × selected rows) and post, then run the remaining RAM batch. Child negates all input into private storage, spins **at least** 400 µs, copies to shared reply and publishes done. Immediately after CPU finish check matching completion once (primary), **then** wait for a late result and copy all rows into a private contiguous buffer before stopping the clock. Full validation outside the clock. A/B same CPU work without transfer. No GPU queue, disk work, actual routing, BF16 pack, TT, pinned pages or device synchronization. No overlap across visits. The extra spin includes no bandwidth load from an accelerator.

For each shape average both observations by arm (visibility counts both checks), then weight stratum empirical distributions by their T285 population sizes within each history. Paired differences in µs. The primary cost threshold uses ratio of weighted means, **not** mean of per-shape ratios. No modelling of how often the selected bank job would really be available.

|History / other file work|Visible|A mean|C mean|B/A|C/A|C−A p50 / p95 / p99|Median paired C/A change|
|---|---:|---:|---:|---:|---:|---:|---:|
|099 yes|93.75%|1114.3|1124.0|0.9971|1.0087|11.9 / 85.2 / 191.1|+1.17%|
|099 no|94.53%|928.9|942.8|1.0031|1.0149|15.2 / 83.7 / 161.2|+1.86%|
|099 combined|94.01%|1052.7|1063.7|0.9989|1.0105|12.8 / 85.2 / 191.1|+1.39%|
|073 yes|97.66%|1284.1|1312.5|1.0146|1.0222|17.9 / 113.5 / 187.7|+1.50%|
|073 no|94.53%|1004.2|1027.6|1.0238|1.0233|18.3 / 79.0 / 185.9|+1.75%|
|073 combined|96.68%|1197.0|1223.9|1.0170|1.0225|18.3 / 106.9 / 187.7|+1.68%|

Unweighted C: 974/1,024 visible, 902 width-one. Median / p95 µs: copy+post 1.38/2.45; pre-post stamp→child acquire stamp 0.33/0.51 (overlaps post); child work to pre-done 407.12/415.89; retire incl late drain 0.91/3.80, but **182.59 µs p99**. Weighted C−B means 12.27 / 6.52 µs; B−A means −1.19 / 20.36 µs. T073 in particular shows polling itself can matter. C repeat difference p5–95 spans −67 to +88 / −102 to +82 µs. Single process tree, order, OS scheduling and heat confounds. No inference of tiny causal overhead from a signed difference. The held shape sample omits empty RAM batches. No live deadlines, savings, numerical equivalence, reliability or general quality established.

## Checks and commands

[Timer](../probes/ista_pool_ipc/timer.cpp), [slot](../probes/ista_pool_ipc/echo.hpp). From lab root with private `.scratch/T294/smoke` directory, `umask 077`, `TMPDIR=$PWD/.scratch/T294`, systemd user scope 2 GiB / swap 0, nice 10, core 0, 60 s for build/smoke:

```
c++ -std=c++20 -O2 -Wall -Wextra -I.scratch/T003/basalt/include -I.scratch/T041/build/generated probes/ista_pool_ipc/timer.cpp -Wl,--start-group .scratch/T041/build/lib{kernels_cpu,ggml_quants,platform}.a -Wl,--end-group -pthread -ldl -o .scratch/T294/timer
taskset -c 0-15 .scratch/T294/timer --test .scratch/T294/smoke
```

Smoke: 36 records; widths 1–8 unit exercise, duplicate credit/retirement, stale reply, invalid width/generation, child death and injected expired deadline checked. Timed program rejects data, hash, sequence, clock, guard or shutdown errors. Child death control only kills its own private synthetic child. Not production IPC or hostile-input testing. [One-shot launcher](../probes/ista_pool_ipc/measure.sh) `bash -p probes/ista_pool_ipc/measure.sh` build manifest SHA-256 `502f33af14b1d86a347dfe22979c14da2408ad523147b8346eb310879ad638e5`. Exit 0, 6.353 s, 744,124,416 B peak, zero swap/pressure events; k10temp temp1 56.75→87.25°C. [Verifier](../probes/ista_pool_ipc/analyze.py) `python3 -IBS probes/ista_pool_ipc/analyze.py` checks 3,168 records against fixtures, output consistency, timing, and raw manifest `eb32b20c288fef9e2d2ca5f6b86c30063420727e08f4c03375fffdcb150c7b0e`. [Details](../.scratch/T294/summary.txt).
