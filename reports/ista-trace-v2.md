# T071 — recovered trace producer and strict reconciliation

After session reload the lead recovered the isolated worker build in `.scratch/T071` (stock.ok, trace.ok, stage tree). No rebuild or GPU run needed for offline verification. Final T071 `stage/bin/basalt` SHA256 `503887889cbe89af8d204e15fbc884d70e67bca704486356b36f4cea64a01f00`. Preserve the full stage. Basalt pin b9761d8, separate copies; T067 and original T070 evidence untouched.

## Failure

`python3 -IBS probes/ista_trace_v2/diagnose_v1.py` confirmed original T070 file identity and checksum. V1 assumed the logged six-token drafter cap was a global verification cap. In `src/models/deepseek41/session.cpp:282–284` the log prints `min(max_window(), kDsparkBlock+1)`; `adapter.cpp:124` permits `kMaxT` with suffix drafting and `include/basalt/models/deepseek41/attn_index.hpp` defines 8. `src/program/serve/slot_window.cpp:58–82` can select a longer proposal, and line 281 counts T−1 offers. V1 rejects rows >6, and its acceptance marker stops after a rejection. Only five complete emission markers survived. The file was below capacity, not overflowing.

2,733 server windows minus 2,572 retained = 161 missing. 6,440 rejected events = 40 layers × 161. The missing 1,067 offered drafts imply 60 T7 and 101 T8 windows if all missing widths were 7/8. Synthetic reproduction using the real old header matched all three counts; widths of omitted records were not observed directly. No partial T070 performance data accepted.

## Offline recovery verification

`bash probes/ista_trace_v2/offline.sh test` passed in the device-free sandbox after reload. [Log](../.scratch/T071/logs/test.log): checked producer/build hashes and actual source header, unchanged flags, SM120/89, dependencies, disabled and unsafe paths, T1–8/42–48 groups, 35 structural negatives, T9 and overflow rejection, terminal clipping, gaps, and synthetic reconciliation for both requests (109,320 records). V2 supports 48 groups, 4096 windows, 48.75 MiB records. Requires a new private 0700 directory in BASALT_ISTA_TRACE_DIR and clean QUIT. Decode with `python3 -IBS probes/ista_trace_v2/decode.py /absolute/trace/ista-v2.bin --timings /absolute/first.jsonl --timings /absolute/second.jsonl`. Use a fresh harness with V2 name and SHA, not the T070 script as-is. No claim of corrected live behavior until verified against a fresh run.
