# T246 — independent CPU-only audit of T242

**Result:** the checked aggregates in [T242](ista-slot-device.md) agree with the private frozen plan, receipts and stdout/stderr. Four changed answer predictions were all **wrong→different wrong**; zero were right→wrong or wrong→right (A=57 to B=53 slots).

## Findings

Across eight unique contexts, 48/685 printed picks changed, including 4/60 answer and 0/8 EOS predictions. There are 16 same-arm repeat pairs: all have identical reported full-logit digests, stdout picks and score objects. All eight A/B digest pairs differ, and eight A digests match T228. Both arms have 0/8 exact answers; first answer misses are `0,0,0,0,0,2,3,0` on both. Repeats are not independent cases.

Equal-context mean answer NLL A/B is 1.941004/1.917566; B−A −0.023438, mean absolute difference 0.060620, sample SD 0.089053, maximum 0.177903. Alnum: −0.020602, 0.082565, 0.121775, 0.247855; EOS: +0.009127, 0.010518, 0.022862, 0.064789, respectively. Round-one first-A/first-B answer deltas are +0.019818/−0.066695; excluding case 8 gives −0.021815.

All 32 stderr logs independently report 33 primary homes, 57/53 slots, 960/960 or 800/800 seeded copies, and zero drops; RAM plus file homes is 351. A/B reads are 13,065/13,009 and 13,035/12,963, with 164,400 lookups per arm per round. Stdout and stderr hashes match receipts; complete/postflight exit seals, candidate and plan hashes match. These checks establish reported digests and summary arithmetic, not the contents of absent raw logits: per-token NLL and the digest computation itself cannot be independently reconstructed. They do not establish physical I/O or a causal mechanism.

## Reproduction and scope

Run `python -IBS probes/ista_slots_verify/audit.py` in the repository. The independent standard-library script parses `.scratch/T227/panel.json`, `.scratch/T228/panel/complete.json`, and `.scratch/T242/r{1,2}/` receipts and stdout/stderr, verifies seals, reconstructs greedy correctness with gold-plan indices, parses tier lines, and recomputes summary statistics from receipt scores. No model, engine, raw logits, network or GPU is used; private inputs remain private. Output is aggregate only.
