# T298 — One fixed layer plan under the smaller stock budget

**The placement signal survives using the stock routing profile.** With 31 primary GPU homes, redistributing RAM alone lowered modeled held file payload by **8.94% / 14.60%** relative to uniform 204. Adding one card beside the variable plan reduced the remainder another **9.95% / 11.91%**. This is a grouped cache simulation; it did not change or run Basalt. Neither percentage is an inference speedup.

## Frozen inputs

`umask 077; mkdir .scratch/T298; ulimit -c 0; ulimit -v 3145728; nice -n10 taskset -c 6 python3 -IB scripts/ista_profile_ram.py > .scratch/T298/aggregate.json`. [Script](../scripts/ista_profile_ram.py) and [receipt](../.scratch/T298/aggregate.json), SHA-256 `bf9adb22a18f98333b2720bc5d6c7a52759ccc4bd44a30f19e41953665c74898`. T041 main profile SHA-256 `4acb3b1defb9a2fc791b7e6a0a86fbec69577903b7df76bcca36e9375bce87c4`. Require full 40×384 pair permutation in [stock order](../.scratch/T003/basalt/src/core/expert_cache.cpp#L21). No expert IDs exported.

At [T195](ista-budget-device.md)'s smaller 57 GiB **flag** (not physical allocation), use 204 RAM homes × 40 as control. Freeze one alternative on T099 first only: [T290](ista-variable-ram.md) greedy static marginal payload gain per padded byte with both **raw and padded** ceilings, initial 150, maximum 222. This chooses counts using training frequency, not runtime expert membership. RAM homes by layer 0…39:

```
222 222 222 222 222 222 203 216 207 190
194 177 212 222 180 222 153 208 191 222
172 205 198 222 174 153 183 219 156 217
214 205 222 222 211 211 208 222 222 222
```

Both plans cost **61,350,084,608 B padded** incl one spare per layer. Raw with spares is 61,326,028,800 vs 61,319,854,080 B (6,174,720 B slack). No inferred PSS or additional headroom. The user flag limits occupied raw homes **before** spares and padding. Mixed blob sizes mean matching counts is insufficient.

For both histories, pin the hottest 31 stock-profile entries per layer as primary (33 separate sensitivity). Initialize RAM to the next h profile entries. Warm grouped stamp model with each first request, clone state, score each second request. Same [T295](ista-bypass-screen.md) group protection, min-ID tie victim and bypass, with **stock profile** order determining hotter identities. For each cap and primary count freeze the same bank across histories: 48 per IQ1_S layer from the outside of the initial profile prefix, by profile rank (edge) or T099-first frequency (trained). Neither learns T073. Admit at most one complete group, preferring higher stock-profile rank. Defer excess to file. Predeclared gates at 31: variable no-card must improve both file payload and file-active visits over uniform on both histories; a common bank rule must reduce both ≥5% vs corresponding no-card. Passed. Not evidence that the same changes persist with active GPU copies/promotions, complete prompt histories, changed routing or real service.

## Held file GB (decimal) / file-active visits

|Trace / primary|RAM|No card|Profile edge|Trained edge|
|---|---|---:|---:|---:|
|099 / 31|uniform|81.155 / 7,690|73.302 / 7,153|73.461 / 7,163|
|099 / 31|variable|73.901 / 7,398|66.546 / 6,838|66.947 / 6,867|
|073 / 31|uniform|190.903 / 17,419|167.630 / 15,925|168.902 / 15,985|
|073 / 31|variable|163.029 / 16,198|143.620 / 14,766|143.724 / 14,772|
|099 / 33|uniform|79.111 / 7,541|71.259 / 7,015|71.570 / 7,024|
|099 / 33|variable|71.797 / 7,253|64.671 / 6,695|64.968 / 6,715|
|073 / 33|uniform|184.659 / 17,024|162.319 / 15,560|163.467 / 15,599|
|073 / 33|variable|157.453 / 15,780|137.843 / 14,280|138.182 / 14,308|

Variable no-card reduces active visits 3.80% / 7.01%; profile edge then 7.57% / 8.84% at 31. The latter admits 2,305 / 5,489 jobs for only 1,064 / 2,808 fewer file groups after feedback. Profile edge avoids more bytes here on fewer dispatches than trained; retain it for its simplicity, not a generalization claim. **Caution:** unlike the T295 trained-primary model, even a uniform 204 + profile bank passes the incremental threshold; rule choice depends on the stock placement. Do not discard that uniform arm. Pilot the variable no-card path separately, with [T300](ista-variable-veto.md) gates and [T301](ista-variable-protocol.md) attribution limits. T294's isolated CPU timing does not apply automatically to these new visits.
