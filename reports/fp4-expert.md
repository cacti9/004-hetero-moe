# T145/A001 B01 — matched direct FP4 M8 controls

**Offline only.** On eight T104 synthetic rows, [T142](fp4-opt.md) conventional MSE BFP4_B reduced full-output relative L2 against direct BFP8_B from **16.67% to 11.72%** with the same native page geometry and no gain. These are CPU results with rounded stage boundaries, not T142 Gaussian results, model quality, device fidelity or timings. All three hosts linked; physical entry is deliberately blocked. No launch authorization, seal or supervisor here.

## Matched design

[Fixture generator](../probes/fp4_expert/fixtures.py) reads only the six SHA-256 pinned private [T133](iq-source-fixture.md) `w1/w3/w2` weight/scale files (gate/up/down). E2M1 low nibble first along K, unsigned E8M0 per 32 K, source `[N,K]` transposed once to contiguous FP32 `[K,N]`. No IQ, intermediate BF16 weight rounding, transpose-B, gains or fitting to activations. Page `kt*Nt+nt`, TL/TR/BL/BR, 64 exponents over 16 neighboring N at fixed K; low fields first. Gate/up Kt×Nt = 160×72, down 72×160.

* Stock `4` and `8`: actual [T138 host SIMD wrapper](../probes/fp4_direct/host.cpp), Metalium `cbd2992f8c73d2f440aa67626cb841eb1510b814` headers only. T138 independent 23-place alignment, RNE and saturation check on every exponent and payload byte. Reproduced [T138](fp4-direct.md) numeric changed lanes 6,090,411 / 0 of 35,389,440; 2,042,364 negative source zeros canonicalized. F8 is numerically exact for these weights only.
* `mse`: same 4-bit factory, independent search on original groups over `floor(log2 peak)+{-2,-1,0,1}`, smallest step breaks ties. All three page-stream hashes match T142 KN-mse, stock 4 matches KN-stock. All **103,680** pages across three encoders independently inverted from actual bytes and matched encoder values bitwise; decoded pages feed references. [Hashes and results](../.scratch/T145/fixture.log).
* Same PCG64 seed 104001, 8×5120 integers −110…110 divided by 64, BF16-exact; input files compared bytewise across variants for prefixes **1,8,2,4**. NumPy FP32 products, RNE BF16 gate/up, `g=min(gate,10)`, `u=clip(up,-10,10)`, RNE BF16 `SiLU(g)*u`, one full down product rounded BF16. Zero clamps in each case. Unit route. Relative L2 pooled over eight rows vs F8 at each boundary:

|Encoder|Gate|Up|Hidden|Output|
|---|---:|---:|---:|---:|
|4 stock|.10729|.10644|.12833|.16667|
|4 MSE|.07479|.07382|.09152|.11722|

## Host and memory contract

[Isolated host](../probes/fp4_expert/host.cpp) retains [T104](expert-bfp8-launch.md) paired resident vs staged protocol: same three resident weights across two five-workload chains, one queue, gate/up, full activation bridge, down 110+50. HiFi4, FP32 destination; BF16 stage boundaries. Resident enqueue through Finish; staged adds [gather, pack/pad, blocking 81,920-byte write and read, unpack and scatter](../probes/expert_staged/staging.hpp). First pair, 10 warmup and 200 measured AB/BA pairs; pre/post poison, stage parity, unchanged T039 packed bounds, timed staged results checked outside timers. Not exercised on hardware.

[Factory](../probes/fp4_expert/factory.hpp) statically binds SDK tile size/format to reader stride and fixture geometry. A/B rings hold one group each; reserve/publish/pop 8, exactly 20 or 9 groups, no tail. C holds one compact tile; DST accumulates across K. Separate activation workload uses three full 2,048 B BF16 CBs for two inputs and result. Projection CB bytes per worker (not total L1 usage):

|Mode|B format ID|A 8×512|B 8×page|C|Total|Resident weights B|
|---|---:|---:|---:|---:|---:|---:|
|4 / mse|7|4096|8×576|512|9216|19,906,560|
|8|6|4096|8×1088|512|13312|37,601,280|

## Offline evidence and limits

[Offline phases](../probes/fp4_expert/offline.sh) `fixtures`, `cpu`, `link` in order, fresh private `.scratch/T145` only (0700, umask 077, two CPUs, one BLAS thread). Keep fixtures private. Each variant pins 23 files, five frozen kernels and nine local kernel sources. No accelerator runtime linked to executed CPU programs. [Scalar C++](../probes/fp4_expert/cpu.hpp) independently walks compact words in ascending K. Zero numeric error at every stage and row count: [4](../.scratch/T145/4/oracle.log), [8](../.scratch/T145/8/oracle.log), [mse](../.scratch/T145/mse/oracle.log). Per mode 52 malformed page, staging, parity and poison negatives refused. All six cross-fixture substitutions refused, including stock/MSE equal-length swaps. Stock byte oracle rejected exponent, payload and tile-swap corruption per matrix and width.

[Protocol](../.scratch/T145/protocol.log): 464 ring traces, three corrupt traces refused; [mocked reader](../probes/fp4_expert/reader_test.cpp) exercises actual reader source for 232 owners per width including page indices and byte strides. [Link log](../.scratch/T145/build.log): three SDK-linked hosts statically inspected for build/submit symbols, **never executed**. No device discovery, mesh, JIT, kernel target compilation, mounts, network or campaign actions. Mock dataflow cannot establish SDK descriptor propagation, NoC, deadlock freedom, SFPU or destination cleanliness.

Further work requires distinct T104-style review, authorization and unchanged safeguards including clean-entry attestation, identity/namespace/lock and health checks, lifecycle, parser negatives, timing and artifact checks, sealed per-mode pins and prior-case protections. Reader compile args now end in `2,bits` after both accessors; verify generated descriptors and format IDs per mode. Do not reuse T104 tokens, parser or seal. Link-only entry refuses unconditionally before discovery.
