# T163 — isolated CPU reference, no engine binding

[C++ T158 Provider](../probes/ista_provider/reference.cpp) passed 75 Boundary calls (25 matched anchors × I/F/KN-MSE, other layers synthetic). Synchronous unweighted FP32, K64 partials, clamp 10, SiLU, no FMA. Maximum row-relative error vs independent [T156-style](fp4-routed.md) NumPy GEMMs **2.28e−6**. Pooled slot / six-term routed difference vs F: **I 52.015/26.551%, MSE 10.386/5.367%**. Not quality evidence.

[Test](../probes/ista_provider/test.py) provisioned private pins from trusted local fixtures after [T157](fp4-matched-check.md) verification, three bounded IQ preads, not independent prior IQ authentication. SHA-256 binds metadata, selected blobs, ledgers, source/version, arm, keys and decoded triplets. C++ rehashed owned copies, rejected altered weights, manifests and requests. Final verifier cannot enroll; rechecked private pin and 500 corruptions without rereading weights. No live Pack attestation.

[Results](../.scratch/T163/result.json), peak 1,804,672 KiB. `python3 -IB probes/ista_provider/test.py --manifest-only`; full replay requires fresh read authorization and `.scratch/T163/test.so` (`g++ -std=c++20 -O3 -ffp-contract=off -shared -fPIC probes/ista_provider/reference.cpp -lcrypto -o .scratch/T163/test.so`).
