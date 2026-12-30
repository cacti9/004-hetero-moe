# T187 — real bounded provider continuity

**Passed once.** The retained read-only T050 pack descriptor reproduced the existing T163 context; all 18 T155 tensors matched their pinned ledger digests. All 27 decoded FP32 matrices matched via nine ordered triple commitments and three arm identities (I, F, MSE). This confirms continuity with prior local enrollment, **not** whole-model authentication or a live T166 provider.

[Gate](../probes/ista_continuity/gate.py) · [aggregate result](../.scratch/T187/result.json) · [synthetic negatives](../probes/ista_continuity/test_gate.py) · [test log](../.scratch/T187/tests.txt). One CPU (0), nice 10, virtual-memory cap 2 GiB, core dumps off, umask 077, `python3 -IB`; peak RSS **251,300 KiB**. One-shot marker `.scratch/T187/consumed` created before opening the pack. Authorization consumed; no retry or enrollment. No model or capture imports, captures, inference, vendor runtime, network or device work. No raw data, coordinates, matrix exports or per-expert results written.

|Logical reads|Bytes|
|---|---:|
|T050 header + meta + experts.layout|4,637,726|
|T050 three IQ1_S blobs|20,736,000|
|T050 total|25,373,726|
|T155 nine weights + nine scales|56,401,920|
|Combined bounded reads|81,775,646|

Separate metadata: T163 500-byte manifest, three T155 ledgers and their length/header metadata (783,744 header/length bytes); local source and literal codebook checks. Counts are logical requests, not physical I/O.

## How the gate decides

1. [Metadata](../probes/ista_continuity/gate.py#L107) checks the pre-existing [T163 pin](../probes/ista_provider/test.py#L20) `d65d9efb2c6c818f4d7959f5ed4ff96b2999d3d6860013281d75c9f7e634d39d` before interpreting coordinates. Rehash each arm identity, require one identical sorted selection, and reconcile all T155 names, shapes, offsets, sizes and receipt pairs with the private header entries. Use exact historical T163 source hashes and IQ grid, not an identity derived from current weights.
2. [Descriptor verifier](../probes/ista_continuity/gate.py#L240) borrows one read-only regular descriptor; never reopens its path. Validate size, pinned T049 header and metadata sections, geometry, selected type/stride/clamp and bounds. [Ordered reads](../probes/ista_continuity/gate.py#L65) charge before each exact `pread`; reject overlaps, short reads and changed descriptor fingerprints. Rebuild T163 context including the three actual raw blob hashes, comparing before F reads. Each F file is opened privately once and hashed before decoding. This separates acquisition from verification so a future owner could pass a retained read-only sealed descriptor instead; this run used the real local regular file, **not** a sealed copy.
3. [Decoders](../probes/ista_continuity/gate.py#L182) transpose native IQ1_S and E2M1/E8M0 (`w1,w3,w2` = gate, up, down) to conventional KN; MSE uses ascending four-step search per 16 N lanes, nearest-even rounding, saturation and no gain. Require finite contiguous little-endian FP32 and correct shape. Hash matrix bytes in memory one projection at a time; verify the three hashes jointly against each arm/context/coordinate-specific T163 triple. No digest fitting or numerical tolerance.

Six synthetic tests passed, including read-only enforcement, overlap, truncation, substitution with identical bytes, stale/corrupted manifests, swapped projections, altered context/coordinate, invalid scale and nonfinite matrices. Safe synthetic-only rerun: `umask 077; ulimit -c 0; ulimit -v 2097152; taskset -c 0 nice -n 10 python3 -IB probes/ista_continuity/test_gate.py -v`.

**Remaining limit:** descriptor fingerprints are not writer exclusion. Untouched native bytes, future file state, separate engine reopens, upstream full shards and provider execution are not verified. [T178](ista-provider-provenance.md) whole-pack trust, immutable lifetime, linked-build and separate live-run gates remain.
