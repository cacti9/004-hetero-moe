# M57 · Nano N1 — offline build and decision

**Ready to request one gated N2 window, not cleared to run.** No silicon, GPU, service, PCI recovery, downloaded model, deployment, public release or throughput result in N1. No changes to STQ, the serving launcher or deployed v1. Final filesystem snapshot: 630.638 GiB available on Home, 332.200 GiB on ResourceVol (60 GiB minimum each). [Source deltas and reproduction](../probes/bh_nano/README.md) are private; [nvidia-tt-hints](../nvidia-tt-hints/README.md) is the separate public-facing draft.

## Frozen inputs and outputs

Basalt `b9761d8d944888a0b8de5b568f7e4b24e1f1580d`, GCC 16.2.1, nvcc 13.5.79, CMake 4.5.2, Release `-O3 -DNDEBUG`, CUDA architecture 120, `BASALT_MODELS=mistral5`. CUDA ABI execution/native detection disabled. 313 stock steps. Dual replays the same stock recipes for five changed C++ units, reuses unchanged objects, adds host peer/device/quant/embedded firmware and dynamic libcrypto for bank digest verification. No GPU binary executed, even for help. The named engines share the same `data/` sibling of `bin/` including profile and MTP vocabulary.

| Artifact | SHA-256 |
|---|---|
| `~/ResourceVol/basalt-daily/models/Mistral-5-Nano-Preview-MXFP4.basalt` (read only; 59,214,119,810 bytes) | `a4112e8130f4ac34979a4e3b41ef93327786e5cb85a8ccc64d8a25a653fcc200` |
| `~/p150-nano-bank/A.bin` | `a7212a716fe83610d80ed8a770f2cbcbe6d1ac499e31f522dc96ae98b621fb06` |
| `~/p150-nano-bank/B.bin` | `2915928be1274f719d45bc352ff45732154920abfb4da9ac2a8ce47dc1ac0611` |
| `~/p150-nano-bank/manifest.json` | `50a080ba2a99a1ec288bc66a826ed9fb2d33605f84b213039b59b550eee90562` |
| `.scratch/T481/bh/build/brisc_bh_gsq.bin` (volatile, 115648 B) | `49066e65f0cb06ba05d5d118704307cac31e8853c5e3d92e3d3733e316c29432` |
| `.scratch/T489/nano_kat` | `bdb1b8fcb10488a0f54da95ae7ecea179b2b21f1ce97532428369f4d6b67b923` |
| `.scratch/T484/bin/basalt-nano-stock` | `3990372e121f0820247782673eb9e3491e6810eebcdf2c3dd4af06cd6a2845d2` |
| `.scratch/T484/bin/basalt-nano-dual` | `58f91c450d74665fc0191f9f570acc9a021ddb93a926fe136015d0457579db51` |

Use the final T490 build, **not** the earlier T481 test image or intermediate dual link. Receipts under `.scratch/T490/`: `rebuild.log`, `link.log`, `cpu-kat.log`, `merges.log`, `runtime.sha256` (relative to T484), `sources.sha256` (lab root), `kit.sha256` (kit root), `tokens.log`. Source manifest SHA-256 `1a80f8dd17ccd6a38a2597310b02a61c0c6ecc599ac2738068032fa49422a8bb`. Applying both patches to fresh baseline files with zero fuzz matched all eleven edited files byte for byte. The linked overlay was compared against all six staged source files.

## N1a · Volatile firmware, packetization and probe

[Raw firmware notes](../probes/bh_nano/T481/notes.md) · [driver notes](../probes/bh_nano/T482/notes.md) · [KAT receipt contract](../probes/bh_nano/T489/README.md). Dedicated command 13, not SwiGLU. Replaces an unused indexer in this **private** overlay. W1 4096×768, `max(0,16*tanh(u/16))²` via SFPU, hidden rounded to BF16, W2 768×4096, final weights applied once into FP32. W1 owns 3 strips on tiles 0–15, 2 elsewhere. Only 48 tiles own W2; all 120 must join. Two 64 KiB hidden stages prevent the next expert overwriting a slow reader. Full T=1..32 split into disjoint windows of at most 8 rows, stable grouping by expert per window, at most 80 entries (7712 bytes). No promise of weight reuse across windows or different experts.

`make nano-test`: layout, malformed packets, L1 bounds, ARC scratch and forbidden FP instruction checks pass. Stack audit 1008/7168 B. Scalar interpretation of 94 emitted instructions with ideal reciprocal seed: sampled max absolute error 0.00031168 before BF16. No SFPU timing/rounding, NoC ordering or packed matmul claim. Independent T491/T492 reviews prompted per-worker stack checks **before** final publication; boot-only slave status was stale. Host poisons each DMA output before dispatch and disallows re-init. Packetizer: 9600 CPU packets, all 7168 slots × 120 tiles × two runs, invalid bounds/routes and serial policy. Synthetic CPU KAT: eight batches including 80 disjoint singletons and 44 alternating grouped/singleton entries, sparse row 7 and last slot. Timeout, nonfinite, lane, scale, worker and park failures rejected. Silicon thresholds remain unvalidated.

## N1b · Precision before capacity

First routed ordinal 0 = `blk.5` (first `E` at pattern index 6). Direct split-half E2M1 + per-32 UE8M0 conversion to native 16×16 GSQ BFP4 strips. [Frozen protocol](../probes/bh_nano/T483/freeze.md): seed 483001, 64 synthetic inputs (32 Gaussian, 16 sign, 16 Student-t4), actual RMS normalization, latent projection, router and bias. Selection uses biased sigmoid; final FP32 weights use selected **unbiased** scores normalized and scaled by `3.1600000858306885` from metadata. No extra scale. Compared weighted latent against decoded MXFP4 with FP32 dots and exact softcap before latent norm/up.

| 316 distinct routed experts | median relL2 | worst relL2 | median cosine | minimum cosine |
|---|---:|---:|---:|---:|
| GSQ BFP4 | 8.306898% | 9.580727% | 0.99729145 | 0.99626784 |
| + BF16 input/hidden rounding proxy | 8.299837% | 9.602579% | 0.99729402 | 0.99626856 |

All 64 passed both 10% / 0.99 cuts. Separate zero, endpoint basis and large alternating edge checks passed. Not real activation traces, held-out answers or full-model quality. Only after PASS: 14 × 512 slots per card, 25,367,150,592 B each, **47.25 GiB total on Home**. `slot=(ordinal//2)*512+expert`; eight channels of 442368 B/slot each (32 W1 then 6 W2 strips), contiguous pool [512,3536) MiB/channel. Wide bounds checked; relative deltas can exceed signed 32-bit. Full post-write SHA readback, independent 19,712 column-group reconstructions across all ordinals for experts 0/511 and every strip chunk, all eight original section hashes verified. `.scratch/T483/{gate,build,verify}.log` and CSVs retain evidence.

## N1c · Matched build, not yet a matched run

[Split and limitations](../probes/bh_nano/T485/README.md). GPU 0 + host stock vs the same pack with **all** 28 decoder routed layers assigned by ordinal (even serial …4050 / odd …413D). No duplicate local trunk expert bank. The extra MTP layer 28 stays in a 512-home GPU-only tier, reserved but unused for `--spec 0`. `--spec 4` means an anchor plus up to three proposals, not four guaranteed accepted drafts. Main verification and text prompt windows use the peer. Shared branch, router, latent-down, latent RMS norm and latent-up remain local. No local decoder fallback. Costs include disabling main decoder capture, synchronized host transfers and 16-row prompt windows; these changes may dominate any RAM relief. This is a system comparison, **not** isolated device speed or identical arithmetic.

Mock bridge: 5600 calls / 11200 stream fences, both spec modes, B=1/2/4/8, multi-chunk and injected failures. Independently, real peer session + packetizer feeding CPU slot mocks: 896 merges across 28×32 shapes, 20 mutations rejected by guard or independent unpacketized oracle, including dropped, duplicated, wrong or reweighted slots, dirty/missing lanes, empty/oversized calls and nonfinite abort. ASan/UBSan rerun passed. Four lock, preflight and receipt test groups passed. Mock tests cannot prove actual engine admission, numerical correctness or shutdown.

## N1d · Standalone draft

11 cards, each `scope`, `witness`, `reopen_if`, with prior execution or CPU evidence; Nano lessons explicitly offline. Nano pack tokenizer and Basalt cased pre-tokenizer: 288-token INDEX, 301–480 tokens/card, largest two plus index 1214. `python3 -IB -m unittest discover -s checks` from the kit: **21 passed**. Local links, routing and identifying-path checks passed. Nine matched historical comparison rows; no substitution of BH-only or historical controls. The requested ~200 µs `ttnn.generic_op` + trace timing lacks a corresponding receipt here. The card calls it a hypothesis, not a measurement; actual blocking mesh and KMD echo results have different semantics. No push, version tag, blind eval or Nano benchmark yet.

## N2 handoff — permission required

1. Operator must authorize a single exclusive RTX 5090 + both P150a window and stop the daily Nano service. Do not touch ASR/4060 Ti or STQ. Prepare a separate direct-engine supervisor; no N2 launcher is enabled here. Recheck source SHA, immutable receipts, filesystem reserve, model inode/stamp, GPU identity, temperatures, openers, PCI/journal and both locks before any load. Hold locks through independent postflight. Use the existing guarded KAT and then `nano_kat` sequentially for A and B. Require 61,440 finite lanes/card, worst row relL2 ≤0.03 and peak/RMS ≤0.15. Abort before banking on any failure.
2. Launch direct engines, not `basalt-bench` (serial slot 0; parent may ignore an engine error). Use the literal source path, one visible GPU, fresh sessions, no cross-arm disk or prefix reuse, identical prompts/limits/greedy policy, disabled suffix lookup, `--max-running` 1/2/4/8 × explicit `--spec` 0/4. Actually overlap independent requests; validate active slots and drafts offered, accepted, and per-arm token counts. Width histograms include prefill, **not** proof of concurrent decode. Record TTFT, warm generation per stream and aggregate, RSS/PSS, load, wall time, errors and parks. No imputed missing arms.
3. Dual needs both serials in `BASALT_BH_SERIALS`, `BH_VERIFY=1`, inherited lock FDs `NANO_LOCK` and `NANO_LEGACY` in Phase 21 order. The engine itself runs the pinned Phase 21 KAT before opening its own devices; ~0.65 s is a historical observation, not a deadline. Require exact bank pins, three independent NoC word samples per slot/channel, 28 matching ordinal histograms and balanced card totals. [Receipt checks](../probes/bh_nano/T490/receipts.py) check the actual child status and combined log. Normal QUIT and explicit checked park are required. Any fault, missing receipt, nonfinite, guard violation or unconfirmed teardown is a **terminal stop**, not an automatic retry, reset or timer kill. A timeout park is not proof of DMA quiescence.
