# T232 — finite CPU model of striped stock-pair readers

**Both groupings passed the sampled schedules.** Moving from one logical row to two saves another **1,617,920 DRAM bytes** per pair but more than doubles peer requests and semaphore traffic. Retain 11 as the smaller synchronization control; no performance ranking follows.

[Simulator](../probes/pair_stripe/sim.py) · [CPU log](../.scratch/T232/check.log) · [T226 protocol](pair-row-share.md) · [T134 plan](../probes/pair_stock/pair.hpp). From lab root, private `.scratch/T232` mode 0700:

```sh
(umask 077; ulimit -v 286720; ulimit -c 0; nice -n 10 taskset -c 2 python3 -IBS probes/pair_stripe/sim.py >.scratch/T232/check.log)
```

## Scope and checks

Generate AG/AU/BG/BU then AD/BD owners in independent 110-core waves, local position `i=11*y+x`. Group by `floor(i/width)` **and source** within each wave. Width 22 joins logical rows (0,1), (2,3), …, never adjacent waves. Only X shares across experts. Direct index arithmetic checks every owner, matrix-local n and complete active coverage before simulation. The second down wave splits at i=50 (HA at 0…49, HB at 50…109): one-row group 44…54 becomes 6+5, two-row group 44…65 becomes 6+16. Synthetic injective XY permutation and uniform aligned addresses stand in for already validated mappings; no rectangle assumption.

|Width|X group sizes|H group sizes|Activation DRAM pages|Peer pages|Peer read requests|Atomic increments (+same ACKs)|Total kernel DRAM B|
|---:|---|---|---:|---:|---:|---:|---:|
|11|26×11, 2|28×11, 6, 5, 1|6,552|62,568|5,996|11,984|79,089,664|
|22|13×22, 2|13×22, 6, 16, 12|3,392|65,728|12,420|24,832|77,471,744|

Per pair and schedule. For size g, K=160 X or 72 H, count K DRAM pages, `(g−1)K` peer pages, `2g(g−1)` increments. Each remote contiguous floor-divided stripe requires one ≤32-page request except 80-page tails in the X group of two (three requests each). Kernel bytes subtract displaced pages ×512 from T134's 111,124,480 B, including unchanged bridge costs; no host savings. Payload moves to peer reads, not eliminated. Width 22 would require a **different** runtime peer list (53 vs 31 words with T226's fixed layout), semaphore target up to 21, separately validated capacity and address placement.

Each reader reserves all CB0 and fills its own disjoint range via delayed 512-byte DRAM completions in batches ≤8. READY and DONE increments have independently scheduled delivery and ACK, separate single-use counters with sender identities checked, outgoing drain then exact local wait. Cyclic peer reads complete before next chunk. Guard remote source lifetime, disallow duplicate fills, and require every peer finished pulling before publication. For each core compare all staged bytes against contiguous direct input. Independent compute and writer tasks wait on CB availability; compare every consumed activation and synthetic 1,088-byte weight against direct K-major `(source,k)` and `(matrix,k*Nt+n)` strings. Test pages are deterministic SHAKE-128 bytes, not decoded weights. Release only after consumption; writer models a single completion token, not numerical output.

Per schedule **608** CB0 whole-K reserve/push pairs, **8,640** CB1 eight-page pushes and paired CB0/1 pops, **69,120** ordered page pairs checked, **608** CB16 outputs fenced and drained. CB0 K×512 + CB1 8×1,088 + CB16 512 = **91,136/46,080 B** X/H per owner; separate two 16-byte semaphore slots. No simultaneous staging scratch, no cross-wave reuse. Excludes other L1 reservations and placement overhead. T134's two bridge waves are dependency boundaries, not simulated.

## Scheduling and failures

Each disjoint group runs independently; no shared network queues modeled. Pick a random runnable task or in-flight event (seeds 232 and 12345); skew seed 31415 delays rank 0 and its issued completions whenever other work is runnable. No polling transitions: stalled frontier or per-group step cap fails. Finite loops under reliable progress: READY issuance needs only local reads, pulls need only staged sources, DONE issuance needs only completed pulls, then B production alternates with consumption. No source must publish to enable another pull. Skew encountered 2,996/6,208 DONE deliveries before the receiver finished pulling, safely counted independently of READY. This is sampled, not exhaustive.

**34/34 negatives rejected** (17 per width): short CB, stale counter, nonuniform offset, wrong H, wrong n, missing/duplicate owner, semaphore alias, misalignment, cross-boundary swap, early READY/DONE, dropped READY (deadlocked frontier), duplicate increment, skipped DONE wait, corrupted activation, shifted weight. No vendor build/runtime, hardware, model files or network. Neither real NoC ordering/forward progress, semaphore initialization, physical addresses, DST, fidelity nor timing is established. T226 admission obligations remain.
