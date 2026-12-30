# T205 — L0 expert and projection alignment

**All 1,152 fixed expert/role comparisons passed.** At the same coordinates, the weakest official-vs-ISTA cosine was **0.7635**. Across all 441,216 same-role wrong-ID combinations, the strongest absolute cosine was **0.0280**. The smallest within-query gap over the strongest wrong-ID control was **0.7479**. This supports keeping numeric IDs and `w1/w3/w2 → gate/up/down` unchanged for [T190](fp4-whole-layer.md), not fitting a remapping. It does not prove lineage, full matrix equivalence, runtime correctness or quality.

[Script](../probes/iq_source/layer_alignment.py) · [aggregate results](../.scratch/T205/result.json). Statistics over 384 experts per role. Relative L2 uses the official sample norm as denominator.

|Role|Same cosine min / median / max|IQ/source norm range|Median rel. L2|Worst p05 N / K|Max abs. off-ID|Max abs. GU swap|E8M0 bytes min–max|
|---|---|---|---:|---|---:|---:|---|
|Gate|.8306 / .8404 / .8565|.9758–1.0666|.5722|.7982 / .6828|.0235|.1135|119–123|
|Up|.8318 / .8406 / .8551|.9739–1.0672|.5712|.7987 / .6873|.0248|.1128|119–123|
|Down|.7635 / .8314 / .8699|.9099–.9762|.5662|.7207 / .5021|.0280|—|119–125|

## Fixed design

- Adapted [T137](iq-source-alignment.md) to stratified weight sampling, not full-matrix projection tests. In `[N,K]` storage, PCG64 seed 205 selects one output row in each of 128 equal strata and one **pair** of adjacent even/odd inputs in each of 128 equal pair strata. Restart the generator per matrix; identical shape means identical positions for every ID and both representations. Compare their Cartesian product: 32,768 of 11,796,480 weights per matrix (1/360), 37,748,736 matched coordinates total. No per-ID choice, search, centering, fitted gain or transforms.
- Preset gates per matrix: cosine >.60, IQ/source norm in (.60,1.40), p05 cosine >.40 across both sampled output rows and sampled input columns. Every negative control absolute cosine <.20. Full 384×384 normalized cross-products per role use FP32; diagonal checked against FP64-accumulated samples within 2e−5. Compare the same expert to swapped gate/up, incorrect flattening `k*N+n` instead of `n*K+k` (max .0211), reversed nibble order (.0264), and cyclic shifts of one sampled row (.0242) or one sampled input pair (.0205).
- All **424,673,280** L0 official scale bytes screened, no 255 or extreme exponents. Decode low nibble first, multiply by `2^(byte−127)` for each input group of 32; independent significand vs table checks on sampled codes including zero signs. All **53,084,160** native IQ1_S block bases finite. Gather uses pinned T003 CPU grid literals, checked against the full T054 decoder on synthetic blocks at both storage interpretations. Sampling can miss localized permutations, corruptions and unsampled differences. Substantial weight errors remain despite clear alignment.

## Read and execution boundaries

`umask 077; ulimit -c 0; ulimit -v 1843200; taskset -c 0 nice -n 10 python3 -IB probes/iq_source/layer_alignment.py --screen > .scratch/T205/result.json` (private directory). Peak RSS 437,460 KiB. Read [T197](fp4-shard.md) once in file order, rehashed all 7,415,462,408 bytes against its whole-shard SHA and verified header pin and 2,304 L0 tensor names/shapes/types; other shard entries only fed the digest. T050 reads **only** `[459276288,3113484288)` (384 × 6,912,000 bytes), from archived pinned T049 metadata. Read-only no-follow descriptor and path stats matched the pinned [T189](ista-rehash.md) receipt before and after under a shared advisory download lock. Not a fresh whole-pack hash or writer exclusion. No raw outputs, network, devices, inference or pack changes.
