# T285 — One job on one card, with the displaced tail still readable from file

**Keep the simple tail as control.** With one admission per layer visit, it substitutes for ~31% of static file groups and completely removes ~22% of file-active visits at the same planned host cut. Neither alternative wins consistently. Nearly nine in ten dispatches coincide with four or more immediately RAM-resident singleton jobs. But the strict 6→5 comparison from [T284](ista-pool-device.md) is rare. Measure the mixed batches instead of multiplying the 106 µs figure.

## Contract

`umask 077; ulimit -c 0; ulimit -v 2700000; nice -n 10 taskset -c 4 python3 -IB scripts/ista_one_job.py > .scratch/T285/aggregate.json` ([source](../scripts/ista_one_job.py), [aggregate](../.scratch/T285/aggregate.json) SHA-256 `33989e46adb670bb5131affbcf7fe5373a2710f4b3652b8f28e9e464bca9465d`). CPU replay, toy tie check, two strict reader reconciliations, held denominators and unrestricted tail counts checked against [T175](ista-keep-spill.md). No inference, dispatch or payloads.

Per trace train on request one, test on request two only. Keep T175 seed 75 tie ranks, 31 primary homes, cut 48 RAM homes on each of 16 all-IQ1_S layers (222→174 / 223→175), no regrowth. At fixed reduced RAM let F+D be all file-backed homes including displaced tail; this is the **no-card control**. Bank 48 per layer, 768 × 37,601,280 B = 28,877,783,040 B BFP8_B. Gross padded host allocation change **4.9375 GiB** vs original static planner, **zero extra vs no-card cut**. No allowance for runtime buffers, additional fallback storage or fault handling. A file copy must stay usable, not a second RAM copy.

Three frozen policies: tail = hottest 48 in F+D; cover = repeatedly maximize additional distinct training visits covered; singleton = most training visits as sole file group (not necessarily one row). Ties prefer hotter ranks. Admit at most one routed bank group per visit, hottest first, irrespective of hardware readiness. Every other file group still uses file, including excess bank hits. This is perfect availability per visit, no cross-visit queue, no promotions or cache dynamics, not a prediction of stock refills or storage I/O. Unrestricted comparison = serve all bank hits ignoring time.

## Held outcomes

T099: 9,968 visits, 13,280 file groups on 6,444 visits; 3,035 sole file groups. T073: 23,040 visits, 34,743 file groups on 15,232 visits; 6,391 sole file groups. Clear = all file groups removed on a previously active visit.

|History / rule|Bank hits|Admitted|Excess to file|File left|Clear (unrestricted)|Clear (capped)|≥4 RAM NT1 jobs alongside|Strict 6→5|
|---|---:|---:|---:|---:|---:|---:|---:|---:|
|099 tail|6,084|4,164|1,920|9,116|1,862|1,385|3,640|52|
|099 cover|6,084|4,217|1,867|9,063|1,924|1,422|3,674|52|
|099 singleton|6,180|4,245|1,935|9,035|1,956|1,436|3,706|53|
|073 tail|17,537|10,832|6,705|23,911|4,791|3,369|9,955|102|
|073 cover|16,544|10,787|5,757|23,956|4,681|3,391|9,887|96|
|073 singleton|16,063|10,659|5,404|24,084|4,597|3,369|9,760|99|

Strict = sole file group, one row, five more RAM jobs all one row. A RAM-only remainder of 3–6 singletons (ignoring any further file work and bank width) occurred just 535 / 781 times on tail. Of the 1,385 / 3,369 cleared, 1,157 / 2,921 had ≥4 RAM singletons. Wider jobs may also occupy the CPU. Neither counts nor standalone medians identify actual overlap. Replacing an already available CPU job differs from avoiding a file load and a later CPU batch. Even unrestricted tail could only restore the original static file count, and the capped rule still adds 1,920 / 6,705 reads in that model versus the original RAM plan. [T177](ista-spill-dynamic.md) prevents causal replay. Do not attribute the planner cut to TT or equate it with [T195](ista-budget-device.md) measured PSS.
