# T217 — identical-path Blackhole DM PCH reproduction

**STOP at T216’s first gate.** Two clean compiler-only builds of the independently derived T120 profile `3b14e3f04e27e661` produced *different* `pch.h.gch` files at identical absolute paths. First difference at zero-based byte 192,459 ([cmp](../.scratch/T217/comparison.txt)); lengths differ by 42 B. The 617-byte header matched and both logs were empty. Neither result is a trusted expected digest for a later candidate.

|Pass|Bytes|SHA-256 of raw `.gch`|
|---|---:|---|
|1|28,029,453|`2614a6fdb401ccdf602c7b8c2ebec173e34348e284e0f68f9258e0fa3d6b3508`|
|2|28,029,411|`68343a9e7fd31f7ca5bed2187910068bee1b6e4b2c08136ca8c6d218adbd6f02`|

[Driver](../probes/iq_pch_repro/check.py) and [artifact hashes](../.scratch/T217/artifacts.sha256), 54 MiB private scratch. No prior `.gch` or build output used as a template. No JIT, engine, runtime load, firmware, hardware, discovery, network, installation, mounts or vendor edits.

## Independent derivation

Source `tt-metal` HEAD `cbd2992f8c73d2f440aa67626cb841eb1510b814`, paths relative to `tt_metal/`. Selected one recipe *before* matching any key. [T112 factory](../probes/iq_factor_diag/factory.hpp#L47) data movement config defaults to `O2` (`api/tt-metalium/workload/legacy/kernel_types.hpp:50`, `impl/kernels/kernel.cpp:308–312`), not build-state fallback `Os`. Local SFPI driver, no ccache. Exact space-terminated flags from `jit_build/build.cpp:264–345,507–514,675–679,1217–1252`, Blackhole DM suffix `-mcpu=tt-bh -fno-tree-loop-distribute-patterns ` (`llrt/hal/tt-1xx/blackhole/bh_hal.cpp:225–250`). Include `-g` because inspector defaults on with no override, analytics/gathering off (`llrt/rtoptions.hpp:114–115,306–308,351,899–911`). No changes to T120 guards.

`jit_build/pch.cpp:31–43`, `common/stable_hash.cpp`, `jit_build/jit_build_utils.cpp:76–141`: BLAKE3 over absolute compiler path plus trailing space, first `--version` line including newline (`riscv-tt-elf-g++ (tenstorrent/sfpi-DIY:8.5.0) 16.2.0`), `O2`, flags **including** `-MMD`, and umbrella bytes, no separators. First eight digest bytes interpreted little-endian matched one complete triple in the [pinned 89-path inventory](../probes/iq_factor_policy/background.txt). No key search. Per `pch.cpp:57–130`, stage `hw/inc/internal/pch.h` by copy and rename; `-x c++-header -O2` plus flags **without** `-MMD`, no kernel defines/includes, absolute staged header and temporary output. Temporary suffix `.15230420762275077548_4079458.gch` held fixed across compiler processes. Same cwd `.scratch/T217/cache/tt-metal/tt-metal-cache/pch/3b14e3f04e27e661/` under canonical lab root; move completed `cache` aside between passes. The two trees had separate staged files, no cache hits. This reproduces the compiler recipe, not a future launch environment or runtime: diagnostics captured via pipe then saved, not directly appended.

## Isolation and interpretation

Verified T104 manifest SHA-256 `ddf86b8163dcca8a4e11314183390ac3dd2ad0e1813ba1db5b077631fc964dc8`, complete 1,538-file SFPI compiler tree, umbrella, Python executable and compiler loader/library pins before and after. Used local libblake3 and libseccomp pinned from package metadata. One CPU, nice 10, isolated Python, core dumps off. Compiler children inherited no ambient build flags; Landlock restricted file reads/exec to compiler tree, selected drivers/libs, loader cache and private scratch, regular output confined to scratch. Seccomp blocked socket creation, mount/namespace changes and io_uring. No guard or ASLR changes to improve determinism.

Fresh empty 0700 T217 directory only: `env -i PATH=/usr/bin:/bin LC_ALL=C taskset -c 2 nice -n 10 /usr/bin/python3 -IBS probes/iq_pch_repro/check.py`. The final `STOP` is an experimental result, not a compiler error. Preserve the existing trees.

This falsifies reliable byte-for-byte prediction by the proposed two-clean-build method for this profile, **not** semantic equivalence or every possible build method. No cause assigned to the variance. Do not normalize bytes, relax [T120](iq-factor-policy.md), repin either file, retry for a match or proceed to CQ. A separately reviewed trusted build-once architecture would be a different experiment as noted in [T216](iq-provenance-design.md).
