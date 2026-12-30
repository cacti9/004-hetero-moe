# T157 — matched FP4 / IQ1_S

**9/9 projections passed** [T137](../probes/iq_source/alignment.py) unchanged. [Probe](../probes/fp4_matched_check/run.py) verified [T155](fp4-matched-source.md) receipts and mapping, [T096](../probes/ista_alignment/check.py) pack size, pinned header, metadata/layout and stable mtime; three 6,912,000-byte expert preads. Independent FP4 lane and sampled IQ scalar checks. No fitted transforms.

IQ vs official: cosine .864–.878, projected .862–.879, impulses .865–.883, minimum input/output p05 .808/.859, norm ratio .904–.936, relative L2 .479–.509. Maximum absolute control cosine .00722 ceiling (K/N shuffles, adjacent swap, gate/up swap).

N16×K32 E8M0 spans 0/1/2/3: 468/204610/2281/1. Conventional BFP8_B changed **0/106,168,320** numeric weights; signed zeros ignored. [T142](fp4-opt.md) KN BFP4_B pooled relative Frobenius error vs official **10.701% stock → 6.831% MSE** without gain (gate/up/down 6.961/6.771/6.762%). [Aggregates](../.scratch/T157/results.json). CPU only; not provenance, hardware or quality evidence.
