# T225 — Is one logical row enough for M8 activation sharing?

**One row captures most of the DRAM reduction, but leaves little timing margin.** For non-GPU work on fixed layers 0 + 4, with fully hidden fanout and 1 µs added per wave, one-row sharing fits **99.4% / 78.6%** of T099 / T073 historical file-finish intervals. Two-row sharing reaches **99.9% / 91.4%**, whole-wave sharing **100% / 99.1%**. At 5 µs even whole-wave falls to **81.8% / 57.9%**. These are conditional screens, not measured service rates.

[Script](../scripts/ista_layer_clusters.py) · [aggregate results and wave ledger](../.scratch/T225/aggregate.json). `umask 077; ulimit -c 0; ulimit -v 2300000; nice -n 10 python3 -IBS scripts/ista_layer_clusters.py > .scratch/T225/aggregate.json`. One CPU. Strict [T215](ista-layer-bounds.md) readers, both second requests; [T220](ista-layer-traffic.md) fixed grouping, no tuning. All or non-GPU means all routed groups or only historical RAM and refill groups. Include rejected verification work. Per-core and global wave endpoints reproduced T220 compact BFP4_B serial time sums exactly in all four cells. No model, runtime or device work.

## Sharing domains and mixed hidden operands

Reuse [T134 owner slicing](../probes/pair_stock/pair.hpp) and [logical core order](../probes/expert_bfp8/common.hpp#L23) `x=i%11,y=i//11`, resetting ordinal at **each** workload. Compare singleton domains, contiguous 11-core rows, aligned 22-core two-row domains and a domain spanning all active cores. One operand read per distinct `(wave,domain,operand)`; no carryover. Each pair has common X but **separate** hidden H_A and H_B. Singleton tails follow [T104](../probes/expert_bfp8/factory.hpp) with separate gate and up. The alternate BFP4_B pages and sharing are hypothetical, not features of T134.

|Schedule / operand (owners)|Per core reads|11-wide row|Two rows|Whole wave|
|---|---|---|---|---|
|Pair X (110,110,68)|110,110,68|10,10,7|5,5,4|1,1,1|
|Pair H (110,110,100)|110,110,100|10,11,10|5,6,5|1,2,1|
|Tail X (72,72)|72,72|7,7|4,4|1,1|
|Tail H (110,50)|110,50|10,5|5,3|1,1|

The middle down wave is **50 A + 60 B**. The domain crossing ordinal 50 must fetch both H values: row 44–54 splits 6/5, two-row 44–65 splits 6/16. No cross-expert H reuse. Guarded row fragments may need multiple hardware multicast operations. Pair activation waves (110,34) and tail (72) remain unchanged. For each expert, fixed logical DRAM = 19,906,560 weight + 266,240 other bytes (two intermediate writes, three bridge transfers and final M8 write); add X reads ×81,920 B and H reads ×36,864 B. Bridge zero fills are local, not DRAM.

### Device and fabric payload

Assume first active member per operand/domain reads from DRAM. **Forward** = one operand copy delivered to every *other* member. **Inject** = optimistic one sender copy per nontrivial operand-domain with ideal multicast; it is not total NoC traffic. `DRAM + forward` equals per-core DRAM by construction. Forwarding shifts traffic; it doesn't remove receiver consumption. No additional GPU or host copies assumed.

|Domain|DRAM B pair / tail|Forward B pair / tail|Inject B pair / tail|Max extra receivers|
|---|---:|---:|---:|---:|
|Core|75,735,040 / 37,867,520|0 / 0|0 / 0|0|
|Row|43,700,224 / 21,872,640|32,034,816 / 15,994,880|3,317,760 / 1,699,840|10|
|Two rows|42,082,304 / 21,123,072|33,652,736 / 16,744,448|1,736,704 / 950,272|21|
|Whole wave|40,738,816 / 20,410,368|34,996,224 / 17,457,152|393,216 / 237,568|109|

Non-GPU 6,057 / 14,485 pairs plus 621 / 1,431 tails. Total DRAM **482.2 / 1151.2 GB** per core policy → **278.3 / 664.3** row → **268.0 / 639.8** two rows → **259.4 / 619.3** whole wave. A row captures ~91.5% of maximal modeled savings. Unicast from the first member instead of multicast costs 174.9 / 191.5 / 308.7 MB·logical-hops per pair for row / two rows / whole wave under Manhattan distances. Logical grid geometry does not establish physical links, routing or multicast support. Packet overhead, credit, barriers, buffering, injection limits and contention with DRAM traffic are not included.

## Service model and headroom

Old deadline F = `lookup_end→file_done` per affected visit. Charge compact BF16 **one width-sized input per visit**, selected assignment returns (10,240 B/row), serialized link 3 GB/s both ways around computation. This retains full padded DRAM outputs but needs new compaction; no compaction cost assumed. For each wave sum **across** waves, not across cores: time = `max(DRAM/200 GB/s, math/40 TFLOP/s, forward/N) + h`. Projection math uses the T220 110-core-equivalent path even underfilled, `110×2×8×32×K` FLOPs with K=5120 or 2304. No bridge nonlinear charge. A pair has eight waves, a tail five, including bridge. N denotes **incremental delivered payload** GB/s available for fanout, not PHY or injection bandwidth. Alternative serialized fanout adds `forward/N` after the DRAM/math maximum. Ceil to ns by resource. No inter-visit slack pooling.

With fanout fully hidden (also obtained at N=200 in this model), percent fitting F for **h=0 / 1 / 5 µs per wave**:

|Scope|Core|Row|Two rows|Whole wave|
|---|---:|---:|---:|---:|
|T099 non-GPU|41.8 / 41.3 / 39.2|99.9 / 99.4 / 63.9|100 / 99.9 / 72.2|100 / 100 / 81.8|
|T073 non-GPU|39.9 / 39.4 / 36.6|91.5 / 78.6 / 52.9|99.5 / 91.4 / 55.1|100 / 99.1 / 57.9|
|T099 all|22.2 / 21.3 / 17.0|41.7 / 40.7 / 35.4|42.8 / 41.7 / 37.2|44.1 / 42.6 / 38.0|
|T073 all|16.7 / 15.9 / 13.6|36.6 / 35.4 / 30.3|38.2 / 36.6 / 31.6|39.6 / 38.0 / 33.2|

**Maximum common h for 90% non-GPU fit**, exact visit order statistic of `(F−modeled time)/waves`, T099 / T073: row **2.345 / 0.135 µs**, two rows **3.336 / 1.124**, whole wave **4.175 / 1.954**. Core cannot pass even at zero. None of the all-group cases reaches 50% at zero.

**Finite NoC sensitivity**, non-GPU fit % T099 / T073 at zero added wave overhead:

|Domain|N=100 overlapped|N=400 serialized|N=800 serialized|
|---|---:|---:|---:|
|Row|46.3 / 45.2|48.6 / 47.3|64.5 / 53.0|
|Two rows|45.3 / 43.5|49.0 / 47.7|70.7 / 54.9|
|Whole wave|44.5 / 42.4|49.3 / 48.0|76.9 / 56.7|

To hide all fanout per wave requires up to ~149 / 162 / 174 GB/s delivered for row / two rows / whole wave at these assumptions. At N=200 serialized the forwarding replaces the entire DRAM saving in time. **Test a mixed-H two-row slice first**, including tail masks and synchronization, before valuing network-wide fanout. Actual overlap, fidelity, original work removed, new joins and downstream effects remain unknown. No forecast of latency or throughput.
