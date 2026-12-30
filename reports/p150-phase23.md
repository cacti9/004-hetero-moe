# Phase 23 · dual-card prompt tiling

## 23A · host-only integration (T449)

[Build](../probes/bh_p150/build23.py) reproduced the installed striped STQ Phase 22 and capped IQ1_M Phase 13 executables byte-for-byte by relinking. Each candidate is a separate private tree. Default 8K `speed2` (T407), installed launchers, packs, banks and both rollback trees are unchanged. The common prompt router, read-ahead and verifier sources matched between modes. No accelerator or service used during 23A.

| 262144 context | Baseline SHA-256 prefix | Candidate SHA-256 |
|---|---|---|
| `stq225-dual` | `3fe38edcb40e` | `04d2b5fcf5623c89d44d0cebe2dcc85af4134486f1fcecdfbadee1b069d98e93` |
| `speed2` | `43435c1ff223` | `3b849efe675d4d57deabe733886d6ade1d749b53c5f8b4873d2f47492ce90a86` |

The bypass was in `PrefillFfnImpl::route_bh`, not just STQ staging. Ported [tile13](../probes/bh_p150/tile13.py) to the **8192** planner cap with matching peer cutoff, full-map verification and read-ahead reservations. `prime_files` now skips exclusive STQ homes for all supported rows. The T447 `stripe22::prompt` path, variable-width spans, layout, direct-file and async reader archives stay intact. IQ1_M keeps its own non-striped archive and 2048 short threshold. Its read-ahead threshold (50,000 pairs) exceeds 8192 × 6; guard the indices even there.

Each logical layer accounts once. Only peer inputs and output slices advance by tile: `first × 6` IDs/weights and `first × 5120` floats. Join each nonempty slice before reuse; zero empty outputs. One global map with −1 sentinels and one weighted merge. `start` retains the 2048-row physical limit. At 75 homes × 4 quarters there are at most 300 entries (ABI 500), 49,152 physical pairs and 8,168,832 bytes/channel including aligned metadata, within 32 MiB scratch at 256 MiB, below the 320 MiB bank. No firmware changes.

[CPU tests](../probes/bh_p150/test23.py) passed **73 merges per mode**, using the generated router and checker with mock copies/peer, width 8 and UBSan. Covered layers 0/19/20/39; 1, 64, 2047, 2048, 2049, 2288, 2668, 4095–4097, 4398, 5147, 6144–6145, 7999, 8192 and unsupported 8193; full, mixed, empty and skipped tiles; count, mask, output and ring-index faults. Verified both private trees, T447 prompt diff, zero cutoff logic through 8192 and the five installed profiles at both contexts. These tests do not establish hardware parity.

## 23B · admission protocol

Approval `e79c11cc-7148-4924-ada3-c1c272829fcb`. Require A+B active KAT and standard guards per cold start, exact sampled reductions including seams, full route accounting, clean park, no faults. Compare T389 F/R vs T448 (STQ) or contemporaneous T416 (IQ1_M), plus one synthetic 34,122 prompt per arm. No cross-mode admission. Require clean 8K and 34K TTFT gains and no material warm regression for STQ (pre-set 2% noise band); require no warm loss for IQ1_M. Only promote after a passing automatic-canary dynamic-vision smoke. No answer-quality claim.

[Supervisor](../probes/bh_p150/matched23.py) uses the frozen T389 workload and the T440 synthetic request (`request19.py`, max_tokens 16). Each fresh server has 262144 context, vision off for timing, 59.50 GiB budget, FP8 KV and the respective installed placement policy. The auto KAT under both locks precedes the session clock. NVMe guard remains <80 °C throughout; cool to <64 °C before each KAT. Replay via [table23.py](../probes/bh_p150/table23.py); [compare23.py](../probes/bh_p150/compare23.py) uses the harmonic mean of warm rates and arithmetic means of latencies. T389's 8K request gives 7999 rows through layer 19 and 2668 after compression. The 34,122-token request gives 4398, 8192 × 3 and 5147 input rows. In the middle three chunks all rows stop at layer 20. This is **not** a 262K-token prompt.

### STQ parity

An initial engine parked normally after seven responses. Postprocessing incorrectly required `calls == tiles` even on synthetic rows with no routes to the cards. This stopped the sequence before a receipt. The first trace is preserved in `.scratch/T450/initial-stq-audit/`. Corrected validation checks nonempty job counts, possible hit counts, exact masks and seam samples, layer order, physical/logical totals and full dispatch for L33 and L8. No device code or safety thresholds changed. A fresh pass produced `.scratch/T450/stq-audit/complete.json` SHA-256 `b616758cba4c543eba5898bf2069436726d4a40d95e5c5bd8d47cf9d9b798167`.

- **104 exact sampled merges**, 2,104,320 floats and 665,682 mask entries. Includes 2288, 2668, 4398, 5147, 7999 and 8192 rows. This checks the weighted reduction against actual returned peer contributions, not equality to the previous local weights or model logits.
- 220 tiled layers; 621 nonempty submissions out of 640 possible tiles. 1,024,274 of 6,643,680 prefill routes served by the cards, **cutoff 0**. All 80 boundary images and 4800 NOC words passed. Four occupancy snapshots at 1320/1320 and 3000 hot homes, zero conflicts. Both drives logged prompt and decode reads.
- [Offline receipt tests](../probes/bh_p150/check23.py) passed including 12 negative log mutations, per-mode build separation and invalid labels.

### STQ timing · retain striped Phase 22

| Metric | T448 / untiled | T449 tiled | Change |
|---|---:|---:|---:|
| T389 warm tok/s | 53.34 | 53.77 | +0.8% |
| Short TTFT (s) | 1.87 | 1.82 | −2.7% |
| 2K TTFT (s) | 16.52 | 16.18 | −2.0% |
| **8K TTFT (s)** | **17.40** | **20.57** | **+18.2%** |
| Session (s) | 200.36 | 200.30 | −0.03% |
| **34K TTFT (s)** | **16.247** | **38.734** | **+138.4%** |
| 34K server prompt (s) | 16.115 | 38.610 | +139.6% |
| 34K summed FFN (s) | 13.921 | 36.507 | +162.2% |

Same 14/33/140 placement. T389 compares the historical striped pair to the new forward/reverse pair. Both 8K orders slowed (17.33→20.61 and 17.48→20.53 s). The separate same-boot 34K comparison ran one cold server per arm, untiled first, identical frozen input, no reuse. Completions differed (16 vs 11 tokens, cap 16); compare prompt time and first token, not total generation. Offload went from 0 to 576,215 routes (327,523 A / 248,692 B) out of 4,734,840; cutoff went from the full amount to zero. This is **0.42×** baseline prompt throughput, not a speedup.

The 34K control finished with HTTP 200, exit 0, zero drops and clean park. The T389 postprocessor then rejected an identical 33-slot reattachment **after** the five chunks and **before** the first prompt summary. No `run.json` or full process snapshot receipt was emitted for that arm. To avoid another live run, `compare23.stq_control34` verifies the surviving pinned stream, engine, service and observer trace separately, including identities, KAT, original timings and the two identical placements. Subsequent 34K parsing permits this only after the exact five chunks. No duplicate startup was accepted. Decision `.scratch/T450/stq-decision.json` SHA-256 `9eaf4cff8bb52dac641e05e59856fec83c4cd8994a2bd70be8fdba0b4b17f67e`.

**Interpretation:** the two cards serve alternating layers. The router stages the whole logical activation, submits each nonempty tile, joins and copies the result before running the local FFN. Both cards participate over a prompt, not concurrently on the same layer. On 34K the extra 22.49 s of server prompt time tracks the 22.59 s FFN increase. Summed peer join counters were 22.39 s; these overlap worker time and must not be added to it.

### IQ1_M `speed2` 262K · audit passed, timing blocked

Separate T416-based candidate. `.scratch/T450/iq-audit/complete.json` SHA-256 `0a143c7572e173f30b87ea7b173ecf7b2b5d7043c72cb4786669a62e25b36bf3`: 30/55/213 placement, **108 sampled exact merges** (2,278,400 floats and 665,886 masks), 80 images / 4800 words. 611 nonempty tile submissions over 220 layer calls. 1,024,609 of 6,643,680 prefill routes served; cutoff 0. All 40 exclusive hot-home and serial assignments checked. The IQ1_M build does not emit the STQ dynamic occupancy snapshots.

The next cold start, the installed Phase 13 forward control, failed the NVMe temperature check during loading before Ready. No requests or routes ran. The observer enforces valid positive readings strictly below 80 °C but does not record the failing sample, so the exact temperature is unknown. It stopped the engine, which exited 0 and parked. No retry, no relaxation, and no further device use except postflight. No matched IQ timing, warm-decode or latency claim; neither 262K nor default 8K `speed2` changed. Any future comparison needs improved NVMe thermal headroom and a newly approved window.

## Disposition and release

**Neither candidate admitted.** STQ failed both prefill latency gates; IQ1_M has incomplete performance evidence. No rollout or promotion smoke was appropriate. Both private trees remain under `.scratch/T449/` for inspection. The deployed executables, Phase 22 stripe, shared bank and serving configuration are unchanged. Final host-only regression: 39 unit tests, 73 simulated merges per mode, STQ comparison replay and IQ1_M audit replay passed.

At 03:43:51 KST on 2026-12-29 the hardware window was closed. Eight automatic A+B KATs and eight explicit engine parks verified, including the stopped control. A/B idle with advancing heartbeats at 800 MHz, no 5090 compute clients, AER zero and journal check passed. Daily inactive; RTX 4060 Ti and ASR untouched, ASR active. All five deployed modes rechecked offline at both contexts. Home / ResourceVol free 204.70 / 189.80 GiB. All permits archived and the permission gate restored. Final receipt `.scratch/T450/closed.json` SHA-256 `ff2d5e165dafc48330f0d84bc27ff5ef6dec311d154324adc146282a48330208`. Less local prompt I/O alone did not offset the serialized work.
