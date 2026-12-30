# T349 — synthetic whole-context plan

Eight independently authored ASCII source passages form four training and four test contexts, in order: prose, technical description, code example, and numerical exercise in each split. Their topics differ between splits. They are not chat templates or recordings of prior traffic. Whitespace is normalized to single spaces before encoding, including in code examples; these are plain-text code descriptions, not executable fixtures. Each context is exactly BOS followed by the first 127 ordinary IDs from one source passage; truncation can occur within a word or code construct. There is no EOS or other control in the ordinary span. The entire encoded source is checked against the independent T199 BPE oracle, decoded back to its normalized source, and checked against the independently implemented ASCII splitter. Thus the selected sequence is a contiguous token prefix, not independently assembled fragments.

[`plan.py`](../probes/gsq_context/plan.py) defines deterministic `build()` and canonical `blob(plan)`. The codec is the checked [`panel._codec()`](../probes/ista_panel/panel.py), which authenticates T199 and reads only the stock pack's pinned tokenizer sections; no template is executed. Build checks all source tokens are ordinary, verifies BOS/EOS identities and the 128-ID geometry, and rejects any change to the pinned plan digest. The frozen private artifact is `.scratch/T349/plan.json`, SHA-256 `5bee5d7338b8bed1d6e737dbb633810ec2289e09198c0d03cf82de8a557cb28b`; file mode 0600, parent mode 0700. The plan records the tokenizer-section index hash. No token lists are published here.

## Split overlap

All eight whole contexts are distinct. For overlap, remove the common BOS, form sets of contiguous token n-grams within each context separately, and compare the union within each split; no n-gram crosses a context boundary. Distinct n-gram set sizes and intersections are:

| n | train | test | shared |
|---:|---:|---:|---:|
| 1 | 318 | 302 | 56 |
| 2 | 475 | 469 | 16 |
| 3 | 497 | 489 | 0 |
| 4 | 496 | 494 | 0 |
| 5 | 492 | 492 | 0 |
| 6 | 488 | 488 | 0 |

Maximum common ordinary-token prefix over the 16 train/test pairs is one token (two including mandatory BOS). Shared short tokens are expected and whole-context disjointness does not mean statistical independence or guarantee distributional representativeness.

## Verification

From the repository root, run `.scratch/T042/venv/bin/python -IB -c "import sys; sys.path.insert(0, '.'); from probes.gsq_context.check import main; main()"`. [`check.py`](../probes/gsq_context/check.py) rebuilds the plan, byte-compares it to the freeze, verifies hash and private modes, checks order and split, and recomputes overlap. The command passed. No engine, device, network, route/output record, or non-tokenizer weights were accessed; execution was CPU-only.
