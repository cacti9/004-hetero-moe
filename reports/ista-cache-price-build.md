# T325 private offline cache-price build

Built and linked `.scratch/T325/bin/basalt` from a private copy of `.scratch/T003/basalt`, clean at commit `b9761d8d944888a0b8de5b568f7e4b24e1f1580d`, plus the seven-file `.scratch/T322/overlay`. The pinned T322 manifest SHA-256 is `c439a72f1bbe0c37c46f5971437d6c130d1d2425cbda835317ebdf1967b1aa8a`. The manifest and all seven overlay files were verified both outside and inside the sandbox. After the build, all seven installed source files also passed the manifest check, and `git diff --check` passed. Six files are tracked modifications; `src/core/lab302_caps.hpp` is untracked and is preserved and hashed in `probe/overlay` (the tracked `logs/overlay.patch` does not include it).

The T315 scripts are adapted in `probes/ista_cache_price_build/{build.sh,inside.sh}`. The build used a private bubblewrap namespace, including isolated networking, a minimal device tree without GPU or TT devices, read-only host toolchain and CUDA toolkit, and offline environment. No engine was launched. Limits: 6 GiB virtual memory, nice 10, idle I/O, four build workers and 1200-second timeout. Configuration: Ninja Release, CUDA architecture 120, `/opt/cuda/bin/nvcc`, `CUDAToolkit_ROOT=/opt/cuda`, `BASALT_MODELS=deepseek41`, Python environment and tests disabled, PEER_ADA and PEER_AMPERE disabled. The build completed 327/327 steps.

SHA-256 (paths relative to `.scratch/T325`):

- `bin/basalt`: `a1e9ca72bb76d7d51e380cf9fb56552c1a2bb0406327968bbc9e463ef785b397`
- `probe/manifest`: `c439a72f1bbe0c37c46f5971437d6c130d1d2425cbda835317ebdf1967b1aa8a`
- `logs/build.sha256`: `b12ba502f91ca6d2a42228bfb749c4c0fc44d245000c7291d2156b1e72b7dfb8`
- `logs/seal.sha256`: `fdd0fce9aa97f18ead26d6043db1618652be7579d84e97c7908dd3bf9f436517`
- `data/profiles/deepseek41-40x384.prof`: `4acb3b1defb9a2fc791b7e6a0a86fbec69577903b7df76bcca36e9375bce87c4`
- `data/profiles/deepseek41-dspark-3x128.prof`: `c19861de959fc354187296dfe07f14524781ca712d7a001610c7e71206294bcd`

The relative-path `logs/build.sha256` covers scripts, manifest and overlay, source pin, toolchain hashes, source status, tracked patch, readelf inspection, Ninja/CMake configuration, profiles, binary and completed build log. The build log was added and `logs/seal.sha256` written after sandbox exit; both checksum files passed `sha256sum -c`. These are integrity checksums, not signatures. The scripts, like T315's, do not themselves perform that post-exit sealing step.

`logs/readelf` records ELF64 x86-64 PIE, interpreter `/lib64/ld-linux-x86-64.so.2`, dependencies libstdc++, libm, libgcc_s, libc and ld-linux, and RUNPATH `/opt/cuda/lib`. This is static build/link verification only, not runtime, allocation, safety, performance or launch validation. T322's restrictions and lack of adapted launch/receipt integration remain as described in `reports/ista-cache-price-overlay.md`.
