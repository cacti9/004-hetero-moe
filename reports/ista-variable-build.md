# T315 private offline variable build

Built and linked successfully in `.scratch/T315`, without launching the engine. Private clean source was copied from `.scratch/T003/basalt`, clean at commit `b9761d8d944888a0b8de5b568f7e4b24e1f1580d`. The seven-file `.scratch/T313/overlay` was checked against manifest SHA-256 `e1891389d81d1e1034ed62cef68c7527b1ca326defa680d8df90c1b8d2d57de2` both before copy and in the sandbox. `src/core/lab302_caps.hpp` is intentionally untracked; the six other overlay files are tracked modifications. `logs/source-status` records this and `logs/overlay.patch` excludes the untracked header, which is preserved and hashed in `probe/overlay`.

The T266 sandbox/configuration was adapted in `probes/ista_variable_build/{build.sh,inside.sh}`: private bwrap namespaces including network, isolated device tree with no GPU/TT device, read-only host toolchain and CUDA toolkit, offline environment, no weights, 6 GiB virtual-memory limit, nice 10, idle I/O, maximum four build workers. CMake Ninja Release, CUDA architecture 120, `/opt/cuda/bin/nvcc`, `CUDAToolkit_ROOT=/opt/cuda`, `BASALT_MODELS=deepseek41`, `BASALT_PYTHON_ENV=OFF`, `BUILD_TESTING=OFF`, `PEER_ADA=OFF`, `PEER_AMPERE=OFF`, target `basalt`. No network, physical device, vendor change, or engine launch was performed. Build completed 327/327 steps.

SHA-256 (paths relative to `.scratch/T315`):

- `bin/basalt`: `350daf68570a4beb046dca1e58de5b98034488b9590246befeec522563a3a4d4`
- `data/profiles/deepseek41-40x384.prof`: `4acb3b1defb9a2fc791b7e6a0a86fbec69577903b7df76bcca36e9375bce87c4`
- `data/profiles/deepseek41-dspark-3x128.prof`: `c19861de959fc354187296dfe07f14524781ca712d7a001610c7e71206294bcd`
- `probe/build.sh`: `fc281febf3b2e675849749047ec630810735cdaa425ce07c2e3c55bd1414157b`; `probe/inside.sh`: `348d97344df20444f8432d391d09d6ef2f6b685386771ea4777233a2c6f098fb`
- `build/build.ninja`: `cb98856510b69be712f5e79fc3532c788f95b3625ccc97c8911266eab8715d1d`; `build/CMakeCache.txt`: `cae66cf9aaa823b6990a3c0f6343df23d597b2242dce46130d7a5e22b5689c81`
- `logs/toolchain.sha256`: `eca9ae37dfd7c5f46fe9d8eb17530830b52a351ce6e5c8690d0378ad400ce6ea`
- `logs/build.sha256` seal: `9f51cfa528094adc779388266b8f08ec34fccc4a5ffa9dfe9e07a5398ae995bc`, also recorded in `logs/seal.sha256`.

The relative-path `logs/build.sha256` covers scripts, all seven overlay files, manifest, pin, toolchain hashes, source status, tracked patch, readelf inspection, Ninja/CMake configuration, binary, profiles and completed build log. Both it and `logs/seal.sha256` passed `sha256sum -c`. The seal was written after the sandbox exited so the completed build log could be included; it is an integrity checksum, not a signature. `logs/toolchain.sha256` records host tool paths and their digests. `logs/readelf` shows an x86-64 PIE, interpreter `/lib64/ld-linux-x86-64.so.2`, dependencies on libstdc++, libm, libgcc_s, libc and the dynamic loader, and RUNPATH `/opt/cuda/lib`. Inspection was static only; this is not a runtime validation.
