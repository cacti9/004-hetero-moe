# T011 BF16 × BFP2_B reduction probe

## Scope and status

Initial work was host-only and refused physical execution. Following explicit fresh operator authorization, a guarded K=32 then K=64 physical sequence was run; see the appended results. T010's original `probes/bfp2_matmul/` and `.scratch/T007` baseline remain unchanged. The probe retains T010's dump suppression, target descriptor/BDF and visibility checks, with a new one-shot launcher. Lead records campaign.

## Construction

`probes/bfp2_reduce/main.cpp` extends the T010 single output-tile program to Kt=1 or 2, with one DRAM page per input tile, single-tile circular buffers and the original reader/compute/writer kernels in `probes/bfp2_reduce/kernels/`. The compute kernel keeps one destination register tile acquired across all Kt matmuls and packs once. Reader indexes A and B separately by kt. The BF16 control uses the decoded BFP2 weights, not the original unquantized values; both control and mixed runs compare exactly against the same CPU result. The authorized results below test this design only for the specified fixtures.

`probes/bfp2_reduce/fixtures.py` produces deterministic nonidentity, nonsymmetric, signed 32×32 A and W tiles with values in {-1,0,1}; K=64 uses two different A and packed W tiles. Each group has exactly representable BFP2 values and all sums are small integers exactly representable in BF16. It uses the independent T007 reference encoder/decoder (`probes/bfp2_host/run.py`) and computes CPU matrix products from the *decoded packed bytes*. It separately checks the original exact weights give the same sums. Fixture layouts are tile-major, each tile logical row-major BF16 little-endian; packed BFP2 tiles use T007 face order. Host code tilizes the BF16 input and control tiles; packed BFP2 bytes are supplied as-is.

`probes/bfp2_reduce/check_packer.py` compiles and runs the existing T007 Metalium host packer in mock mode, comparing FP32 and BF16, row-major/face-major/single tile packing and unpacking against both K=64 fixtures. This is a host-side packer test, not a device result. Mock cluster warnings in `.scratch/T011/packer.log` reflect the mock descriptor.

## Results

- Host executable compiled successfully: `.scratch/T011/build.log`.
- Independent fixture and Metalium packer checks passed: `.scratch/T011/fixtures.log`, `.scratch/T011/packer.log`.
- K=32 CPU output: range −20..14, 791/1024 nonzero. K=64: range −22..22, 943/1024 nonzero.
- K=64 negative CPU checks detect dropping tile 0 in 791 positions, dropping tile 1 in 892, and swapping B tiles in 558. These validate fixture sensitivity, not hardware execution.
- Both Kt=1 and Kt=2 pass offline length, kernel-path and saved T010 target descriptor checks; the non-offline invocation is refused before discovery: `.scratch/T011/offline.log`.
- Fixture binary lengths and SHA256 are in `.scratch/T011/fixtures.log`; inputs and expected outputs are under `.scratch/T011/k32/` and `.scratch/T011/k64/`.

All initial host-only commands ran offline in bubblewrap with a read-only host root, synthetic `/dev`, network unshared, and only `.scratch/T011` bound writable. Temporary compiler and packer files, HOME and cache stayed in that directory. Relevant prior evidence: `reports/bfp2-host.md`, `reports/bfp2-matmul.md`; sources: `probes/bfp2_host/`, `probes/bfp2_matmul/`. No sibling lab or checkout was modified and nothing installed.

## Freshly authorized physical sequence

The operator reserved P150a `0000:19:00.0`, authorizing one bounded invocation per size, in order, with the existing shared UMD locks and lab-backed sandbox `/tmp`. `probes/bfp2_reduce/run_authorized.sh` implements an atomic one-shot campaign directory, checks fixture/kernel/executable SHA256 before each invocation, and gates K=64 on K=32 status 0, both zero-mismatch markers, explicit successful close, wrapper release and clean kernel postflight. It uses 115 seconds plus a 5-second kill grace per invocation. Before each, it checks the exact target and ASIC, 800 MHz, fuser/lslocks idleness and kernel journal. The sandbox has read-only host root, isolated network, only the target accelerator node, the four original writable shared lock inodes and lab-local runtime/cache/tmp. As in T010 these are point-in-time checks, not an exclusive reservation mechanism. No reset, retry, or recovery was performed.

Offline first: rebuilt host executable (`.scratch/T011/build-authorized.log`), checked both fixtures and saved descriptor in synthetic `/dev` (`.scratch/T011/offline-authorized.log`), ran `bash -n`, then verified target-node mount, shared lock inodes and lab-backed `/tmp` (`.scratch/T011/mount-check.log`). The initial refusal noted above describes the earlier offline executable; the authorized rebuild enables the physical path. The one-shot directory now exists, preventing a rerun.

| K | BF16 control mismatches / max abs | BFP2_B mismatches / max abs | process | close |
|---|---:|---:|---:|---|
| 32 | 0 / 0 | 0 / 0 | 0 | explicit close 1, wrapper released |
| 64 | 0 / 0 | 0 / 0 | 0 | explicit close 1, wrapper released |

For both cases the device log shows BF16 control first and BFP2_B second; K=64 started only after K=32 completed and passed. Preflights at 18:51:36 and 18:51:40 +09:00 found no fuser holders, no matching locks or new matching kernel faults; kernel postflights had no matches. The complete commands, preflights, gate and statuses are in `.scratch/T011/authorized-sequence/sequence.log`; each `k32/` and `k64/` subdirectory contains `device.log`, fuser/lslocks evidence and kernel pre/postflight logs. Inputs and code identities are in `.scratch/T011/authorized.sha256`.

These results establish exact agreement for the two deterministic small-integer fixtures on one core with the tested HiFi4 configuration and the specified output layout; they are not general accuracy, throughput, TTNN support, or broad shape/format claims. The dropped/swapped-tile tests above are CPU fixture sensitivity checks, not injected device failures.
