# T058 — offline TQ1_75 to Metalium weight bridge

`probes/ista_qb2/bridge.py` repages T054 cold L0 E0 into 448-byte aligned pairs (7×64 B, no extra padding). For scalar K index tile kt, output tile nt, pair ID = floor(kt/2) × Ntiles + nt; select half kt%2. Each half holds 4×56-byte faces ordered K-half then N-half, each with 4 exponents, 4 remainder bytes and 48 ternary bytes. One core consumes both halves consecutively; pairing independent output tiles would force redundant reads in T039. This is a new lab layout, not a QB2 weight-cache image.

`expand.hpp` uses a 243-word lookup table to produce 320 B per tile (64-byte exponent plane then 256-byte sign/magnitude payload). All-zero rows have canonical exponent zero. Caller must discard all output if invalid; the host wrapper checks buffer lengths, not integrity, and requires disjoint aligned buffers. An eventual accelerator reader must validate inputs on host and handle errors without abandoning outstanding CB consumers.

```
mkdir -p .scratch/T058
g++ -std=c++17 -Wall -Wextra -Werror -O2 -shared -fPIC probes/ista_qb2/expand.cpp -o .scratch/T058/expand.so
OPENBLAS_NUM_THREADS=2 python3 -B probes/ista_qb2/bridge.py > .scratch/T058/manifest.json
```

Result: 5,760 pairs → 11,520 pages for each of gate/up/down, 7,741,440 B → 11,059,200 B total. All 34,560 expanded pages match the T030 host packer byte-for-byte; unpacked floats match the T054 four-shard cold reconstruction exactly. T007 scalar decode spot checks (5/projection), zero case, nine negative checks passed. Hashes and payloads in `.scratch/T058/`. No further weight loss beyond T054. The 30% DRAM saving requires on-chip expansion; offline expansion alone cannot deliver it. No hardware, Metalium kernel build, throughput or overall inference fidelity claims.
