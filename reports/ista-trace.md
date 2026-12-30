# T067 — opt-in ISTA routed-expert host trace

**Offline engineering probe only.** No offload, CUDA synchronization, live server, hardware discovery, installation, download, or model access. Intended for a matched one-slot [T055](ista-peer-device.md) HTTP run to test [T065's assumptions](ista-tt-integration.md). Not a loader, accelerator integration, or qualification to launch.

## Reproduce and stage

From the lab repository root on the existing Linux toolchain, in order (fresh `.scratch/T067` only):

```bash
bash probes/ista_trace/offline.sh stock
bash probes/ista_trace/offline.sh trace
bash probes/ista_trace/offline.sh test
```

[Wrapper](../probes/ista_trace/offline.sh) and [build](../probes/ista_trace/inside.sh) reproduce the [T053](ista-peer-build.md) recipe without writing T003 or using T053 artifacts. Private bubblewrap namespaces, no device nodes for accelerators, network routes or `/sys`, read-only system tools, pin and probe, all writable paths including home/tmp/cache under T067. `stock` requires clean `b9761d8d944888a0b8de5b568f7e4b24e1f1580d`, copies it to `.scratch/T067/src`, configures DeepSeek41 Release, CUDA 120 plus Ada peer kernels, Python env/tests off, four jobs, nice 10, idle I/O, 6 GiB per-process virtual limit. `trace` applies [trace.patch](../probes/ista_trace/trace.patch) plus [ista_trace.hpp](../probes/ista_trace/ista_trace.hpp) only there, then rebuilds in place. Keep the whole `.scratch/T067/stage` tree including `bin`, `serve`, `tools`, `assets`, `data` and release metadata together. `trace` replaces the local stock ELF; use the same final binary with tracing off/on, not an unverified mixed tree. `logs/stock.sha256` refers to the intermediate ELF.

## Offline verification

**Passed:** [stock, 333 build steps in 316.606 s](../.scratch/T067/logs/stock.log), [trace, 12 incremental steps in 5.546 s](../.scratch/T067/logs/trace.log), [tests](../.scratch/T067/logs/test.log). The final engine reports `v0.11.0 (b9761d8d94-dirty)` as expected for the isolated patch. [Input hashes](../.scratch/T067/logs/inputs.sha256), [final hashes](../.scratch/T067/logs/trace.sha256): `stage/bin/basalt` 155,205,808 bytes SHA-256 `cfa2e59ac2a54d79aa328920033d477e3f9a6b7328ca74e5e662866cac88d714`; `stage/bin/basalt-vision` 3,071,920 bytes SHA-256 `b6c41c5ee2ddb9eacee5ee41bbcb91607ad66102e11ff723dae861ec2d12c081`. Both dependency checks passed, `--list-flags` matched local stock, both 120 and 89 appear in the [engine cubin listing](../.scratch/T067/logs/trace.cubins). The isolated stock rebuild is not byte-identical to the T053 release; do not substitute its digest for T053's.

[Host fixture](../probes/ista_trace/mock.cpp) used the actual producer header with synthetic lookup arrays, not engine execution. [Tests](../probes/ista_trace/tests.py) checked disabled and six path-refusal conditions, T=1..6 (240 records), all eight tiers, no/host/direct join, maximum 36 groups, summary and JSONL, 28 malformed or unsafe inputs including recomputed checksums and late-record failure with no partial export, capacity and unsupported geometry rejection. `bash -n` passed all scripts. No live behavior, measured trace overhead, or output parity is claimed.

## Measurement contract

- One Linux serve command thread; `Runtime::execute` starts recording after initialization. `batch_round.cpp` scopes only the two singleton `decode_window` branches, excluding folded prompt reads, draft passes, admission work outside these branches and grouped multi-slot windows. `slot_window.cpp` tags the final layer with accepted draft and emitted counts after verification. There is **no request ID**: window index is process-wide. Reconcile each request by cumulative window counts and server counters; reject a mismatch rather than treating missed windows as zero. Not for concurrent, split, lossy routing, CLI generate or non-slot serve paths.
- Both `KernelOps::routed_run` (single) and `routed_shared_window` record around existing calls in `src/models/deepseek41/ops_kernels_routed.cpp`. Final groups are `(expert ID, assignment count, tier)` in lookup order: one per expert, counts from CSR `start[i+1]-start[i]`, not slot count. Tiers `main`, `peer`, `bus_main`, `bus_peer`, `ram`, `mapped`, `refill_pending`, `refill_ready`. The first four use **post-fetch** flags, not static homes. CPU mapped-file fallback is tagged in [lookup](../.scratch/T003/basalt/src/core/expert_tier_lookup.cpp#L187). RAM means a host place, not necessarily CUDA-registered. Refills reflect the *first existing scan* of states by [run_reading_cpu](../.scratch/T003/basalt/src/core/expert_tier_lookup.cpp#L527) after initial CPU drain, not state at lookup, simultaneous snapshots or disk completion timestamps. A pending refill can become ready during another sub-batch. No new polling or waits.
- `ns` has twelve host steady-clock timestamps: `before_ids`, `ids_ready` bracket existing host polling/sync; `lookup_begin`, `lookup_end` bracket tier lookup including any read issue; `fetched` follows fetch scheduling; `before_cpu`, `published` bracket CPU start including quantization; `sum_queued` is return from enqueue, not kernel completion; `drain_begin`, `drained` bracket the ready-pool join including caller work; `file_done` follows read/CPU sub-batches; `released` follows `jw.raise()` before gap/pump, including promotion decisions and any nondeferred peer finish. `wait_ns` alone is a duration, the sum around successful `wait_one` calls (not final `await_reads` or mapped page faults). Conditional regions are timestamped even if empty. `host_join=false` means the release site did not ring the host word. Flags identify peer-only join, deferred peer and fused shared addition. Host intervals are **not GPU stall, pure compute, SSD service time, or causal savings**.
- No clock/file work on disabled layers; enabled costs twelve clock samples/visit plus two per `wait_one`, ≤36 small group records, no hot-loop file I/O or per-visit allocations. One 40 MiB zero-initialized array, 163,840 visits = 4096 complete 40-layer windows (T055 reported 3007/3174), no wraparound. Fixed 32-byte little-endian header, 256-byte records, 8-byte end marker; maximum 41,943,080 bytes. No token IDs, prompts, route weights, tensors, addresses or model bytes. Expert patterns and timing can still leak workload information: keep private. Trace timing/memory may change scheduling, adaptive policies, sampling and placement; benchmark perturbation, do not assume equivalence.
- Disabled unless `BASALT_ISTA_TRACE_DIR` is set to an existing absolute **0700 owner-only directory**. Linux `openat2` disallows symlinks including parents, pins the directory; exclusive fixed `ista-v1.bin`, mode 0600, no following, truncation or reuse. Use a fresh private trusted local directory, not shared/network storage. Unsupported syscall, permission/path conflict or allocation failure silently bypasses recording; absence or empty output invalidates measurement. Flush only after `run_requests()` returns successfully on normal shutdown, not on crash or abort. No fsync guarantee. [Decoder](../probes/ista_trace/decode.py) checks file type/owner/mode, size, layout, footer, FNV-1a payload check (accidental corruption only), rejection counter, layer order, geometry, group uniqueness, row sums, monotonic host timestamps, wait constraints, join flags and acceptance. An overflow, partial run or unsupported geometry is not a usable trace.

## Future 5090-only comparison (not executed)

Use a separately reviewed successor of [T055 runner](../scripts/basalt_warm.py#L16) with fresh run paths and final ELF hash; do **not** weaken the frozen hash check, repurpose T055 folders or just set an environment variable on its old binary. Preserve verified pack and interpreter, UUID visibility, one slot, paused ASR and restoration, desktop-active policy, pre/post journal/health checks, resource controls, prompt order, client and limits. Only after approval, the engine argument/environment delta is:

```bash
# ROOT, RUN = absolute lab root and new private run directory; engine launched by future guarded harness
BIN="$ROOT/.scratch/T067/stage/bin/basalt"
PACK="$ROOT/.scratch/T050/DeepSeek-V4.1-Flash-1214-GSQ-RCO-IQ1_M.basalt"
PY="$ROOT/.scratch/T042/venv/bin/python"
unset BASALT_ISTA_TRACE_DIR                    # control: same ELF
# enabled arm only, fresh run: mkdir -m 700 "$RUN/trace" && export BASALT_ISTA_TRACE_DIR="$RUN/trace"
# equivalent argv, not a standalone launch authorization:
argv=("$BIN" serve "$PACK" --python "$PY" --host 127.0.0.1 --port 18942 --alias basalt
      --gpu 0 --vision off --max-running 1 --max-context 8192 --ple-io direct --kv fp8
      --ram-reserve-mib 8192 --vram-reserve-mib 2304)
```

Pass the variable specifically to the server's inherited engine environment (not client). Require a newly created empty trace on enabled startup, then a successful graceful engine QUIT, valid trace and clean postflight. After shutdown, from repository root:

```bash
umask 077
python3 -IBS probes/ista_trace/decode.py "$RUN/trace/ista-v1.bin"
python3 -IBS probes/ista_trace/decode.py "$RUN/trace/ista-v1.bin" --jsonl > "$RUN/visits.jsonl"
```

Compare alternating disabled/enabled fresh servers and an original-stock control with the same two coding prompts. Check zero cache reuse, produced/accepted/offered/window counts, tier totals, active placements, pool settings, errors and identical deterministic controls separately from sampled throughput. Track `predicted_ms` per generated token, TTFT, and distributions conditioned on T, ready RAM groups, refill readiness, layer and request. Reject incomplete/mixed scope. T055's lifetime tier totals differed from request sums; don't force equality. A host-only trace cannot tell how much late CPU work is hidden behind CUDA, or prove a TT deadline; follow with separate controls before considering any routing change.
