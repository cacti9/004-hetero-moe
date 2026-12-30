# T279 · Raw and byte-transposed Zstd cannot match the smaller stock cache on this screen

**Stop these codecs.** The best tested fixed scheme saved 1.694% after rounding and a small index, versus 6.73% needed at 217 homes to match [T195](ista-budget-device.md)'s observed 4.068 GiB process-memory difference. Even ignoring decode scratch, transient copies and fragmentation, it misses by about 3 GiB in the simple projection. No engine or P150a work for this variant.

[Probe](../probes/ista_compression/screen.py) used the read-locked T050 pack after T189 receipt/stat and T049 header/layout checks. Deterministic endpoints E0 and E383, every layer L0…39; 80 native experts, **598,302,720 B**. Not random or profile-selected. Each independent frame stores a whole expert or falls back to original bytes if not smaller; 4 KiB allocation plus 64 B index each, versus unrounded native bytes. Byte shuffle transposes each gate, up and down matrix as (46,080 blocks × block bytes) before concatenation. Block sizes 50/56/66/74/82 for IQ1_S/IQ1_M/IQ2_XXS/IQ2_XS/IQ2_S. All 320 frames decompressed and inverted byte-exactly, even when bypassed. Zstd 1.6.0. Synthetic permutation, all 25 format pairs and invalid-size tests passed.

|Input / level|Compressed bytes before bypass|Bypass count|Net saving %|Projected GiB 217 / 220|
|---|---:|---:|---:|---:|
|Raw 1|598,228,027|79|−0.0104|−0.006 / −0.006|
|Raw 6|598,228,040|79|−0.0104|−0.006 / −0.006|
|Shuffle 1|588,686,124|0|1.5826|0.957 / 0.970|
|Shuffle 6|587,989,256|0|1.6942|1.024 / 1.038|

Within the 32 all-IQ1_S experts, shuffle 6 saved 1.701%; across the eight gate/down type combinations it saved 1.346–2.246%. Projection sums each layer's mean sampled savings times occupied homes. This is **not** a PSS measurement, codec speed test, entropy bound, or evidence that all lossless representations fail. [T275](ista-compression-bounds.md) gives the capacity and latency conditions. A field-aware scheme should first estimate achievable size on held-out data before attempting fast decoding.

Lab root: `.scratch/T042/venv/bin/python -IB probes/ista_compression/screen.py --test`; `--screen` required a fresh private `.scratch/T279/` and was run under `systemd-run --user --wait --collect --pipe` with 2 GiB limit, zero swap/core, 300 s deadline, nice 10, CPUs 4–5, single-thread OpenBLAS and OMP. Service exit 0, 899.7 MiB peak, zero swap. [Private size-only output](../.scratch/T279/sizes.json) SHA-256 `8430ff0f4e21d08b85e958dbd59669932d92b75b34e5277881103c6e423155c3`. No weight or compressed payload files emitted.