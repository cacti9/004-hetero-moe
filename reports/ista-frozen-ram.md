# T309 — Frozen GPU copies and RAM eviction replay

**Prioritize testing redundant-first eviction over adding TT**, under this surrogate and the stated 5% gate. Against LRU with the same no-card RAM plan, redundant-first cuts both nominal file bytes and file-active visits by at least 11.9% in both histories and both plans. Profile-edge TT also clears 5% under either eviction policy; it is not rendered unnecessary by this result. This is an offline victim-policy comparison, **not an engine implementation or measured I/O, speed, RSS or quality claim**.

[Replay and synthetic checks](../scripts/ista_frozen_ram.py) · [aggregate ledger and results](../.scratch/T309/aggregate.json). Reproduce from the repository root with `umask 077; OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 nice -n 10 python3 -B scripts/ista_frozen_ram.py > .scratch/T309/aggregate.json`. The job ran on CPU, single-threaded, with no model, accelerator or network use. The imported strict reader authenticates and reconciles the existing histories and layout; the [T298 profile/vector code](../scripts/ista_profile_ram.py) pins the T041 profile and freezes the T099-first-request trained 57 GiB vector. T073 is retrospective transfer, not a prospective trial.

## Setup and accounting

In each layer, fix the profile's first 33 experts as GPU primaries and copy the next 24 RAM-resident experts to GPU: 57 GPU identities, initially 960 duplicated RAM slots across 40 layers. Initial RAM is the next 204 profile experts or the T298 frozen layer-specific count; these include the 24 copies. The vector is unchanged between histories and arms. One profile-edge card bank has 48 identities per IQ layer, 768 total, chosen just beyond that plan's initial RAM edge; at most one qualifying miss per visit goes to the card, chosen by stock profile rank. A card-served miss bypasses RAM admission. No-card has no bank. Each arm independently replays its own first request, including its eviction and card policy, then continues its state into the second request. No per-expert output is emitted.

All non-copy initial stamps are zero; copy stamps increase in copy order, matching the relative ordering of successful sequential `bulk_place` calls ([source](../.scratch/T003/basalt/src/core/expert_tier_plan.cpp#L37-L47)). Each group is protected as a whole before choosing victims, all RAM-resident visited identities have their stamp updated including GPU copies, and a GPU hit never refills RAM. LRU chooses the lowest stamp and then lowest expert ID; redundant-first chooses an eligible still-RAM-resident GPU copy first, then applies the same LRU rule. These are explicitly fixed-GPU assumptions, not a claim that stock engine performs redundant-first eviction. Tests cover whole-group protection, GPU stamp updates, deterministic ties, duplicate-first selection, one-credit bypass, no GPU refill, group conservation and capacity initialization; each run checks held visit totals and group conservation (`groups = gpu + ram + file + tt`). File bytes are per-layer blob size times modeled file groups, not measured disk traffic. File-active means at least one such group in a visit.

## Held request results

Bytes are decimal GB. Each pair shows file bytes / file-active visits; TT jobs are card-served groups. Initial and ending duplicate counts are totals across 40 layers; mean is retained duplicate slots per visited layer after each held visit, not a 40-layer instantaneous total.

|History|RAM plan|Victim|Card|GB / active visits|TT jobs|Duplicates start → end|Mean per visit|
|---|---|---|---|---:|---:|---:|
|T099|uniform|LRU|none|64.875 / 6,591|0|501 → 387|10.74|
|T099|uniform|LRU|profile|58.440 / 6,099|2,549|526 → 409|11.24|
|T099|uniform|redundant-first|none|54.231 / 5,660|0|0 → 0|0|
|T099|uniform|redundant-first|profile|47.906 / 5,139|2,311|0 → 0|0|
|T099|variable|LRU|none|59.896 / 6,345|0|504 → 405|11.02|
|T099|variable|LRU|profile|54.298 / 5,840|2,294|532 → 428|11.63|
|T099|variable|redundant-first|none|48.483 / 5,346|0|0 → 0|0|
|T099|variable|redundant-first|profile|42.725 / 4,800|2,098|0 → 0|0|
|T073|uniform|LRU|none|140.218 / 14,150|0|349 → 295|7.99|
|T073|uniform|LRU|profile|123.187 / 12,802|5,903|373 → 313|8.50|
|T073|uniform|redundant-first|none|121.670 / 12,457|0|0 → 0|0|
|T073|uniform|redundant-first|profile|104.300 / 11,044|5,517|0 → 0|0|
|T073|variable|LRU|none|121.097 / 12,981|0|374 → 317|8.54|
|T073|variable|LRU|profile|106.416 / 11,644|4,917|405 → 346|9.27|
|T073|variable|redundant-first|none|100.370 / 10,997|0|0 → 0|0|
|T073|variable|redundant-first|profile|85.662 / 9,644|4,533|0 → 0|0|

Relative to **same-plan LRU no-card**, redundant-first no-card reduces bytes / active visits by **16.41% / 14.13%** (T099 uniform), **19.06% / 15.74%** (T099 variable), **13.23% / 11.96%** (T073 uniform), and **17.12% / 15.28%** (T073 variable). Thus both metrics exceed 5% for both histories, satisfying the priority rule for both plans. For context, TT versus the *same victim policy's* no-card arm reduces bytes / visits by 9.92% / 7.46%, 9.35% / 7.96%, 12.15% / 9.53%, 12.12% / 10.30% respectively under LRU; under redundant-first, 11.66% / 9.20%, 11.88% / 10.21%, 14.28% / 11.34%, 14.65% / 12.30%. These effects are not additive because each arm has a different warm and held cache history.

## Limitations and handoff

Fixed routing and fixed GPU residency ignore GPU swaps, actual placement failures, promotion, concurrency, retries and physical cache/page behavior. The request trace is not a counterfactual model run: a different implementation, precision or execution path could change routing. Visit-level stamp updates approximate runtime semantics; actual engine can restore stamps for rejected speculative rows via [`stamp_rows`](../.scratch/T003/basalt/src/core/expert_tier_lookup.cpp#L211-L222), which is not reconstructed here. Equal timestamps and deterministic lowest-ID victim choice are modeled; cross-layer absolute startup tick offsets do not change per-layer ordering. Copy success, 24 eligible copies and no refill are assumptions. The card model excludes conversion, scheduling, capacity costs, fidelity and service time. No engine equivalence or deployment safety follows from these aggregates.

Next, independently audit the real lookup's protection, stamp restoration and copy lifecycle, then build a guarded off-switch-equivalence test and matched runtime instrumentation before considering a live victim-policy change. Verify actual GPU/copy IDs and per-layer capacity; measure physical reads, latency and quality under the same workload. The existing [variable-cap veto](ista-variable-veto.md) remains in force.
