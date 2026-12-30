# Single-tile BFP2_B matmul probe — offline host build

**Status:** host executable compiled and linked; **not run**, and neither device kernel JIT nor Blackhole execution has been tested. This is a proposed low-level test, not evidence that BFP2_B matmul works or that TTNN supports BFP2. The source audit and encoding assumptions are in `reports/formats.md`; the referenced TT Metal revision was `cbd2992f8c73d2f440aa67626cb841eb1510b814`.

## Probe

`probes/bfp2_matmul/main.cpp` constructs two separate single-core, single-32×32-tile Metal programs at logical core (0,0), each doing identity × weight via `matmul_tiles` (HiFi4, default destination accumulation) into BF16. The mixed program uses a 320-byte Bfp2_b CB 1 and BF16 CB 0/16; the control uses BF16 CBs throughout and the decoded reference as its weight. Input and output use DRAM page buffers; host converts the BF16 identity and control from row-major to face order, and untilizes output. The BFP2 tile is uploaded unchanged. Each program has one page per CB and one tile per dimension. Kernel sources under `probes/bfp2_matmul/kernels/` are copied from TT Metal's Apache-2.0 single-core matmul example; no TT checkout files were changed.

Inputs, supplied at runtime, are exactly 320 bytes of packed Bfp2_b tile and 2048 bytes of decoded row-major little-endian BF16 values, respectively. The probe checks file sizes and rejects non-finite reference values. It assumes the packed tile's face order, shared exponents and matrix orientation match that reference; it does not independently decode the packed bytes. Both programs compare all 1024 finite values numerically for exact equality (signed zeros compare equal), report the first eight mismatch coordinates and max finite absolute error, and return nonzero on mismatch. Exact equality is a deliberately strict identity diagnostic, not a general matmul tolerance or a bitwise signed-zero test. The control must pass before attributing a mixed failure to BFP2; both can fail for layout, runtime or kernel reasons. Non-finite output counts as mismatch, but is excluded from the reported max absolute error.

## Offline build and later execution

With an existing matching TT Metal build and its dependencies available, from the lab root:

```sh
# Optional overrides: TT_METAL_HOME=<checkout> TT_BUILD=<existing-build-dir>
python3 probes/bfp2_matmul/build.py > .scratch/T008/build.log 2>&1
```

The build script reads the existing build's compile database for the upstream single-core example's includes and preprocessor flags, then compiles and links the host only, placing its executable and compiler temporaries in `.scratch/T008`. This succeeded with the existing `build-arch` and produced `.scratch/T008/bfp2_matmul`; the link uses existing TT libraries and records their absolute paths. It does not invoke CMake, rebuild the checkout, run the executable, or compile device code. The compile database here includes `TT_UMD_BUILD_SIMULATION`; the build result alone does not establish compatibility with a physical Blackhole runtime. Rebuild against the intended matching Blackhole software/runtime as necessary.

**Historical interface only; do not launch the T008 executable.** T010 superseded the unguarded T008 artifact with a target-checked host build and validated the one-tile identity case under separate operator authorization. See [T010's device report](bfp2-device.md). The original three positional arguments were:

```sh
.scratch/T008/bfp2_matmul .scratch/T007/weights.bin .scratch/T007/expected.bin \
  "$PWD/probes/bfp2_matmul/kernels"
```

The third argument is an absolute kernel-directory path. Success requires `BF16 control mismatches=0` and `BFP2_B mismatches=0`, exit status 0, and a clean device close. Inputs were not available/required during this offline build; their format and agreement must be established independently. Runtime may create JIT/cache files; arrange the runtime's cache/output directories per the operator's environment and write policy before executing. Nothing here confirms absolute external kernel paths, BFP2 CB page handling, dataflow, format configuration, or JIT compilation work in the target environment.

## Limitations and blockers

No hardware access, device enumeration, program launch, device compilation, measured output, performance, format validation, or numerical support claim was made. Even a future pass validates only this particular tile, identity input, core, default accumulation and HiFi4 path; test signed values/exponents, other operands and accumulation modes, repeated launches and address changes separately. A launch hang, JIT failure, unsupported format, invalid page allocation or output mismatch is a test result requiring investigation, not proof of general hardware incapability. The probe does not test TTNN, native packed arithmetic, or throughput.
