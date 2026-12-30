# T185 · Routed BFP4_B layouts

[T156](fp4-routed.md) strict T155/T097 replay: 25 correlated anchors, one F substitution per ordered FP32 six-term sum, five slots unchanged. [T142](fp4-opt.md) no-gain MSE; [energy](native-regroup.md) sorts hidden units offline. Versus F, pooled FP64 metrics; p95 across rows. Wins count paired L2 reductions versus KN.

|Output|Layout|Relative L2 %|p95 %|Cosine|Norm ratio|Wins|
|---|---|---:|---:|---:|---:|---:|
|Expert|KN|10.386|11.940|.995068|.96428|–|
||NK|10.197|11.773|.995688|.95336|21|
||Energy KN|10.303|11.893|.995161|.96417|17|
|Sum|KN|5.367|8.112|.998604|.98914|–|
||NK|5.298|8.215|.998673|.98624|21|
||Energy KN|5.352|8.400|.998612|.98912|17|

NK improved pooled sum error for all three experts (7/8/10 rows); energy worsened the eight-row group. Both worsened overall sum p95. KN reproduced T156. All 311,040 pages decoded exactly. No fitting, hardware or quality inference.

[Probe](../probes/fp4_routed_layout/layout.py) · [Anonymous breakdown](../.scratch/T185/results.json)
