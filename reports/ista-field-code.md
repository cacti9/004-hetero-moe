# T280 · Conditioning IQ grids buys space, but not enough

**Do not build either codec.** The better model predicts 2.69–2.70 GiB relief at 217 occupied homes, versus the 4.068 GiB [T195](ista-budget-device.md) comparison. This misses by ~1.38 GiB even before decoding, concurrent buffers or allocator effects. The result is about these models and held-out inputs, not a universal compression limit. No storage, PSS or speed improvement was measured.

[Probe](../probes/ista_compression/fields.py): train each layer/projection separately on E0; price E191 and E287 independently with the same frozen counts. These holdouts are distinct from [T279](ista-compression-device-free.md)'s endpoints but are not a random sample of actual cache residents. All 40 layers and all three matrices, 120 expert blobs, 897,454,080 bytes. Split every 256-value block into the two bytes of its half scale, local scale indices, grid codes, and shift or sign codes. Reassemble and require bit identity on **every** block, including split IQ1_M scale bits. The code models are:

- Marginal: per-field categorical counts pooled across positions within a matrix. Signs for IQ2 are symbols of 7 or 8 bits, not eight independent Bernoulli trials.
- Conditional: same except each grid symbol is conditioned on its local scale index, and for IQ1 also the shift flag. No fitted holdout parameters. Both estimate `−log₂ [(count + ½)/(context total + alphabet size/2)]` bits per symbol. Uniform counts reproduce the original bit budget, including signs and scales.

|Held-out expert across all layers|Model|One-home allocation, B|Saving before tables|Table charge, B|Projected net GiB at 217|
|---:|---|---:|---:|---:|---:|
|191|Marginal|287,799,808|3.795%|1,089,792|2.2931|
|287|Marginal|287,808,000|3.792%|1,089,792|2.2914|
|191|Conditional|285,751,808|4.479%|13,454,592|2.6955|
|287|Conditional|285,776,384|4.471%|13,454,592|2.6905|

Each estimate rounds up the ideal bits of a whole expert to bytes, adds 64 B framing, permits original-byte bypass, rounds to 4 KiB pages and adds 64 B index. Net bytes = 217 × (299,151,360 − one-home allocation) − 4 B per histogram cell shared across homes. This is cross-entropy accounting, **not** an implemented bitstream. The inverse validates only field representation. Conditional ideal reductions before charges ranged from 3.85–3.87% for IQ2_XXS to 5.23–5.28% for IQ1_M; IQ1_S (90/120 matrices) gave 4.66–4.67%. Matrix counts are not byte weights. The registered screen required ≥4.068 GiB on both panels. No tuning to exceed it.

Used [T279](ista-compression-device-free.md) read leases and checks; same bounded CPU-only recipe with `probes/ista_compression/fields.py --test` and `--screen`, private fresh `.scratch/T280/`. Zero/ones/random all-format inversion, bit budgets and smoothing fixture passed. Service exit 0, 1 GiB peak, no swap. No model launch, weight persistence or new packed derivative. [Private aggregate](../.scratch/T280/lengths.json) SHA-256 `059df3b4cc3105fbdde67cf522c1e5bde2d3099f0e9a1de6f2147123360dbed5`.