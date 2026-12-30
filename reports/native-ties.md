# T179/A001 · fixed-exponent ties only, CPU

Nine hash-checked T133 FP4 tiles: gate/up/down × KN tile indices (1,1), (2,2), (3,3), each 32². [Probe](../probes/native_ties/run.py) reuses [T169](../probes/native_sequential/run.py) MSE (E −120…120, smallest minimizer, RNE) and signed-magnitude page codec. Only exact half steps with both endpoints legal can flip. Eight forward sweeps k=0…31 minimize each lane’s training cost, keeping ties. Every row update was nonincreasing. Both methods round-tripped 320/576-byte pages exactly. Each flip negates one residual, preserving every squared lane error (verified exactly after decode), hence every diagonal input-moment loss.

Shared PCG64(179) generation order: `choice([-1.,1.], (32,4))` for U, standard Gaussian 128×32 times transpose of lower Cholesky of H(U), then independent V like U. H(A)=.5I+AAᵀ/8. Train on XᵀX/128 only; score exact population H(U), independent factor redraw H(V), and white I without selection. Mean per-tile squared relative output error, fraction:

|bits|eligible lanes|method|train|population|redraw|white|
|---|---|---|---:|---:|---:|---:|
|2|1628/9216 (17.67%)|RNE|.210786|.211819|.203915|.199774|
|2||ties|.133395|.141806|.205561|.199774|
|4|875/9216 (9.49%)|RNE|.005918|.005768|.005687|.005654|
|4||ties|.004103|.004233|.005640|.005654|

Both widths improved matched population on 9/9 tiles, but redraw on only 3/9 and 5/9 respectively. No correlated-shift guarantee. One synthetic draw, not evidence of activation realism or model quality. Per-tile aggregates: `.scratch/T179/results.json`.
