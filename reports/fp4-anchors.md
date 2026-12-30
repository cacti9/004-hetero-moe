# T146 — Frozen L0 E0 formats on real L0 inputs

**E0 was selected in 0 of 12 T097 layer-0 anchors** (0 of 72 top-six slots). There is no selected-E0 score. These are **forced**, unit-route, single-expert evaluations of the unmodified input vectors, not replay of an actual E0 call, weighted sum, or router decision. Against official F, KN MSE reduced pooled error from 13.090% stock BFP4_B to **9.781%**; its row median **10.398%** and p95 **11.068%** were both above 10%. F8 reproduced F numerically. None of these establish deployment fidelity or quality.

## Fixed references and protocol

- [Probe](../probes/fp4_anchors/anchors.py) uses the [strict T090 reader](../probes/ista_capture/decode.py) for the full private file; only the 12 L0 input rows and E0 membership counts are used after validation. No captured output is used as a target. [T097](ista-capture-device.md) is a single trajectory with failed greedy off/on parity. These are ISTA-path inputs, not observations of the official model routing E0.
- **F** = decoded official [T133](iq-source-fixture.md) FP4, **I** = decoded IQ1_S reconstructed from the local T106 fixture by [T137](iq-source-alignment.md). References evaluated separately; I here does **not** include the native CPU or GPU Q8 activation paths. **F8**, **F4** = stock direct KN BFP8_B/BFP4_B from F, **MSE** = [T142](fp4-opt.md) KN BFP4_B per-face-row exponent rule, no gain, no transpose. No tuning, activation calibration, coordinate matching, input rescaling or parameter selection on these rows.
- Verified the T142 aggregate SHA-256 `7cf902dc882f0b8919b1cff8a2fa57046fe86095f824e02c710a994e348adc4f` and all **six** gate/up/down KN-stock and KN-mse page hashes before anchor evaluation. Regenerated MSE directly over the four fixed candidate steps, with smaller-step tie break. Both stock widths passed [T138](fp4-direct.md) host byte/value checks. T138 did not pin F8 page digests; all three F8 streams matched hashes computed independently in memory from the exact integer codes and peak exponents, and all expanded weights equaled F numerically (signed zeros canonicalized).
- T138 FP32 projection convention, gate upper-clamped at 10, up clipped to ±10, software SiLU × up, four 576-wide down partials summed in order. Own hidden per arm for full output. Secondary mode rounds input, hidden and each down partial to BF16 nearest-even on **both** sides, not a device simulator. Synthetic PCG64 54001 input hash checked against T138, 32 rows at each RMS. Separately reproduced both T142 single-down-GEMM error sweeps within 1e−6 absolute before reporting the four-partial convention.

## Forced E0, 12 rows

Errors are relative L2 percent. Pooled = `100 × ||candidate−reference||₂ / ||reference||₂` over all rows flattened. Median and linear p95 are over 12 individual row errors; cosine and candidate/reference norm ratio are pooled. Final column gives pooled error with the secondary BF16 boundaries. The 12 related observations do not support a reliable population tail estimate.

|Reference|Candidate|Pooled %|Median %|p95 %|Cosine|Norm ratio|BF16 %|
|---|---|---:|---:|---:|---:|---:|---:|
|F|F8|0|0|0|1|1|0|
|F|F4|13.090|13.728|15.463|.992211|1.03241|13.093|
|F|MSE|9.781|10.398|11.068|.996105|.95378|9.775|
|F|I|38.070|40.216|52.204|.924876|.90674|38.065|
|I|F or F8|41.986|44.150|56.110|.924876|1.10285|41.978|
|I|F4|44.618|46.339|58.710|.921011|1.13859|44.611|
|I|MSE|40.351|42.726|55.042|.923887|1.05188|40.351|

MSE's lower relative error than F **against I** does not imply better directional agreement: cosine is lower, but the norm ratio is nearer one. Changing denominators also changes reported relative error for identical differences.

### Isolated projection errors, FP32 pooled %

Gate/up are pre-clamp. Hidden uses each arm's own gate/up. Down alone applies the candidate down matrix to the **reference hidden** (F or I).

|Reference|Candidate|Gate|Up|Hidden|Fixed-hidden down|
|---|---|---:|---:|---:|---:|
|F|F8|0|0|0|0|
|F|F4|7.932|8.584|7.595|10.632|
|F|MSE|5.647|6.149|6.445|7.129|
|F|I|20.777|22.739|21.222|33.365|
|I|F or F8|21.197|23.162|22.339|34.693|
|I|F4|22.725|24.702|23.982|35.835|
|I|MSE|21.484|23.531|21.694|34.451|

## Distribution shift

|Reference|Candidate|Gaussian .25 %|Gaussian 1 %|Gaussian 4 %|Forced %|
|---|---|---:|---:|---:|---:|
|F|F8|0|0|0|0|
|F|F4|16.574|16.740|17.167|13.090|
|F|MSE|11.784|11.935|11.949|9.781|
|F|I|76.570|77.669|80.221|38.070|
|I|F or F8|84.502|85.032|87.662|41.986|
|I|F4|87.028|87.488|89.652|44.618|
|I|MSE|82.306|82.764|86.210|40.351|

The forced vectors differ in both scale and direction from the Gaussian bank: pooled RMS **.121**, below the .25 sweep minimum, and mean pairwise cosine **.337** versus **.001** for the unit-RMS bank. No gate/up clamping occurred on forced inputs or synthetic RMS .25/1 in any arm. Thus clipping alone cannot explain the difference from RMS 1. The I–F discrepancy contracted much more than either BFP4 error; the synthetic sweep is not a proxy for this distribution. Different expert selection, correlated rows and amplitude remain confounded. Actual selected calls on independent requests are needed.

Reproduce locally with `bash probes/fp4_anchors/offline.sh`, existing T138 host library and verified private inputs. [Wrapper](../probes/fp4_anchors/offline.sh) caps execution at two CPUs, nice +10, cores and bytecode off. Aggregate summaries only; no new logs, private files, arrays or weights persisted. No devices, server, downloads, installs, original model reads or campaign changes.
