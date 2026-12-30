# T137 · B01 · Can we compare FP4 and ISTA directly?

**Yes for this L0 E0 fixture, not proof of exact checkpoint lineage.** We compared the official [T133](iq-source-fixture.md) expert to the [T106](iq-factor-pack.md) decoded IQ1_S expert with no fitted gain, permutations or search. Both remain private. Command: `OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 python3 -IB probes/iq_source/alignment.py` from lab root. No network or original pack reads. Aggregate output `.scratch/T137/summary.json`.

[Script](../probes/iq_source/alignment.py) pins the receipts, reconstructs T106 by digest, and decodes FP4 [N,K] low nibble first with one E8M0 scale per 32 inputs, then transposes into [K,N]. Scalar exponent/significand definition vs table checked every possible packed byte for every observed exponent including signed zero; all rows checked at boundary columns. Fixed w1→gate, w3→up, w2→down. Acceptance rules set before the run: whole, random projection (64 seeded Gaussian rows) and pooled impulse (every 31st input) cosine >0.60, fifth percentile input and output vector cosine >0.40, IQ/source norm ratio in (0.60,1.40), absolute cosine <0.20 for shuffled inputs, shuffled outputs, adjacent nibble reversal and gate/up swaps. These are practical mismatch screens, not statistical confidence bounds.

|Projection|Weight cosine|IQ/source norm|Relative L2|Random projection cosine|Impulse cosine|p05 over inputs / outputs|Max abs negative control|
|---|---:|---:|---:|---:|---:|---:|---:|
|Gate|.8370|1.0129|.5748|.8374|.8402|.7475 / .8309|.00383|
|Up|.8374|1.0120|.5738|.8365|.8410|.7493 / .8316|.00326|
|Down|.8337|.9460|.5635|.8335|.8371|.7360 / .8244|.00205|

The unmodified orientation clearly separates from the negative controls. The substantial existing weight difference means that preserving ISTA exactly and approximating official FP4 are **different objectives**. Compare direct and cascaded targets to the same FP4 reference; report incremental error vs ISTA separately. Weight error is not expert output error or a model quality result. Mixing an official reference expert into the ISTA engine would still require routed and model-level validation.
