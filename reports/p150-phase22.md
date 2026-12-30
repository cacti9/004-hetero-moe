# Phase 22 — STQ 2.250 dual-NVMe cold reads

## 22A · Local stripe and host qualification (T447)

[Extraction](../probes/bh_p150/stripe22.py) used the embedded STQ v8 layout, not a constant stride. For each of 40 layers, copy the 192 odd expert IDs from the local ResourceVol pack to Home. Each blob needs 512 zero bytes to round up to a 4 KiB multiple. Total 76,719,144,960 payload + 3,932,160 pad = **76,723,077,120 bytes (71.454 GiB)**. No download or source mutation. Creation took 68.82 s and the second independent direct pass took 56.53 s. All 7,680 records matched newly read source bytes, including zero-pad checks. Both passes hashed to `9d06ccd81a105904618ab3188af95ecc8afb128c1c5305014ebafee2757b481a`. UUID, inode, size and times in `.scratch/T447/receipt.json`, SHA-256 `db3d0e02cc32a0db134bcee41ea62769a858e643c97d04f9e2cae43904d20108`.

[Build](../probes/bh_p150/build22.py) first relinked the original STQ dual ELF byte-for-byte. Private ELF `3fe38edcb40e4d94efe1e017cb99a11cb0f9931b00973f62e8c804123b262e76` uses a [logical-to-physical map](../probes/bh_p150/stripe22.hpp). Split reads at logical expert boundaries **before** rounding physical reads for direct I/O. The async queue preserves completion tags and selects ResourceVol (`0b:00.0`) for even and Home (`02:00.0`) for odd. Both io_uring and pread submissions understand the private odd offset bit. Synchronous STQ prompt fallback is routed too. No buffered rescue. No change to initial tier population, T400 ranks 55–129, routing policy or compute. T436 remains intact.

[CPU test](../probes/bh_p150/check22.cpp) linked the actual patched archives. An unpaced run stopped at the NVMe thermal guard after 36 layers. A fresh, paced non-timing run with the same <80 °C guard passed: 15,360 offsets/sizes and async byte comparisons covering 153,566,576,640 bytes, 1,920 mixed batches plus 320 crossing reads, synchronous prompt samples and invalid bounds. Peak NVMe sensors 76.85/59.85 °C. `.scratch/T447/check.json` SHA-256 `67b1a2d5b618ccead4e1e6928ac52f15550269d28c244c445811fd667ce66361`.

## 22B · Qualification protocol (T448)

Standing approval `4a6108d7-f5bc-4196-88a4-e6528d8e5dea`. [Supervisor and replay](../probes/bh_p150/matched22.py) use the frozen T389 workload. The T389 list still names the retired T388 single-card executable; require that exact retired entry absent, verify the whole list hash and all eight remaining entries, then independently pin the actual STQ binaries. Replayed T437 baseline SHA-256 `85c5d2b700c9ad8a3eeb4901ecd78d9999a7461e7b2b78a5e31388f85703f3c8`. Test at 262,144 configured context, **not a 262K prompt**. Run the active A+B canary under both locks before every start, outside the session timer. Require sampled exact audit and clean parks before admission. Deploy only if both warm throughput and session time improve cleanly. No quality claim.

**Audit passed** (`.scratch/T448/audit/complete.json`, SHA-256 `5d9299212593430957ceb414a15f43996e416610cae2cffb9aa16510d3cc303a`). Five requests, 80 boundary images, 4,800 NOC words, 89 exact sampled reductions (1,576,960 floats; 64,320 mask entries). At steps 0 and 606, all 1,320 GPU slots were filled, 3,000 peer homes and zero conflicts. 14 primary / 33 slots / 140 RAM per layer. Measured 18.86/19.47 GB async and 43.69/43.64 GB synchronous reads on ResourceVol/Home, consistent with the system counters (63.17/63.20 GB during requests). This is sampled peer parity plus host byte parity, not full-model logit equality. Clean park and exit 0.

### T389 results at 262,144 configured context

| Runtime | GPU primary / total, RAM | Warm tok/s | Short / 2K / 8K TTFT (s) | Ready (s) | Session (s) | Final PSS GiB |
|---|---|---:|---|---:|---:|---:|
| T437 unstriped, earlier boot | 16 / 34, 140 | 51.36 | 2.71 / 22.68 / 21.19 | 34.61 | 226.23 | 63.32 |
| T448 striped, forward | 14 / 33, 140 | 53.68 | 1.71 / 16.50 / 17.33 | 36.05 | 198.87 | 63.31 |
| T448 striped, reverse | 14 / 33, 140 | 53.00 | 2.03 / 16.53 / 17.48 | 35.90 | 201.84 | 63.34 |
| T448 striped, combined | 14 / 33, 140 | **53.34** | **1.87 / 16.52 / 17.40** | 35.98 | **200.36** | 63.33 |

Against T437, both directions improved on warm rate and session duration. Combined (harmonic warm rate, arithmetic mean times) **+3.84% warm, −11.44% session**; TTFT −30.90/−27.16/−17.89%, at the cost of 1.36 s more startup time. System read counters during the 17 requests per run rose by 243.94/245.23 GB and 250.97/251.93 GB on ResourceVol/Home. These counters are not process-exclusive. No drops, no swap or cgroup limit/OOM events, both parks and exits clean. Peak cgroup 72.44 GiB, minimum host available 16.09 GiB, peak card temperatures 68.86/66.94 °C. Receipt `.scratch/T448/long/complete.json` SHA-256 `059e4f36cc336e6b30cbc1f8340d4f6448fbb3117b45765e9672bbe4ad1d9706`.

T437 differs in placement despite identical flags. The comparison above is system-level. An extra [same-boot control](../probes/bh_p150/control22.py) tested the unchanged T436 binary at 14/33/140. Its first four streams finished (forward warm 52.38 tok/s) but the NVMe temperature guard stopped the run during L8. No full forward session or reverse run, hence **no same-boot matched pair**. No retry or thermal guard relaxation. Trace SHA-256 `e629d9a32dadde73552ea428f1fcc62ad5f0aa23c9a78d7d0115b0455202d2b2`.

All four benchmark engines, including the interrupted control, exited 0 and parked cleanly. Initial postflight `.scratch/T448/parked.json` SHA-256 `5f2c62d716450c69aecd33f77ca515ab1c7e2f47fc5568be9d89085a9300f1df`.

## Deployment · 2026-12-29

**Released for `stq225-dual` only.** The operator accepted the complete T437 comparison under `86517e4b-a670-480b-8285-73dc7e622431`. No further unstriped stress. [Publication](../probes/bh_p150/release22.py) replayed both sealed comparisons and checked each order for higher warm rate and shorter session. An initial staging call returned a non-callable guard before any switch; corrected and rechecked before publication. [Launcher](../scripts/p150_service.py) SHA-256 `4f8088f03c766310a74e0b3f5d4616aa2b24fac5d6657f13f12e1ddc6ae3e2c1` selects `v1/phase22/stq225-dual` for 8K and 262K. Qualification receipt `v1/phase22/qualified.json` SHA-256 `622d6dbdc71e57128557e2fe2ec7f626ac89a3f28ec0f42f5bf8f894fbc1b5e9`. Keep `~/p150-stq225-stripe/odd-experts.bin` on Home and the original pack on ResourceVol. The [profile](../scripts/p150_stripe.py) requires the sealed files, two descriptors and NVMe health checks. No silent fallback. The original `v1/stq225-dual` and prior launcher are retained for explicit rollback under locks; the other four modes are unchanged.

Both authenticated text smokes with dynamic vision enabled returned HTTP 200 and `19`. Automatic A+B canaries passed before loading (262K 0.637 s; 8K 0.631 s), ready 36.47 s each. Placements 14/33/140 and 15/33/140 respectively. Both sessions logged nonzero async and prompt traffic to both drives, correct serial bindings, clean parks, removed temporary keys and exit 0. Offline suites `test_daily.py`, `test18.py`, `test21.py`, `test22.py` passed 13+6+10+6 tests.

**Closed 02:33:18 KST.** A/B idle with advancing heartbeats, RTX 5090 free, AER zero, journal clear, daily inactive, ASR active and untouched. Hardware released and permission gate restored; new access needs fresh approval. Home/ResourceVol free 204.72/190.01 GiB. Final postflight and smoke pins `.scratch/T448/closed.json` SHA-256 `24e73a3aa2da16013362c0db23554093ef08eb964c957924445432db8cbab2b3`.
