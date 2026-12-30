# T018/A001 — Mixed BFP2_B / BFP4_B for one STQ expert

**CPU weight-only result, crossed with an offline capacity estimate.** For one full context, the best fit-eligible assignment in both synthetic cohorts is **`224` (BFP4_B down) at nominal scale**, but **`242` (BFP4_B up) under clipping stress**. For eight full contexts, **`222` is the only eligible assignment** in this sweep. The one-BFP4_B mixes have **+1.592 GiB** modeled host margin for one context and miss by **0.319 GiB** for eight. Neither a positive margin nor these synthetic fidelity scores qualify a production format.

## Fidelity × capacity

Digits are in **gate/up/down** order (`2` = BFP2_B, `4` = BFP4_B). Fidelity cells are **relative L2 / cosine** against the decoded STQ expert at the same input scale. Host margins (GiB) are above the T005 host safety floor; a negative value is a shortfall. Each full context is **262,144 tokens per request**, not a split aggregate of 262,144 tokens.

| Format | MiB/expert | TT slots/layer | Host 1 full | Host 8 full | Seed 42 nominal | Seed 42 stress | Held-out nominal | Held-out stress |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| 222 | 10.5469 | 145 | +10.532 | +8.621 | 0.67988 / 0.74983 | 0.85035 / 0.63584 | 0.68997 / 0.74330 | 0.85156 / 0.63623 |
| 224 | 13.3594 | 114 | +1.592 | -0.319 | 0.55490 / 0.83569 | 0.76297 / 0.70836 | 0.56586 / 0.82943 | 0.76197 / 0.71017 |
| 242 | 13.3594 | 114 | +1.592 | -0.319 | 0.59599 / 0.81238 | 0.68500 / 0.76443 | 0.60187 / 0.81007 | 0.68664 / 0.76357 |
| 422 | 13.3594 | 114 | +1.592 | -0.319 | 0.58730 / 0.81969 | 0.75190 / 0.71557 | 0.59404 / 0.81557 | 0.74608 / 0.72079 |
| 244 | 16.1719 | 94 | -4.176 | -6.087 | 0.42773 / 0.90488 | 0.54392 / 0.85268 | 0.43130 / 0.90361 | 0.54447 / 0.85209 |
| 424 | 16.1719 | 94 | -4.176 | -6.087 | 0.40786 / 0.91412 | 0.63610 / 0.79736 | 0.41858 / 0.90947 | 0.62585 / 0.80439 |
| 442 | 16.1719 | 94 | -4.176 | -6.087 | 0.47763 / 0.88440 | 0.51486 / 0.86698 | 0.48063 / 0.88357 | 0.51639 / 0.86638 |
| 444 | 18.9844 | 80 | -8.214 | -10.124 | 0.17081 / 0.98538 | 0.25881 / 0.96664 | 0.17599 / 0.98454 | 0.25694 / 0.96707 |

Both metrics agree on the winners. At one full context, `222`, `224`, `242`, and `422` fit arithmetically. On held-out rows, moving just down to BFP4_B lowers nominal relative L2 from **0.68997 to 0.56586**; moving just up lowers stress relative L2 from **0.85156 to 0.68664**. The improvement is conditional on the input distribution; this is not evidence for a token-by-token format switch. At eight full contexts, `222` has headroom but still large error. `444` is the fidelity leader at both scales and both cohorts but exceeds the host budget at either context count.

## Measurement and identity

- The only weight sample is the [T014 STQ blob](../.scratch/T014/expert-L000-E000.bin), layer 0/expert 0. Its SHA-256 is `91ac7ef7dd4686ffe9af2efe393f16db8a9d4ea0b0b5d9f1877162fdbb3fb60c`; the [T014 metadata](../.scratch/T014/sample.json) and actual bytes agree. The probe uses the pinned local Basalt CPU decoder (`b9761d8d944888a0b8de5b568f7e4b24e1f1580d`, codebook digest `c089b4eb`), checks all three float64 hashes against T014 and T016, then casts the weights to FP32.
- The probe reruns the six real host conversions using the existing [T016 packer source](../probes/stq_fidelity/metal.cpp) and built binary, not a surrogate quantizer. The [T016 method](stq-fidelity.md#method-and-integrity) uses row-major 32×32 K×N tiles, B-format exponents and face-row exponent groups of 16. The executable is hash-checked; it uses the pinned Metalium checkout `cbd2992f8c73d2f440aa67626cb841eb1510b814` and runs in the T016-style read-only/no-network sandbox with synthetic `/dev` and a mock descriptor. Driver/board messages in the log refer to the mock descriptor, not physical hardware.
- NumPy `default_rng(seed).standard_normal((rows, 5120), dtype=float32)` supplies the exact T016 cohort (**seed 42, 16 rows**) and an independent held-out synthetic cohort (**seed 20261224, 64 rows**). Each cohort uses the same rows at scale **1** (nominal) and **16** (stress); the cohorts and scales are not pooled. No gate/up values clip at scale 1. At scale 16, STQ clips **34.64% / 66.33%** of seed-42 gate/up values and **34.16% / 66.08%** of held-out gate/up values. Clipping explains why the stress case tests a different nonlinear regime; it is not a measured deployment activation distribution.
- For all assignments and the STQ reference: `silu(min(x @ W_gate, 10)) * clip(x @ W_up, -10, 10)`, then `@ W_down`. The FP32 CPU path follows T016's exponent cap of ±80 inside the sigmoid; the one-sided gate clamp and symmetric up clamp come from the pinned Basalt kernel and layer-0 metadata. Outputs are flattened and measured in float64: `||test − ref||₂ / ||ref||₂` and `dot(ref, test) / (||ref||₂ ||test||₂)`. Seed-42 `222` and `444` match the four T016 output endpoints within `1e-6` on both metrics.

## Budget basis: pack average is not sample size

**Pack ledger:** T005's [capacity model](capacity.md#placement-and-bytes) uses the **1.750 bpw** pack-wide routed estimate, i.e. **7,741,440 B (7.3828 MiB)** per source expert. As in T005, this is a nominal mean, not a measured all-in blob length; the non-routed CUDA residual is the difference between the 122.1 GiB loaded pack estimate and the modeled routed bytes. The [T014 pack audit](stq-fetch.md#source-addressing-and-integrity) also found **1.750 trellis bpw** across all 15,360 rows; those actual rows additionally include scale vectors. **Sample:** the measured layer-0/expert-0 blob is **8,523,264 B (8.1284 MiB, 1.9267 bpw)** including 44,544 B of scales. It has 1.875/1.875/2.000 trellis bpw for gate/up/down (1.9167 mean) and is not used to estimate bytes displaced by every resident expert.

**TT placement:** each projection contains 11,520 tiles. Measured bytes are 3,686,400 for BFP2_B and 6,635,520 for BFP4_B, including 64 exponent bytes per tile. Summing the three tile streams gives 11,059,200 / 14,008,320 / 16,957,440 / 19,906,560 B, with 0/1/2/3 BFP4_B matrices respectively (2.5 / 3.1667 / 3.8333 / 4.5 effective bpw). The sums already satisfy T005's 256 B stride alignment and do not include extra runtime padding. The same triplet is applied to all TT-resident experts in a row of the table; the two cards cover disjoint 20-layer ranges with equal slots per layer. T005's host/CUDA/TT reserves, combined-runtime overhead, exclusive TT ownership, and CUDA-first packing of the remaining experts are unchanged. FP8 KV and index workspace are charged for one/eight full contexts on CUDA; no live memory values were sampled.

A one-BFP4_B assignment places **4,560** experts across both cards (114/layer); eight full contexts need **4,605** exclusive moves before rounding, or at least **116 slots/layer** under this equal-slot rule. Its miss is thus conditional on the T005 budget, despite positive TT slack per card. The positive CUDA slacks are whole-expert rounding beyond the explicit reserve and do not absorb a replica. The pure `222`/`444` capacity endpoints reproduce T005's host margins at both context counts.

## Reproduction and limits

From the lab root, with the existing T014 artifacts, T016 binary and pinned local dependencies, including NumPy (2.5.5 here) and `bwrap`:

```sh
mkdir -p .scratch/T018
OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 PYTHONDONTWRITEBYTECODE=1 \
TMPDIR="$PWD/.scratch/T018" HOME="$PWD/.scratch/T018" \
XDG_CACHE_HOME="$PWD/.scratch/T018" python -B probes/stq_mix/run.py \
  > .scratch/T018/run.log 2>&1
```

[Probe source](../probes/stq_mix/run.py) · [generated table](../.scratch/T018/table.md) · [full JSON](../.scratch/T018/results.json) · [run log](../.scratch/T018/run.log) · [verification](../.scratch/T018/verification.log). All experiment writes are lab-local; no downloads, installs, or accelerator access. No full-pack load, kernel accuracy/throughput test, or user traffic was run.

The held-out rows check sensitivity to the input draw on **one expert**, not generalization to other experts, layers or real tokens. STQ, not BF16 master weights, is the reference. Routing, aggregation, residuals, activation precision, accelerator accumulation, fallback, and real model quality are untested. BFP2_B and mixed-format execution are not established end-to-end paths (see [formats](formats.md) and [T005 support gates](capacity.md#checks-sensitivities-and-limits)). Removing source copies is a budget assumption; retained copies, actual selected blob sizes, allocator/shard padding, extra kernels/workspace and prefill peak memory can overturn the fit. The comparison does not rule in or out alternative placements or packed STQ storage.
