# T257 — factorized IQ1_S at T253 mixed sums

**BF16 meets the decoded CPU-K32 numerical target in this host replay; the modeled BFP8_B does not generally meet it.** With native Q8_K gate/up inputs and factorized projections on all 307 CPU-owned slots, BF16 down inputs beat the T253 decoded-K32 mixed-sum error on all 72 anchors. BFP8_B beats it on 4/72. This is a numerical comparison on one captured trajectory, not hardware or quality evidence.

| CPU replacement | CPU slot median % | Mixed sum median % | Mixed p95 % | Mixed wins / losses vs decoded K32 |
|---|---:|---:|---:|---:|
| Decoded IQ, Q8_K → K32 (T253 control) | 1.1439 | 1.0208 | 1.2395 | — |
| Factor, Q8_K → K32 | 1.1439 | 1.0207 | 1.2395 | 30 / 42 |
| Factor, Q8_K → BF16 | 0.7571 | 0.7617 | 1.0200 | 72 / 0 |
| Factor, Q8_K → BFP8_B | 1.2564 | 1.0873 | 1.3417 | 4 / 68 |
| Factor, BF16 → BF16 | 0.2360 | 0.4872 | 0.9680 | 72 / 0 |
| Factor, BFP8_B → BFP8_B | 1.2585 | 1.0807 | 1.3355 | 5 / 67 |

Arrow denotes gate/up input → down input. Relative L2 uses decoded-IQ, unquantized-FP32 six-slot sum as denominator, with metrics in FP64. Wins are strictly lower absolute mixed-sum L2 error against the same reference, not comparison to native captures. Decoded K32 control reproduces [T253](ista-down-scale.md) reported rounded metrics; 30/42 K32 reversals show FP32 summation-order differences despite almost identical aggregates. Replacing both boundaries additionally changes CPU gate/up inputs, unlike T253; GPU slots remain unchanged.

## Arithmetic and scope

[Replay](../probes/ista_factor_mixed/replay.py) uses the existing [T107 immediate factor kernel](iq-factor-fidelity.md): signed activation-sum correction, FP32 scale and group accumulation, AVX512 group reduction, separate multiply/add, ascending groups. Gate/up use one 5120-wide projection; down has four 576-wide shards with ordered FP32 summation, **without BF16-rounding down partials**, matching T253's FP32 down reduction rather than T107's BF16-boundary experiment. No BF16 rounding at gate/up output. The CPU K32 down quantizer is T253's per-32 FP32-scale nearest-even model applied to factorized hidden values. Nonlinearity and clipping follow T243. The untouched 125 GPU-owned slots use T243 decoded-weight Q8_1-like host emulation at both boundaries, not captured GPU outputs. Routing weights and ordered FP32 six-term sum match T253; there is no shared expert.

BF16 means nearest-even widen at indicated activation boundaries. BFP8_B is an approximate host format model: contiguous 16 K values share the maximum exponent, signed magnitude, seven magnitude bits with nearest-even and saturation, using the T100 23-bit aligned ratio convention. A synthetic 32×32 tile agrees exactly with the existing T100 format oracle. This assumes K-contiguous groups and does not establish actual activation tile layout, pack/unpack behavior, underflow behavior for arbitrary data, or accelerator reduction/SFPU parity. BF16 and BFP8 are activation-only; IQ weights, correction, and FP32 accumulators remain unrounded. Neither result proves a realizable TT implementation.

All 72 T097 anchors, 214 distinct same T096 pinned IQ1_S expert slices, and 307 CPU / 125 GPU slots are included. Fixed recorded routing/inputs, one correlated trajectory with capture-off parity failure; no future-token feedback, logits, quality, performance, or generalization claims.

## Verification and reproduction

Existing T096 reader and T107 factor shared objects are required; nothing is built. `test` exercises T253 quantizer checks, T107 synthetic decoder/FP64 identity/ordered arithmetic tests, BF16/BFP zero and sign checks, and tile-oracle agreement. The real replay also executes these tests, checks pinned file size/identity, aggregate finiteness, and exact anchor/slot/expert counts. Reproduce from repository root:

```sh
mkdir -p .scratch/T257; chmod 700 .scratch/T257
( umask 077; ulimit -c 0; ulimit -v 3145728
  export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 MKL_NUM_THREADS=1
  nice -n 10 taskset -c 4,5 python3 -IB probes/ista_factor_mixed/replay.py real > .scratch/T257/aggregate.json )
```

[Private aggregate](../.scratch/T257/aggregate.json), SHA-256 `dc6bc4f5bae1333410ebd7234487cacc014b1c7b8a03d3ce2fce3d14cf377f1e` (the later-added oracle test does not affect replay arithmetic). Read-only CPU replay only; no runtime, GPU, model launch, compiler, network, vendor edits, or raw output persisted.
