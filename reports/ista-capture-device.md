# T097 — live capture: framing passed, output parity failed

Ran `bash scripts/run_basalt_capture.sh` once after separate user approval. T090 staged SHA-256 `1a169aeef9c6d0b0a6e8b71241034dd4cd3aeee1a0914bef4a0901555352c9ad` checked; pinned pack download record, size and metadata sections checked. Desktop-active 5090 only. Transfer health 4096 and 1310720 B passed. Both single-slot server launches exited cleanly; no monitored driver/AER fault or cgroup swap. ASR remained active. No TT. Both requests used the identical synthetic coding JSON body (compared stream request objects in `.scratch/T097/{off,on}/first.jsonl`), temperature 0, 105 prompt tokens, no cache, 128 completion tokens each. Client request IDs differed. No speed claims (synchronizing instrumentation).

|Arm|Verification windows|Draft offers / accepts|Response characters|
|---|---:|---:|---:|
|off|44|90 / 84|504|
|on|43|110 / 86|479|

The strict reader accepted 72 anchor records, 307 CPU and 125 GPU slots, 10,326,560 bytes in mode 0600 under private 0700 directory. Capture remains local. The supervisor then **exited 1** at output comparison. Generated text shares 255 initial characters, not proof of identical tokens or hidden state. No rerun. This pair does not isolate capture effects from variability in speculative windows, dynamic expert ownership or execution order. It is not a model quality result or evidence about P150a arithmetic. Neither arm uses TT.

[T096 offline native alignment](ista-alignment.md) subsequently passed. `bash probes/ista_alignment/offline.sh build` and `nice -n 10 bash probes/ista_alignment/offline.sh check "$PWD/.scratch/T097/on/capture/ista-anchors-v1.bin"` produced `.scratch/T096/real-alignment.json`. All 307 CPU and 125 GPU rows had zero measured relative L2 against their owner-specific arithmetic. No ambiguous matches, displacements or swaps. This supports exploratory comparisons on the captured inputs. It does not independently verify router weights, prove identical off/on behavior, or resolve the text mismatch. For causal attribution, separately authorize repeated off/off and on/on controls and fixed verification settings (consider `--spec 0` and explicit suffix disable in both arms), preserving synthetic-only workload and monitoring. No raw arrays or prompts in reports.
