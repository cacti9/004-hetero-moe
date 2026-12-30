# T072 — M8 buffer depth on 19:00.0

T069 seal 1169cb9b394732f7ccb3f16f73a448fdc4bbc3be69d57119320dd454a2455db7. [Sequence](../.scratch/T069/authorized-gate-overlap/sequence.log): all four cases passed (one-core K512 then 72-core K5120, r1 and r8), all postflight gates zero, exact saved output parity. Matched 200 trials/arm, resident gate only; no host input/output traffic timed. See [protocol](gate-overlap-launch.md).

|K5120 arm|r1 p50/p95/p99 µs|r8 p50/p95/p99 µs|
|---|---|---|
|group4 depth4|80.871 / 84.640 / 86.601|80.771 / 101.571 / 133.481|
|group4 depth8|80.611 / 84.631 / 92.431|80.461 / 84.530 / 113.781|
|group8 depth8|78.331 / 82.561 / 112.471|78.000 / 81.400 / 85.931|

Double buffering alone cut medians by only 0.3–0.4%. Group8 improved medians by 3.1–3.4% over group4 depth4, but not every tail percentile. No inference about exposed USB latency or end-to-end throughput. Next prioritize entire expert and compact host transfers.
