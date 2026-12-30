# P150a Phase 1 — bare-metal bh-gsq over USB4 (M13, T368–370)

**GO to real-weight fidelity, not deployment.** Both P150a cards ran verified device-initiated DMA in one process and closed cleanly. One card at T=1 ran six full-width experts in **374.3 µs BFP4** or **231.3 µs BFP2_b**, including the host call. Both clear the 450 µs layer gate and the 100 µs marginal gate. BH-IQ3 is too slow here. This is synthetic silicon performance, not Basalt throughput or answer quality.

## Reproduce from the lab root

```sh
set -e
bash probes/bh_p150/build.sh
python3 probes/bh_p150/run.py solo
python3 probes/bh_p150/run.py dual
for f in 7 15 33 32; do python3 probes/bh_p150/run.py decode "$f"; done
for f in 7 15 33 32; do python3 probes/bh_p150/run.py prefill "$f"; done
```

[Build](../probes/bh_p150/build.sh), [archive delta](../probes/bh_p150/p150.patch), [launcher](../probes/bh_p150/run.py), [driver](../probes/bh_p150/main.cpp). Local `.scratch/qb2/bh-gsq-tp4-m9.tar.gz` SHA-256 `7dd8e720f2d97f17ebcf6f58af33d384414b38f78f5f142b150777a3861a809a`; only the three patched files differ. SFPI 7.96.0 GCC 15.1.0, archive flags, static stack/FP/scratch checks passed. Volatile BRISC binary `e3f8cdd5c1c7809e1a2498f3d0c919abc28b451f1ef8bbc2a70fc3d31af1d556`; no flash, driver change, TT-Metal or UMD. KMD 2.12.0 exclusive opens, per-fd max clock request, park Tensix workers before unmapping. 4 GiB cgroup, no service swap, cores disabled, 120 s timeout. Devices idle before/after, advancing heartbeats, zero endpoint AER/thermal trips, no matching kernel errors including Xid, ASR active, 4060 Ti untouched. Peak sampled 63.735 °C; maximum recorded in-process cgroup peak 152,104,960 B across reported runs.

## Transport and lifecycle

`49:00.0` (0) and `19:00.0` (1), firmware bundle 19.17.1.0, Gen4 ×4 endpoints sharing ASM4242 Gen4 ×2 upstream. Both discovered **120/120** usable/selected workers (`harvested=0x781`, `rows_off=0x3`), 120 NCRISCs reporting up, two multicast rectangles, dual NoC. Both sampled **800 → 1350 → 800 MHz** (not proof of sustained clock). One 1 MiB KMD NoC DMA mapping per card, no MMIO payload fallback. Dual process exit 0, 131.6 MiB service peak. Does not fix the old TT-Metal teardown crash; bypasses that library.

Echo p50/p95 µs, 10 warm + 200 timed per size, equal payload each way, including host copies, MMIO trigger and DMA completion; bytes checked after timing. Dual = concurrent sweeps released together, not synchronized per packet.

| Per direction | Solo 0 | Dual 0 | Dual 1 |
|---|---:|---:|---:|
| 64 B | 5.16/5.19 | 5.16/5.25 | 5.18/5.50 |
| 10 KiB | 11.53/11.59 | 11.56/11.65 | 11.55/11.68 |
| 40 KiB | 30.56/30.91 | 32.32/43.22 | 32.34/43.18 |
| 60 KiB | 43.41/44.14 | 67.03/73.89 | 66.68/69.72 |
| 128 KiB | 86.39/87.18 | 147.10/148.99 | 147.03/148.03 |

128 KiB effective combined payload (2× bytes/RTT): 3.03 GB/s solo vs 1.78 GB/s per card concurrent. Prefer one card per layer, not both on every layer.

## Fused decode, card 0

[Probe](../probes/bh_p150/decode.cpp): `BH_CMD_MOE_LAYER`, resident 5120→2304→5120, BF16 X/Y, **all T tokens hit all E slots**. Same deterministic gate/up values, distinct rotated down strips, different route weights. Validation then five warm + 100 timed host calls per cell. p50/p95 µs; marginal = (p50 E6 − p50 E1)/5, not a standalone expert cost. Excludes packing/upload. Quantized CPU proxy vs silicon across all output coordinates on validation call: relative L2 0.90–0.99%, below 5% cutoff. Does **not** measure error against original weights.

| Format | T | E1 | E2 | E4 | E6 | Marginal µs |
|---|---:|---:|---:|---:|---:|---:|
| BFP4 | 1 | 84.0/86.6 | 142.1/145.0 | 258.7/261.9 | 374.3/380.1 | 58.1 |
| | 4 | 131.4/132.6 | 213.7/217.4 | 359.7/364.3 | 510.9/516.7 | 75.9 |
| | 6 | 164.5/165.9 | 248.8/252.7 | 428.0/429.8 | 591.0/594.6 | 85.3 |
| BFP2_b | 1 | 60.3/61.4 | 94.9/96.0 | 163.5/165.2 | 231.3/234.4 | 34.2 |
| | 4 | 113.2/113.8 | 164.9/166.5 | 269.3/270.2 | 377.8/379.5 | 52.9 |
| | 6 | 154.2/155.0 | 213.1/214.2 | 354.9/356.2 | 481.5/483.0 | 65.5 |
| BH-TQ1_75 | 1 | 128.4/130.1 | 226.5/228.4 | 423.7/427.1 | 618.4/621.2 | 98.0 |
| | 4 | 183.3/184.5 | 301.4/302.8 | 541.1/542.4 | 789.7/801.2 | 121.3 |
| | 6 | 213.0/214.5 | 346.2/358.1 | 626.5/629.0 | 896.3/898.2 | 136.7 |
| BH-IQ3 | 1 | 1123.6/1128.1 | 2209.8/2213.1 | 4379.2/4384.0 | 6543.6/6552.5 | 1084.0 |
| | 4 | 1189.0/1198.2 | 2291.0/2293.7 | 4513.1/4515.7 | 6745.5/6748.8 | 1111.3 |
| | 6 | 1231.9/1233.8 | 2340.5/2342.7 | 4609.5/4612.1 | 6865.1/6868.1 | 1126.6 |

Pool stride across eight channels: BFP4 19,906,560 B; BFP2_b 11,059,200; TQ1_75 7,741,440; IQ3 **16,588,800** (3.75 bpw, not 3.25). The archive IQ3 path expands via a paired LUT to BFP8 on BRISC. Its measured latency rules it out for current decode even if accurate.

## Fused prefill, card 0

[Probe](../probes/bh_p150/prefill.cpp): `BH_CMD_PREFILL_MOE` including transfers, six independent resident full experts, **one expert per token**, four 576-wide entries per expert accumulating into the same Y. Not the native 2304-wide decode layout or a 384-expert layer. Median of five warm calls; times are ms per layer and tokens/s for that layer alone. Six sampled tokens per size against four separate batch-1 expert calls each: cosine ≥0.9999986, relative L2 ≤0.168%; not an independent weight reference.

| Format | 512 ms | tokens/s | 2048 ms | tokens/s |
|---|---:|---:|---:|---:|
| BFP4 | 11.122 | 46,036 | 44.350 | 46,178 |
| BFP2_b | 10.859 | 47,149 | 43.509 | 47,070 |
| BH-TQ1_75 | 11.575 | 44,235 | 45.635 | 44,878 |
| BH-IQ3 | 37.383 | 13,696 | 141.840 | 14,439 |

Integration must either use one common resident layout for both stages or account for extra storage. No SSD savings, end-to-end latency, or quality gain inferred. Next: compare real routed sums per [Phase 2](../ADVICE.md).

Raw logs under `.scratch/T368/`: `solo-1798247150473876399.log`, `dual-1798247151559595581.log` (executable `89cb19e5…`), `decode-*-17982472*.log`, `prefill-*-17982472*.log` (`d17b1cfc…`). Earlier solo exited 0 but its wrapper rejected journalctl's no-match status 1; rechecked health, fixed parser and ran fresh. Earlier BFP smoke with identical slots/16-coordinate validation and single-timed prefill excluded.
