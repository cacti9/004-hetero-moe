# Phase 19 — first decode after bypassed prefill

**19A update (2026-12-29 KST): both cold diagnostics failed. Hold B/dual serving pending investigation.** A five-token prompt reproduced nonfinite output. The long test hit a firmware completion timeout instead. Both cards are idle, but the long run did not certify clean parking. The permission gate is restored; no fix or rollout. Deployed v1 and active receipts unchanged.

## What failed

The two `speed2` sessions ending `1798467711835748936` / `1798467985340809645` and the `stq225-dual` session ending `1798468312617107632` report `bad BH output`. Their engine counters agree:

- Prompt 34,122; 34,121 prefill tokens in chunks 4,398 / 8,192 / 8,192 / 8,192 / 5,147. The first 20 layers process all rows; the last 20 process 2,668 / 0 / 0 / 0 / 2,668. Every nonempty group exceeds 2,048. This accounts for exactly `6 × 20 × (34121 + 5336) = 4,734,840` cutoff routes, no BH prefill calls.
- Only `5/12` decode routes served by BH: A (`…4050`) one call, three pairs; B (`…413D`) one call, two pairs. Combined with the source and failure point, this indicates layer 0 completed and layer 1 failed on an active singleton. The inactive-lane check cannot explain that singleton. Zero B join microseconds alone would not prove failure. The old logs don't show actual sequence numbers, routed IDs or bad BF16 words.
- The operator reported no AER/IOMMU faults and checked the source bank exponents. Finite activations (including BF16 conversion) and finite selected weights are necessary but don't verify their magnitudes, actual device bytes or intermediate results. Neither differing model names nor three identical failures establish a card defect.

## Offline trace

1. **Publication and join** (`.scratch/T441/audit.md`). The single-GPU path orders the normalized row, weights and IDs; the peer snapshots inputs and selected pairs before returning. `route_bh` bypasses each long group before submission. There is no outstanding BH prefill result to join. CPU acquire polling alone doesn't prove CUDA mapped-memory visibility. On error, `JoinWord` can release a queued GPU sum before the BH destructor drains it; `finish` can also throw after partially filling `bh_y`. This is a separate containment risk **after** failure, not a demonstrated source of the raw nonfinite. PID/FD checks race engine exit and descriptor closure; `engine changed` / `missing P150a FD` are consistent with secondary errors but cannot be dismissed without timing. Keep these guards.
2. **Host/loader** (`.scratch/T439/audit.md`). Independent per-card DMA mappings and completion storage start zeroed; firmware load sets `fast_seq=0`. Release before GO, MMIO fences, completion poll and acquire precede host copy. Firmware waits for output writes before signaling completion. An untouched fresh zero page is not NaN. This does not prove DMA coherence. `coverage.py` checked exact loader/dispatch address equality over 6,000 quarters per card: B layer 1 = global records 75–149, local experts 0–74, address per channel `0x14000000 + (4*r+q)*622080`, end `0x1f1fa800` exclusive. No gap/overlap; no fresh live readback.
3. **Firmware** (`.scratch/T438/audit.md`, with quarter correction). Three and two **logical** experts expand to **12 and 8** entries, respectively, each `n_tok=1`, not 3 and 2 firmware entries. All use the same down run. Both counts are multiples of four, so neither a zero-token prepack nor tail padding explains this command. With the default KSPLIT geometry, distributed clamped SwiGLU is expected: 36 strips of 16, H gathered by strip then repacked per quarter. `exp_negative` uses `-abs(g)`; ordinary finite moderate values should stay finite. The first non-ADD dispatch zeros accumulators; 80 tiles × 48 lanes plus 40 × 32 cover 5,120 outputs. Both 8 and 12 entries are enough for both stolen-strip peer contributions when steal is enabled. Actual data, tile sync and gather contents remain unverified. Integer FP32→BF16 rounding can turn an existing NaN into infinity or zero; that does not explain how the NaN arose. Do not mask the output check or assume a warm-up fixes the defect.

## Reproducible private diagnostic

- Clean SFPI rebuild under `.scratch/T440/firmware` from T368 including generated SFPU: 115,648-byte firmware SHA-256 `e3f8cdd5c1c7809e1a2498f3d0c919abc28b451f1ef8bbc2a70fc3d31af1d556`. Exact image occurs once in each pinned `speed2`, `ram2`, `ram2-lite`, `hybrid2`, `mxfp4-dual`, `stq225-dual` executable. This is embedded-image provenance, not live L1 readback.
- `probes/bh_p150/build19.py` relinked the original T434 archives and recompiled the untouched T407 device/peer objects; both controls matched deployed STQ ELF `1e4b2e1117452e6dcd8e62c6d4be2320983b78a20854364f0d04126507065aa0`. Private diagnostic ELF `d9240d5560989899eb412d9a8d7002b8525806b35106696a8f8aa40d611ce221`; build receipt `3d10cf790e4dd960ddddbcc3015c5308d8a8560d7a81b389ba6dea35159556a0`.
- `diag19.hpp` / `observe19.inc`: record actual dispatch sequence, layer, card, T, pf, selected IDs and exact hex weights, max absolute FP32/BF16 input, nonfinite/inactive counts and first eight bad words. On singleton failure, save a private 30,784-byte record with input, IDs, weights and raw output. After dispatch, compare master input/gather to host, inspect master H and prepack, sample FP32 owner accumulators. These are post-command snapshots, **not** proof of the first failing operation. The original fatal check and firmware are unchanged. Extra logging/reads can perturb timing.
- `request19.py` froze `hi` and a seeded synthetic system/user request (offline counts 5 and 34,122, latter root 4,398). Plan SHA-256 `7627fffa1f0481c3fb7b413fea07d95102c62a87512597f961d169007c6672a0`. Geometry, not the operator's private prompt or routes, is the target. Validate actual chunk/cutoff and sequence from logs; a different split or finite answer is **not** evidence of a fix.
- `python3 -IB probes/bh_p150/test19.py`: **4/4 passed**, including all 65,536 BF16 patterns, mock input/gather/pack/tile reads, failing-lane boundaries, exclusive record creation, replay record validation, request hashes, negative log fixtures and disarmed gate. `python3 -IB probes/bh_p150/diagnose19.py --check` passed both offline schedules. No engine was executed. Both volumes remain above the 60 GiB reserve.

## T442 — authorized diagnostics, 00:04–00:09 KST

Approval `97a8a9df-4826-4fa5-aec1-24e0a9f55dcc`. Two independent cold `stq225-dual` starts at 262,144 context, T400, `primary/slots/RAM=14/32/140`, vision off, authenticated synthetic text, maximum 16 generated tokens. Each start passed idle, device, driver and headroom guards. A=`…4050` at `49:00.0`, B=`…413D` at `19:00.0`. Both requests ended in error with **zero** generated tokens. Neither is a successful qualification.

### `hi`, 5 tokens, 0 reused

The first call used the four-row step window (`T=4`, `pf=0`, `seq=1` on both cards), **not a singleton**. Layer 0 on A returned finite output, with max |x| 0.557006061. Layer 1 on B returned **714 nonfinite BF16 words** with max |x| 0.927492082, max |BF16(x)| 0.92578125 and zero inactive nonzero words. Both cards had three logical pairs. B's routes in dispatch order:

| Row | Expert IDs | Weights (exact FP32 hex) |
|---|---|---|
| 0 | 381 | `0x1.ed8cccp-5` |
| 2 | 227, 343 | `0x1.87476p-3`, `0x1.9b538cp-3` |

Rows 1 and 3 inactive. The first eight failures were row 0, indices 752–759: `7f80 7f80 ff80 ff80 ff80 7f80 ff80 ff80` (±∞). These lanes belong to the third strip of output tile 15, not proof of where corruption started. `decode=6/48`, `prefill=0/0`. **Neither a long prompt nor exactly two pairs is necessary** for this error. The observer saves input and intermediate state only on failing singletons. The success-only log validator also assumed `T=1` for `hi`; it did not run because the actual stream failed, and must allow the observed short step geometry before reuse. The engine explicitly logged `BH parked all opened cards`; both devices passed idle checks before the next start.

### Synthetic 34,122 tokens, 0 reused

All five chunks and partial layer-20 cuts matched the original geometry. The server then reported `exec_moe_layer(DMA) fail/timeout chip=1 T=1 E=4 err=0xbad10002 wp=0x10101010`. This is a **different failure**, with four quarter entries (one logical pair) and no successful B return. No `BH19` result or final exposure line was produced. Layer, actual sequence and selected IDs cannot be read back from this log. The source predicts bypass from the observed chunk geometry; no final cutoff counter is claimed.

`device.cpp:2218–2234` reads tile 0's sticky error while waiting for DMA completion. `brisc_bh_gsq.cpp:139–145` defines `BAD10002` as the timeout waiting for register 63 after `TTI_STALLWAIT` and `TTI_SETDMAREG`. `fail_stop` writes the NoC command-buffer availability value into the waypoint, not a call-site address. This establishes a Tensix completion timeout, **not** a host DMA timeout alone, PCIe failure, a particular blocked operation, or a common root cause for the infinities.

### Safety stop and release

The long run logged `BH shutdown failure` after B's counters, before A's counters and before the explicit park marker. `global_peer.cpp:168–190` checks B workers before parking it; an exception skips the normal path. Owned active device destructors call `park()` before unmapping and closing. The normal dual park **cannot be certified** from the process exit. Neither the required bad singleton capture nor clean teardown was available: **no standalone replay, restart, reset or further device run**.

At 00:09:04 KST both card nodes had no openers, 800 MHz idle clocks and advancing heartbeats; RTX 5090 compute list empty, AER totals zero and kernel journal guard clear. Daily service inactive, ASR active. Both server exits were 0, both stream supervisors correctly rejected the requests. Maximum sampled card temperatures 66.171/63.479 °C, zero cgroup swap. Permits removed, runner disarmed. Closure `.scratch/T440/closed.json` SHA-256 `46a8fb3685acda44cdbc85c702320e124192c4d10fb5b0b1802dd81ddf440f74` pins the traces and engine/server logs.

**Recommendation:** avoid additional operator prompts on B or dual modes. Seek separate authorization for isolated card requalification before any model retest. The A/B runs used different layers and data, so they do not establish a physical card defect. Any future investigation should distinguish failed command launch/completion from invalid arithmetic by recording the dispatch before GO and marking individual firmware waits. No performance or quality result.
