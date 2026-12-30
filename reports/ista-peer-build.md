# T053/A001 — Stock Basalt ISTA build for RTX 5090 + RTX 4060 Ti

**Scope:** offline build and host-only verification. The RTX 5090 is the Blackwell main card and the RTX 4060 Ti is an Ada **routed-expert peer**. This does not validate a live dual-GPU run.

## Build and verification

- Source: [`.scratch/T003/basalt`](../.scratch/T003/basalt), stock pin `b9761d8d944888a0b8de5b568f7e4b24e1f1580d`. Reused [T041](basalt-build.md)'s recipe with `PEER_ADA=ON`, `PEER_AMPERE=OFF`, `CMAKE_CUDA_ARCHITECTURES=120` and `BASALT_MODELS=deepseek41`. This is a DeepSeek41-only Release build, not the full multi-model distribution. `BUILD_TESTING=OFF` and `BASALT_PYTHON_ENV=OFF`; no package installs, downloads or borrowed runtime environment.
- Outputs, cache, home and temporary files are under [`.scratch/T053`](../.scratch/T053). The [sandbox](../.scratch/T053/sandbox.sh) mounted source, tools and CUDA read-only; private namespaces had only synthetic `/dev`, no accelerator nodes or `/sys`, and only loopback with no routes. Nothing was built against a live device. Ninja used at most four jobs, nice 10, idle-class I/O and a 6 GiB **per-process** virtual-memory limit. Toolchain: CUDA 13.5.79, GCC 16.2.1, CMake 4.5.2 and Ninja 1.13.2. The source pin and checkout cleanliness were checked in the sandbox. Runtime files were staged from `git archive HEAD`; keep `bin/`, `serve/`, `tools/` and `data/profiles/` together ([launcher](../.scratch/T003/basalt/src/program/cli/serve.cpp#L49-L81), [profiles](../.scratch/T003/basalt/src/program/generate/adapter.cpp#L417-L445)).
- To reproduce in a fresh lab directory, use the [build recipe](../.scratch/T053/build.sh) and [verification script](../.scratch/T053/verify.sh) via `bash .scratch/T053/sandbox.sh /usr/bin/bash /lab/build.sh` and `bash .scratch/T053/sandbox.sh /usr/bin/bash /lab/verify.sh`. The verification expects the staged runtime files and `.scratch/T053/{home,cache,tmp,logs}`; see [sandbox](../.scratch/T053/sandbox.sh) for mounts, and run the archive step through it: `git -C /src archive HEAD assets data docs serve tools LICENSE README.md THIRD_PARTY_LICENSES pyproject.toml uv.lock | tar -xf - -C /lab` (inside the sandbox).

**Passed:** [build log](../.scratch/T053/logs/build.log) / [exit 0](../.scratch/T053/logs/build.exit), 333 Ninja steps in 308.020 s; [verification log](../.scratch/T053/logs/verify.txt) / [exit 0](../.scratch/T053/logs/verify.exit). CLI version: `v0.11.0 (b9761d8d94)`. Both ELF executables have `/opt/cuda/lib` RUNPATH and no missing `ldd` dependencies in the sandbox; this does not test dynamically loaded driver/cuBLAS paths.

| Artifact | Bytes | SHA-256 | Embedded cubins |
|---|---:|---|---|
| [`.scratch/T053/bin/basalt`](../.scratch/T053/bin/basalt) | 155,201,328 | `3c2101c3f0e70d23727d71b8d1dfdc5b881090112bf0e8e3c2d3eed4738e8801` | [52 `sm_120`, 9 `sm_120a`, 37 `sm_89`](../.scratch/T053/logs/basalt-cubins.txt) |
| [`.scratch/T053/bin/basalt-vision`](../.scratch/T053/bin/basalt-vision) | 3,071,920 | `a7053e97d5a9c1d249ba7dd8aa475f465de015ba3e1778ee7d266aacf235d32e` | [2 `sm_120`, 2 `sm_89`](../.scratch/T053/logs/vision-cubins.txt) |

- **Ada is actual native code, not an option string or PTX fallback.** In the linked engine, the [SM 8.9 symbol dump](../.scratch/T053/logs/basalt-sm89-symbols.txt) includes IQ1_M grouped decode (`native_down_multi_kernel<29,…>`), MMQ prefill (`mul_mat_q<(ggml_type)29,…>`) and DeepSeek41 prompt activation (`k_swiglu_split`). `cuobjdump` also verified the individual CUDA objects: grouped IQ/EXL3 and IQ1_M prefill have `sm_89`, while the sampled DeepSeek41 dense attention and Q8 tensor-core objects have only `sm_120` and `sm_120a`, respectively. Neither binary lists Ampere cubins; [engine PTX](../.scratch/T053/logs/basalt-ptx.txt) is `sm_120` only. This matches the [per-file CUDA flags](../.scratch/T003/basalt/cmake/core_libs.cmake#L37-L98) and [sidecar flags](../.scratch/T003/basalt/tools/vision/CMakeLists.txt#L80-L95).
- **CLI settings verified offline.** `--help`, `--list-flags`, sidecar help, and server help passed. The stock [GPU selector test](../.scratch/T003/basalt/tests/program/gpu_select_test.cpp), linked against the T053 selector, passed with synthetic card tables: Ada is accepted as a peer with this build and rejected as primary, split or tensor. The [server parser test](../.scratch/T053/verify-cli.py) used fake metadata and a fake GPU plan to verify that `--gpu 0,1 --gpu-mode peer`, `--peer-reserve-mib`, and the ISTA controls reach the engine argv. It also verified the DeepSeek41 vision restrictions without loading a pack ([test log](../.scratch/T053/logs/cli-parser.txt)).
- **HTTP dependency caveat:** system Python can print help but lacks `regex` (needed for tokenization), `tqdm` and `pypdf`; some other versions differ from the [pinned manifest](../.scratch/T003/basalt/pyproject.toml). For a later authorized HTTP run use an already-provisioned interpreter; T051 used `.scratch/T042/venv/bin/python`, not mounted or retested here.

## Settings for a future authorized run — not executed

Keep the 5090 first in `CUDA_VISIBLE_DEVICES` and select visibility-relative `--gpu 0,1 --gpu-mode peer`. Use two explicit UUIDs, not `all` or machine-global indices. Leave `--gpu-share` unset for the initial run: it does not promise a fixed percentage of expert homes; DeepSeek41 sizes the peer's layer block and slots against free memory. `--peer-reserve-mib 600` (default) leaves VRAM free on the Ada card, separate from `--vram-reserve-mib` on the main card; increase the peer reserve if it shares the card or cannot fit its prompt workspace. Do not turn on `--peer-exclusive` or otherwise change tier policy for the first comparison. See [GPU selection and shares](../.scratch/T003/basalt/docs/configuration/gpus.md#L3-L24) and [DeepSeek41 placement](../.scratch/T003/basalt/docs/models/deepseek41.md#L121-L139).

```sh
B="$PWD/.scratch/T053/bin/basalt"  # from the lab repo, before any chdir
PACK="$PWD/.scratch/T050/DeepSeek-V4.1-Flash-1214-GSQ-RCO-IQ1_M.basalt"
PY=/absolute/path/to/already-provisioned/python
PAIR=GPU-REPLACE-WITH-5090-UUID,GPU-REPLACE-WITH-4060TI-UUID

# Native placement plan: DOES open CUDA contexts, despite not loading weights.
CUDA_VISIBLE_DEVICES="$PAIR" "$B" --model "$PACK" --serve --gpu-plan \
  --gpu 0,1 --gpu-mode peer --peer-reserve-mib 600 --max-running 8 \
  --max-context 8192 --kv fp8 --ple-io direct --ram-reserve-mib 8192 --vram-reserve-mib 2304

# HTTP server, same T051 text/slot/context/cache/reserve settings, with Ada peer added.
CUDA_VISIBLE_DEVICES="$PAIR" "$B" serve "$PACK" --python "$PY" \
  --host 127.0.0.1 --port 18942 --alias basalt --vision off \
  --gpu 0,1 --gpu-mode peer --peer-reserve-mib 600 --max-running 8 \
  --max-context 8192 --kv fp8 --ple-io direct --ram-reserve-mib 8192 --vram-reserve-mib 2304
```

The [T051 control](ista-concurrency.md) used the previously [verified T050 ISTA pack](basalt-ista-warm.md), a six-token DSpark window with 32 experts/stage as logged, and the 1/2/4/8-client sweep on an eight-slot server. These commands preserve the default draft policy rather than forcing a new spec cap; confirm it in the engine log. Keep client requests, sampling, reasoning-off, token limits and slot/context settings matched if comparing. Rerun the one-card arm with the **same T053 binary**, only the 5090 UUID visible, `--gpu 0`, and no mode/share/peer-reserve flags, rather than assuming a comparison to the historic T051 run isolates the peer. Do not reuse the old telemetry/output directories for later runs. The native `--gpu-plan` [reads live free VRAM](../.scratch/T003/basalt/docs/configuration/gpus.md#L31-L44) and was not invoked here.

## What the build does and does not establish

- Ada serves standard-CUDA routed expert decode and eligible prefill rows. Dense weights, attention, KV, DSpark and Blackwell-specific kernels stay on the 5090. The peer's rows normally cross pinned host memory on this consumer pair; `peer` names a compute role, not verified CUDA P2P or NVLink. Long-prompt participation depends on staging, chunk size and measured links (the stock slower-peer rule limits the standard path to chunks up to 2,559 rows), so a second GPU need not improve every workload. See [older-peer rules](../.scratch/T003/basalt/docs/configuration/gpus.md#L344-L364) and [peer dispatch](../.scratch/T003/basalt/src/core/peer_experts_run.cpp#L291-L365).
- The RTX 4060 Ti cannot be the main card, take a DeepSeek41 layer split, participate in tensor mode or serve as an independent replica of this build (`pool` would make it a main card). `--vision dynamic` remains in-engine on the 5090; `--vision 1` and `--vision cpu` are rejected for DeepSeek41. `basalt-vision` is the generic sidecar, not a separate DeepSeek41 projector backend; finding Ada code there doesn't change the restriction ([server guard](../.scratch/T003/basalt/serve/engine/modelfile.py#L123-L148), [card 0 vision](../.scratch/T003/basalt/src/models/deepseek41/session_prompt.cpp#L135-L169)). This build does not add TT support.
- The [T051 log](../.scratch/T051/batch1/.cache/basalt/8a03640ef3154ea5/engine.log) had 31 main/213 RAM/140 file homes per layer (5,600 file homes, ~39 GiB). Do not assume zero SSD spill or that adding peer VRAM displaces RAM/file homes one-for-one; slots and reserves are replanned. `--ple-io direct` is about Engram, not routed-expert SSD residency. If authorized, record both card identities and free VRAM, peer allocation and link path, the new expert-home split, `TIER final` reads, RAM and PCIe health, TTFT and aggregate throughput. Earlier topology notes put the 4060 Ti behind a separate chipset root and saw another compute process; neither fact is a fresh availability check ([hardware report](hardware.md)).
- No driver/cuBLAS runtime compatibility, live peer path, pack initialization, image encode, inference correctness, capacity or speedup was measured. There was no server listener, live device probe or pack load. Evidence is limited to artifacts, code inspection and offline parser checks.
