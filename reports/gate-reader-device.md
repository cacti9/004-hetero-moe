# T068 — M8 gate read scheduling on P150a

T063 seal `8e55b54c1eebbec146c6849a6a8f5a70404389c3995f5a20574e90a5015e3ef0`. Only 0000:19:00.0. Mount and one-shot exited 0. [Sequence](../.scratch/T063/authorized-gate-reader/sequence.log) ends ALL FOUR GATE READER CASES PASSED. All device/holders/metadata/journal/log/artifact gates zero. No retries. [Design](gate-reader-launch.md): BF16 M8, fixed BFP2_B weights, HiFi4 FP32 accumulation, shared input, three different output buffers. Latencies are host enqueue-through-Finish with resident inputs, 10 warmups then 200 triplets cycling six arm orders per case.

|K5120/N2304, 72 workers|r1 p50/p95/p99 µs|r8 p50/p95/p99 µs|
|---|---|---|
|Serial, 320 read barriers/worker|162.522 / 166.182 / 173.452|162.861 / 170.002 / 198.972|
|Paired, 160|110.821 / 115.431 / 134.181|111.181 / 117.811 / 134.741|
|Group4, 40|81.521 / 85.940 / 103.051|81.801 / 87.621 / 126.031|

Group4 was faster than serial in 200/200 trials at each row count, and faster than paired in 199/200 and 196/200 respectively. Median paired differences vs serial: 81.011 and 81.156 µs. Independent reread of each `paired-ns.csv` reproduced p50; all six `*.bf16` per case identical byte-for-byte. Full-length packed-oracle relative L2 0.00166690 and 0.00166683. One-core K256 serial/paired/group4 p50 21.460/18.770/16.370 µs r1 and 21.260/18.340/15.970 µs r8.

Holding logical requested traffic fixed at 9,621,504 bytes, grouped scheduling nearly halves latency. This includes changed CB capacity and grouped consumption, not pure isolated barrier cost. Compared with the separate T062 M32 r1 187.972 µs, group4 is 2.31× as fast. Only the gate projection; no serving throughput inference. Next compare one vs two groups in flight, unchanged group size, then port the winning reader to the full expert.
