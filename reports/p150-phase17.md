# Phase 17 · Full-row Hessian-GSQ for uniform BFP4

**Gate failed. Retain both installed banks.** Damped full-row feedback increased held-out SSE from **49,988.43 to 61,000.16 (+22.03%)** instead of reducing it by at least 10%. For all 54 matrices, the sampled baseline strips matched the deployed bytes. No Phase 17B build, swap, speed test or T391 run. No serving changes.

At handoff, both P150a cards were parked and idle, the 5090 had no compute process, and no new AER or kernel faults were detected. Daily serving was inactive, ASR active. All eight artifact checks and 12 offline tests passed. Postflight `.scratch/T429/post.json`. The overnight authorization has ended; further lab accelerator use requires fresh permission.

| Sample | Current GSQ BFP4 SSE | Hessian-GSQ SSE | Error change |
|---|---:|---:|---:|
| Layers 0, 10, 19 | 17,340.83 | 11,340.55 | −34.60% |
| Layers 20, 30, 39 | 32,647.60 | 49,659.61 | +52.11% |
| Gate | 22,832.45 | 28,260.12 | +23.77% |
| Up | 22,959.16 | 28,357.90 | +23.51% |
| Down | 4,196.83 | 4,382.14 | +4.42% |

All six prompts regressed in aggregate, including L8 (+2.15%) and L33 (+45.85%). Each sampled early layer improved, but each sampled late layer worsened. After compression there are only 2,668 calibration rows for 5,120 gate/up input dimensions. This is a plausible limitation of this single-prompt calibration, not proof of cause. Neither a universal failure of Hessian methods nor an answer-quality conclusion follows. No post-hoc selective bank was adopted.

CPU gate ran 48.42 s. `.scratch/T429/gate.json` SHA-256 `63804c63fa7f54e75faa07af038696c386a9e05625dfb31e4df61cbccbf5b00b`. Rows by network half and by matrix family are two different breakdowns of the same total.

## Verified live capture

The fresh diagnostic run completed all seven streams with 262,144 configured context, 0 permanent GPU homes, 16 copies and 82 RAM homes. 80 boundary images, 4,800 NOC words, 103 exact sampled reductions (416,334 masks and 2,053,120 floats), no conflicts or drops. Peak 78.62 GiB cgroup with 0 swap; minimum available 14.64 GiB. A/B peaks 69.12/67.07°C. Exit 0, both cards parked. The T429 audit is `49892064173ead8b3a829d64780d7b43b5d10fdcd8985f1d23c05b71f94af7de`; 84 files are bound by `.scratch/T429/capture.json` SHA-256 `e606da66de8b50d9ee159d1a88a9678bc2b98d29a194a6e3fde3dd080e97b7b3`. This is the **existing bank**, not a parity test of the proposed quantization.

## Protocol and scope

T428/T429, operator order `bcfbdeda` followed by `09547144`: prioritize the calibration gate, defer the three-arm T391 panel and any long T391 re-score. No download. The gate concerns **activation-weighted matrix output error**, not generated answers, logits or a runtime optimization. `hybrid2` uses the T417 ranks 17–91 bank. The installed native `mxfp4-dual` still uses T416 ranks 55–129, not the rejected T418 placement. The two banks overlap at ranks 55–91 only.

- [Capture build](../probes/bh_p150/build17.py) reproduced the T416 control first and relinked a private capture-only ELF `a760f2b77d4a580c22644f6a96e80496215d9ec71252a063c9a4f708af16a2e0`. Record actual complete prefill input tiles at the host peer boundary before dispatch, not generated decode states or synthetic vectors. Check file sizes, order, request boundaries and SHA-256. Use BF16 round-to-nearest-even at the peer input boundary.
- [Capture supervisor](../probes/bh_p150/capture17.py): a separate local 15,992-token code/report review request for calibration (payload SHA-256 `f8336a886f053e8fdbfd9aca0c07857ee7db0afa153415f83e4839413eb571cc`). No repetition of the held-out L8 request. The offline codec predicted 16,000, but the server counted 15,992, so the first live attempt failed the exact client length check and was excluded. Its engine exited 0 and parked both cards. Re-pinned only the observed length for this private protocol, keeping the request bytes and strict usage and tile checks. The initial preflight also caught a supervisor return-value check before any server launched. No T391 material was used.
- Six held-out whole prompts: S0, C13, R23, I43, L33, L8. Calibration uses 15,991 rows at layers 0/10/19 and 2,668 at 20/30/39 due to prompt compression. Validation uses 10,619 and 5,288 respectively. These are all captured prompt rows at each layer, not just rows routed to a given expert. Late-layer inputs are from the existing deployed mixed engine; this measures transfer to those inputs, not a simulated second inference with new weights.
- [Gate](../probes/bh_p150/gate17.py): ranks 17, 54 and 91 on each of those six layers, **18 experts, 54 matrices**. Read type-39 weights directly from T410 part 01. For each matrix sample eight evenly spaced groups of 16 output rows including both ends, retaining **all** 5,120 input columns for gate and up or 2,304 for down. Down inputs come from the full reference gate and up matrices with the runtime’s 10.0 clamps, SiLU, product and BF16 rounding. This isolates weight error in each projection; it does not propagate quantization errors from gate/up into the down comparison.
- [Quantizer](../probes/bh_p150/hessian17.py): the installed baseline is nearest-grid with GSQ exponent search enabled, not naive maximum-exponent rounding. Require byte equality to the corresponding installed BFP4 strips. The candidate uses the same 16-output-row shared exponents, sign/magnitude nibbles, and strip order. Form `H = XᵀX + 0.01 mean(diag(XᵀX)) I` on calibration rows, `UᵀU = H⁻¹` with upper triangular `U`. After quantizing column `j`, subtract `(w_j − q_j) / U_jj` times `U[j,j+1:]` from the remaining columns. Defer cross-panel updates to BLAS every 128 columns without truncating feedback. Synthetic tests checked the original C++ packer through K=2064, scalar feedback, full inverse factor, invalid inputs and a nonzero cross-panel update.
- Primary criterion fixed before scoring: sum `‖X_val (Wq − W)ᵀ‖²_F` over all sampled projections and held-out prompts, then take `1 − candidate / baseline`. Identical output counts make this the relative MSE reduction too. Require ≥10%, finite checks, no aggregate regression in either network half or any matrix family. This is a sampled deployment gate, not an independent estimate for every expert or domain.
