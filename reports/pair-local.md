# T248 — CPU-only no-exchange control

`probes/pair_local/protocol.hpp` supplies two standalone reader-protocol sketches using T241's `pair_tree::Args`, K=160 and NT=72. Whole-K reserves 160 A pages, reads locally in eight-page batches with barriers, drains the first B block, then publishes A and B; streaming reserves and publishes both in eight-page blocks. Neither protocol has peer pulls, semaphores or atomics. Each rank requests exactly 160×512=81,920 A bytes and 160×1,088=174,080 B bytes, matching replicated streaming's logical DRAM demand; no claim is made about physical transactions or timing. The whole-K ordering corresponds to T241 drain-first, not overlap-first.

`test.cpp` provides deterministic delayed read completion at barriers, poisoned reservations, and immediate consuming publication checked byte-for-byte against an independent synthetic page/offset oracle. All 198 combinations of group sizes 1–11, ranks, and columns 0/35/71 passed for both arms. Negative tests rejected undrained A/B, A page permutation, wrong B column, double reserve and leaked reservation. Counts and final ownership are checked. This is an isolated reader/consumer mock, not numerical matmul validation, a device implementation, a concurrency/progress model, or evidence of performance. Synthetic oracle coverage is not exhaustive; host allocation, address/ABI launch validation and real compute/CB semantics remain untested. No hardware, SDK build, runtime, model, network, or vendor writes were used.

Reproduce from repository root (single CPU, bounded address space):

```sh
mkdir -p .scratch/T248
(ulimit -v 350000; ulimit -s 512; ulimit -c 0; export MALLOC_ARENA_MAX=1; taskset -c 0 nice -n 10 g++ -std=c++17 -Wall -Wextra -Werror probes/pair_local/test.cpp -o .scratch/T248/test && timeout 30s taskset -c 0 nice -n 10 .scratch/T248/test) > .scratch/T248/run.log 2>&1
```
