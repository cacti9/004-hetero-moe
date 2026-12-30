# T221 — independent T218 keys and split review

**All eight keys pass. No wording or canonical-format defect requiring a new panel found.** Proceed to a separately authenticated offline freeze, not inference. Reviewed [T218](ista-loss-followup.md) SHA-256 `639a817e37afe97251ef6814dcad04b41bf9dc5565403e9f4426fb5b672e32e3` as published. No pack, tokenizer, fixture, model, network or engine access. [CPU checker](../probes/ista_panel_keys/check.py) reads only that report; independent calculations use literal parameters, not the supplied traces, expected output or executable prompt text. [Results](../.scratch/T221/check.log).

|Case|Canonical answer|Independent derivation / ambiguity check|
|---|---|---|
|1|`1102,1576,2176`|Sum per unit with fixed charge once per order. Tax in cents 72.10, 103.11, 142.38; exact rational total rounding is equivalent because subtotals are integers. No half tie. “17 per additional unit” inherits cents.|
|2|`19,39,76`|Evaluate `14·3ⁿ + 7·Σ(t·3ⁿ⁻ᵗ)` modulo 97, t from 1 to n. Step numbering explicit.|
|3|`KJNTR,KJRTN,KNJRT,KRJNT`|J can only be position 2 or 3, T at J+2. Filter the 12 completions by K precedence and R/N separation. “Two positions after” means one intervening letter, not two. Lexical order and capitalization consistent.|
|4|`5,8,9,13`|Enumerate directed paths. Minima via SBA, SBAD, SCE, SCEF. The suffix defines direction; no implicit reverse arcs.|
|5|`CFB,GEA,D`|Count surviving seats clockwise on successive circuits. A is counted, not removed first. Removed C F B G E A; three fields as requested.|
|6|`11,30,36`|Simultaneous RHS uses previous values, so b maximizes a nonadjacent subset sum on each prefix; exhaustive subsets confirm. No Python evaluation.|
|7|`2,9,CAD`|Reuse distance below 3 only at accesses 3 and 8. Three most recent distinct letters sorted by last position give CAD oldest first.|
|8|`2,8,4,12,5`|Postorder intermediates of `((5−3)×4 + 8/2)−7`; division exact. The third top is 4 before addition, not 12.|

Use the literal prefix ending in `spaces.` plus exactly one ASCII space then the suffix, no case number/table syntax. Assistant body is only the uppercase/decimal comma-separated string, no spaces, backticks, terminal period or LF. Case 3 still uses commas, not a newline-separated list. Require one independent chat pair per case, not T208 multi-turn history.

## T208 applicability

All 16 bodies pass [T208's domain](../probes/ista_loss_plan/plan.py#L58): printable ASCII, stripped, single internal spaces. An independent character scanner matches the literal T208 regex transcription and reconstructs every body. Numeric runs split **from the left** in groups of at most three (`1102` → `110`,`2`). Punctuation immediately before letters can attach: `,KJRTN`, `,GEA`, `,D`, `,CAD` are pre-BPE pieces. Never infer token counts from fields or pieces; apply the sensitivity mask to **actual normal answer tokens**, retaining a token containing both comma and letter/digit. EOS is separate. Primary includes all answer tokens. Predict target i from row i−1; the final row predicts nothing scored.

With byte-level BPE only merging bytes and five singleton controls (BOS/User/Assistant/thinking-end/EOS), upper bounds on IDs by case are **345, 190, 291, 243, 307, 221, 334, 328**, all below 512. Conditional only: no actual JoyAI behavior, BPE IDs, exact lengths or masks established. At freeze retain T208's fail-closed actual `_split` comparison, independent BPE IDs, normal types, strict round trip, exact full vs segmented rendering and length checks; stop and investigate disagreements rather than editing keys. T208's fixed plan/scorer dimensions are not reusable unchanged.

Reproduce from lab root: `taskset -c 0 python3 -IBS probes/ista_panel_keys/check.py`. A changed T218 report fails the version pin.
