# Phase 13 — MXFP4 dual long context and prefill

**Deployed.** MXFP4 dual now runs at 18.97 warm tok/s at 8K and 18.81 at 262K. The 262K setting also passed a live `speed2` smoke test. The 48-task T391 comparison remains deferred.

## Changes and checks

- `probes/bh_p150/build13.py`, `copies13.py` and `tile13.py` build private T416 engines from pinned earlier sources. MXFP4 dual SHA-256 `7ae5ed96bbd42597e40d0334911ece92b03ad60a2506cf1621aac61518f665bc`. Keep `kMaxChunk=16384`; `plan13.cpp` and the planner tests pass at context 262144. The extra workspace versus 8192 is 2,921,725,952 bytes before attention/Engram. Context capacity is not the length of a measured prompt.
- Accept 0–8 permanent GPU homes. With none, use a uniform lendable base (6–16 copies per layer), no extra extension. Verify the seed and reject conflicts with the 75 T400 experts per layer. With permanent homes, retain dynamic extensions up to 16 total. `scripts/p150_geometry13.py` checks all forty layer maps.
- 82 RAM homes instead of 72: an additional 7,520,256,000 bytes (7.00 GiB) against T412's 20.39 GiB minimum available. Candidate admission 80 GiB available, 12 GiB live floor, 82 GiB cgroup ceiling, no cgroup swap. This is a candidate, not a measured safe maximum.
- MXFP4 short threshold 1024 instead of 2048; require the 2046-row L2 prefill to run in one chunk. Split longer logical peer calls into up to eight 2048-row tiles. CPU mocks passed 81 route/reduction cases and 960 read-ahead groups, including the 8333/8334 transition, compressed layers, seams, bad indices and error injection. No inference or device parity is implied.
- Private `speed2` long-context build `43435c1ff2235c55f2b17f9654f74df4e7fe9a6744f0d3a37e315b767286a2f6` caps workspace at 8192. IQ1_M keeps its 2048 peer cutoff and current short-prompt policy. Default 8K `speed2` stays on T407.
- Private launcher checks passed for seven modes at both contexts, preserving `--max-context`, model aliases and vision options. Eleven offline tests passed. Bank, model stamps and candidate tree checks passed. No bank files or original binaries changed; deployment adds a separate runtime tree.

## 262144-context audit

Window `35e78738-8b3d-4c46-a65e-27b0687c44e1`. First admission correctly refused at 78.9 GiB; after the operator freed memory, the idle checks passed. The first seven-stream run closed cleanly but the parser expected L33 in one chunk. The actual 2288 rows were 2048+240. Archived it unscored, added strict checks for both segments and reran from scratch, without changing the binary.

`matched13.py audit launch` and `table13.py audit`: receipt `63268cde972d83069a8baa0680a305cabefe0268f19333d5ff044b208e4aff59`. Ready in 36.33 s, 0 permanent / 16 copy / 82 RAM homes, seed 640/640. No conflicts in four occupancy samples; 471 and 107 slots populated immediately after the two long prompt loans, so startup capacity is not sustained occupancy. 80 boundary images and 4,800 NOC_READ words passed. 104 exact sampled checks covered 416,454 mask entries and 2,073,600 reduction floats, including tile seams. L33 again split 2048+240 and both segments passed. L8 (7999 → 2668 rows after layer 19) used 120 peer calls, 335,036 hits; L16 (15999 → 2668) used 200 calls, 566,632 hits. Zero cutoff, drops or cgroup swap, clean park. Peak cgroup 80.50 GiB, minimum available 15.77 GiB, A/B peak 69.25/66.94 °C. This validates a 262144 context **setting** and prompts up to 16000 tokens, not a full 262144-token prompt.

## Speed protocol

`speed` and `long` run T389 forward/reverse at 8192 and 262144. `table13.py` replays the [Phase 12](p150-phase12.md) dual reference (17.24 tok/s warm, 44.30 s L2 and 40.12 s L8 TTFT); comparisons to it include both placement and prefill changes. Each candidate used two starts, 17 requests per start, fixed 59.50 GiB budget, 2,496 MiB VRAM reserve, FP8 KV and vision off. The warm figure pools the two rates harmonically; other values are arithmetic means. The comparisons are descriptive, not isolated effects or a quality evaluation.

| Metric | T412 8K | T416 8K | T416 262K |
|---|---:|---:|---:|
| Permanent / total GPU / RAM homes per layer | 4/16/72 | 4/16/82 | 0/16/82 |
| Warm tok/s | 17.24 | 18.97 | 18.81 |
| Short / L2 / L8 TTFT (s) | 5.76 / 44.30 / 40.12 | 5.40 / 29.04 / 38.39 | 5.40 / 27.82 / 37.69 |
| P150a decode share | 27.71% | 27.76% | 27.54% |
| Refills | 82,939 | 72,476.5 | 73,165 |
| Request / warm reads (GiB) | 2,199 / 986 | 1,864 / 878 | 1,863 / 876 |
| Final process-tree PSS (GiB) | 57.87 | 64.92 | 64.95 |
| Total session (s) | 499.89 | 449.20 | 450.09 |

8K vs T412: warm +10.05%, L2 −34.44% (one 2046-row pass in both directions), L8 −4.31%, session −10.14%. Neither the 20 tok/s target nor halving L2 was achieved. At 262K, forward/reverse warm rates were 18.44/19.19 vs 18.92/19.02 at 8K. The −0.85% pooled difference changed sign by direction. Retain 16K chunks: no consistent decode regression, and the audit processed 15999 rows in one sweep. No direct 8192-vs-16384 cap speed comparison at fixed 262K was made.

Peak cgroup 80.46/81.20 GiB, minimum available 15.94/16.25 GiB at 8K/262K. Zero cgroup swap, high/max or OOM events, drops and new hardware faults. The 262K pair logged `sock_throttled=2`; machine-wide swap counters increased during both pairs. This is not a system-wide zero-pressure result. Keep 82 RAM homes; only 0.80 GiB remained under the peak cgroup ceiling including file cache.

Receipts under `.scratch/T416/`: `speed/complete.json` SHA-256 `32cb846a646c526caf978566424e00cc3e8efb76bc7af8070efbd13934bb0853`, `long/complete.json` `f33bef030af7afa260209b6cb664038157660b269b6e14314e837d286c3de5df`. Replay with `python3 -IB probes/bh_p150/table13.py audit` (also `speed`, `long`).

## Release

`release13.py publish` added `~/ResourceVol/p150-serving/v1/phase13/` with `pins.json` SHA-256 `f6839157e4b77566020ceacd197b99b6faa5b3fe89e39ed213d0effc8b8de936`. Launcher swapped atomically; prior copy retained privately. All seven normal preflights and both extended-context preflights passed. `smoke13.py` tested authenticated loopback with the mode alias and default dynamic vision. Ready: MXFP4 8192 **36.07 s**, MXFP4 262144 **36.48 s**, speed2 262144 **44.08 s**. All returned HTTP 200 `19`, opened A+B only, dropped zero routes and parked on SIGTERM (exit 0). Daily unit inactive; ASR active. No automatic start.

```sh
scripts/serve_p150.sh --mode mxfp4-dual --max-context 262144 --check
scripts/serve_p150.sh --mode mxfp4-dual --max-context 262144
# Alternatively, after Ctrl-C:
scripts/serve_p150.sh --mode speed2 --max-context 262144
```
