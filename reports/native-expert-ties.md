# T180/A001 · Offline expert ties

[Probe](../probes/native_expert_ties/run.py) · [aggregates](../.scratch/T180/results.json). Full nonlinear FP32 relative L2 (%) vs T133 L0E0, normalized Gaussian rows per RMS:

|KN MSE BFP4_B|Wick|[T142](fp4-opt.md) 32 × (.25/1/4)|PCG64(180) 128 × (.25/1/4)|
|---|---:|---|---|
|RNE|11.621|11.784/11.935/11.949|11.740/11.803/12.015|
|Neutral|11.486|11.592/11.719/11.947|11.583/11.660/11.993|
|Joint|11.480|11.568/11.714/11.929|11.572/11.657/11.981|

Weight-only: neutral greedily reduces absolute residual projection (descending absolute weight×step, index order). Joint minimizes Gaussian product SSE per hidden over eight toward/away triples plus RNE (retained once). Wick pools terms separately, omitting SiLU, clamps and cross-hidden interactions. Ranking held throughout; gains shrank at RMS 4. Both reduced cosine versus RNE. No model-quality inference.

RNE hashes matched; 3,165,017 eligible exact ties. All 103,680 576-byte pages round-tripped with fixed exponents and identical per-lane squared errors.
