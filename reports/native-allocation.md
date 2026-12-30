# T171 · Hard limits after a relaxed native allocation

**Keep the exact discrete check.** In three constructed cases the independent modes of expected-feasible policies exceeded a card limit every time. A feasible decoder matched the optimum once; its other two gaps were 8 and 7 synthetic loss units. Charging each group a separate startup also missed all three optima. These are counterexamples, not frequencies or hardware predictions.

## Fixture and scope

[Probe](../probes/native_allocation/allocate.py) · [tests](../probes/native_allocation/test_allocate.py). Six fictitious (layer, expert) pairs in two layers of three. Pick one permanent encoding and exclusive residence per pair, reused across visits. IQ and MX share one GPU; TT choices are pinned by layer to TT0 or TT1. These are payload-only budgets after hypothetical reservations; no scratch, duplicates, transfers, alignment overhead, fallback or displacement. No actual memory relief implied.

For `N = 5120 × 2304` weights per projection, charge gate + up + down:

|Code|Bytes per pair|Basis|
|---|---:|---|
|I|6,912,000 first layer; 7,649,280 second|[T049](ista-placement.md) 19/19 or 19/16: `(100 + down) × N/256`, down = 50 or 66, IQ1_S gate/up and IQ1_S or IQ2_XXS down|
|M|18,800,640|[T149](fp4-gpu.md) MXFP4: `3 × 17 × N/32`|
|2 / 4 / 8|11,059,200 / 19,906,560 / 37,601,280|[T049](ista-placement.md), [T100](ista-precision.md) TT BFPw_B: `3 × (64 + 128w) × N/1024` including exponents|

Minimize the sum of invented `LOSS` entries, not teacher KL or exposure. All-IQ loss 88, all-MX 0 by construction. `VISITS` gives three group-length vectors per layer, zeros absent. Assume other IQ work always remains, so each distinct non-IQ format present splits off a bucket. In code order `IM248`, charge `(0,2,1,2,3)` per row plus `(0,8,6,9,12)` **once per active bucket per visit**. Work is an aggregate toy constraint, not time. E.g. `IIIMMI` pays 48, not 64: two co-active visits save two MX starts. Motivated by [T162](ista-mixed-shapes.md), not fitted to it. Keep quality, latency and placement claims separate per [T147](architecture-decision-t147.md).

## Methods

- Enumerate `5^6 = 15,625` plans, checking each integer card sum and work against its own inclusive cap. Minimize `(loss, plan string)` lexicographically. Separable control repeats this with startup per active group, a conservative overcharge in this model only.
- [RCO-inspired](../research/gsq-rco.md) distinction between expected and hard budgets, not paper replication. Independent categorical rows `p[i,c]` give linear expected bytes, loss and row work. For visit support S, expected startup for c is `start[c] × (1 − ∏(1 − p[i,c]))` over S. Its derivative drops i from the product and multiplies by `start[c]`.
- From IQ with zero prices, iterate 400 parallel updates. Mix 20% `softmax(−(marginal loss + charges)/T)` into each row, `T = 2 − 1.6t/400`. Charges use resource derivatives divided by respective caps, times prices. Update prices by `4 × (expected usage / cap − 1)` clipped at zero from below. Keep lowest expected loss among expected-feasible iterates including seed. Nonconvex heuristic, no convergence or bound claimed.
- Decode independently by row mode (first code wins ties); **unsafe**. Safe alternative starts at IQ and tries modes in descending confidence then index order. Accept only feasible moves; repeatedly take the best feasible single change strictly improving `(loss, plan string)` until none. Finite descent, no global guarantee. This baseline requires positive caps admitting IQ; enumeration does not.

## Comparison

Caps are `(GPU, TT0, TT1)` MiB plus work. Hard entries are `plan / loss / true work`. Δ = safe minus exact loss.

|Case: caps; work|Exact|Separable|Safe|Δ|
|---|---|---|---|---:|
|tight: 56,20,24; 85|IIIMM4 / 44 / 85|4IIM2I / 52 / 84|4IIM2I / 52 / 84|8|
|middle: 58,39,32; 120|44IMM2 / 27 / 120|MI4M4I / 33 / 120|44IMM2 / 27 / 120|0|
|wide: 66,48,40; 165|M44M8M / 9 / 161|MM8M4I / 17 / 148|8IMMM8 / 16 / 165|7|

|Case|Expected loss; work|Mode|Violated bytes used > cap|Safe bytes GPU / TT0 / TT1|
|---|---|---|---|---|
|tight|42.57; 80.38|IIIMMI|GPU 65,986,560 > 58,720,256|40,273,920 / 19,906,560 / 11,059,200|
|middle|21.44; 113.53|444MMM|TT0 59,719,680 > 40,894,464|44,513,280 / 39,813,120 / 11,059,200|
|wide|7.19; 164.49|MMMMMM|GPU 112,803,840 > 69,206,016|63,313,920 / 37,601,280 / 37,601,280|

Middle mode would pass a pooled TT check (71 MiB total) but TT1 cannot pay TT0's bill. The exact middle plan would be discarded by the separable check (154 instead of 120). A better hard decoder could consider whole-visit exchanges before scaling; replace synthetic inputs with independently validated pair losses and joint costs before drawing any operational conclusion.

Reproduce offline from root, CPU 0, Python standard library only:

```sh
taskset -c 0 python3 -IBS probes/native_allocation/allocate.py
taskset -c 0 python3 -IBS -m unittest discover -s probes/native_allocation -v
```

Five tests passed, including comparing the expected-cost formula with a direct 64-outcome distribution, infeasibility, per-card overflow, geometry and discrete loss regressions. No weights, traces, device or inference runtime used.
