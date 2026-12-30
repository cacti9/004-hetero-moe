# P150a serving · operator guide

**Preset 2 · STQ only (T479, 2026-12-29).** Choose `stq225-dual` for the RTX 5090 plus both P150a cards, or `stq225-stock` for the 5090 alone. Both use alias `deepseek-v4.1-flash-1214-stq-2.25bpw`. `--mode` is required; dual always selects the striped engine with automatic active canary unless explicitly skipped for debugging. No silent fallback. `speed2`, `mxfp4-dual` and `mxfp4-stock` are retired. [Disk and verification record](#preset-2-offline-retirement).

**[Phase 23](p150-phase23.md): retain the existing long-prompt policy.** The 2048-row tile candidate passed sampled parity but slowed striped `stq225-dual` first-token latency at 8K (17.40→20.57 s) and on a synthetic 34,122-token prompt (16.25→38.73 s). Neither candidate was deployed. STQ dual still bypasses the cards for prefill chunks over 2048 rows.

**[Phase 22](p150-phase22.md): `stq225-dual` now stripes cold reads across both NVMe drives.** Keep the 71.454 GiB `~/p150-stq225-stripe/odd-experts.bin` on Home and the original pack on ResourceVol. At 262K configured context it beat T437 (53.34 vs 51.36 warm tok/s, 200.36 vs 226.23 s per session). GPU placement differed. An extra same-boot unstriped control stopped at the NVMe thermal guard. Both striped serving contexts passed authenticated smoke checks.

**[Phase 18](p150-phase18.md): `stq225-stock` and `stq225-dual` are opt-in.** At 8K the two cards increased warm decode from **17.75 to 39.58 tok/s** and cut total session time 40%, with about 14 s longer startup. Dual reached **40.08 tok/s** at 262K configured context. Both modes accept `8192` or `262144`, require 80 GiB available and use alias `deepseek-v4.1-flash-1214-stq-2.25bpw`. No STQ answer-quality result.

## Start and stop

[Phase 21](p150-phase21.md): dual starts and `--check` now actively test both cards under the serving locks before loading weights. Standalone: `scripts/check_p150.sh` (or `--card A` / `--card B`). The pair took 0.656 s. Stock modes do not open cards. `--skip-canary` is for debugging only, never a remedy for a failed test. Stop and investigate any failure; PCI recovery is manual only.

Obtain explicit hardware permission before any preflight or launch. Run from this lab on the qualified machine as the deployment account, not root. No download or installation needed.

```sh
# STQ 2.250 bpw: choose one. Stop with Ctrl-C before changing modes.
scripts/serve_p150.sh --mode stq225-dual --check
scripts/serve_p150.sh --mode stq225-dual --max-context 262144 --vision dynamic
scripts/serve_p150.sh --mode stq225-stock  # 5090 only, 8K by default

# Alternative port and persistent key
scripts/serve_p150.sh --mode stq225-dual --port 18943 --api-key-file "$HOME/.config/basalt/key"
```

Wait for `Ready:` (~36–37 s striped dual, ~24 s stock). The launcher prints the URL, model alias and **key file path**, never the token. `--port` defaults to `18942`, strictly on `127.0.0.1`; change the client URL when overriding it. One user, one concurrent request. Defaults: `--max-context 8192 --vision dynamic`; benchmarks used `--vision off`. A 262K configured window is not a full-window benchmark.

The default is a fresh session token. For a persistent token, supply an **existing regular, user-owned 0600 file** with a nonempty ASCII bearer token on its first line. Symlinks are rejected. The supervisor takes a private snapshot for Basalt, removes the snapshot on exit and never modifies the supplied file. Restart to pick up a rotated key. The snapshot can remain after an unclean kill; protect the private session directory.

In another Bash shell, set `keyfile` to the printed key file path. Example for the default port:

```bash
printf 'Authorization: Bearer %s\n' "$(head -n 1 -- "$keyfile")" | \
  curl --fail --silent --show-error -H @- -H 'Content-Type: application/json' \
  http://127.0.0.1:18942/v1/chat/completions \
  -d '{"model":"deepseek-v4.1-flash-1214-stq-2.25bpw","messages":[{"role":"user","content":"What is 12 plus 7?"}],"max_tokens":32,"temperature":0,"chat_template_kwargs":{"enable_thinking":false}}'
```

Stop using **Ctrl-C** or send **SIGTERM to the foreground launcher PID**. Wait for `Both P150a cards parked.` or `Stock server stopped.` before a new run. A stop during initialization is deferred until startup completes so the normal close path can run. If the foreground process was lost, use `systemctl --user stop p150-daily.service` to request a supervised stop. Do not kill the worker or reset the card. On a failed park or driver fault, stop for hardware requalification; do not bypass the guard. A clean reboot alone does not require editing the launcher. No guarantee of cleanup under SIGKILL, power failure or hung firmware.

`~/ResourceVol/p150-serving/sessions/<mode>-<timestamp>/` is private. Check `service.log` and `.cache/basalt/*/engine.log` there if initialization fails. Treat session data as sensitive. The ephemeral 0600 `api-key` is removed on normal shutdown; logs and caches remain for diagnosis.

## Preset 2 offline retirement

T479 removed the two Home MXFP4 shards and directory, the deployed IQ1_M reflink, the three retired runtime trees, `native-{active,pack}.json`, `iq1-active.json`, `phase13/` and 18 exclusive retired trial/control binaries. Historical [Phase 20](p150-phase20.md), [hybrid](p150-phase15.md), [native stripe](p150-phase16.md) and [Hessian](p150-phase17.md) results remain available. Old build/release scripts may require retired paths; they are not serving instructions.

| Available space (GiB) | Before | After Btrfs sync | Change (bytes) | Change (GiB) |
|---|---:|---:|---:|---:|
| Home | 204.359638 | 680.030445 | +510,747,639,808 | +475.670807 |
| ResourceVol | 134.517910 | 135.473511 | +1,026,068,480 | +0.955601 |

**476.626408 GiB net**, not the sum of apparent file sizes. The deployed 241,049,124,689-byte IQ1_M file had **zero exclusive data bytes**. The original `.scratch/T050` checkpoint and distinct `.scratch/T212` L0 research derivative still share most extents. Both were excluded from this deletion plan pending separate authorization. Free-space deltas include concurrent filesystem activity and metadata, not guaranteed physical attribution.

Before unlink: active paths and receipts checked, separate inodes, single-link files, mount and identity pins, `fuser -I` and `lsof` clear, nonblocking serving/download/file locks, second `lsof` excluding the inspector, exact plan rechecked. Scratch ELF extents verified exclusive by FIEMAP. Preserved inventory unchanged across removal, including both STQ trees, T400, Phase 22, T436 rollback, seals and canary. `.scratch/T479/done.json` SHA-256 `23bedce344c3b7eee4d94844e2a9d04060af7aebbcfa19b39e61a1f3d1cb2ef4`.

Offline verification: `python3 -IB -m unittest discover -s probes/bh_p150 -p 'test*.py'` (40 tests), plus `python3 -IB probes/bh_p150/test23.py` (73 STQ CPU mock merges). Both contexts on both profiles passed installed artifact checks and mocked preflight, including dual-only canary invocation and failure veto. No live `--check`, device, model run, service control or ASR change. Hardware gate remains active.

## Historical measurements (including retired profiles)

| Configuration | Resident budget GiB | Warm tok/s | Short / 2k / 8k TTFT s | Final PSS GiB | 48-task passes |
|---|---:|---:|---:|---:|---:|
| IQ1_M stock (reference) | 59.50 | 55.68 | 1.59 / 17.89 / 14.25 | 63.50 | 20 |
| **speed** · IQ1_M single | 59.50 | 81.33 | 0.86 / 10.94 / 14.57 | 63.57 | 25 |
| **speed2** · IQ1_M dual | 59.50 | **100.31** | 0.62 / 7.35 / 15.36 | 63.56 | 21 |
| **ram** · IQ1_M single | 53.50 | 74.41 | 0.98 / 13.12 / 16.08 | **57.71** | not tested |
| **ram2** · IQ1_M dual | 53.50 | 92.03 | 0.73 / 8.71 / 16.59 | 57.71 | not tested |
| **ram2-lite** · IQ1_M dual | 39.50 | 71.01 | 1.11 / 14.92 / 20.24 | **43.61** | not tested |
| **stq225-dual** · 8K | 59.50 | 39.58 | 3.40 / 29.51 / 30.46 | 63.28 | not tested |
| **stq225-dual** · 262K | 59.50 | 40.08 | 3.05 / 29.78 / 30.57 | 63.29 | not tested |
| **stq225-stock** · 8K, solo 5090 | 59.50 | 17.75 | 6.74 / 45.39 / 30.06 | 63.28 | not tested |
| **mxfp4-dual** · 8K | 59.50 | 18.97 | 5.40 / 29.04 / 38.39 | 64.92 | deferred |
| **mxfp4-dual** · 262K | 59.50 | 18.81 | 5.40 / 27.82 / 37.69 | 64.95 | deferred |
| **mxfp4-stock** · solo 5090 | 59.50 | 9.09 | 8.74 / 63.66 / 41.67 | 57.69 | deferred |
| iq2-stock · retired, solo 5090 | 59.50 | 33.17 | 2.98 / 21.43 / 15.40 | 64.26 | **30** |
| iq2 · retired, UD-IQ2_XXS single | 59.50 | 47.72 | 1.94 / 17.91 / 15.30 | 64.32 | 23 |
| iq2-dual · retired, UD-IQ2_XXS dual | 59.50 | 63.25 | 1.31 / 14.33 / 15.55 | 64.32 | not tested |

MXFP4 stock is from [Phase 12](p150-phase12.md), dual from [Phase 13](p150-phase13.md). Both request 59.50 GiB and reserve 2,496 MiB VRAM. Stock uses 72 RAM homes, dual 82. Dual measured 4 primary + 12 copy slots at 8K and 16 dynamic copies at 262K. Expect substantial SSD reads even on dual. The other peer speeds pool two starts per mode from [Phase 9](p150-phase9.md) or [Phase 11](p150-phase11.md) for `ram2-lite`. Stock references and earlier answer scores come from [Phase 6](p150-phase6.md) and [Phase 7](p150-phase7.md). In Phase 9, dual cut request reads by 36–39% vs single but took longer for the full 17-request workload at every budget. Those session totals used the old loader. IQ1_M dual won 5 tasks, lost 9 and tied 34 vs the earlier single run. Treat dual as a throughput option, not a quality upgrade.

PSS is not a hard memory limit. Both STQ modes require **≥80 GiB MemAvailable**, `MemoryMax=82G`, `MemorySwapMax=0`, a 60 GiB free space floor on both volumes and a 12 GiB live host-memory floor. Admission does not guarantee successful loading on a busy desktop. Warm gains do not imply faster 8K prefill.

The 48-task tests used the same frozen prompts and private Python tests, exact math and API keys, one generation per arm. IQ2 hot won 2 tasks vs IQ2 stock, lost 9 and tied 37; 19 vs 8 responses reached the output cap. Do not describe this trade as quality-neutral. SSDs, backbone weights and chat templates differ across packs.

## Deployment and safety

- [Launcher](../scripts/serve_p150.sh), [supervisor](../scripts/p150_service.py), [historical installer](../scripts/install_p150.py). `~/ResourceVol/p150-serving/v1/` holds the runtime trees, serving venv, canary and dual bank at `T400/dual_hot/`. `pins.json` provides the runtime hash template and interpreter pin, `fast-pins.json` records loader provenance. Neither enables historical modes or requires their files. Dual starts require both serving locks. Do not run other lab jobs concurrently.
- All large payloads were fully SHA-256 verified at deployment. At startup the supervisor verifies the local manifest digest `f288059e636bc6e6e3f842ab2199910af4886a1502ba6306ed8abb1ec3ada0ca`, executable, runtime tree, interpreter and venv hashes and payload identity (filesystem UUID, inode, size, modification and change times; device number also checked within a run). Large files are not rehashed per request or per launch. This is a local change guard, not signed provenance. Reinstalling or moving files requires fresh verification and pins. The initial installer refuses to overwrite v1; the separate pinned migration replaces only peer ELFs.
- Phase 8b added only the T041 stock runtime (`--add-stock`), not another copy of any pack or bank. Its ELF SHA-256 is `303f6aba860d258598dd2326c1c3eb796aa7bdd007a2be461c2785a58ba61422`; its frontend/assets/profiles match the pinned `speed` tree byte for byte. The old `iq2-stock` mode was retired with its pack in Phase 12.
- **5090 only** via CUDA UUID; the 4060 Ti is not selected. ASR status is informational, never changed. All modes check GPU headroom, AER, host memory, disk, kernel faults, artifact pins and loopback port. No core dumps. **Card A = `0000040331924050`, B = `000004033192413D`.** All peer modes require A and B. Neither PCI address nor Linux node index is a card identity. The launcher resolves the serial, verifies node type and major:minor with sysfs, and checks the exact engine FD set. The engine cross-checks KMD PCI identity before programming. Missing, duplicate, wrong-type or changing bindings block operation. The post-rescan mapping A → node 1, B → node 0 passed [Phase 9 qualification](p150-phase9.md); the earlier B fault remains unexplained. Never rescan or unplug during use. Firmware 19.17.1.0, P150a type, DMA/DMA-FQ, x4 16 GT/s link, zero AER and trips, temperature below 80°C, idle clock 800 and device availability remain mandatory.
- **Kernel policy:** scan the current boot for AER, Xid, IOMMU/DMAR faults, AMD-Vi events, OOM kills or Thunderbolt disconnects. Benign device information does not block launch. Only on boot `da683e86-79ba-4b3e-8042-77ab483460b4`, start at `@1798249990` and exempt once each the exact operator-approved T374 card-1 fault at `1798249995.919659` and T382 deliberate replug at `1798256583.003345`. Any change or repeat blocks. On every other boot, scan the entire current boot with no exceptions. Missing or unreadable kernel history fails closed.
- T398 replaced only the three original peer executables, after a byte-identical control relink. The [installer](../scripts/install_p150.py) pins those replacements separately from the original `pins.json`. The stock image did not change. Use the launcher, not archived numeric-device lab probes.
- STQ dual uses duplicate-first RAM eviction. Prefill eligibility is **per chunk** ≤2,048 tokens.
- Dual modes require **both** cards; no silent fallback. A owns the even layers and B the odd layers, 75 experts per layer (ranks 55–129). `--add-dual` installed the verified 59.72 GB combined bank at `T400/dual_hot/` under v1 and the three dual runtimes. `dual-pins.json` SHA-256 `06b613e6c591bfb80d8639e9c6f02bed791651f281be66b2857825a9a93d8a0a`. If a fault occurs, stop and review it; the post-rescan pass does not explain the previous fault.

## Phase 18 deployment · T436

[STQ profiles](../scripts/p150_stq.py) use the verified 311.12 GiB single-file STQ v8 pack in `~/ResourceVol/p150-stq225/`. The `stq225-stock` runtime is T041; `stq225-dual` is the T447 overlay in `v1/phase22/stq225-dual`, with T434 retained for rollback. It reuses `v1/T400/dual_hot/`. Both pin 140 RAM homes per layer, 2,304 MiB VRAM reserve and a 54-slot ceiling. The benchmark measured 32 total GPU slots at both contexts on dual. All ten then-installed modes passed preflight at the STQ rollout. All four STQ mode/context combinations passed an authenticated text smoke with dynamic vision enabled (31 total GPU slots); stock opened neither card, dual parked both on exit. The 8K comparison used two windows, same placement and workload, with stock reverse in the second window. The 262K benchmark uses the same prompts up to 8K; it does not measure a full 262K prompt. [Results and receipts](p150-phase18.md).

## Historical Phase 13 deployment · T416 (retired)

`v1/phase13/` supplied `mxfp4-dual` and `speed2` above 8K (8K `speed2` used T407). No replacement packs or banks. The three live smoke checks passed with the printed aliases and clean dual park. [Performance, resource limits and receipts](p150-phase13.md).

## Historical Phase 12 deployment · T412 (retired)

`v1/native-active.json` pinned both runtimes, the pack receipt, parity, speed and the explicit deferred quality status. The launcher used both original files in `~/p150-mxfp4/` and the existing `v1/T400/dual_hot/` bank for dual only. All seven preflights passed. Both native launcher smoke tests returned HTTP 200 `19` with zero drops and exited cleanly on SIGTERM. Stock opened neither device; dual opened A and B only and parked both. Avoid `tt-smi` and other device probes during exclusive tests: even a telemetry open can invalidate their device-access evidence.

## Historical deployments (retired modes included) · Phase 11 / T408

`--add-lite` added only `ram2-lite/`, using the existing IQ1_M pack and T400 bank. `ram2-lite/bin/basalt` SHA-256 `7723528884a7dacc694e64bb0f1a83dd229a91427de55e95c29eb523b2d979d5` is pinned separately from the unchanged T407 manifest. The same concurrent loader, serial binding and duplicate-first policy apply. All 40 layers checked: 30 primary GPU, 141 RAM, 75 P150a and 138 file homes. Benchmark peak 68.89 GiB including cache. Eight preflights passed. Launcher Ready **36.47 s**, authenticated HTTP 200 with `19`, zero drops, dual park and exit 0. [Benchmark, safety checks and receipts](p150-phase11.md).

## Phase 10b deployment · T407

These are the Phase 10b pins (IQ2 entries now inactive) under `~/ResourceVol/p150-serving/v1/<mode>/bin/basalt`. `--fast-upgrade` published the six-mode set under both peer locks. The launcher requires the complete `fast-pins.json` (SHA-256 `92a5b2c1725487d0a9daa9f2c8b703a1a2f4fbd901f7a68e123859caf0e7faad`) for every peer mode. `iq2-stock` does not depend on it.

| Mode | Ready s | ELF SHA-256 |
|---|---:|---|
| `speed` | 39.27 | `54a3f1a5f2d3dcd14897c7ee4030803304cbdf7983aae8d2e0e8dde231287c03` |
| `ram` | 36.07 | `86fa6e648715be88c77b7518720f797380c5f68251554f19894385295014007e` |
| `iq2` | 36.47 | `727ec80a8c693f5c4cbe0d4552d2beb198408bc9e33ac37b40a67cfb9f4d18b4` |
| `speed2` | 44.88 | `2d4e729cf6861366854ea4d147503f4f529d69dbfb87c0d0119ce5a738211728` |
| `ram2` | 42.88 | `9e30b6ac53c9fefeb6d9e810a987486780c5212facc08cbc001e54c30652c168` |
| `iq2-dual` | 36.07 | `106aefc80df17158fee470964a3ed8f801e29b38ce42f07e649a811018ae12f1` |

All seven preflights and seven offline tests passed. Each upgraded mode ran once through the public launcher, returned authenticated HTTP 200 with `19`, verified only the requested devices, dropped zero routes, parked on SIGTERM and exited 0. No new kernel faults or AER events. [Receipts and methods](p150-phase10.md). Earlier launcher timings below are historical.

## Phase 9 verification · T398–403

Seven preflights and six offline tests passed. On the swapped nodes, `speed` opened A alone. [Dual launcher checks](../probes/bh_p150/smoke9.py) on port 18948 observed only the two requested serials, authenticated HTTP 200 with the correct `19`, no drops, clean dual SIGTERM park, key removal and exit 0. Ready times: `speed2` 112.50 s, `ram2` 111.30 s, `iq2-dual` 100.89 s. Receipts in `.scratch/T398/speed.json` and `.scratch/T403/{speed2,ram2,iq2-dual}.json`. Post-test `speed2 --check` passed, `p150-daily.service` inactive, ASR active.

## Phase 8b verification · T397

All four `--check` calls passed. Six [offline tests](../probes/bh_p150/test_daily.py) covered clean and faulty simulated boots, strict exception matching, swapped card identity, mode limits, inactive ASR, key safety and port bounds. No real reboot or ASR change was performed. [Live checks](../probes/bh_p150/smoke8b.py) used one authenticated request each, no throughput reruns:

| Mode | Port | Ready | Request and SIGTERM |
|---|---:|---:|---|
| `speed` | 18946 | 69.27 s | HTTP 200, correct answer, zero drops, exit 0, card 0 parked, persistent key unchanged |
| `iq2-stock` | 18947 | 15.66 s | HTTP 200, correct answer, zero drops, exit 0, ephemeral key removed, no peer |

For stock, inotify watched both device inodes and `/dev/tenstorrent` throughout startup, inference and shutdown. **Zero device opens** were observed; the stock ELF positive control fired. The ready check also verified the live pack and binary, no TT descriptors and no peer logging. Receipts: `.scratch/T397/{preflight.log,speed.json,iq2-stock.json}`. No daily service left running. ASR remained active.

## T396 original three-mode launcher acceptance

[Smoke client](../probes/bh_p150/smoke8.py) ran each mode through the public shell entry point. All rejected an unauthenticated request with HTTP 401, returned HTTP 200 and the correct `19` to the authenticated `12 + 7` request, ran both peer paths, dropped zero routes and exited with status zero. The following are **launcher** timings, not throughput estimates.

| Mode | Ready s | Signal | P150a decode / prefill pairs | Confirmed park |
|---|---:|---|---:|---|
| speed | 68.06 | SIGTERM | 47 / 462 | yes |
| ram | 68.08 | SIGINT | 46 / 467 | yes |
| iq2 | 58.88 | SIGTERM | 49 / 459 | yes |

Receipts: `.scratch/T396/{speed,ram,iq2}.json` include session paths and engine log hashes. After the tests neither device was held, ASR was active, the key files were gone, and a fresh `speed --check` passed. No server was left running. ResourceVol had 305 GiB free, home 487 GiB.
