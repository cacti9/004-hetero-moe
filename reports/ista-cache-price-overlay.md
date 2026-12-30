# T322 — uniform cache-price source overlay

[Generator](../probes/ista_cache_price/overlay.py) derives the seven-file [sparse overlay](../.scratch/T322/overlay) and [manifest](../.scratch/T322/manifest) directly from T313. It checks the pinned input manifest SHA-256 `e1891389d81d1e1034ed62cef68c7527b1ca326defa680d8df90c1b8d2d57de2`, every listed file, path safety, uniqueness and the sparse file set; output creation is exclusive. Generated manifest SHA-256: `c439a72f1bbe0c37c46f5971437d6c130d1d2425cbda835317ebdf1967b1aa8a`. All seven generated hashes verify. Manifest comparison shows only `src/core/expert_tier.cpp`, `src/core/expert_tier_ram.cpp`, and `src/core/lab302_caps.hpp` changed; four other entries are identical.

The only active `LAB302_CAPS` values are `uniform`, `low198`, and `low189`, paired with either `LAB313_VICTIM=stock` or `duplicate`; `variable` is rejected. Both variables absent still bypass the overlay; one absent or an invalid value rejects. The helper accepts only those three uniform vectors, retains its 150–222 bounds and geometry/baseline checks, and allows the exact larger reductions under its existing raw/padded budget check. The runtime separately pins both exact totals, and checks the padded allocation and attached raw total. The fixed planner still uses 204, the 57 GiB setting, 33 primary, 24 GPU copies and 2280 slots; no redistribution or change to victim selection is introduced. Direct serial scope and all other T313/T318 restrictions remain, including fail-stop guards; this is not a launch authorization.

| mode | RAM/layer | file/layer | raw bytes including spares | 2 MiB padded bytes |
|---|---:|---:|---:|---:|
| uniform | 204 | 147 | 61,326,028,800 | 61,350,084,608 |
| low198 | 198 | 153 | 59,531,120,640 | 59,550,728,192 |
| low189 | 189 | 162 | 56,838,758,400 | 56,904,122,368 |

These totals are allocation accounting, not a claim that the baseline raw allocation is below 57 GiB; the retained planner's budget semantics and exact geometry checks apply.

## Verification and limitations

Generated with `python3 -IB probes/ista_cache_price/overlay.py`; `sha256sum -c` passed for all files. A separate Python calculation independently summed the pinned 40 blob sizes, one spare per layer, and per-layer 2 MiB rounding for all three modes; it checked helper cap bounds, baseline 204 and the disabled branch by source inspection. Exclusive creation rejected a rerun. The full source diff was inspected; retained guards and selector are otherwise unchanged. No build, executable helper test, device, model, or network was used. The existing T313 receipt parser and launch machinery are not adapted to these new modes; future use requires separately authorized integration, testing and review. These static checks do not demonstrate runtime allocation, serial safety, or performance.
