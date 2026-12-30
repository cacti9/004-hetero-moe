# T208 — Frozen multi-turn answer-loss diagnostic

**CPU fixture only.** [Plan and scorer](../probes/ista_loss_plan/plan.py) define a single new conversation of 18 interleaved short-answer turns, six each math, logic and Python 3. **415 IDs, 29 scored answer tokens, 18 excluded EOS tokens.** No inference, engine, accelerator, network, holdout or user data. No quality result.

Private `.scratch/T208/plan.json` (0600): SHA-256 `b34c6b793097ba61c9568c193b2d3ee090fd247aa27158870567ba4bdf2e68f3`. The digest covers compact sorted JSON with one final LF. The plan includes `ids`, `answer_indices`, `eos_indices`, `turns`, `vocab` and provenance. `turn` is 1-based for reporting; **all token indices are zero-based absolute target positions**, not predictor rows. Keep the complete sequence including final EOS; do not append a generation header or truncate on internal EOS.

## Construction

- Literal answers cross-checked against fixed arithmetic, constraints/permutations, truth tables, and explicit Python operations. Python keys omit `print`'s terminal newline. No evaluation of input strings. The 36 plain message bodies are printable ASCII. Control delimiters are the tokenizer's own special literals.
- Used the SHA-pinned [T199](ista-pilot-codec.md) section reader and T003 source loader, not the T191-only `Codec.encode`. Five tokenizer section digests and T189 continuity checked; no weight reads. T003 `encode_messages` in chat mode, no system, tools or thinking. Exact format: one BOS, then User + question + Assistant + thinking-end + answer + EOS per turn. Full-message tokenization with special parsing had to equal separately encoded normal spans plus singleton control IDs, and round-trip strictly. Independent ASCII splitting checked JoyAI boundaries and the T199 BPE oracle checked all ordinary IDs. No general Unicode tokenizer claim.

## Predeclared scoring

`probes/ista_loss_plan/plan.py:score(plan, logits)` takes the parsed frozen JSON and a native NumPy float32 array or memmap of shape **(415, 129280)**, exactly **214,604,800 bytes** for raw contiguous logits. For answer position `i` use the distribution in **row `i−1`** and target `ids[i]`. Only these 29 rows are read. Each must be finite. Compute in float64, `max(row) − target_logit + log(sum(exp(row − max(row))))`. The last row and rows predicting prompts, boundaries or EOS never enter either metric. The [stock serial prompt code](../.scratch/T003/basalt/src/program/generate/adapter.cpp#L136) writes a row after each consumed prefix token and [another after the final token](../.scratch/T003/basalt/src/program/generate/adapter.cpp#L182); the caller must separately verify actual file provenance, completeness and order.

- **Primary** `mean_answer_nll`: arithmetic mean over all answer tokens (7 math, 8 logic, 14 code), nats/token, lower is better. **Secondary** `mean_turn_nll`: equal mean over 18 within-turn means. `per_turn` supplies ordered turn number, family, answer-token count and mean. Summary is JSON-compatible, no IDs or logits. Pair only identical plan hashes and matching complete turn records. Report B minus A for both means and per turn; no post hoc exclusions.
- This is teacher forcing on one shared context. Turns are correlated; primary weights longer keys more, and references are one spelling each. Not exact-answer generation, a broad quality benchmark, a parity test or evidence of specific expert exposure.

## Reproduce

```sh
umask 077
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 MKL_NUM_THREADS=1
taskset -c 0 /usr/bin/python3 -IBS probes/ista_loss_plan/plan.py
taskset -c 0 /usr/bin/python3 -IB probes/ista_loss_plan/test_plan.py -v
```

[Five tests](../probes/ista_loss_plan/test_plan.py) passed (`.scratch/T208/tests.txt`): exact regeneration, uniform and huge shifted logits, synthetic aligned answer boosts with NaNs in unscored rows, distinct weighting, extreme gaps, and rejection of mutated plans, wrong shape/dtype or nonfinite scored rows. No logits persisted.
