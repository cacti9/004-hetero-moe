# T220 — Sharing a host input does not eliminate projection rereads

**T134 sends X once per pair, but still requests it 288 times from device DRAM.** For layers 0 + 4, non-GPU groups only, the [T215](ista-layer-bounds.md) 90%-fit BFP4_B weight thresholds of 160/173 GB/s become **461/516 GB/s** with the pair's actual traffic pattern and serialized PCIe at 3 GB/s. Compact transfers alone bring that to **319/345**. A hypothetical multicast of **both** X and hidden per wave brings it to **171/186**. These are required rates for a traffic model, not measured device bandwidth or a demonstrated kernel.

## Exact logical traffic

[T104 reader](../probes/expert_bfp8/kernels/reader_impl.hpp), [projection/activation factory](../probes/expert_bfp8/factory.hpp), [bridge read](../probes/expert_bfp8/kernels/bridge_reader.cpp) and [write](../probes/expert_bfp8/kernels/bridge_writer.cpp); [T134 schedule](../probes/pair_stock/pair.hpp). M8 BF16 pages are 512 B. One expert has X = 160 pages = 81,920 B; hidden H = 72 pages = 36,864 B. Each projection has 11,520 weight pages. Distinct experts do not share weights or hidden activations.

|Per expert, B|Weight reads BFP8_B|Activation reads|Writes|Total|
|---|---:|---:|---:|---:|
|Gate + up, 72 owners each|25,067,520|144X = 11,796,480|2H = 73,728|36,937,728|
|Clamped activation bridge|0|2H = 73,728|H = 36,864|110,592|
|Down, 160 owners|12,533,760|160H = 5,898,240|X = 81,920|18,513,920|
|Total|37,601,280|17,768,448|192,512|55,562,240|

The full-tile bridge reads two 256 B faces per source, fills six more locally (221,184 B zeros/expert, **not DRAM**) and writes two faces, not a 2,048 B DRAM page. Thus nonweights are exactly **17,960,960 B** = `144X + 160H + 5H + X`. [T134](pair-stock.md)'s pair requests **111,124,480 B**, unchanged from two singles. The pair saves one 81,920 B host upload and two waves, not the hidden fanout. Apply alternate [BFP4_B](formats.md) 19,906,560 B or [factor](iq-factor-pack.md) 11,888,640 B weights only as hypothetical traffic substitutions, keeping stage order. They are not the 1,088 B T104 kernel. Compact factor includes sidecars but ignores decoding, affine correction, partial traffic and synchronization. Expanded coefficients cost the BFP4 footprint. No quality equivalence assumed.

## Replay and pricing contract

[Script](../scripts/ista_layer_traffic.py) · [aggregate results](../.scratch/T220/aggregate.json). `umask 077; ulimit -c 0; ulimit -v 2300000; nice -n 10 python3 -IBS scripts/ista_layer_traffic.py > .scratch/T220/aggregate.json`. One CPU, no model, runtime or device access. T215 strict readers, second requests only; match [T202](ista-layer-homes.md) group counts. No tuning: fixed **0 + 4**, all routed groups or non-GPU only (exclude historical main). Pair within each layer visit, `floor(g/2)` pairs plus one T104 singleton for odd g. Every reference visit active, including rejected verification work. Score against each recorded `F=file_done−lookup_end` independently, never pooling slack. T099 / T073 counts:

|Mode|Visits|Groups|Pairs|Singleton tails|Workload waves|
|---|---:|---:|---:|---:|---:|
|All|1246 / 2880|23208 / 58317|11318 / 28490|572 / 1337|93404 / 234605|
|Non-GPU|1246 / 2880|12735 / 30401|6057 / 14485|621 / 1431|51561 / 123035|

- **Pair I/O:** one M8 write per pair or tail, one M8 read per group. Non-GPU total decimal MB sent/returned: 547/1043 and 1304/2490. **T215 Requests** instead shares window-width X once across the visit, M8 returns. Its aggregate staged ns and excess reproduce exactly in all 12 cells. **Compact** additionally returns only assigned rows: 10,240 B × assignments, preserving unweighted stock slots. Non-GPU 49/149 and 120/351 MB. This needs new packing/gather logic; continue charging full device output writes but no extra compaction pass. No assumption about token union, no on-card merge. No extra device DMA charge against DRAM, host marshaling, metadata, launch latency or contention in base cases.
- **Wave reuse** assumes multicast once per wave for each distinct operand. Gate/up waves 110/110/68 can share a single X each; **down** 110/110/100 contains A, A+B, B, thus **four H**, not three. Singleton gate and up need two X; down 110/50 needs two H. Keep all writes and bridge reads. Pair nonweights fall from 35,921,920 B to `3X + 4H + 2(5H+X)` = **925,696 B**. Still need on-chip fanout, barriers, storage and layout validation. Retaining X across all waves and H across both down waves saves little more (one X per visit, one H per group). No such reuse in T134.
- Assume decimal B=200 GB/s effective logical requests, L=3 GB/s link in each direction and P=40 TFLOP/s aggregate **scenarios**, not established peaks. Per wave memory time = requests/B; projection math = `110×2×8×32×K/P` (K=5120 gate/up or 2304 down), i.e. equal peak share per core even for underfilled waves. No bridge nonlinear time charged. **Serial stage floor** = TX/L + sum over waves of `max(memory,math)` + RX/L. Waves and pairs do not overlap. **No overlap** adds memory and math instead. **Ideal** optimistically overlaps everything including link directions, taking `max(TX/L,RX/L,total requests/B,8g×70,778,880/P)` with no underfill penalty. Round resource times up to ns. Conditional floors only under those access, rate and scheduling constraints; logical requests are not physical counter readings.

## Improvement required

For 90% of active visits, take the nearest-rank p90 of `requested bytes/(F−serialized link time)`; nonpositive remainder needs infinite rate. This necessary memory threshold ignores math and additional stalls. **Non-GPU**, GB/s, T099 / T073:

|Weight format|Pair I/O, owner reads|Compact I/O, owner reads|Compact + X multicast|Compact + H multicast|Compact + both|
|---|---:|---:|---:|---:|---:|
|8|677 / 757|468 / 506|369 / 400|419 / 453|320 / 347|
|4|461 / 516|319 / 345|220 / 239|270 / 292|171 / 186|
|Factor|364 / 407|251 / 272|153 / 166|202 / 219|104 / 113|

At 200 GB/s with compact I/O, the maximum **constant** nonweight allowance per group for 90% fit is **3.856 / 2.053 MB** at BFP4_B, requiring **79% / 89%** reduction vs 17.961 MB. Neither isolated multicast suffices. Factor needs **34% / 44%** reduction; X alone clears the traffic threshold. BFP8 weights alone exceed that budget by **13.838 / 15.642 MB/group**. Even compact factor weights alone miss for **all** groups by 3.025 / 4.086 MB/group. No reduction in nonweights can fix those cases at this rate.

**Non-GPU fit %**, T099 / T073. Pair assumes owner reads. Both assumes compact I/O + both multicasts.

|Format|Pair ideal|Pair serial stage|Compact only, serial stage|Both serial stage|Both no overlap|Both +5 µs/wave, serial stage|
|---|---:|---:|---:|---:|---:|---:|
|8|28.0 / 27.0|22.5 / 21.4|27.3 / 26.2|41.6 / 39.8|39.8 / 36.9|39.0 / 36.6|
|4|42.4 / 40.5|35.4 / 34.1|41.8 / 39.9|100 / 100|92.5 / 64.8|81.8 / 57.9|
|Factor|50.2 / 48.4|42.4 / 40.4|48.6 / 47.3|100 / 100|100 / 100|100 / 100|

Example non-GPU BFP8 pair serial stage time sums to **4.068 / 9.711 s**, with **1.520 / 3.796 s** positive excess. Even both multicasts plus compact I/O leave **0.422 / 1.154 s** positive excess. BFP4's nominal 100% falls to **65.5 / 53.7%** at 5 TFLOP/s or **99.9 / 89.3%** at only 2 µs/wave overhead at 40 TFLOP/s. With **all** groups, serial stage fit for 8 / 4 / factor is respectively **6.9 / 4.9**, **14.0 / 11.7**, **22.8 / 17.4%** for pair I/O; even compact + both reaches just **21.9 / 16.5**, **44.1 / 39.7**, **74.6 / 65.7%**.

**Decision:** don't advance shared host X alone as a solution. First establish a real multicast/retention path, compact returns and per-wave overhead; price down as well as gate/up. Historical F includes work a replacement would change. Passing this screen would not demonstrate live scheduling, stable GPU homes, acceptable fidelity, service tails or speedup.
