# IQ1_S × injected Q8_1 CPU fixture

`probes/ista_q81_fast/run.sh` builds a standalone synthetic CPU benchmark against the actual T003 `iq_avx512.cpp` and runs pinned to the first permitted CPU at nice 10. It requires the existing `.scratch/T003/basalt` offline checkout and an AVX-512 VNNI/BMI2 host. No engine, model, GPU, or network is involved.

The injected path uses BMI2 pdep to form grid indices, grid+1 unsigned × signed `vpdpbusd`, precomputed exact integer activation sums, eight group contributions per vector FMA, 32 accumulator lanes, and the same pairwise XOR-partner reduction as T247. The scalar oracle is copied from `probes/ista_q81_vector/witness.cpp`. In this deterministic random fixture all **5,120 rows were bitwise equal** to that oracle at K=2,304. This is a fixture witness, not exhaustive correctness for arbitrary inputs. `raw_sum` is not used; integer sums are computed from codes before timing.

The stock control calls T003 `iq1s_512_rows`, NT=1, directly, with the identical IQ1_S matrix and activation codes; Q8_K requires one activation scale per 256, so the injected groups are given that same scale. This restriction makes the controls comparable but does not exercise independently scaled Q8_1 groups. Stock arithmetic and reduction differ, and stock output is not claimed bitwise equal to the injected result. Activation preparation is excluded from both timings. Matrix is 2,304,000 bytes, repeatedly reused (hot control); this is not a cold/rotating-matrix or end-to-end inference measurement. Random weights and codes are synthetic.

Host: AMD Ryzen 9 9950X, one pinned logical CPU, `-O3 -march=native -ffp-contract=off`; two warmups, ten timed repetitions, sequential fast then stock. Milliseconds:

| repetition | injected | stock Q8_K |
|---:|---:|---:|
|0|0.670486|0.416164|
|1|0.674957|0.393484|
|2|0.716227|0.395694|
|3|0.678656|0.394284|
|4|0.675497|0.396684|
|5|0.685297|0.394494|
|6|0.786557|0.473374|
|7|0.676827|0.397874|
|8|0.678636|0.395154|
|9|0.683167|0.399114|

On this fixture the injected implementation is slower than stock. Runs are not interleaved; frequency and scheduling noise may affect comparison. Raw output: `.scratch/T250/results.txt` (private, reproducible with the script). No broader speed claim is made.
