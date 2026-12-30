# T188/A001 — native M8 transpose-B diagnostic, link only

**Not runnable or authorized.** Isolated [worker](../probes/fp4_transpose_native/host.cpp) links a P150a probe but `main` unconditionally refuses before discovery. No launcher, hardware observation, vendor-runtime execution, device kernel compilation/JIT, model or capture reads, timing or campaign action. This narrows [T184](fp4-transpose.md) to one full gate-shaped projection and one shared synthetic B, not an expert, down-wave or quality test.

## Proposed diagnostic

- [Factory](../probes/fp4_transpose_native/factory.hpp): M8 × K5120 × N2304. One queue, 72 output owners, 160 K tiles, 20 groups of eight, one tile per core. A/B/C DRAM bytes 81,920 / 6,635,520 / 36,864. Per worker CB0 BF16 8×512, CB1 BFP4_B (ID 7) 8×576, CB16 BF16 1×512 = 9,216 B. Same buffers, reader accessor suffix `2,4`, logical B page `t*72+u`. Only projection compute arg 2 differs: `{160,2,0}` KN (`P`) and `{160,2,1}` NK (`Pᵀ` **within** the page). [Reverse startup](../probes/fp4_transpose_native/kernels/compute_impl.hpp), HiFi4, FP32 DST, `matmul_init(a,b,transpose)` and unmodified `(i,i,0)` tile calls. See [T183](fp4-transpose-audit.md) for expected XY and face-swap behavior.
- Explicit Blackhole **paired** math-clear acquire/release on every section (`tt_metal/hw/inc/api/compute/experimental/reg_api.h:16–39`); no ordinary release or independent DST writes. Acquire invalidates accumulator rows; release does not clear. Final zero-input KN projection checks a zero result after nonzero panels. Neither this nor a packed readback proves physical contents or a clean handoff for arbitrary subsequent kernels. Retain clean-entry and successor review; after any failure do not run a cleanup workload, reset or retry.
- Upload B once; require complete B readbacks equal before/after. Five `(t,j)` panels in order `(7,24),(8,0),(8,8),(8,16),(8,24)` straddle the ring wrap. For each, one A upload with row `r=0…7` selecting `32t+j+r` via BF16 +1, all else +0. Execute KN then NK, poisoning output and host readback with `0x7fc0` before each, blocking read and save before validation. End with zero A and one KN check: **11 workloads, no warmups or timer**. Each active panel must match all 18,432 BF16 words exactly; no PCC or error threshold. Each has exactly 17,856 lanes distinguishing flags. Terminal zero accepts either zero sign only.

## Independent future validator contract

[Generator and oracle](../probes/fp4_transpose_native/synthetic.hpp). All B pages zero except K tiles 7,8 at every N tile `u=0…71`. To reconstruct output `r,c` (`c=0…31`), take physical `(y,x)=(j+r,c)` for KN or `(c,j+r)` for NK. Set `f=2*(y//16)+x//16`, `h=16*f+y%16`, `l=x%16`. Exponent byte `E=80+h` at t=8, `143−h` at t=7. Define

```
z = (t-7)*97 + f*19 + (y%16)*23 + l*11 + (y%16)*l*7
mag = 4 + z%4
sign = ((z//7 + y%16 + 3*l)%2) XOR ((u >> (l%7)) & 1)
value = (-1)^sign * mag * 2^(E-129)
```

Code `8*sign+mag` is low-first at byte `64+8*h+l//2`; decode the original physical exponent. T184 adaptation uses magnitudes 4…7 so differing exponents cannot alias (compile-time assertion). At `t=8,j=0,u=0,r=0` the expected KN/NK BF16 words at `c=0,1,16` are respectively `a820/a820`, `2800/2880`, `3000/b860`. All active lanes are normal exact dyadics. Output lane index `256*u + 128*(c//16) + 16*r + c%16`, little-endian. Require exactly `{kn,nk}-<t>-<j>.bf16` for each panel plus `zero.bf16`, each 36,864 B, private fresh output directory. Require ordered begin/lanes PASS markers (orientation count 0 only on zero), both B checks, queue drained, successful explicit close, wrapper released, worker complete **and clean process exit**. Recompute all lanes independently, reject missing/stale files and wrong flags. These are proposed checks, not executed validations.

## Evidence and admission blockers

`nice -n 10 taskset -c 2,3 bash probes/fp4_transpose_native/offline.sh` from root with fresh private `.scratch/T188` only. [Build](../.scratch/T188/build.log) at Metalium `cbd2992f8c73d2f440aa67626cb841eb1510b814` succeeded. Static [symbols](../.scratch/T188/symbols.log) include worker/build/submit. [Six embedded kernel pins](../.scratch/T188/pins.inc) SHA-256 `41e0882a01a11c1124c764b80f8368ab732ce8db5a5cbf8b2de4a3c802247cef`; link-only ELF `4e73f6915e559be84802c5372beefc2224b9065640ee7347b810a13745c2f471`. [Local hashes](../.scratch/T188/local.sha256) `9bc0db3585f5c48aff13338ad0e40ace8672a071cfb4150bd0cf8689dea6ed5b` are **not** a launch seal. No ELF execution or oracle run.

Reserved interface only: canonical kernel directory, `11x10`, `--physical-authorized` as three arguments, `FP4_TRANSPOSE_NAMESPACE=T188-one-node-checked`, CUDA visibility empty. **No argument or token admits this ELF.** A future separate review must explicitly resolve the hard veto and rebuild/reseal. [Backend](../probes/fp4_transpose_native/backend.hpp) retains one Blackhole unit mesh, logical 0 / physical 1, `0000:19:00.0`, 110-worker live grid checks and [T104 lifecycle](../probes/expert_host/lifecycle.hpp) with persistent buffers through failure drain/close and no close retry. Requires an independent [T104-style supervisor](expert-bfp8-launch.md) including ASIC `8FB73AF33254E512`, clock and reservation, exact locks/sole node, overlap, journal and health gates, isolation, bounded timeouts, immutable inputs/dependencies, parser negatives and fresh approval. Review explicit-clear exit state, descriptor/ELF variants and both compile-time flags before any hardware qualification. No T104 authorization or seal transfers.
