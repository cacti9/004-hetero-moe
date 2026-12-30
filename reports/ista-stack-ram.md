# T296: exact grouped-recency host-cap optimizer

CPU-only offline replay; T290 trained ranks and 31 pinned main experts per layer. All 40 layers have an independent non-main cache of capacity 150 through that trace's stock host capacity. Initial cache contains the hottest trained ranks; the full-stack initial stamps are rank−353. Each visit classifies every group against the pre-visit cache, protects all visit members, assigns a shared visit stamp, then evicts oldest stamp and smallest expert ID on ties. Request 2 starts with the warmed request-1 state. This is a counterfactual dynamic-cache model, not a claim about stock execution, promotions, causality, or timing.

The full-stack algorithm orders tied stamps by descending actual ID, so a group misses iff its pre-visit zero-based stack position is at least the capacity. It produces all-capacity request-1 miss curves. A multiple-choice integer DP in 2 MiB padded-byte units exactly minimizes request-1 file payload bytes under the T290 selective budget; no held data enters optimization. Backtracking verifies the exact DP value and feasibility. Spare padded allocation is included using `padded((h+1)*blob)` per layer. The selected capacities and all aggregates are in `.scratch/T296/aggregate.json`.

## Results

Payloads are exact bytes; file-active counts count layer visits with at least one file miss. Original exceeds the selective budget and is an unconstrained reference. Uniform, selective and variable use their frozen T290 caps but are replayed with these same dynamic semantics.

| Trace | Plan | Padded bytes | Slack bytes | Train file bytes | Held file bytes | Held file groups | Held file-active visits |
|---|---|---:|---:|---:|---:|---:|---:|
| T099 | uniform | 61,350,084,608 | 88,080,384 | 46,474,352,640 | 70,601,840,640 | 9,645 | 6,860 |
| T099 | selective | 61,438,164,992 | 0 | 57,701,744,640 | 79,629,926,400 | 11,119 | 7,143 |
| T099 | variable | 61,433,970,688 | 4,194,304 | 38,783,324,160 | 63,183,605,760 | 8,569 | 6,528 |
| T099 | original | 66,739,765,248 | −5,301,600,256 | 30,461,552,640 | 51,691,622,400 | 7,077 | 5,379 |
| T099 | stack optimal | 61,438,164,992 | 0 | 37,955,358,720 | 63,299,819,520 | 8,590 | 6,528 |
| T073 | uniform | 61,656,268,800 | 111,149,056 | 144,902,799,360 | 157,610,373,120 | 21,555 | 14,947 |
| T073 | selective | 61,767,417,856 | 0 | 173,617,643,520 | 189,943,142,400 | 26,644 | 15,989 |
| T073 | variable | 61,765,320,704 | 2,097,152 | 124,503,920,640 | 131,326,341,120 | 17,874 | 13,512 |
| T073 | original | 67,069,018,112 | −5,301,600,256 | 101,069,291,520 | 109,155,686,400 | 14,956 | 11,186 |
| T073 | stack optimal | 61,767,417,856 | 0 | 123,180,595,200 | 131,176,212,480 | 17,807 | 13,467 |

Held coverage: T099 24,920 layer visits and 399,892 groups; T073 57,600 visits and 992,686 groups. Training optimum improves on the feasible T290 plans in both traces, but T099 held payload is slightly worse than T290 variable despite equal active visits; no held-optimality claim follows.

## Verification

`nice -n 10 taskset -c <one-allowed-CPU> python scripts/ista_stack_ram.py`, with BLAS/OMP threads set to one and virtual memory limited to 3 GiB, completed both traces. For every layer, each evaluated plan and both request segments, an independent bounded-cache simulation checks stack-derived miss and active-visit counts, including warmed state and coverage. Synthetic cases explicitly exercise pre-touch classification and ID ordering within tied visits, and compare stack and direct simulation at several capacities. Input readers reconcile trace/server counters using the existing T290 machinery. DP feasibility, padding units, backtracking objective and dominance over the feasible comparison plans are asserted. No raw trace exports are written.
