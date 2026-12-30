# T228 — Stock repeat on eight harder contexts, RTX 5090

All 8 adjacent pairs returned byte-identical FP32 logits, even though RAM homes differed within four pairs. Both labels scored **1.941004 nats** per answer token averaged equally across contexts. All exactness checks failed before EOS: six at the first answer token, two later. This is teacher forcing, not free generation. It is neither evidence of zero launch noise nor evidence about model quality generally. In particular [T229](fp4-serial-verify.md) found stock drift elsewhere.

[Protocol](ista-loss-followup.md), [freeze](ista-panel-freeze.md), [source review](ista-panel-review.md). NLL and zero-based first mismatch below are identical A and B. Both labels stock; A/B pairs in the last two columns. All primary/slot counts 33/57, file homes = 351 minus RAM.

|Case|Answer|Alnum|EOS|First miss|RAM homes A/B|File reads A/B|
|---:|---:|---:|---:|---:|---:|---:|
|1|3.010196|4.012929|0.012374|0|205/205|1889/1889|
|2|2.899388|4.832220|0.000681|0|208/209|1474/1466|
|3|1.046093|0.961919|1.674309|0|208/208|1558/1558|
|4|1.537098|2.689769|0.000358|0|206/207|1738/1722|
|5|3.045575|3.045575|0.008255|0|208/208|1547/1547|
|6|1.716621|2.860930|0.000555|2|208/209|1634/1620|
|7|1.145211|1.431452|0.044898|3|208/207|1765/1776|
|8|1.127853|1.886873|0.012637|0|207/207|1721/1721|

Alphanumeric-bearing NLL 2.715209, EOS NLL 0.219258. Both exact 0, A only 0, B only 0, neither 8. Every paired delta (including both launch order strata), mean absolute delta, SD and maximum absolute delta zero on all three metrics. No interval inferred. 328,800 total lookups, no drops. Preserve T231's independently drawn balanced order, registered before observing this panel. No changes to prompts or objectives.

`bash -p scripts/run_ista_panel.sh --panel-stock ccf37c3cf8d7f6666f762cd57b5b78106e294bc1a3d837912742f80da50abf9c` exited 0. T230 remedies before entry: exact 70–98 row singleton path audited against T003 `adapter.cpp:125–200`; same final EOS as T211, no input stop. Fsynced staged marker linked atomically after successful independent postflight, bound to its digest and requiring external zero exit. 16 fresh processes, 479.92 s including load/verification; no benchmark speed inference. 339 pressure samples, retained slice peak 73,560,219,648 bytes, zero max/OOM/swap, teardown clear and ASR active. Private `.scratch/T228/` preserved `sealed/` sources, `postflight.json` SHA256 `3e8777522b06439855cc08b72210790f37f08ba78f89bdfd2350e6bd652f05aa`, `panel/complete.json` `778dd2e9f5fde66f4f53953f28170eb0aaf79587ff91f90a11215038fa1dfeb8`. Logit hashes only.
