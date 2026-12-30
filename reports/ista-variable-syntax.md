# T307: T302 host syntax check

**Result: all four translation units passed** `g++ -fsyntax-only`, exit 0 each, with no compiler diagnostics. This is a host-language syntax check only: no link, engine invocation, device operation, runtime correctness, or behavioral validation is established.

| T302 unit | Exit | Diagnostics |
|---|---:|---|
| `expert_tier.cpp` | 0 | none |
| `expert_tier_lookup.cpp` | 0 | none |
| `expert_tier_plan.cpp` | 0 | none |
| `expert_tier_ram.cpp` | 0 | none |

The compiler was `g++ (GCC) 16.2.1 20260810`; T003 source HEAD was `b9761d8d944888a0b8de5b568f7e4b24e1f1580d`. The [runner](../probes/ista_variable_syntax/run.sh) and [inner checker](../probes/ista_variable_syntax/inside.sh) retain the exact invocation. T267's `expert_tier` build rules supply `-DBASALT_CUDA_CC=120 -DBASALT_NVTX=1 -O3 -DNDEBUG -std=c++20 -Wall -Wextra` and the original include and CUDA/CCCL system paths. The sparse T302 include directory precedes T003's include directory; `-I/src/src/core` additionally restores quoted relative includes that would otherwise resolve next to the original, non-sparse source. The T302 `.cpp` and its local `lab302_caps.hpp` are read directly from the overlay; missing headers resolve to T003. An initial attempt without the source-core fallback reported missing `expert_tier_internal.hpp` and `../kernels/cpu/sectors/async.hpp`; that was a search-path artifact, not a syntax result, and the corrected run above supersedes it.

[Aggregate log](../.scratch/T307/logs/run.log), [per-unit exit codes](../.scratch/T307/logs/results.txt), [input hashes](../.scratch/T307/logs/inputs.sha256), and individual `expert_tier*.log` files preserve compiler output; the individual diagnostic files are empty. To reproduce, run `bash probes/ista_variable_syntax/run.sh` from the repository; it refuses to overwrite an existing `.scratch/T307`, so first archive or remove that scratch directory. It requires the pinned local T003/T302 trees, CUDA headers, and bubblewrap; the hashes record the actual overlay inputs, not an authentication of the original tree or compiler dependency closure.

The bwrap namespace follows the T266 build sandbox: unshared namespaces including network, read-only T003, T302, toolchain and root, private writable scratch and tmp, private read-only `/dev` and `/proc`, no `/sys` or accelerator devices, and an empty CUDA visibility setting. The check uses one sequential compiler at a time, `OMP_NUM_THREADS=1`, nice +10, idle I/O priority, a 600-second outer deadline, and a 3 GiB per-process virtual-address limit. It generates no object or linked binary. Original and overlay sources were mounted read-only; no hardware, engine, vendor or network writes were performed.
