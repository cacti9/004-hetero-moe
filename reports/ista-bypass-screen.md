# T295 — Move RAM first; then test the card

**The one-card design only clears this screen with better RAM distribution.** A 768-home card beside the old 16-layer cut actually leaves 7.1% / 20.5% **more** modeled file payload than the best lower-RAM no-card control. Beside variable per-layer RAM, the same size bank served at most once per visit reduces payload 12.71% / 16.25% and file-active visits 10.08% / 13.62%. This warrants a dynamic-policy shadow prototype, **not** a live bypass. Grouped synthetic replacement, fixed routes and no service failures; not physical I/O, measured PSS or speed.

## Contract

`umask 077; ulimit -c 0; ulimit -v 3145728; nice -n10 taskset -c 5 python3 -IB scripts/ista_bypass_screen.py > .scratch/T295/aggregate.json`. [Script](../scripts/ista_bypass_screen.py), [aggregate](../.scratch/T295/aggregate.json) SHA-256 `d7a7fb1edf2abb828528aaac899b6e68e2acd9799ca251fb6c21e61999d3b5f9`. Both strict readers, 40 layers, second request including rejections. No model payload or device. Verify T290 cap receipt, padded budget including one spare per layer, toy eviction/tie/bypass/protection, group totals, visit counts, capacity and one-credit accounting. Predeclared screen: **same** cap/bank policy must lower both all-layer payload and active visits by ≥5% against best reduced no-card controls on each history.

Fixed first-request trained 31 hottest primary homes per layer. Start other RAM with next h hottest, stamp = ascending frequency rank − 353. Warm no-card on request one and fork exact RAM state per cap plan. Classify all non-primary groups against pre-visit residents. Serve at most one bank miss, highest training rank, without a file read, insertion or RAM touch. Protect all hits before evicting oldest untouched resident, ties smallest expert ID. Each inserted and hit resident gets the same visit stamp. This differs from [T291](ista-one-lru.md)'s trained-rank within-visit tie order. All other misses allocate and charge one source blob; available capacity always exceeds group count. Subsequent miss sets evolve independently.

Use [T290](ista-variable-ram.md) plans and slacks unaltered. Original budget 222/223 homes per layer is an over-budget reference. Reduced plans all fit a 4.9375 GiB gross padded cut; uniform 204/205, selective removes 48 only on 16 IQ layers, variable optimizes training **static payload** heuristically, transfer takes the other history's caps with budget repair, retaining recipient ranks. Training-frozen bank rules on IQ1_S layers: **edge** (`static` in JSON) = 48 hottest outside each initial main+RAM prefix, **local** = 48 most training misses per layer, **global** = 768 most training misses across layers. Ties hotter then lower layer. All cost 28,877,783,040 B of BFP8_B weights, excluding runtime buffers. Credit assumed free every visit; bank membership can subsequently overlap RAM. No second RAM copy credited or TT resident memory verified.

## Held results

Cells: modeled GB decimal / file-active visits. All 24 reduced card-policy cells shown; no parameter fitting to these outcomes. Best reduced no-card plan in this set on both metrics and histories is variable. **All three bank rules pass with variable and transferred caps; none pass with uniform or selective.**

|History / plan|No card|Edge|Local misses|Global misses|
|---|---:|---:|---:|---:|
|099 original|51.692 / 5,379|—|—|—|
|099 uniform|70.602 / 6,860|61.236 / 6,149|63.987 / 6,373|64.077 / 6,433|
|099 selective|79.630 / 7,143|67.645 / 6,385|70.340 / 6,582|72.248 / 6,748|
|099 variable|63.184 / 6,528|55.152 / 5,870|57.219 / 6,030|58.007 / 6,109|
|099 transfer|64.140 / 6,580|56.308 / 5,943|57.877 / 6,055|58.555 / 6,145|
|073 original|109.156 / 11,186|—|—|—|
|073 uniform|157.610 / 14,947|133.646 / 13,195|138.208 / 13,533|139.618 / 13,879|
|073 selective|189.943 / 15,989|158.252 / 14,167|162.309 / 14,395|169.656 / 15,159|
|073 variable|131.326 / 13,512|109.982 / 11,671|114.323 / 12,121|115.850 / 12,384|
|073 transfer|133.796 / 13,683|112.576 / 11,866|116.447 / 12,289|117.760 / 12,552|

Variable + edge uses 1,910 / 4,360 jobs, 1,723 / 4,106 alongside ≥4 singleton RAM hits. File groups change 8,569→7,407 and 17,874→14,786, only **0.61 / 0.71 net reads avoided per job**. It clears its own last file group on 1,180 / 2,778 visits, but only 658 / 1,841 fewer visits are file-active than no-card after feedback. No wall time inferred. [T294](ista-pool-ipc.md) tested *different*, static selective shapes; the new shape population and busy/late fallback need separate validation.

These histories have been used for earlier design work. Request-two is held out from rule fitting, not an independent generalization panel. Real GPU promotions, asynchronous swaps, prefill boundaries, unavailable workers, output precision and storage effects are missing. [T292](ista-variable-path.md) outlines the differences from the real engine. Cross-check against dynamically optimized no-card caps and prospective workloads before spending on a physical bank.
