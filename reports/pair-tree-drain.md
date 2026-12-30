# T241 — drain-before-READY CPU control

`probes/pair_tree_drain/protocol.hpp` is a separate source-level successor using T234's actual `Args`, constants and tree, hence the same 33-word runtime ABI and layout contract. `produce<true>` drains the first eight B reads before entering READY; `produce<false>` retains T234's drain after READY. Both publish A and first B only after DONE, with unchanged later B blocks. This is an R-interface protocol, **not a device reader binding**. Existing T234 sources were not modified.

`test.cpp` executes both successors and T234's original protocol for every g=1–11. B reads remain queued until a read barrier; at READY each rank observes 0 outstanding in drain-first and 8 in both overlaps. The mock checks 160 A pages, all 20 indexed B blocks, exact tree counter targets, reservation balance, no B publication with outstanding reads, no source release until all g×(g−1) stripe pulls finish (160×(g−1) pages), and no pull from a published source. Deliberate isolated faults reject early B publication, double reserve, early A publication, pull after release, and incorrect B indexing. These are mock invariant tests, not injected failures in a complete distributed launch.

Reproduce (one CPU, 350000 KiB virtual memory limit; 512 KiB thread stacks and one malloc arena avoid virtual-memory exhaustion):

```sh
mkdir -p .scratch/T241
(ulimit -v 350000; ulimit -s 512; ulimit -c 0; export MALLOC_ARENA_MAX=1; taskset -c 0 nice -n 10 g++ -std=c++17 -Wall -Wextra -Werror -pthread probes/pair_tree_drain/test.cpp -o .scratch/T241/test && timeout 30s taskset -c 0 nice -n 10 .scratch/T241/test) > .scratch/T241/run.log 2>&1
```

Passed; log at `.scratch/T241/run.log`. The mock makes A reads and atomics immediate, barriers deterministically complete all queued B reads, consumes CBs immediately, and uses host mutex/condition-variable ordering. It does not model NoC progress, real ordering, hardware CB/compute behavior, failures, numerical fidelity, exhaustive interleavings, or speed. It cannot establish that draining avoids hardware deadlock or admit a launch; the review gates and supervision in `reports/pair-tree-review.md` remain. No JIT, device, runtime, network or model access.
