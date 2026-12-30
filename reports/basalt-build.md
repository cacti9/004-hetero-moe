# T041/A001 — Stock Basalt build for RTX 5090

**Scope:** pinned Basalt `b9761d8d944888a0b8de5b568f7e4b24e1f1580d`, unmodified source, DeepSeek V4.1 Flash enabled, Linux x86-64, discrete Blackwell (SM 12.0). No live GPU session, model load, server listener, package install, or download.

## Build and evidence

- Source: [`.scratch/T003/basalt`](../.scratch/T003/basalt), mounted read-only and checked against the pin. Build output and staged server distribution are under [`.scratch/T041`](../.scratch/T041). Use `bin/basalt` for the CLI, stdio engine (`--serve`) and Python HTTP server launcher (`serve`); `bin/basalt-vision` is the generic sidecar, **not** the DeepSeek41 encoder. Tracked runtime files (`serve/`, `tools/`, `data/`, `docs/`, `assets/`, Python lock/manifest and licenses) were staged from `git archive HEAD`. Keep the staged tree together: `basalt serve` changes to the directory above `bin/`, and Basalt resolves shipped `data/profiles/` from there ([launcher](../.scratch/T003/basalt/src/program/cli/serve.cpp#L49-L81), [profile loader](../.scratch/T003/basalt/src/program/generate/adapter.cpp#L417-L445)).
- Reproduce the local build with `bash .scratch/T041/sandbox.sh /usr/bin/bash /lab/build.sh`; inspect the [sandbox wrapper](../.scratch/T041/sandbox.sh), [build script](../.scratch/T041/build.sh), [build log](../.scratch/T041/logs/build.log) and [CMake cache](../.scratch/T041/build/CMakeCache.txt). Private user/PID/IPC/network namespaces, read-only `/usr`, `/opt/cuda` and `/src`, synthetic `/dev`, no `/sys` or accelerator nodes, loopback only and no routes. Home/cache/temp and all writable build paths were under `.scratch/T041`. Release Ninja, CUDA **13.5.79**, GCC **16.2.1**, CMake **4.5.2**, Ninja **1.13.2**; max **4** build jobs, nice 10, idle-class I/O and a **6 GiB per-process virtual-memory limit** (not a job-wide RSS limit). `CMAKE_CUDA_ARCHITECTURES=120`; upstream selects `120a-real` for architecture-specific kernels. `BASALT_MODELS=deepseek41` is a stock build option to limit compile cost; this is not the full multi-model release. `PEER_ADA`, `PEER_AMPERE`, `BUILD_TESTING` and `BASALT_PYTHON_ENV` were off; the latter prevents `uv` download/sync and source-tree `.venv` creation.
- **Build succeeded:** [exit 0](../.scratch/T041/logs/build.exit), 333 Ninja steps in **243.872 s**; the checkout was clean at the pinned commit before and after. The CLI reported `v0.11.0 (b9761d8d94)`. Device-free `--help`, `--list-flags`, `basalt-vision --help`, and `basalt serve --python /usr/bin/python3 --help` passed. [`cuobjdump`](../.scratch/T041/logs/basalt-cubins.txt) found `sm_120`/`sm_120a` in the engine and [only `sm_120`](../.scratch/T041/logs/vision-cubins.txt) in the sidecar. The [ELF/loader verification](../.scratch/T041/logs/verify.txt) found no missing ELF dependencies and `/opt/cuda/lib` RUNPATH. CUDA/driver and cuBLAS dynamic loading at runtime are outside that check.

| Artifact | Bytes | SHA-256 |
|---|---:|---|
| [`.scratch/T041/bin/basalt`](../.scratch/T041/bin/basalt) | 105,834,720 | `303f6aba860d258598dd2326c1c3eb796aa7bdd007a2be461c2785a58ba61422` |
| [`.scratch/T041/bin/basalt-vision`](../.scratch/T041/bin/basalt-vision) | 2,723,736 | `058c57d53bdaf7364427ce56f7916c3beac52a2e06bfa1f2d8b3fae35b7402ca` |

- **HTTP runtime prerequisite not met by the sandbox system Python:** Python 3.14.10 can print server help, but `regex` (imported by the actual tokenizer), `tqdm` and `pypdf` were not available, and some installed versions differ from the [pinned manifest](../.scratch/T003/basalt/pyproject.toml). See [dependency/help probe](../.scratch/T041/logs/server-preflight.txt). A real server needs an existing compatible interpreter with the locked dependencies; no environment was installed or borrowed. CLI on pretokenized IDs does not need Python. Driver, cuBLAS runtime compatibility, full pack integrity, model initialization and inference are not established by the host-only checks.

## Future authorized run: 5090-only 1214 STQ control

Examples only — **not run**. Supply an absolute path to an authorized complete pack and, for HTTP, an absolute path to an existing Python environment with the project's dependencies. The [T014 artifact](stq-fetch.md) is one sampled expert, not a loadable full pack. Replace `GPU-REPLACE-WITH-5090-UUID` with the 5090's actual NVIDIA UUID. With just that card visible, `--gpu 0` selects it inside the visibility list ([GPU selection](../.scratch/T003/basalt/docs/configuration/gpus.md#L10-L23)). Do not pass `--gpu-mode`, `--gpu-share`, or a second device.

```sh
B=.scratch/T041/bin/basalt
PACK=/absolute/path/DeepSeek-V4.1-Flash-1214-STQ-1.750bpw-v2.basalt
V5090=GPU-REPLACE-WITH-5090-UUID

# Native engine, one short greedy generation; file holds exact token IDs for this pack.
CUDA_VISIBLE_DEVICES="$V5090" "$B" --model "$PACK" --gpu 0 \
  --tokens-file /absolute/path/prompt.ids --greedy --max-new 16 \
  --max-context 8192 --spec 0 --suffix-draft 0 --ple-io direct --kv fp8

# Stock OpenAI-compatible HTTP server, one active slot, text only.
CUDA_VISIBLE_DEVICES="$V5090" "$B" serve "$PACK" \
  --python /absolute/path/to/compatible/python --host 127.0.0.1 --port 8080 \
  --gpu 0 --vision off --max-running 1 --max-context 8192 \
  --spec 0 --suffix-draft 0 --ple-io direct --kv fp8
```

For a later independent-request comparison, set `--max-running` to the test arm's concurrency and send independent requests; keep the pack, tokenized workloads, sampling, cache settings, context bound and speculation settings matched. `--spec 0` explicitly disables speculative verification; `--suffix-draft 0` disables prompt lookup. `--ple-io direct` streams the Engram table from NVMe rather than pinning it in RAM; **this says nothing about routed expert SSD residency**. The lightest documented 1214 STQ pack is **279.5 GiB on disk / 122.1 GiB loaded**. Prior lab estimates give ~**102.1 GiB** available across host and the 5090 before extra runtime budgets, so expect SSD expert spill if the stock control starts under similar conditions. Single GPU is a hardware restriction, not an all-VRAM or SSD-free baseline. Record the `expert homes of 384 per layer` split, `TIER final` disk reads, and RAM/VRAM headroom for any future measurements ([placement and Engram](../.scratch/T003/basalt/docs/models/deepseek41.md#L48-L105), [prior capacity estimate](capacity.md#checks-sensitivities-and-limits)).

## Can the 4060 Ti do only 1214 vision (no peer experts or split)?

**No, not with this unmodified DeepSeek41 implementation.** [DeepSeek41 sets `in_engine_vision=True`](../.scratch/T003/basalt/serve/models/deepseek41.py#L363-L381). For that dialect, [the server permits only `--vision dynamic` when vision is enabled](../.scratch/T003/basalt/serve/engine/modelfile.py#L125-L148): `--vision 1` (or any numbered GPU) and `--vision cpu` are rejected. The synthetic metadata check [script](../.scratch/T041/verify-vision.py) / [log](../.scratch/T041/logs/vision-placement.txt) confirms both refusals and accepts off/dynamic with no GPU. For dynamic vision, [the session selects `m_.card_device(0)`](../.scratch/T003/basalt/src/models/deepseek41/session_prompt.cpp#L135-L169) and borrows from that card's expert tier. With the 5090 first/only, that is the 5090. The stock generic sidecar opens its default `qwen3vl_merger` projector ([sidecar](../.scratch/T003/basalt/tools/vision/vision.cpp#L125-L148), [default](../.scratch/T003/basalt/include/basalt/vision/mmproj.hpp#L39-L45)), not the `deepseek41v` projector ([model](../.scratch/T003/basalt/src/models/deepseek41/model.cpp#L497-L503)); explicitly pointing at this sidecar does not bypass the dialect restriction. `PEER_ADA=ON` gives older cards **expert-peer** kernels, not an independent DeepSeek41 encoder; split requires Blackwell and DeepSeek41 vision still runs on the first card ([GPU constraints](../.scratch/T003/basalt/docs/configuration/gpus.md#L344-L364), [DeepSeek41 card modes](../.scratch/T003/basalt/docs/models/deepseek41.md#L121-L139)). Keep the 4060 Ti out of the stock control. For a later stock multimodal run, use `--vision dynamic` on the 5090 with a pack that carries the projector.
