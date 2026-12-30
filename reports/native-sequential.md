# T169/A001 · sequential KN, CPU only

Three hash-checked T133 FP4 tiles (32² gate/up/down), synthetic inputs only. Mean squared relative linear output error (fraction), [protocol](../probes/native_math/protocol.py):

| bits | method | train | same | white | shift |
|---|---|---:|---:|---:|---:|
|2|mse|.189996|.192216|.201620|.195699|
|2|sequential|.061410|.073902|.318033|.359513|
|2|ridge|.058062|.069132|.256973|.293243|
|4|mse|.005023|.005188|.004771|.004132|
|4|sequential|.002082|.002455|.009674|.010954|
|4|ridge|.001853|.002170|.007001|.007505|

[Probe](../probes/native_sequential/run.py): MSE start (E −120…120, RNE, lowest tied E); eight forward sweeps on calibration H or H+.25I, retaining ties. Monotonicity, diagonal invariance, signed-magnitude page roundtrip and exhaustive toy checks passed. Both updates improved matched AR(+.85) but hurt white and AR(−.85); no evaluation-based selection or model-quality inference. Aggregates: `.scratch/T169/results.json`.
