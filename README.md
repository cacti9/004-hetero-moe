# 004-hetero-moe — Heterogeneous NVIDIA + Blackhole MoE Lab

> **Looking for the clean, distilled summary & coding-agent toolkit?** Start at **[cacti9/nvidia-tt-hints](https://github.com/cacti9/nvidia-tt-hints)**.  
> This repository is the **full raw lab archive**: firmware patches (`probes/bh_p150/`, `probes/bh_nano/`), serving & canary scripts (`scripts/`), phase-by-phase experiment reports (`reports/`), and research notes (`research/`).

**[Operator guide and disk reclamation](reports/p150-final.md)** — Only two STQ 2.250 bpw modes remain. With hardware permission, use `scripts/serve_p150.sh --mode stq225-dual` for the RTX 5090 and both serial-bound P150a cards ([Phase 22](reports/p150-phase22.md), requires the 71.454 GiB Home stripe plus the ResourceVol pack), or `--mode stq225-stock` for the 5090 alone. Both accept 8192 or 262144 context, `--port`, `--api-key-file` and `--check`. **Dual `--check` actively exercises both cards** using the automatic [Phase 21 canary](reports/p150-phase21.md); `scripts/check_p150.sh` runs it standalone. Preset 2 retired `speed2`, `mxfp4-dual` and `mxfp4-stock`. Earlier results below are historical.

**[Phase 10b: fast loaders deployed](reports/p150-phase10.md).** Pipelined loader plus concurrent dual-card writes cut `speed2` launcher Ready from 112.50 to **44.88 s** (concurrency alone cut `67.68 → 44.49 s` in a separate audit). All six upgraded modes passed live checks. Weight and reduction parity passed; greedy outputs are not repeatable even on the old binary. Adaptive DSpark stays unchanged.

**[Phase 9: dual P150a](reports/p150-phase9.md).** After the operator rescan, both cards passed qualification. A owns even layers and B odd layers. Two cards improved warm IQ1_M decode **81.33 → 100.31 tok/s** and IQ2 **47.72 → 63.25 tok/s**. With the previous loader startup took 43–44 s longer; dual IQ1_M passed 21/48 vs the earlier single 25/48. The 5090-only `iq2-stock` scored 30/48.

**[P150a-first plan](ADVICE.md) · [Phase 1: GO](reports/p150-phase1.md).** Both P150a cards closed cleanly; one card ran six resident full-width experts in 374 µs BFP4 or 231 µs BFP2_b at T=1. [Phase 2: BFP4 GSQ on, shared 4 × 576 layout](reports/p150-phase2.md). [Phase 3: live Basalt on 5090 + one P150a](reports/p150-phase3.md#t378--matched-serving-m18) — 1,500 resident experts improved warm coding decode **56.54 → 69.95 tok/s (+23.7%)** with 41.8% fewer logical refills. Startup and 8k TTFT were slower, PSS essentially unchanged.

**[Phase 4: one usable P150a](reports/p150-phase4.md).** With prefill limited to chunks ≤2,048 tokens, warm decode improved **57.24 → 69.27 tok/s** and 8k TTFT was within 0.20 s of stock. A smaller cache saved **5.79 GiB final PSS** at **60.14 tok/s**, but slowed 8k prefill. Stock remains the default and wins on cold sessions. Card 1 passed eight-channel BAR4 readback but was quarantined until Phase 9 after the unresolved IOMMU fault and BAR-only merge failure. 

**[Phase 5: 40 layers + duplicate-first RAM eviction](reports/p150-phase5.md).** Warm decode **57.32 → 77.21 tok/s (+34.7%)**, logical refills **−56.6%**. Global placement without the eviction change reached 69.05 tok/s. At 53.5 GiB, **70.42 tok/s and 5.80 GiB less final PSS** vs stock. Startup still costs ~42 extra seconds, and the fastest arm missed one rubric item out of 28. No defaults changed.

**[Phase 6: official FP4 hot experts](reports/p150-phase6.md).** Matched warm decode **55.68 stock → 76.43 cold → 81.33 tok/s hot** (+46.1% vs stock). Hot cut refills 61.8% vs stock. On 48 automatically graded tasks, stock/cold/hot scored **20/22/25**; hot vs stock won 8 and lost 3, not conclusive. Startup still costs ~42 s extra and 8k TTFT is slower. Card 1 was still quarantined in Phase 6.

**[Phase 7: IQ2 comparison](reports/p150-phase7.md).** IQ2 hot improved warm decode **33.17 → 48.17 tok/s (+45.2%)**, but passed **23/48** vs **30/48** for IQ2 stock. IQ1_M hot was fastest in Phase 7 at **81.33 tok/s**. The observed quality leader was IQ2 stock, not the hot configuration.

**[Engine A decision: keep stock ISTA IQ1_M + IQ4_NL](reports/engine-a-decision.md).** Q6_K Engram maintained warm coding speed (59.47 vs 58.99 tok/s) but did not improve generated answers (93/192 vs 94/192 correct across 96 prompts in two orders). See the [inference milestones](research/inference.md) and [research portfolio](research/portfolio.md) for context and deferred ideas.

- [Architecture trade-offs](architecture-search.md) — ownership, placement, communication and scheduling.
- [Constraints to challenge](research/constraint-breaking.md) — quantization, runtime, alternative workloads and quality.
- [Native quantization math](research/gsq-rco.md) — calibration, rounding ties and the difference between scale and direction.
- [Experiment evidence](research/experiments.md) — scoped results and limits, including unsuccessful experiments.
- [Initial plan](p150-moe-initial-plan.md) — historical starting assumptions, not the current decision record.

*Note:* Reports reference local build artifacts and captures under `.scratch/` (excluded from git) and are historical experiment logs rather than turnkey hardware launch instructions.

## Credits

- **[yunsooJ / DeepSeek-V4.1-Flash-1214-GSQ-RCO-QB2](https://huggingface.co/yunsooJ/DeepSeek-V4.1-Flash-1214-GSQ-RCO-QB2)** (`bh-gsq-tp4`) & **Tenstorrent** (`tt-lab`, Apache-2.0) — Bare-metal Blackhole Linux KMD + volatile L1 RISC-V firmware (`brisc_bh_gsq`) and 16×16 BFP4 quantization foundation that our patches extend.
- **[jesdga95/basalt](https://github.com/jesdga95/basalt)** (Jesús Gulfo, MIT) — Host CUDA SM120 inference engine and model packs used for all RTX 5090 baselines and peer hooks.
- **[SunandBean/heterogeneous-inference](https://github.com/SunandBean/heterogeneous-inference)** (MIT) — Independent NVIDIA + Blackhole MoE project consulted during architecture and Mistral 5 Nano exploration.
- **AI research & coding agents** (Antigravity, Pi / Gemini, Codex) — Executed bounded research, firmware patching, auditing, and verification under operator (`cacti9`) direction.
- **Upstream models & toolchains** — DeepSeek (`DeepSeek-V4.1-Flash`), Mistral AI & NVIDIA (`NemoChonk-Nano-95B-A7B-Preview`), ISTA-DASLab (`GSQ-RCO`), Tenstorrent KMD/SFPI.

## License

Licensed under the **[Apache License 2.0](LICENSE)** (`Copyright 2026 cacti9`, see [NOTICE](NOTICE) for required attribution and upstream third-party notices). Upstream software and model weights retain their own licenses and are not redistributed here.

