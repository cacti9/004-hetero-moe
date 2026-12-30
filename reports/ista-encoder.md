# T066 — changing the encoder, not the hot BFP2_B format

**The calibrated encoder improves hot direction and gain-corrected error in all 18 held-out cases, but does not generally beat the smaller cold baseline.** At RMS 1 on five transfer experts, hot cosine rises .88530 → .90644, relative L2 falls .46460 → .42230. Cold is .90784 / .41927. Without the gain the new encoder actually increases mean RMS-1 relative L2 from .55057 to .61862.

## Protocol and representation

- Follow [T057](ista-qb2-calibration.md), including its [six-slice reader](../probes/ista_qb2/calibrate.py) on T050 (6 × 6,912,000 bytes total); IQ1_S gate/up/down only. Recomputed both T057 codecs via [T054](ista-qb2-fidelity.md); all 36 rows matched slice hashes, BF16 local gains exactly, and raw cosine, raw and local L2 to absolute tolerance 1e-7 vs `.scratch/T057/cal.json` (SHA256 `408fb488d4a45f8f449071f82572b5668877dbf29932feb056d93fdc0483caa8`).
- PCG64 57001, same normalized Gaussian rows as T057. Select global encoder settings **only** on the first 32 unit-RMS L0/E0 rows by full output cosine vs decoded IQ. Before evaluating any held-out rows freeze the choice. For each expert and variant separately fit only one scalar `BF16(dot(y,p)/dot(p,p))` on its own first 32 rows; apply after the expert, not in the nonlinearities. This is transfer of encoder settings, **not** zero-shot gain. Remaining rows are three disjoint sets of 32 at RMS .25, 1, 4, shared across experts. T054 FP32 TP4 output, clamp 10. Flatten outputs within each set for cosine (before positive gain) and `||g p-y||/||y||`; transfer numbers are unweighted means of the five per-expert metrics, not pooled norms.
- All new variants use ordinary 32×32 BFP2_B pages, 64 exponent bytes then 256 sign/magnitude bytes. [T030 host pack/unpack](../probes/full_expert/oracle.py) round-tripped all new matrices exactly; per-projection hashes recorded. 3 × 11,520 × 320 + 2 = **11,059,202 B per expert**, same as hot with gain. [T058 cold pairs](ista-qb2-bridge.md) with gain cost **7,741,442 B** (before expansion); IQ source 6,912,000 B. Excludes padding outside pages. No new runtime coefficients, block tables or activation steps.

## Candidates and decision

1. **Search.** For each input column over 16 output lanes, [search.cpp](../probes/ista_encoder/search.cpp) chooses the dyadic magnitude `s` minimizing SSE; quantize to signed `s` for `2|w|≥s`, otherwise zero. Benefit vs zero is `s Σ max(2|w|-s,0)`. Descend powers from just above peak (higher powers cannot improve zero), exponent byte 7–254. Stop if `2s Σ|w|` cannot beat incumbent even before subtracting the penalty; ties prefer larger `s`, all-zero output canonical. Checked against all exponents on 512 synthetic groups. Unlike hot max-exponent packing, permits trading a few clipped lanes for the bulk.
2. **Tuned.** Multiply each source projection by `2^(i/5)` before search; one coordinate sweep gate→up→down from zero, `i ∈ {0,−1,1,−2,2}`. These are encoder targets, not extra decode factors. Down can shift the dyadic grid without needing to undo its overall amplitude before a nonlinearity. L0/E0 calibration chose indices **(0,0,2)**, i.e. down ×1.31951. Cosine .878000 → .881463 (down +1 nearly tied at .881361).
3. **Balanced.** From tuned targets additionally multiply 16 contiguous up rows by `2^(i/5)` and divide corresponding down columns by the same value, picking `i` independently per block to minimize summed up and down relative squared weight errors vs their rescaled targets. Invariant in exact arithmetic only without up clipping. Calibration cosine .881180: **tuned selected**, not balanced. The block decision essentially collapsed to another global setting: +1 in 143/144 calibration blocks and every transfer block (net indices 0,1,1). No evidence that an adaptive block rule itself is needed.

## Unseen inputs

Cells are **cosine / gain-corrected relative L2**. L0/E0 only (new rows):

| Encoder | .25 | 1 | 4 |
|---|---|---|---|
| Hot | .87202 / .48949 | .87093 / .49151 | .87392 / .48699 |
| Search | .87849 / .47776 | .87890 / .47703 | .88421 / .46721 |
| **Tuned** | .88267 / .47000 | .88224 / .47083 | .88836 / .45926 |
| Balanced | .88264 / .47005 | .88173 / .47177 | .88816 / .45958 |
| Cold | .88064 / .47379 | .88010 / .47481 | .88707 / .46166 |

Transfer: L4/E61, L14/E122, L21/E183, L31/E244, L36/E383:

| Encoder | .25 | 1 | 4 |
|---|---|---|---|
| Hot | .88628 / .46290 | .88530 / .46460 | .88509 / .46589 |
| Search | .90433 / .42685 | .90385 / .42775 | .90359 / .43154 |
| **Tuned** | .90686 / .42150 | .90644 / .42230 | .90630 / .42612 |
| Balanced | .90758 / .41991 | .90704 / .42097 | .90708 / .42462 |
| Cold | .90809 / .41884 | .90784 / .41927 | .90753 / .42457 |

Tuned beat search, and search beat hot, on both metrics for every case. Tuned beat cold on all three L0/E0 tests but **lost 13/15** on transfer for each metric. Worst deficits: L31/E244 cosine −.00331 at RMS 4 and relative L2 +.00682 at RMS 1. Balanced lost to tuned on all three L0/E0 tests but improved both metrics in all 15 transfer cases; still worse than cold for 10/15 cosines and 9/15 errors. This reversal argues for broader calibration rather than retroactively selecting balanced. No claim about real traces, routing, model quality, device math or latency.

## Reproduce

From repo root, local inputs plus existing compiler/Python/NumPy, no external code downloads or vendor execution:

```sh
mkdir -p .scratch/T066
g++ -O3 -std=c++17 -Wall -Wextra -Werror -shared -fPIC probes/ista_encoder/search.cpp -o .scratch/T066/search.so
OPENBLAS_NUM_THREADS=2 OMP_NUM_THREADS=2 taskset -c 2,3 python3 -B probes/ista_encoder/run_encoder.py
sha256sum .scratch/T066/scores.json
```

[Probe](../probes/ista_encoder/run_encoder.py) and [full results](../probes/ista_encoder/results.json) including raw errors, calibration sweep, gains, hashes and all individual evaluations. Scores SHA256 `50fa6cd2795c4e4f19da28bc910426a10656cf31e838f3d4b07fddde0198e2dd`. No packed weights retained.
