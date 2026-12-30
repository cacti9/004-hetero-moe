# T253 · What matters for CPU down activations?

**Smaller groups, not refitting one scale.** Keeping the 256 codes fixed and optimizing their common scale removes only 0.286% of hidden activation squared error. With a separate FP32 scale every 32 values the reduction is 76.05%. In this replay, every one of the 72 routed sums was closer to decoded-weight FP32 at widths 128, 64 and 32 than at stock 256. The direction is consistent within one capture, not evidence of better answers.

## Fixed comparison

[Probe](../probes/ista_down_scale/scale.py) uses [T243](ista-backend-delta.md) host arithmetic and all 72 [T097](ista-capture-device.md) anchors. All 307 CPU-owned slots get the same selected change together. CPU gate/up inputs remain native Q8_K dequantized; 125 GPU slots remain host Q8_1-like at both boundaries. All branches keep decoded IQ1_S, routing and FP32 weighted sum order, no shared expert. Reference: all six slots, same weights but no activation quantization. Columns are pooled activation SSE divided by stock SSE over CPU slots, median CPU slot relative L2, median and p95 relative L2 of the **mixed six-term sum**, median cosine vs reference, and strict sum wins vs stock. All L2 columns in percent.

|CPU down input|SSE ratio|CPU slot|sum|sum p95|cosine|wins/72|
|---|---:|---:|---:|---:|---:|---:|
|Stock 256|1.00000|1.8993|1.5979|2.0408|0.9998728|–|
|256 least squares|0.99714|1.8974|1.5959|2.0381|0.9998729|54|
|128|0.64355|1.6161|1.3395|1.7103|0.9999105|72|
|64|0.40131|1.3476|1.1577|1.4389|0.9999331|72|
|32|0.23945|1.1439|1.0208|1.2395|0.9999480|72|
|32, half scale|0.23955|1.1445|1.0216|1.2403|0.9999479|72|
|T096 host Q8_1|0.23955|1.1445|1.0216|1.2406|0.9999479|72|
|FP32 down input|0|0.7442|0.7431|1.0176|0.9999725|72|

For each group h, compute c = nearest-even(h × (127/max abs(h))), symmetric codes, FP32 reciprocal for the stored scale d, zero groups map to zero. This reproduced all native Q8_K dequantized hidden values exactly at width 256; flipping both code and scale sign is immaterial. On fixed codes, minimizing ‖h − dc‖² gives d = (cᵀh)/(cᵀc), or zero for zero codes. This projection can only remove error parallel to c in exact arithmetic. The half-scale arm rounds only the final d. T096 host Q8_1 also changes the quantizer; near-equal aggregate numbers do not imply identical codes or GPU parity.

The stock emulator vs native unweighted outputs across 432 slots differed by 0.000150% median / 0.02882% p95. The 32 arm perturbs the mixed sum vs stock by 1.4123% median; it changes the computation, not just the storage. [T250](ista-q81-fast.md) found the first GPU-style dot about 1.7× as costly as stock on a synthetic hot matrix. Test a simpler CPU-native reduction with per-32 scales before integration. [T251](ista-down-path.md) limits this change to IQ1_S down (16/40 layers); no extrapolation to other types, model loss, speed or placement independence. No calibration or test-set fitting; these are correlated observations from a trajectory with failed capture-off parity.

## Reproduction

From lab root with existing T096/T097 dependencies:

```sh
( set -eu; umask 077; ulimit -c 0; ulimit -v 3145728
  export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 MKL_NUM_THREADS=1
  nice -n 10 taskset -c 0,1 python3 -IB probes/ista_down_scale/scale.py --test
  nice -n 10 taskset -c 0,1 python3 -IB probes/ista_down_scale/scale.py --replay )
```

Zero/tie, nonfinite rejection, native and scale tests passed. [Private aggregate](../.scratch/T253/aggregate.json) SHA-256 `2dc3a8e28998e759f5ef5916f9292c970f2049f973ac0f670b9447fab10c61c4`. Read-only CPU replay of 214 expert slices; no model launch or weight output.
