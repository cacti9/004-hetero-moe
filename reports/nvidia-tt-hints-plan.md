# NVIDIA + Tenstorrent Optimization Hints Kit (`nvidia-tt-hints`) — Working Plan

**Saved:** 2026-12-29 (before starting the `qfn` / `Qwen3.8-Flash-Next` journey)  
**Research basis:** [agent-library-research.md](agent-library-research.md) (C007 M54, 61 URLs) + *Beyond the Headers* / Alloy (`arxiv.org/html/2612.16421`).

## Goal & Scope
Build a tight, **Alloy-style, minimal-context kit specifically for coding agents doing heterogeneous NVIDIA (CUDA) + Tenstorrent (Blackhole) inference** — *not* a giant universal hardware compiler.

- **Target consumer:** Coding agents working on CUDA + Tenstorrent setups (PCIe or USB4), keeping working context `< 2K` tokens per lookup.
- **Core rule (Alloy style):** Only **execution-tested** optimization hints, runtime/composition traps, and adversarial verification witnesses — keyed by target, firmware/SDK, and explicit `reopen_if:` caveats so dead ends don't become blind dogma.

## Target Structure (Assemble & Polish After `qfn`)
```text
nvidia-tt-hints/
├── INDEX.md                 # ~300 tokens: symptom/task -> exact 1-2 hint cards
├── hints/
│   ├── link-and-overlap.md  # USB4/PCIe shared-cut contention, sync vs async join DAG (Phase 23)
│   ├── blackhole-layout.md  # 120-tile grid, Q=1 vs Q=4, 500-entry prefill cap, >2 GiB unsigned delta
│   ├── quant-and-banks.md   # BFP4 GSQ-on vs Phase 17 Hessian overfit, exclusive hot-band math, hybrid2 trap
│   ├── silent-faults.md     # Why tt_heartbeat lies, <1s 8-ch BAR4+DMA KAT canary, PCIe remove+rescan
│   └── cuda-tt-handoff.md   # Pinned staging, dirty-buffer zero-fill, no double-weighting, empty-tile judge bug
├── checks/                  # Tiny executable witnesses (dropped/doubled slot, dirty buffer, missing park)
└── cases/                   # Short receipts: DeepSeek-V4.1-Flash (Phases 1-23), Qwen3.8-Flash-Next (qfn)
```

## 3 Lightweight Habits During the `qfn` Journey
1. **No leaked DeepSeek / single-rig constants** in new `qfn` code — keep `model_config`, `rig_config`, and `peer_interface` cleanly separated.
2. **Capture 1 short (`< 500`-token) execution-tested hint card** whenever `qfn` uncovers a new CUDA + Blackhole trap, layout invariant, or falsified idea (with exact `scope`, `witness`, and `reopen_if:`).
3. **Defer full repo packaging** until `qfn` completes so every hint is battle-tested across *two* distinct MoE architectures (`DeepSeek-V4.1-Flash` 748B + `Qwen3.8-Flash-Next` 125B + 51B n-gram).

## Already-Proven Seed Hints from DeepSeek-V4.1-Flash (Phases 1–23)
- **Silent Tensix wedge (`Phase 19/21`):** `exit 0` + advancing `tt_heartbeat` + `0` AER does **not** prove finite output or clean park; run a `<1 s` 8-channel BAR4 + DMA known-answer canary before loading weights (`0.656 s`), recover wedged PCIe/USB4 endpoints with `remove` + parent `rescan`.
- **Synchronous prefill tiling trap (`Phase 23`):** `104/104` exact merges & `cutoff=0` still regressed 34K TTFT `16.25 → 38.73 s` (`+138%`) because `bh->finish()` serialized before local GPU/CPU FFN (`reopen_if: asynchronous overlap`).
- **Judge mutation trap (`Phase 23`):** `calls == tiles` wrongly rejects legitimate empty tiles (`621/640`); `calls <= tiles` silently accepts dropped work; derive expected nonempty count from routes/masks and test the judge against injected drops/duplicates.
- **Calibration trap (`Phase 17`):** Single-prompt Hessian-GSQ improved early layers (`−34.6%`) but overfit row-starved late layers (`+52.1%`, net `+22.0%` worse SSE); always include late strata + held-out prompts before converting a bank.
- **Asymmetric NVMe striping (`Phase 16/22`):** Striping across `Gen4×4 + Gen4×2` hurt decode (`18.97 → 14.96`); after moving `M.2_2` off shared USB4 lanes (`Gen4×4 + Gen4×4` = `13.54 GB/s`), odd-expert striping cut 2K/8K TTFT `−27%/−18%` and eliminated single-drive NVMe thermal trips.
- **Mixed-format boundary (`Phase 14/15`):** Moving hotter ranks (`17–54`) off GPU onto uniform `BFP4` (`hybrid2`) + 3-way quantizer mix slowed decode (`100 → 69 tok/s`) without proven quality gain; retired cleanly.
