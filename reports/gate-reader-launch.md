# T063/A001 — M8 gate reader benchmark, sealed offline

**Ready for lead review, not a physical pass.** Added a new matched three-arm gate benchmark and guarded launcher; no previously sealed code or evidence changed. No physical worker invocation, device discovery, live journal/health or mount check, network or installs. The [T062](gate-m8-device.md) r8 journal timeout remains a failed on-time gate; this campaign has its own bounded deadlines and does not reinterpret that run.

## Comparison

The new [host](../probes/gate_reader/host.cpp) uses the T059 packed oracle, M8 layout and blocking enqueue-through-`Finish` timer, with shared resident input and weights, three distinct output buffers, and shared [reader/compute protocol](../probes/gate_reader/kernels/protocol.hpp). The same 8×32 BF16 two-face activation/output pages (512 B), 32×32 BFP2_B weights (320 B), ascending K, HiFi4/FP32 destination, BF16 pack and clean-entry requirement apply to all three arms.

| Arm | Input CB capacities A/B | Reader issuing pattern | K256 / K5120 read barriers per worker |
|---|---|---|---:|
| `serial` | 1 / 1 | T062 order: A read, barrier, publish; B read, barrier, publish | 16 / 320 |
| `paired` | 1 / 1 | Reserve both, read A/B, one barrier, publish both | 8 / 160 |
| `group4` | 4 / 4 | Four consecutive A/B page pairs, one barrier, publish both groups | 2 / 40 |

**Why group4 can wrap safely:** the whole ring is one group, not double buffered. A reserves 2,048 B, B 1,280 B. The [reader](../probes/gate_reader/kernels/reader.cpp) uses separate base pointers plus `i×512` / `i×320` for `i=0..3`, and waits for all reads before publishing. [Compute](../probes/gate_reader/kernels/compute.cpp) waits for both groups, multiplies page `i` against page `i` in order into the same DST0, then pops exactly four from both. The push/pop steps hit the limit exactly, never overshoot; both `Kt=8` and `160` have no partial group. A new producer reserve can wait for the previous group, but that group is already fully published before the next reserve. Each consumer waits only on its current group, never on the next before popping. Assuming ordinary SDK/NoC progress this protocol has no circular wait. See the pinned `tt_metal/hw/inc/api/dataflow/dataflow_api.h:188–220,230–275` wrap contract and `tt_metal/tt-llk/tt_llk_blackhole/llk_lib/llk_unpack_AB_matmul.h:473–491` for indexed tile addresses. Hardware progress has not been observed in this campaign.

- Four fresh cases in order: **one core K256/N32, r1 then r8**, then **72 cores K5120/N2304, r1 then r8**. K256 is eight T022 K pages from output tile 0, strided by 72 in the original packed weight stream and compacted for the one-core run. Its reference is recomputed from these pages, not sliced from a full-K result. It exercises two group4 iterations. The long arm retains all 11,520 weight pages and the T022 reference. Full-gate logical bytes are unchanged at **9,621,504 B** per arm. This isolates read scheduling and grouped consumption, not weight compression or host transfer.
- First dispatch + validation, 10 warmups and **200 matched timed trials per arm**. Six permutations are cycled (33 full cycles plus two trials), each arm having its own enqueue/`Finish` interval. A NaN poison before the first and last measured-result validations is outside timers. Both complete readbacks of all arms are kept, checked for exact bit equality, nonfinite values, inactive padding and the existing packed-reference limits (global and worst-row relative L2 ≤0.01, absolute error ≤0.125). The artifact audit independently checks exact parity across **all six** raw buffers, the observed JIT M8/HiFi4/FP32 descriptors and kernel variants, and the 200-row `paired-ns.csv` against nearest-rank summaries. No claim that every untapped intermediate dispatch wrote new data.

## Offline evidence

`bash -p probes/gate_reader/offline.sh` compiled and linked both [host variants](../.scratch/T063/build.log) in the private-dev, read-only-root and network-unshared build sandbox. The physical binary was never executed. The offline worker refused the physical CLI. The [cross-build](../.scratch/T063/cross-compile.log) used archived T061 M8 descriptors: [22 relocatable Blackhole RISC-V objects](../.scratch/T063/objects.log), including both K lengths and all three compute arms, passed. This is not a device JIT or live resource-allocation check.

- [CPU test](../.scratch/T063/oracle.log): four fixture/packed-oracle cases and four single-bit peer-parity negatives passed; K256 was additionally cross-checked against strided original packed pages. [Shared protocol test](../.scratch/T063/protocol.log): 438 bounded two-thread producer/consumer traces (each arm, both starting orders, one preliminary + 72 full owners), validation of all steps and whole-ring wrap, with missing barrier and wrong-page corruptions refused. [Prior lifecycle](../.scratch/T063/lifecycle-test.log) fault-injection passed, including retained resources on drain failure.
- [Parser tests](../.scratch/T063/parser-tests.log): four synthetic runtime logs + 70 negatives, one retained-artifact test + nine malformed raw/JIT/trace negatives. [T061 archived policy replay](../.scratch/T063/reviewed-replay.log) passed both classifier bindings with no new exemptions. Passive-wait mocks accepted 31 and 89 seconds, refused 90 and 91. No events were injected or requested from the live journal.
- [Seal](../.scratch/T063/seal.log) extends reviewed T061 `91bba5a66414267487f1671c9619ee774264a7051fa6cc4a5b87568f851df8f4`. **15,392 paths**, plus per-namespace recheck of 10 [case inputs](../.scratch/T063/case-inputs.sha256). Physical binary SHA-256 `a55f2e92b7b3bc734b90522ef4889b594d18337cfbcae284009408131a2f050d`. [Verify-only](../.scratch/T063/verify.log) passed, [wrong seal](../.scratch/T063/wrong-seal.log) refused. No mount or campaign marker created.

## Launch safeguards and precise lead commands

[`run_gate_reader.sh`](../scripts/run_gate_reader.sh) retains the T061 exact `0000:19:00.0` / ASIC `8FB73AF33254E512` / physical index 1 / 800 MHz, boot/link/AER, holder, quiet, overlap, single-node sandbox and four shared-lock identity checks. It requires a non-root `bash -p`, clean-entry attestation and an unchanged target snapshot across the one-shot mount check and one-shot campaign. [`gate_m8_reviewed.py`](../scripts/gate_m8_reviewed.py) drives preflight and is imported for the identical reviewed postflight classifiers and bracketed capture by [`gate_reader_launch.py`](../scripts/gate_reader_launch.py). **Only the deadlines change**: 90 s for passive journal coverage and 105 s total postflight from the exit marker, with a 110 s outer postflight command timeout plus 2 s kill grace. Existing 115 s + 5 s worker timeout, immediate checks on failure and 15 s + 2 s artifact audit remain. Budget up to several minutes for four cases; a lead-side wrapper should not impose the previous 30/45 s postflight caps. Both K256 passes, including journals and artifacts, are required before creating `k256-passed` and admitting either full-K case. Stop on failure; no retry, reset, exemptions or second card.

From `/home/thebe/ResourceVol/repos/my-labs/004-hetero-moe` in **separate** shells, in order. Only the first command was run for this investigation; the remaining phases are for the lead under a valid operator reservation and approved clean entry, not authorized by this report.

```bash
exec bash -p scripts/run_gate_reader.sh --verify-manifest-only 8e55b54c1eebbec146c6849a6a8f5a70404389c3995f5a20574e90a5015e3ef0
```

```bash
exec bash -p scripts/run_gate_reader.sh --mount-check 8e55b54c1eebbec146c6849a6a8f5a70404389c3995f5a20574e90a5015e3ef0
```

```bash
exec bash -p scripts/run_gate_reader.sh --authorized-once 8e55b54c1eebbec146c6849a6a8f5a70404389c3995f5a20574e90a5015e3ef0 --attest-clean-entry
```

Evidence locations after physical phases: `.scratch/T063/mount-approved-probe/sequence.log`, `.scratch/T063/authorized-gate-reader/sequence.log` and its `k{256,5120}-r{1,8}/` directories (readbacks, paired trace, JIT cache/audit, postflight, parsed metrics and full device log).
