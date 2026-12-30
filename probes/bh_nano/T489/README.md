# T489 standalone Nano KAT

**Offline N1** (from repo root):

- `bash .scratch/T489/build.sh cpu` builds and runs `nano_cpu` from only the quantizer, T482's header-only CPU packetizer and CPU_ONLY KAT code. Mock diagnostics deliberately include failures. All 80 expert images (270 MiB payload) round-trip through native BFP4; an independent dense T=1 CPU calculation via `bh_nano_run` cross-checks the sparse oracle. Mocked timeout, bad lane, infinity, worker error, failed park and scaling errors must fail and attempt park exactly once.
- `bash .scratch/T489/build.sh host` compiles the N2 front end only.
- After T481 firmware and fresh `bash .scratch/T482/build.sh`, run `bash .scratch/T489/build.sh link` to link `.scratch/T489/nano_kat` with T482/{device,quant,firmware}.o and report SHA256. Never run this binary in N1, not even for help.

**Authorized N2 supervisor only**: destructive writes to 80 non-contiguous synthetic slots/card, including 7167. No bank needed; never assume an existing bank remains valid. The supervisor owns passive preflight, permission, locks, canary, external watchdog policy and postflight. Not a replacement for Phase 21. Under the same two exclusive locks throughout, launch *one child per card, sequentially*, stop on any error. Use non-root, `BASALT_BH_SERIALS=0000040331924050,000004033192413D` for both, argv:

```
.scratch/T489/nano_kat --locked FD1 FD2 PATH BDF A|B
```

FD1 and FD2: inherited decimal descriptors >2 (`pass_fds`), already flocked EX for `$HOME/ResourceVol/p150-serving/device.lock` and `REPO/.scratch/T368/device.lock`, respectively. PATH and BDF are the supervisor's current validated device node and PCI domain:bus:device.function for the chosen serial. Last argument literal A (logical index 0, ordinal 26) or B (logical index 1, ordinal 27), never the Linux minor. Child ignores HUP/TERM/INT for orderly teardown; don't rely on signal termination for clean park.

**Receipt**: require exit 0, no FAIL/error, matching `BH bound slot=... serial=... node=... pci=...`, and eight ordered stderr pairs (`N` = 1,2,4,8,17,32,8,8; append ` disjoint80` and ` mixed44` respectively to the `run` lines of only the final two pairs):

```
run ordinal=O T=N
T=N lanes=768*N worst_row_rel_L2=FLOAT peak_over_rms=FLOAT
```

`lanes` is printed as decimal product. Worst per-row relative L2 <=0.03 and worst per-row max absolute error divided by reference row RMS <=0.15; every lane finite. Require these exact stdout lines with S/O substituted, after all worker checks, successful explicit park, close and binding re-check:

```
PASS nano serial=S ordinal=O workers=120 slot=7167 T=1,2,4,8,17,32,8,8 stress=disjoint80,mixed44 lanes=61440
BH parked all opened cards
```

FP32 oracle: BF16 x; sparse signed dyadic coefficients proven exactly BFP4-representable; `h = (16*tanh(max(W1*x,0)/16))²` as in Basalt `src/kernels/cpu/native_expert.cpp` gateless branch. Sum ten distinct `weight * W2*h` vectors per row with final non-normalized FP32 weights. No BF16 rounding of oracle intermediates; thresholds allow device approximations and are not silicon-calibrated. Original six cases: ID 511 shared across every row, other experts rotated; T=17 has two full groups plus one tail. Two additional T=8 commands: `disjoint80` has 80 singleton entries, `mixed44` has 22 grouped/singleton pairs in strict alternation, including all rows sharing 511, group {0,7} and final singleton {7}. CPU tests verify packet sizes, slot order, alternation and sparse masks via `nano::detail::execute`. This tests synthetic sparse data, not a dense quality or bank integrity claim.
