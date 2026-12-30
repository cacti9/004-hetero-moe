# T195 — Stock Basalt: what a smaller RAM budget buys on this desktop

**Stock alone freed about 4 GiB of process memory in this sample.** The lower-budget runs also read more data and decoded more slowly. Treat the speed difference as descriptive: **not one 2,048-token output matched another**, GPU residency differed in one arm and both large-budget runs were below the requested ceiling. This is not an isolated spill penalty or a TT measurement.

## Measured crossover

Four fresh desktop-active RTX 5090-only services, A/B/B/A (62/57/57/62 GiB requested), T041 stock + T050 ISTA after [T189 rehash](ista-rehash.md). Same 114-token coding prompt → 512 generated, then different 112-token prompt → 2,048 generated, each with zero reused tokens and no reasoning. No cache flush. Greedy, stock drafting; same second request every start. All times below in seconds; decode rate = 2,048 / server `predicted_ms` × 1,000. TTFT and end to end from client. Drafts show accepted/attempted for request two. Read counts and PID I/O include **both** requests from ready through second completion, not startup.

| Arm | Primary/attached GPU | RAM/file per layer | Post-second PSS GiB | Expert reads / lookups | Engine read GiB | 512 tok/s | 2048 tok/s | Long TTFT / total | Drafts / windows |
|---|---|---|---:|---|---:|---:|---:|---|---|
| A1 | 30/54 | 217/137 | 64.578 | 9,329 / 499,967 | 87.88 | 40.73 | 63.18 | 3.135 / 35.551 | 1404 of 1628 / 647 |
| B1 | 31/55 | 204/149 | 60.929 | 12,163 / 500,716 | 110.19 | 39.01 | 55.93 | 3.533 / 40.153 | 1396 of 1642 / 651 |
| B2 | 31/55 | 204/149 | 60.922 | 11,136 / 483,998 | 100.90 | 38.41 | 59.85 | 2.889 / 37.109 | 1490 of 1737 / 561 |
| A2 | 31/55 | 220/133 | 65.408 | 9,593 / 504,183 | 87.29 | 40.88 | 60.89 | 2.701 / 36.336 | 1337 of 1584 / 710 |

- Mean PSS 64.993 → 60.925 GiB (**−4.068**); paired reductions 3.649 and 4.486 GiB. PSS sums live service processes at the snapshot; cgroup anonymous memory independently fell 62.020 → 57.952 GiB. The [T181](ista-budget-control.md) 5.020 GiB plan assumed 222→204, **not achieved**. Both budget requests were verified exactly via Prometheus, including the reported RAM tier size with spare and MiB truncation. A budget is a ceiling, not a reservation.
- Total memory is not PSS. Cgroup peaks in order 69.57, 69.87, 74.28, 75.43 GiB; post-second file charges excluding shmem 4.69, 8.74, 12.94, 9.44 GiB. Minimum sampled machine available memory 14,963, 19,282, 18,418, 14,777 MiB. No service swap or pressure events; **system-wide** swap counters moved (including 39,839 pages out in B2). Don't attribute all machine changes to this service.
- Pooled long decode 62.01 → 57.82 tok/s (−6.8%); mean TTFT 2.918 → 3.211 s, mean total 35.943 → 38.631 s. Reads/lookup rose 1.884% → 2.366%; engine process `read_bytes` grew 87.58 → 105.55 GiB on average. These are not expert-only byte counts or PCIe counters. Prompt+decode reads and terminal engine totals do not identify the critical path.
- Only B1/B2's **short** visible text digests matched; even there, 210 vs 211 windows. No matched A/B outputs, no quality scoring, no claim that shrinking RAM caused text changes. The long B repeat alone differed by 90 windows. B2 vs A2 held GPU placement but not generation. Two samples per arm are not a confidence interval.

## Run and evidence

[Preparation](ista-budget-launch.md), [guard](../scripts/ista_budget_guard.py), [launcher](../scripts/run_basalt_budget.sh). Standing user hardware authority, serial services, ASR active, no 4060 Ti use by the experiment. Before scoring, one preflight stopped before server startup because the user cgroup only delegates memory/pids; `io.stat` is now null when absent, process `read_bytes` still required by analysis. One load-only launch measured 30 primary instead of 31 and stopped before requests, server exit 0. Preserved as `before-engine-01` and `load-only-02` in private `.scratch/T186`. Accepted 30 or 31 primary **before any requests**, requiring agreement across three engine fields, exact home totals and copy counts. Mark 30 exploratory, not an exact T181 match. No change to reserves. Six CPU tests passed. Scored guard SHA-256 `127bc21b374eb9988c6b3e55242acdbdf3292a119be51f59a50b9972978cdf49`.

Executed `bash scripts/run_basalt_budget.sh --stock-solo LABEL` for a1,b1,b2,a2 only. Single-use directories; do not relaunch against these records. Four clean server and service exits, zero drops, no sampled endpoint AER change or journal veto, maximum sampled GPU temperature 53.72°C. Reproduce analysis only: `.scratch/T042/venv/bin/python -IB probes/ista_budget_live/summarize.py` ([source](../probes/ista_budget_live/summarize.py)); it checks receipts, metrics, engine logs, request files, timing order and telemetry in `.scratch/T186`.

**Decision:** a P150a solution needs to beat the *smaller stock cache at comparable measured memory*, not just show relief relative to a larger baseline. To estimate isolated refill cost, hold generated IDs and accepted windows fixed or measure actual deadline overlap; do not convert this difference into a TT speedup. To test quality improvements, first establish stock repeat noise on scored questions, not response hash equality on long synthetic code.
