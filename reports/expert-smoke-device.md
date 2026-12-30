# T038 — physical full BFP2_B expert, one active row

**PASS** at 2026-12-25 12:35:51 JST on reserved `0000:19:00.0`, ASIC `8FB73AF33254E512`. [Sequence](../.scratch/expert-smoke/authorized-smoke/sequence.log) and [device log](../.scratch/expert-smoke/authorized-smoke/r1/device.log). Lead ran the three direct commands in [T036](expert-smoke-launch.md) with seal `4536569cd6c11db2c072b573731dbf21fca323a623d82eda3ab1fff0df9bb51b` under standing authorization, once each, no retries. Single node, fresh process, normal runtime startup. Both mount and workload passed; explicit close 1, bounded process exit 0, immediate holders clear and journal postflight accepted.

Clean-entry basis: standing exclusive reservation, [prior compatible gate series](gate-bench-device.md) cleanly completed, no known interrupted work since. Fresh Metalium initialization covers the full Tensix grid, including 38 workers not used in gate. At pinned TT-Metal revision `cbd2992f8c73d2f440aa67626cb841eb1510b814`, `tt_metal/impl/context/metal_context.cpp:317` calls firmware launch, `impl/device/firmware/risc_firmware_initializer.cpp:241,1483–1517,1650–1686` initializes the logical grid and waits for startup, and `hw/firmware/src/tt-1xx/brisc.cc:516,400` invokes setup with `ex_zeroacc`. See [DST audit](expert-dst.md). This is a source-based entry argument, not raw register observation.

Layer 0 expert 0, optimized BFP2_B gate/up/down, BF16 boundaries, one synthetic active row plus 31 zero rows. Live 110 distinct TENSIX workers on 11×10; final projection 110+50 output tiles. Stages compared against packed CPU BF16 references after the resident pipeline, not the original STQ weights.

|Stage|Relative L2|Cosine|Max abs|
|---|---:|---:|---:|
|Gate|0.00058851976|0.99999983|0.015625|
|Up|0.00074383283|0.99999972|0.015625|
|Clamped SwiGLU|0.00062106588|0.99999981|0.015625|
|Output|0.0015639745|0.99999878|0.015625|

All nonfinite and nonzero padding counts were zero. This verifies the sampled implementation, not throughput or model quality. The [CPU packed-vs-STQ comparison](full-expert.md) for this input had 0.68823 relative L2; conversion loss remains separate and large. Earlier gate-only runs used float32 references, not these BF16 references.
