# T227 — Eight fixed contexts, no inference

[Independent keys](ista-panel-keys.md) and [protocol](ista-loss-followup.md) preceded real tokenization. `OPENBLAS_NUM_THREADS=1 .scratch/T042/venv/bin/python -IB probes/ista_panel/freeze.py --freeze` ran once, no model evaluation. Private `.scratch/T227/panel.json`, 7,901 bytes, SHA-256 `3a8014079dd5ace1e04a2bafdb16a54448be81f8f40389fbbd10a149a76a1643`; scorer [T222](ista-panel.md) pin `43202beac89d2fc702f5c63f5c1a582e17a46814990bfe4d720eba8700516975`. Two regenerations agreed, local token byte content and masks verified; the analytic nonuniform synthetic softmax oracle matched all three NLL estimands to <1e-12 nats. First mismatch, exact including EOS, EOS-only failure and identical-arm pairing checked. No T124 access.

|Case|Input including EOS|Answer|Letter/digit bearing|
|---:|---:|---:|---:|
|1|98|8|6|
|2|70|5|3|
|3|86|16|14|
|4|85|7|4|
|5|81|5|5|
|6|89|5|3|
|7|87|5|4|
|8|89|9|5|
|All|685|60|44|

Preserve T218's separate, fresh, adjacent, balanced stock repeats first. Score by context, not pooled token count. A later candidate comparison is a distinct experiment.
