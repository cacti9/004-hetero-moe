# Phase 16 · Two-drive native MXFP4 reads

**Closed: retain T416.** The 8K pair gave faster first tokens but **21.2% slower warm decode and 5.4% longer sessions**. At the operator’s direction the 262K timing run was stopped, no stripe was deployed, and the unused copy was removed.

**Control:** active T416 `mxfp4-dual`, native ranks 55–129 on T400, per Control Tower decision `4ab9aa06`. Do not promote the slower T418 placement. No change to `hybrid2`, IQ1_M, the original pack, or either card bank.

## T424 — file checks

[Builder](../probes/bh_p150/stripe16.py) validated T410 part 01, its 40-layer type-39 layout and stamps. In increasing layer and expert ID order it copied only odd IDs, not hot-profile ranks, to `v1/mxfp4-stripe/odd-experts.bin` on ResourceVol. For layer `l` and expert `e`, read even IDs at `14,680,064 + (384*l + e)*18,800,640` in the original file, odd at `(192*l + e//2)*18,800,640` in the stripe. Each record is 4 KiB aligned. 7,680 records, 144,388,915,200 bytes (134.47 GiB). Full odd-source stream and independent full direct readback SHA-256 `970d768083d2f192c039bc8bc0821ffd996ceec1ffe98cddad0d46dbbf8cb17f`. Additional 320 byte comparisons, eight per layer. Private receipt `.scratch/T424/receipt.json` SHA-256 `d7c168344aeb79e1528e33bc9112cd173605f8e263616b65d35f6896ea9c0430`. Peak NVMe sensors 58.85/64.85°C, minimum observed free 278/233 GiB (home/ResourceVol), no AER errors.

The two Solidigm drives do **not** perform symmetrically. Both report 16.0 GT/s PCIe on distinct root ports. `current_link_width` / `max_link_width` read **×4 / ×4** at `02:00.0` (home) and **×2 / ×4** at `79:00.0` (ResourceVol). The second link's negotiated width is consistent with the observed ceiling; no attempt was made to change it or diagnose its cause. Four concurrent `O_DIRECT` pread lanes per file, 512 permuted records per drive (9.626 GB):

| Test | Home GB/s | ResourceVol GB/s | Total bytes / makespan GB/s |
|---|---:|---:|---:|
| Part 01 alone | 7.36 | — | 7.36 |
| T400 alone | — | 3.73 | 3.73 |
| Part 01 + T400 | 7.25 | 3.76 | 7.51 |
| Part 01 + new stripe | 7.32 | 3.74 | 7.48 |

Per-drive rates use separate completion times. Adding those rates would overstate throughput for equal work. Equal record counts in storage do not imply equal route frequencies or balanced latency per batch. This test measures file I/O, not raw block devices.

## T425–426 — private implementation

[Build](../probes/bh_p150/build16.py) reproduced the exact control ELF first. The private [routing code](../probes/bh_p150/stripe16.hpp) handles asynchronous `FileReads` (io_uring or worker pread), synchronous FFN prompt reads and read-ahead. Only cold expert reads move; model loading and initial tier seeding stay unchanged. Async pieces split on expert boundaries and retain completion tags. Bit 63 is a private odd-FD flag, removed before POSIX submission. Short/failed direct reads cannot silently fall back to the original pack. Synchronous prompt reads stage unaligned destinations. Opt-in requires a fixed path, matching original file and validated stripe. [CPU integration test](../probes/bh_p150/check16.cpp) linked the actual patched archives; even/odd end records and both cross-record directions, aligned and unaligned buffers, matched the original on all 40 layers on both paths. A separate FileReads test also passed. Candidate SHA-256 `7484c31db4c9deae7bcb0c3081497165d8465ce6aa989a11913c2de7b9422fe7`.

### Live audit

`python3 -IB probes/bh_p150/matched16.py audit replay` verified `.scratch/T426/audit/complete.json` (`56350b8727621cd2942a656f84f855eb349663c79ba8a546f41b6f988f63a8b9`). Seven streams at 262,144 configured context (longest prompt 16,000 tokens); 0 permanent / 16 GPU copies / 82 RAM homes. 80 boundary images, 4,800 NOC words, **100 exact sampled checks** covering 416,310 masks and 1,950,720 floats. L33 split 2,048+240, L8/L16 tiled, zero conflicts or drops, 640/640 initial GPU occupancy. Both devices parked; 69.26 GiB peak cgroup, 15.10 GiB minimum live host available, 69.76/68.35°C peaks. The first offline parser expected PASS at EOF; the supervisor also printed a final authorization check. Replayed the unchanged trace with its whole-file SHA pinned, all three authorization lines validated, PASS immediately before that last line. Subsequent runs keep the additional postflight authorization outside the inner trace.

Async dispatch counted 120.47/124.37 GB (home/ResourceVol) and prompt reads 283.80/279.10 GB. Kernel block counters over ready→last recorded 2,535/2,514 MB/s respectively. Those counters include **all** host processes, not exclusively the engine; submitted bytes and physical reads are different measures. Exact sampled peer reductions and the separate CPU byte tests do not prove logit identity.

### Completed 8K T389 comparison and early stop

Same forward/reverse workload and placement (4 primary, 16 total GPU, 82 RAM). T416 is historical, not interleaved. Harmonic mean for warm decode, arithmetic means otherwise. Receipt `.scratch/T426/speed/complete.json` SHA-256 `23d54836c9189e4644bbebb2768df799b8cc6eb226e267ba15660df25a4dfdd3`.

| Metric | T416 | T426 stripe |
|---|---:|---:|
| Warm tok/s | 18.97 | 14.96 |
| Short / 2K / 8K TTFT s | 5.40 / 29.04 / 38.39 | 3.92 / 21.75 / 30.14 |
| Startup s | 36.35 | 35.97 |
| Total session s | 449.20 | 473.65 |
| Refills | 72,476.5 | 75,303.5 |
| Warm reads GiB | 877.69 | 907.21 |
| Final PSS GiB | 64.92 | 64.92 |

Physical warm reads averaged 2.20/2.23 and 2.25/2.29 GB/s in the two directions. Peak cgroup 68.66 GiB; minimum available 15.19 GiB; A/B ≤69.38/66.82°C. No swap, OOM, drops or new device faults. Equal split does not exploit the faster drive's larger capacity for concurrent reads. Routing counts differed too, so do not attribute the entire regression to link width.

The operator stop arrived during the first 262K direction. The quality handoff was canceled before any T391 launch. T426 received SIGTERM during F2 after 13 streams; the unfinished response produced the expected stream error. Server exit 0, both cards parked, postflight clean. **No 262K timing result**, no retry, no installation. Under both deployment locks and an exclusive stripe lock, rechecked inode/stamp, file mode, all eight serving modes and sole opener via `fuser` and `lsof`. Removed only the T424 file and its empty directory, reclaiming 134.47 GiB (ResourceVol free 234 → 369 GiB). Receipt `.scratch/T426/retire.json` SHA-256 `1a3e18b9fac79f89eaab8d39d5f0117c8e30f97f4a1f820c948d3283f178bd1d`.
