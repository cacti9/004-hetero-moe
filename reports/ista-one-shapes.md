# T287 — RAM batch sizes under T285 tail admission

After one bank job, median RAM batch size is **7–11 expert groups**. Most visits include multirow work. Do not replace them with six singleton jobs. One-job admission on both histories reconciles exactly against the [T285](ista-one-job.md) tail dispatch counts, sole-file counts, RAM job histograms and selected widths.

|History|Chosen sole file group?|Population|RAM jobs p10 / p50 / p90|At least one multirow RAM job|Population / sample mean jobs|Population / sample mean rows|
|---|---|---:|---:|---:|---:|---:|
|099|No|2,779|4 / 9 / 16|1,927|9.71 / 9.72|11.74 / 11.67|
|099|Yes|1,385|4 / 7 / 13|993|8.09 / 8.09|10.16 / 10.12|
|073|No|7,463|6 / 11 / 17|5,948|11.28 / 11.26|14.03 / 14.11|
|073|Yes|3,369|4 / 8 / 14|2,598|8.82 / 8.83|11.34 / 11.16|

`umask 077; mkdir .scratch/T287; ulimit -c 0; ulimit -v 2700000; nice -n 10 taskset -c 4 python3 -IB scripts/ista_one_shapes.py > .scratch/T287/aggregate.json`. [Script](../scripts/ista_one_shapes.py) and [aggregate](../.scratch/T287/aggregate.json). Split each request-two dispatch population by whether file work remains. Sort the anonymous histogram by job count, selected width, ascending list of remaining **RAM** widths (not file or GPU); select the middle occurrence of each of 128 equal-mass bins, then deterministic shuffle seed 287 across strata. Percentiles use zero-based floor(p × (N−1)). `shapes.txt` SHA-256 `9b6d9997d47d51d52df46395b6c7bd660ffe5305706bf876eae22cf1038d018b`: 512 lines of index, history, sole, chosen width, RAM job count, sorted RAM widths. No expert IDs, order, activations or timestamps. Sample medians match all four job medians. Use population weights per history rather than a pooled 50/50 file split.

Not an unbiased sample or independent observations. Omits all 13 zero-RAM occurrences and undersamples extremes. Ascending order, synthetic input reuse, no promotions or file batches, idealized placement and loss of locality can change CPU timing. These are conditional work shapes, not marginal speedup, overlap or proof that the runtime can schedule a card here.
