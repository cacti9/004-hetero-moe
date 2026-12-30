# GSQ isolated build (T353)

**Result:** clean pinned source plus the verified T348 three-file overlay configured and linked successfully, without launching the engine or accessing accelerator devices. This is a compile/link result, not a runtime validation. The resulting executable is **not fully statically linked**: `readelf` reports the ELF interpreter and shared dependencies on libstdc++, libm, libgcc_s, libc and ld-linux. The build used the unmodified T325 CMake/link configuration; no claim of a fully static executable is made.

## Provenance and verification

- Fresh private workspace: `.scratch/T353`; source copied from `.scratch/T003/basalt`. Inside the sandbox, Git checked HEAD `b9761d8d944888a0b8de5b568f7e4b24e1f1580d` and a clean worktree before overlay application.
- Overlay manifest `.scratch/T348/manifest` and its private copy SHA-256: `6f9844c363a2231027fc8020a4745b8cbba909bafd5df29091ebdcc43025d84e`. All three file hashes passed both before and inside the sandbox: `include/basalt/gsq348.hpp`, `src/models/deepseek41/ops_kernels_routed.cpp`, and `src/program/generate/adapter.cpp`. Post-overlay source status records exactly those three paths; `git diff --check` passed.
- Scripts: `probes/gsq_build/build.sh` and `probes/gsq_build/inside.sh`, adapted from the T325 templates only for workspace, overlay, count and manifest pin. The private copies, overlay, source status, patch, toolchain hashes, CMake configuration, build files, profiles, `readelf`, and executable are recorded in `.scratch/T353/logs/build.sha256`. From `.scratch/T353`, `sha256sum -c logs/build.sha256` passed every entry.
- Binary: `.scratch/T353/bin/basalt`, SHA-256 `092ccd7d950d5bbb44b9cd6ade541e20327d100b8f02340d60eb0b9bccd618fe`.

## Isolation and execution

The T325 bubblewrap pattern uses unshared namespaces including network, a private minimal read-only `/dev`, no `/sys`, read-only system/toolchain mounts, and a private writable workspace. The inside script checks mount flags, absence of NVIDIA and Tenstorrent device nodes, and an empty network route table. It sets offline environment variables, runs under `nice`/`ionice`, a 1200-second timeout and 6 GiB virtual-memory limit, and builds with four parallel jobs. The build configured Release with CUDA architecture 120 and target `basalt`; the log ends with `[327/327] Linking CXX executable /lab/bin/basalt` and the success marker. No engine, model, or device was launched or used.

Artifacts: `.scratch/T353/logs/build.log`, `build.sha256`, `pin`, `toolchain.sha256`, `source-status`, `overlay.patch`, and `readelf`. The untracked added header is captured in the verified overlay and manifest rather than the Git diff patch.
