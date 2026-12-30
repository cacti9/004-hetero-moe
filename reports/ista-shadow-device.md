# T099 · Pre-read shadow on desktop-active RTX 5090

`bash scripts/run_basalt_shadow.sh` ran one transfer check and one isolated single-slot T094 server, observing normal Basalt decisions without diverting work. Two synthetic coding requests capped at 2,048 completion tokens each to stay within the 4,096-window buffer even without speculative acceptance. No prompt cache hits, 665 and 623 windows, both generated 2,048 tokens. Clean diagnostic and server exit, no swap, peak service memory 77.2 GiB; ASR active. No P150a activity. [Strict aggregate](../.scratch/T099/summary.json) reconciled both requests. [Instrumentation and limits](ista-shadow.md).

## What passed

51,520 layer visits, 796,560 groups. No rejected pre-read comparisons across 13,896 expert refill blobs and 13,896 victims (101,825,925,120 nominal bytes, not physical reads). No vacancies or mapped cases occurred; those remain synthetic-only. The shadow did not suppress reads or execute a TT fallback.

## Held-out request

First request trains a static 145-expert/layer mirror by refill frequency. The second had 24,920 visits, including 5,365 refill visits with 9.628 s summed explicit host wait. 2,230 visits had every refill mirrored, 641 partial, 2,494 uncovered. 76 complete visits had zero wait. Complete visits include 2,531 groups and 3.248 s of wait (33.7% of total). Do not credit all wait as recoverable.

|Max distinct refill groups per admitted visit|Complete visits|Wait in admitted visits (s)|
|---:|---:|---:|
|1|1,961|2.465|
|2|2,200|3.127|
|4|2,230|3.248|

A two-group limit covers 98.7% of eligible visits and 96.3% of eligible wait. This is a logical admission cap, not two physical devices. It admits 1,961 singleton and 239 paired visits, 2,439 groups. Charging [T091](expert-staged-device.md) medians serially costs 0.662–0.703 s on frozen routes before worker handoff, contention and cache changes. Two sequential executions can test the policy before [T095's paired optimization](expert-pair.md). A single group is enough for initial validation.

## Why bypass needs a separate test

Of 2,527 newly loaded experts with a next same-layer visit, 285 appeared immediately as RAM hits, versus only 17 immediate re-requests for evicted victims. 71 successor visits both reused an arrival and had an uncovered refill. None of the 2,531 selected arrivals immediately crossed the promotion threshold, but later promotions were not tracked. Skipping the original refill can shift or repeat work. Compare bypass against retaining asynchronous admission; do not infer net saved bytes or decode speed. The one capture does not establish fidelity, quality or support across all expert formats.
