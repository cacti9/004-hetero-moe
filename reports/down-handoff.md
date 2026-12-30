# T136/A001 · B06 · Clean FP32 accumulator handoff

**Offline result: a two-section epilogue closes [T121’s dirty exit](down-reuse.md#clean-second-accumulator-blackhole-contract) for compatible Blackhole FP32 accumulation.** There is no requirement for a reset, clean initial row state, or successor-side clear. This is an LLK contract and relocatable-object result for successfully completed, ordered programs. It is **not** a physical memset, arbitrary raw/SFPU-read or cross-precision guarantee, recovery after failure, or hardware validation.

## Matched variant

[Factory](../probes/down_handoff/factory.cpp) reuses T121’s two schedules, setting the kernel directory to `probes/down_handoff/kernels` for both arms. Reader/writer include their unmodified T121 counterparts. [Compute](../probes/down_handoff/kernels/compute.cpp) requires FP32 SyncHalf at compile time. [Shared schedule](../probes/down_handoff/kernels/handoff.hpp) calls the actual T121 compute loop for one or two jobs. Then **twice**, on every participating core:

```
tile_regs_acquire_math_clear();    // MATH: wait and invalidate selected half
tile_regs_commit();                // MATH: drain, post, flip
tile_regs_wait();                  // PACK: wait for post
tile_regs_release_math_clear();    // PACK: return credit, flip, no clear
```

An empty section carries the clear and ownership transfer only. No additional matmul, input wait/pop, pack, output reserve/push, writer action, CB, inter-core dependency or workload. The real jobs retain all their normal packs and waits. Both arms run the same code and pay two cleanup sections **per worker invocation**: A (110 + 50) pays 320, B (110) pays 220. Thus a future [paired comparison](down-reuse.md#future-paired-decision-blocked-pending-separate-review-and-authorization) includes avoided cleanup as well as team reuse, **not** pure dispatch cost. Use T136 for both arms, never a dirty T121 baseline. CB payload remains 13,312 B per core; logical DRAM traffic remains 18,513,920 B per arm.

## Proof and limits

Pinned tt-metal `cbd2992f8c73d2f440aa67626cb841eb1510b814`; paths below from `tt_metal/`, LLK paths from `tt_metal/tt-llk/tt_llk_blackhole/`.

* `hw/inc/api/compute/experimental/reg_api.h:16–40` explicitly requires the MATH-clear acquire and no-clear PACK release for **every** section with normal commit/wait. We do not change modes or mix release types. No independent DST writers, unpack-to-DST, partial SFPU access or direct register operations. `hw/inc/api/compute/reg_api.h:45–62,85–105` makes ownership, not a minimum payload, the prerequisite for commit/release. The LLK bodies below do not count packed tiles or require a pack instruction to transfer a section.
* `llk_lib/llk_math_common.h:94–178` initializes SyncHalf with two credits, waits for an available section, emits FP32 `CLR_HALF` using `dest_offset_id % 2`, and flips on commit. `common/inc/cmath_common.h:242–246,302–313` waits on max with MATH/SFPU/SYNC gated and drains MATH/SFPU before posting. In particular a clear-only section still orders the clear before publication. This uses ordinary synchronization startup, **not** any startup ZEROACC effect.
* `llk_lib/llk_pack_common.h:20–47,50–96` waits on zero with SYNC included (so SEMGET cannot bypass an unmet wait). With `clear_dest=false`, SEMGET waits for PACK itself, then the offset flips. The epilogue does not produce a payload, but still receives and returns each credit. PACK never zeroes either half, avoiding the PACK ZEROACC versus MATH write race.
* Let `m,p` be completed MATH commits and PACK releases. PACK takes sections in order, waits for `m>p`, and returns the credit only after the section is no longer read. MATH can start only if `m−p<2`. For `m=p` the next half is free; for `m=p+1` it is opposite the outstanding one. With two outstanding, even a clear-only acquire blocks. Thus no live pack can be clobbered, including when the output CB is stalled. A MATH stall on full implies PACK has committed work; a PACK stall on empty implies MATH has room. The epilogue has no CB dependency. This assumes progress of the original input/output protocol and LLK handshakes.

|Real jobs|Real half order from 0|Cleanup order|Final state|
|---:|---|---|---|
|1|0|1, 0|Both invalid, three posts and releases|
|2|0, 1|0, 1|Both invalid, four posts and releases|

The same argument swaps 0/1 if starting on 1. A single empty section would leave the last real result valid. Two consecutive clears visit both halves **after their last writes**, and neither PACK nor MATH rewrites them. At completion the semaphore is drained and both offsets agree (not necessarily zero). A compatible ordinary successor may start on either half and accumulate from invalidated rows. This is row validity for accumulation, not erasure of stored bits. A failed or interrupted program, concurrent successor, precision change, or consumer requiring physical zeros remains outside the claim.

## Offline evidence

`taskset -c 0,1 bash probes/down_handoff/offline.sh` from lab root. Uses existing T121 archived objects and fixture hashes read-only. All new outputs are under `.scratch/T136/`; [T121 source inventory](../.scratch/T136/t121.sha256) rechecked unchanged. Only native standalone tests were run. No device/discovery, vendor-linked execution, firmware execution, JIT, mounts, models, network or installs.

* [Test](../probes/down_handoff/test.cpp) captures the actual schedule callbacks with 72 multiplies per real section. Exhaustive finite interleaving of abstract MATH, PACK and writer operations with one CB output credit, two section credits, dirty values in **both** halves, distinct signed results and a no-clear additive successor. [Results](../.scratch/T136/down_handoff.log): each starting half yielded **44** reachable states for one job and **76** for two, including 6/15 simultaneous MATH/PACK ownership states on opposite halves and 5/12 full stalls. All steps advance a PC; every nonterminal has progress, exactly one drained clean terminal per case. **28/28** faulty handoffs rejected (zero or one cleanup, missing commit/release/wait, spurious pack, bypassed full wait × four cases). This is not a cycle simulator. Input streaming is folded into each real dot; read/write payload coverage is checked separately.
* [Unmodified T121 CPU test rebuilt in T136](../.scratch/T136/down_reuse.log): 40,960/40,960 words match both schedules and oracle, same three fixture hashes, 12,800 dirty second-job differences, 10 malformed traces rejected. This verifies the unchanged body, not hardware execution of the new tail.
* [Build log](../.scratch/T136/build.log): T121 descriptor model, five unlinked Blackhole objects, `factory.so` linked with `-z defs` and never loaded. `.text` bytes compared to T121 via its T069 objdump helper: identical reader/writer/UNPACK (992/708/1,636 B), MATH 892→984 B, PACK 1,724→1,804 B. Not linked device binaries or runtime-generated descriptors.
* [MATH disassembly](../.scratch/T136/trisc1.txt#L310): `0x32c` count 2, `0x33c` SEMWAIT, `0x340–348` writes `0x10144000 + (half & 1)` to instruction buffer (FP32 `CLR_HALF`, `common/inc/ckernel_ops.h:1054–1062`, `ckernel_instr_params.h:329`), stalls before `0x354` SEMPOST, flips at `0x35c`; `0x374,3a0–3a4` repeat once. Distinct from static wrapper ZEROACC. [PACK](../.scratch/T136/trisc2.txt#L625): `0x67c` count 2, `0x68c–694` SEMWAIT, stall for PACK, SEMGET, `0x6a0` flip, `0x6b8,6e4–6e8` repeat once; no payload pack or ZEROACC in tail.

Before any separately authorized timing, require the T121 review, seal and lifecycle gates on the new variant, verify actual descriptors and instructions, and add an ordered no-clear FP32 successor test on both one- and two-job owners with distinguishable expected outputs and poison. Any mismatch or unresolved successor contract blocks that use. No timing or deployment claim.
