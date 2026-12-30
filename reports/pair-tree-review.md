# T234 independent source review

**No-go:** no integrated host validates group/layout, initializes counters or establishes worker residency; `valid()` is not called ([protocol](../probes/pair_tree/protocol.hpp), [reader](../probes/pair_tree/reader.cpp)). Equality waits can hang on stale/missing participants. T104 lacks these cross-worker hazards.

[SDK dataflow API](/home/thebe/ResourceVol/repos/FROM-GITHUB/tenstorrent/tt-metal/tt_metal/hw/inc/api/dataflow/dataflow_api.h#L1925) drains reads and invalidates; [atomics](/home/thebe/ResourceVol/repos/FROM-GITHUB/tenstorrent/tt-metal/tt_metal/hw/inc/api/dataflow/dataflow_api.h#L2038) drain nonposted increments; [wait](/home/thebe/ResourceVol/repos/FROM-GITHUB/tenstorrent/tt-metal/tt_metal/hw/inc/api/dataflow/dataflow_api.h#L2118) invalidates. Pending B progress during waits and cross-core visibility remain unproven, not demonstrated vetoes. Tree lifetime and CB balance are conditional; DST clean entry/exit remains unverified.

Minimal control: drain B before READY, otherwise identical. Gate on reviewed NoC1 mapping/ABI, residency, zero/fresh semaphores, uniform disjoint L1, CB/DST lifecycle, parity and timeout/quarantine, plus fresh T104-style supervision and separate authorization. No hardware admission.
