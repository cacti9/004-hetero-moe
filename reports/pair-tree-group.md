# T238 — CPU-only group admission model

`probes/pair_tree_group/test.cpp` decodes the actual T234 33-word runtime ABI and calls its `valid()` helper per rank, then checks group coherence, opaque accessor-record equality, arm, generation and input identity, address extents, mapping attestations, unique n/output ownership, placed CB pointers, semaphore ID-to-offset/zero, and external L1 conflicts. It tests synthetic g=1,2,11 and 21 negative mutations.

Reproduce from repository root:

```sh
mkdir -p .scratch/T238
(ulimit -v 350000; ulimit -c 0; taskset -c 0 nice -n 10 g++ -std=c++17 -Wall -Wextra -Werror probes/pair_tree_group/test.cpp -o .scratch/T238/test && taskset -c 0 nice -n 10 .scratch/T238/test)
```

Result: `24 checks passed`. Choose an allowed CPU if CPU 0 is unavailable.

This is a synthetic model, not a launch gate: accessor records are opaque attestations, not SDK-decoded; mapping/inverse, allocation identities, generations, bounds, output ranges, occupancy and zero/empty state are supplied claims, not discovered or proven. Output ownership is modeled by distinct n, identities and nonoverlapping supplied ranges, not a writer ABI verification. It cannot establish actual accessor interleaving, physical reservations, all other program allocations, race freedom, NoC semantics, numeric fidelity, or hardware progress. Validate those independently before integration; no SDK build or device execution was performed.
