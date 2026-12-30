# T069/A001 — M8 reader depth and group-size comparison

**Sealed offline for lead review; not run on hardware.** [T068](gate-reader-device.md) passed all four T063 cases; the original group4 p50 was 81.521 µs (r1) / 81.801 µs (r8), vs about 162.5 µs for serial. T069 isolates depth and group size around that winning schedule. No source or artifact from a previous seal was changed. No physical binary execution, device discovery, mount check, live health/journal capture, hardware, installs or network.

## Matched arms and wrap audit

| Arm | Tiles per group | Input CB capacity (each) | K512 groups / wraps | K5120 groups / wraps |
|---|---:|---:|---:|---:|
| `g4d4` | 4 | 4 | 4 / 4 | 40 / 40 |
| `g4d8` | 4 | 8 | 4 / 2 | 40 / 20 |
| `g8d8` | 8 | 8 | 2 / 2 | 20 / 20 |

- [`probes/gate_overlap/`](../probes/gate_overlap/) preserves T063 M8 geometry: BF16 A/output 512 B/page, BFP2_B B 320 B/page, one BF16 output CB page, one output owner per worker. A/B CB sizes are 2,048/1,280 B at depth4 and 4,096/2,560 B at depth8. Every group issues consecutive K pairs then **one NoC read barrier** before publishing either input CB. All arms consume ascending K into DST0 at HiFi4/FP32 and pack BF16 once. Logical full-gate payload stays **9,621,504 B per arm**. `g4d8` changes capacity only; `g8d8` has the same capacity/footprint as `g4d8` but uses it for a single group and halves barrier count. Depth may also affect allocation/placement, so latency alone does not prove which ports overlapped.
- **No straddled group.** [`protocol.hpp`](../probes/gate_overlap/kernels/protocol.hpp) reserves, publishes and pops exactly the group size. The SDK write/read pointer wraps at its exact limit. At g4d8 the start slot alternates 0/4, with slot offsets `i×512`/`i×320` inside the reserved contiguous region. Both test lengths divide capacity; K512 uses 16 physical K tiles and exercises two complete depth8 cycles. CB occupancy is tracked separately for A and B. The producer cannot overwrite a live half, and it publishes both current CBs before attempting its next reservation. If it waits for space on B after reserving A, the consumer can still pop both current groups without any dependency on that reservation.
- **Both sides fence before handoff.** NoC reads complete before reader publication. The pinned Blackhole compute pop implementation executes `STALLWAIT(...UNPACK)` before publishing the consumed count (`tt_metal/hw/ckernels/blackhole/metal/llk_io/llk_io_unpack.h:38–65`); producer reserve checks capacity minus received/acked (`tt_metal/hw/inc/api/dataflow/dataflow_api.h:406–430`). Thus slot reuse waits for the unpacker's last L1 use, not for an assumption that FPU or pack finishes synchronously. `matmul_tiles` uses indices relative to the CB read pointer, preserving K order regardless of which half is current. See `tt_metal/tt-llk/tt_llk_blackhole/llk_lib/llk_unpack_AB_matmul.h:473–491`. This is a source/protocol audit, not a physical deadlock-free guarantee or proof of actual concurrent NoC and math.
- **Baseline and distinct JIT identity.** Offline `.text` bytes for full-K `g4d4` and `g4d8` match the T063 group4 reader and all three TRISCs exactly; g8d8 differs on reader, unpack and math, while pack remains identical. Host capacity is separate from these code sections. Each arm has named `reader_<arm>.cpp` and `compute_<arm>.cpp` entries with compile-time arm consistency assertions; the SDK names the kernel from the file stem and derives a variant path. [`gate_overlap_launch.py`](../scripts/gate_overlap_launch.py) requires exactly one generated directory for each named reader and compute arm, checks that wrapper includes point to the respective sealed entry, requires their ELFs and confirms M8/HiFi4/FP32 in all compute descriptors. This is stronger than counting three indistinguishable variants. Host explicitly configures and checks capacity/page size; the runtime descriptor audit is geometry/identity evidence, not an independent read of live CB capacity.

## Workload, evidence and verification

Four fresh cases: **one core K512/N32 r1 then r8, then 72 cores K5120/N2304 r1 then r8**. The preliminary case uses the first 16 K pages, output tile 0 (stride 72 in original T022); it recomputes a short packed reference and checks all wraps. Full K uses the unchanged T022 references and pages. Both K512 cases must pass all log/readback/lifecycle/health/JIT gates before the seal-bound `k512-passed` marker admits K5120. No retries.

Each case shares resident A/B and keeps three distinct C buffers. First use is separate; 10 warmups then 200 matched enqueue-through-`Finish` timings per arm cycle six launch permutations. Retains all six pre/post raw readbacks and the `paired-ns.csv` triplets; parser independently checks parity, padding, and nearest-rank percentiles against the triplets. Host requires exact peer parity and the T063 packed-oracle limits. Output poison before the first and last measured-result validation catches stale output at those points; no assertion about untapped intermediate dispatches. No added host transfers inside the timers.

- [Device-free build](../.scratch/T069/build.log) compiled both host variants; offline ELF refused physical mode. [Cross-build](../.scratch/T069/cross-compile.log) used hash-matched actual T068 M8 descriptors and produced [22 unlinked relocatable RISC-V objects](../.scratch/T069/objects.log), including all K/compute arms; code-section control and group8 distinction passed. This does not constitute live JIT/link/execute.
- [Protocol test](../.scratch/T069/protocol.log) passed 438 two-thread cases (3 arms × 2 entry orders × one preliminary and all 72 full-K owners); depth8/group4 deliberately demonstrated two published groups resident, all wraps and ascending K, and three malformed traces were refused. [CPU oracle](../.scratch/T069/oracle.log): four fixture cases and exact-parity negatives; [lifecycle fault injection](../.scratch/T069/lifecycle-test.log) retained T063 behavior.
- [Parser](../.scratch/T069/parser-tests.log): four synthetic logs, 70 malformed logs refused; one synthetic retained-artifact set, 11 raw/JIT/trace negatives refused, including swapped wrapper identity. 31/89 s mock coverage passed, 90/91 s refused. [T061 policy replay](../.scratch/T069/reviewed-replay.log) passed both classifier bindings unchanged. No event injection.
- [Seal](../.scratch/T069/seal.log) extends T063 `8e55b54c1eebbec146c6849a6a8f5a70404389c3995f5a20574e90a5015e3ef0`: **15,428 paths** and **16** per-namespace case inputs. `gate_overlap_physical` SHA-256 `372aa8814419f1e32d2a331050eda649776460d2213985c06aa05c2e1b932d0b`. [Verify-only](../.scratch/T069/verify.log) passed, [wrong digest](../.scratch/T069/wrong-seal.log) refused. No physical marker consumed.

## Lead-only commands

Preserves T063/T061 reviewed boot/quiet/identity/link/AER/holder and overlap gates, one bound TT device, the four exact shared-lock inodes, read-only roots, and clean-entry/lifecycle rules for `0000:19:00.0` / ASIC `8FB73AF33254E512` / physical index 1 / 800 MHz. Explicitly **90 s** passive journal coverage, **105 s** from exit to complete postflight, **110 s + 2 s** outer postflight cap, **115 s + 5 s** worker cap. Immediate checks and passive postflight run on failure when possible, with bracketed coverage and no injected events. Run in separate non-root shells from the lab root, only under lead reservation and valid clean-entry attestation. No reset/retry/alternate card. Only verify-only was run here.

```bash
exec bash -p scripts/run_gate_overlap.sh --verify-manifest-only 1169cb9b394732f7ccb3f16f73a448fdc4bbc3be69d57119320dd454a2455db7
```

```bash
exec bash -p scripts/run_gate_overlap.sh --mount-check 1169cb9b394732f7ccb3f16f73a448fdc4bbc3be69d57119320dd454a2455db7
```

```bash
exec bash -p scripts/run_gate_overlap.sh --authorized-once 1169cb9b394732f7ccb3f16f73a448fdc4bbc3be69d57119320dd454a2455db7 --attest-clean-entry
```

Future evidence: `.scratch/T069/mount-approved-probe/sequence.log`, `.scratch/T069/authorized-gate-overlap/sequence.log` and its `k{512,5120}-r{1,8}/` cases. Stop on first failure and preserve raw logs and JIT cache. No new latency claim until then.
