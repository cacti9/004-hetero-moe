# CPU IQ1_S down: proposed switch

[T003](../.scratch/T003/basalt/src/kernels/cpu/native_expert.cpp#L538) dispatches IQ1_S AVX512 for nt=1–8; IQ1_M uses its separate exact kernel (six-token groups), IQ2/IQ3 exact kernels require nt≥2; others fall back. [v5](ista-placement.md) has 16 IQ1_S-down layers; other down types remain untouched.

[Jobs](../.scratch/T003/basalt/src/core/expert_tier_lookup.cpp#L350) group same-expert rows, split at eight. [Pool](../.scratch/T003/basalt/src/kernels/cpu/pool_native.cpp#L165) partitions output rows across workers; last gate/up worker quantizes all hidden rows before release-publishing readiness. Stock [Q8_K](../.scratch/T003/basalt/src/kernels/cpu/iq_avx512.cpp#L323) uses 256 values, signed maximum, FP32 scale, nearest-even and 16-value sums.

Propose default-off, job-local switch: finite IQ1_S hidden only, AVX512, canonical nonsector layout, no tail, width divisible by 256. Privately pack each 32 using signed maximum, nearest-even and FP32 scale: 32 int8 plus scale. Adapt IQ1_S dot including signed delta per 32, preserving weight bytes. Allocate bounded per-job/token scratch; publish format tag with readiness; never pass it to ggml ABI. On any unsupported condition or allocation failure use stock quantizer **and** dot. No implementation or fidelity claim.
