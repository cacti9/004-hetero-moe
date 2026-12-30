# T182/A001 · Offline hidden regrouping

[T133](iq-source-fixture.md) L0E0, unchanged [T142](fp4-opt.md) KN-MSE BFP4_B. Relative L2 (%) versus original; nonlinear FP32, PCG64(182), 128 normalized Gaussian rows/RMS.

|Order|Gate/up/down|RMS .25/1/4|Order+copy CPU ms|
|---|---|---|---:|
|Original|7.430/7.410/7.255|11.836/11.768/12.120|23|
|PCG64(18201)|7.426/7.407/7.255|11.776/11.814/12.114|35|
|Energy|7.343/7.342/7.255|11.665/11.646/12.033|35|
|Greedy|7.358/7.354/7.255|11.716/11.701/12.034|57|

|Order|Pooled cosine (.25/1/4)|Norm ratio r (.25/1/4)|
|---|---|---|
|Original|.993500/.993603/.992807|.961106/.960479/.973982|
|PCG64(18201)|.993570/.993567/.992810|.961189/.959931/.974185|
|Energy|.993652/.993683/.992907|.962821/.962578/.974333|
|Greedy|.993608/.993634/.992912|.962264/.962016/.974037|

FP64 versus teacher: rel² = 1+r²−2r·cos within 7.66e−16. Energy (ascending combined gate/up K32 scale sum-of-squares) improved direction and norm versus original order throughout. Greedy: lowest unused channel plus 15 nearest E8M0 exponent signatures by L2; index breaks ties. Reorder gate/up N and down K offline; no gather. Teacher summation drift ≤1.05e−6. All 138,240 pages round-tripped; baseline hashes matched. Encoding/verification 1.27–1.31 CPU seconds/order.

[Probe](../probes/native_regroup/run.py) · [Aggregates](../.scratch/T182/results.json)
