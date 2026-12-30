# T073 — reconciled ISTA verification trace, 5090 only

Ran `bash scripts/run_basalt_trace_v2.sh` once using T071's verified binary, then `python3 -IBS scripts/trace_opportunity.py`. Evidence in `.scratch/T073/{health,off,on}.log`, `summary.json`, `opportunity.json`, per-arm server logs and private trace. Desktop active, 4060 Ti ASR left running, no TT. 4 KiB and 1.25 MiB pinned round trips verified, CUDA context closed. Two launches both exited 0, peak service memory 74.8 / 76 GiB, swap zero. No recorded postflight fault. Same binary, one slot, defaults as T070. Two 5,120-token sampled requests each, 114/112 prompt tokens, no prompt cache.

|Arm|Decode tok/s 1 / 2|Pooled|Decode windows 1 / 2|TTFT s 1 / 2|
|---|---|---:|---|---|
|off|61.4 / 65.5|63.35|1501 / 1518|4.284 / 3.615|
|on|57.3 / 65.0|60.88|1998 / 1440|4.235 / 3.762|

Different acceptance and generated sequences are possible; do not infer instrumentation overhead from those rates. V2 strict checksum, completeness, shape, flags, host clock ordering and per-request timing reconciliation passed. 3,438 windows, **137,520 visits**, 45 T7 and 53 T8 windows. 8,423 offers, 6,804 accepted; emitted 10,238 plus two admission tokens = 10,240. Four accepted-window tokens clipped by request limits. Prompt and draft passes not traced.

## What matters for P150a placement

- 2,066,020 distinct within-visit expert groups, 1,345,723 main and 720,297 CPU (689,390 RAM, 30,505 refill pending and 402 refill ready at scan). 5.24 CPU groups per visit. 627,067 **single-row CPU groups** (87.1%). 108,330 visits with ≥3 CPU groups. Single-user speculative windows rarely fill one expert's M8 tile.
- Only 1.50% of groups were refills but 23,971 visits had one or more. 23,653 visits (17.2%) included explicit `wait_one` intervals. These sum to **44.538 s** across 168.199 s of server decode (26.5% ratio), averaging 1.883 ms per waiting visit. This is time inside the host wait API, **not** physical SSD service or exposed GPU stall. Separate requests recorded 24.092 and 20.446 s. CPU drain region 83.971 s; file region 48.409 s **includes** wait_one. Both are contained in 138.496 s from fetch return to release. Concurrent work can hide these intervals.
- Initial expert homes 31 main / 223 RAM / 130 file per layer, RAM expert tier 62.1 GiB. A lookup-time intervention before file reads is worth testing, not just a post-fetch worker. Refill identities and eviction will change with placement. Do not sum wait times as projected gains.
- Link sensitivity: sum T040 single-P150 locked-host round-trip p50 by actual CPU group multiplicity, vs sending every window row once per CPU-containing visit with a local weighted sum. Widths 3/5/7 linearly interpolated. The first yields 24.06 s and the latter 6.23 s, or 14.3% vs 3.7% of observed decode time as serialized volume proxies. Assumes every CPU group is offloaded, one TT destination per layer, compact BF16, no overlap and no CUDA legs. Not measured end-to-end costs or feasible residency guarantees. The 3.7% is not a guaranteed bound; host staging and both cards' contention remain unknown.
