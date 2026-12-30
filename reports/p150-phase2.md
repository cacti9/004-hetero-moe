# P150a Phase 2 — one resident layout and real-weight selection (M14)

**GO to Phase 3 integration, Case B: BFP4, `gsq_opt=true`, one 4 × 576 layout.** Neither compact format clears 3% median routed-sum error, even replacing just one CPU slot. BFP4 is best here but **not near-lossless**: 4.14% median / 12.60% p95 for one CPU substitution. Start with limited file-tier exposure and keep stock as fallback/control. This is not a serving speed, SSD or answer-quality result.

## T371 — real-weight screen

```sh
umask 077
mkdir -p .scratch/T371
src=.scratch/T368/bh-gsq-tp4/src
g++ -O3 -std=c++20 -fPIC -shared -fopenmp -I"$src" probes/bh_p150/fidelity_quant.cpp "$src/bh_gsq_quant.cpp" -o .scratch/T371/fidelity.so
systemd-run --user --unit=p150-fidelity371 --collect -p MemoryMax=8G -p MemorySwapMax=0 -p LimitCORE=0 -p RuntimeMaxSec=1200 -p Nice=10 -p UMask=0077 -p WorkingDirectory="$PWD" -p StandardOutput=file:"$PWD/.scratch/T371/full.json" -p StandardError=file:"$PWD/.scratch/T371/full.log" /usr/bin/env OMP_NUM_THREADS=8 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 BLIS_NUM_THREADS=1 python3 -B probes/bh_p150/fidelity_screen.py --full
# After the service exits successfully:
python3 -B probes/bh_p150/fidelity_table.py
```

[Replay](../probes/bh_p150/fidelity_screen.py) · [pack/unpack bridge](../probes/bh_p150/fidelity_quant.cpp). 192.55 s CPU-only wall time, 3.6G service peak, `.scratch/T371/full.json` SHA-256 `4c1ff41ee3400e3ca07d9b23cd428512febd7bf30915aa53825bac34bfda1f09`. Full replay supersedes six-anchor pilot. Cells = **median relative L2 % / median cosine**; on/off = archive `gsq_opt`; mixed = BFP2_b gate/up, BFP4 down, same option. No IQ3. FP32 activations and projections, upper-only gate limit, symmetric up limit, four ordered down partials, original six route weights. No shared term, no hardware rounding model.

[T098](ista-real-fidelity.md): 72 anchors in six IQ1_S layers of ISTA IQ1_M, 432 slots, 214 distinct experts. All-six reference reconstructed from native captured outputs. One CPU swaps exactly one of 307 CPU slots, retaining five native outputs; not an estimate of actual cold-tier exposure.

| ISTA vs native | Slot | All six | One CPU | One CPU p95 % |
| --- | ---: | ---: | ---: | ---: |
| Decoded IQ | 1.76 / 0.99985 | 1.60 / 0.99987 | 0.45 / 0.99999 | 1.53 |
| BFP4 off | 18.16 / 0.98359 | 16.72 / 0.98597 | 4.37 / 0.99904 | 13.54 |
| BFP4 on | 17.14 / 0.98625 | 16.00 / 0.98854 | 4.14 / 0.99915 | 12.60 |
| BFP2 off | 47.49 / 0.91247 | 43.04 / 0.92961 | 11.24 / 0.99375 | 33.04 |
| BFP2 on | 51.90 / 0.92382 | 48.23 / 0.93857 | 12.19 / 0.99282 | 37.95 |
| TQ off | 54.88 / 0.92601 | 52.03 / 0.93956 | 13.10 / 0.99188 | 39.13 |
| TQ on | 54.29 / 0.92532 | 51.44 / 0.93945 | 12.83 / 0.99218 | 39.13 |
| Mixed off | 34.93 / 0.94800 | 30.81 / 0.95943 | 8.39 / 0.99653 | 24.42 |
| Mixed on | 35.44 / 0.95484 | 31.68 / 0.96490 | 8.34 / 0.99664 | 24.83 |

Official 1214 FP4 reference: [T197 shard](fp4-shard.md) with T206 plane verification for all 72 L0 slots (12 anchors, 43 experts), keeping the captured ISTA routes/inputs fixed. [T138](fp4-direct.md) standalone weights use 10 captured stimuli, not synthetic RMS bins. [T155](fp4-routed.md) fixture 0 one-swap sums use those same 10 inputs with the other five slots native on both sides.

| Official vs FP4 | L0 slot | L0 all six | T138 standalone | T155 one swap |
| --- | ---: | ---: | ---: | ---: |
| BFP4 off | 13.68 / 0.99303 | 10.96 / 0.99590 | 17.64 / 0.98788 | 6.17 / 0.99809 |
| BFP4 on | 8.86 / 0.99659 | 7.65 / 0.99801 | 11.37 / 0.99378 | 3.76 / 0.99926 |
| BFP2 off | 66.42 / 0.85787 | 50.89 / 0.90978 | 96.29 / 0.75173 | 31.66 / 0.95360 |
| BFP2 on | 53.00 / 0.85681 | 48.67 / 0.91276 | 66.10 / 0.75354 | 21.90 / 0.97410 |
| Mixed off | 37.01 / 0.94513 | 26.00 / 0.97588 | 70.66 / 0.84310 | 22.57 / 0.97556 |
| Mixed on | 37.84 / 0.94233 | 35.72 / 0.97625 | 53.36 / 0.84589 | 17.30 / 0.98415 |

BFP4 down alone does not rescue BFP2 gate/up. Official and ISTA references differ: do not read this as an answer-quality comparison. One historical trajectory; acquisition changed greedy text. Other layer types, rerouting and feedback require live comparison.

## T372 — decode and prefill share one resident copy

```sh
set -e
bash probes/bh_p150/build.sh
for f in 7 15; do for m in decode quarter; do python3 probes/bh_p150/run.py "$m" "$f"; done; done
# After adding the diagonal clamp test and rebuilding:
for f in 7 15; do python3 probes/bh_p150/run.py quarter "$f"; done
```

[Decode](../probes/bh_p150/decode.cpp) and [quarter writer](../probes/bh_p150/quarter.hpp), same [Phase 1 firmware and safety envelope](p150-phase1.md). Card 0 `49:00.0`, 120 workers, Gen4 ×4 over USB4, KMD NoC DMA, 1350 MHz observed, 800 MHz after close, max sampled 59.25 °C, max recorded cgroup peak 105,091,072 B. Clean exits, no service swap, endpoint AER or matched kernel errors; ASR active. Raw logs `.scratch/T368/{decode,quarter}-*-17982485*.log` (host `194dd665…`), clamp confirmations `quarter-*-17982486*.log` (`fbd30640…`).

Host p50 µs **2304 / 4×576**; 5 warm + 100 timed calls, all T tokens hit all E logical experts. Same packed synthetic weights (`gsq_opt=false`), no re-quantization. Quarter entries select matched gate and up blocks, reframe down K-chunks, repeat the route weight on each partial, use `ksplit_gu` and return one BF16 sum. P95s in logs.

| Format | T | E1 | E2 | E4 | E6 |
|---|---:|---:|---:|---:|---:|
| BFP4 | 1 | 84.1 / 80.0 | 142.4 / 136.0 | 258.2 / 246.4 | 374.7 / 357.6 |
| | 4 | 131.5 / 120.1 | 213.8 / 183.9 | 360.3 / 309.8 | 510.0 / 517.6 |
| | 6 | 164.5 / 141.4 | 248.7 / 208.3 | 427.2 / 441.6 | 591.0 / 616.8 |
| BFP2_b | 1 | 60.3 / 58.6 | 95.1 / 93.3 | 163.6 / 160.6 | 230.8 / 229.9 |
| | 4 | 113.1 / 98.1 | 164.7 / 139.5 | 269.3 / 221.1 | 377.5 / 429.6 |
| | 6 | 154.2 / 120.8 | 213.1 / 167.3 | 354.9 / 381.5 | 481.6 / 530.8 |

Quartering met the 15% ceiling in every cell (worst +4.4% BFP4, +13.8% BFP2_b). T=1 E6 marginal `(E6−E1)/5` 55.5 and 34.3 µs respectively. All outputs checked against the packed-weight CPU proxy (<1% relative L2). Same 24 quarter slots then served 512 prefill tokens, one of six experts/token, six repeated input vectors: 0.9625% / 0.9515% relative L2. Repeating T6 E6 decode **after prefill** returned bit-identical BF16 to before for each format. This checks reuse, not equivalence to ISTA.

Stride across eight channels unchanged at 19,906,560 / 11,059,200 B per logical expert. 30 GiB/card fits at most 1,618 / 2,912 logical experts (80 / 145 uniform per layer over 20 layers), excluding other allocations. 75 BFP4/layer uses 27.81 GiB/card. No duplicate weights needed. Do not infer zero file misses from capacity.

**Clamp parity:** `brisc_bh_gsq.cpp:3167` calls `bh_gsq_kernels.sfpu:80–90` for a nonzero limit. The gate has only `sfpmin`; up has `sfpmin` then `sfpmax`, matching T003 `expert_tile.cuh:165–166`. Corrected the CPU proxy's lower gate clamp. Separate sparse diagonal projections on both formats, T1 decode and T64 prefill, yielded the same four outputs for `(g,u)=(-16,1),(16,1),(1,16),(1,-16)`: `−1.80304e−6, 10, 7.3125, −7.3125`. A lower gate clamp at −10 would give ~−0.000454. No firmware change.
