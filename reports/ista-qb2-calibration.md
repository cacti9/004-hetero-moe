# T057 — output gain calibration, CPU only

`OPENBLAS_NUM_THREADS=2 OMP_NUM_THREADS=2 python3 -B probes/ista_qb2/calibrate.py > .scratch/T057/cal.json` (SHA256 408fb488d4a45f8f449071f82572b5668877dbf29932feb056d93fdc0483caa8). Uses T054 exact packing and clamp for IQ1_S-only gate/up/down. 6 × 6,912,000 B read. Fit g = dot(y_IQ, y_packed)/dot(y_packed, y_packed) on 32 synthetic unit-RMS rows then BF16 round. Seed 57001; three separate 32-row evaluation sets. Same input bank across experts. Multiply the expert **after** clamped SwiGLU and down, equivalently fold into the final route coefficient after routing normalization, never change top-k or renormalize. Two bytes per expert per active codec, no weight tile change. No device arithmetic or routing implementation measured.

Mean per-expert relative L2 over five experts L4/E61, L14/E122, L21/E183, L31/E244 and L36/E383. Transfer = use gain fitted only on L0/E0 (hot 0.81640625, cold 0.7421875); local = separate calibration of each expert, held-out inputs only. Oracle = unrounded scalar fitted on evaluation outputs, descriptive lower bound only.

|Format|RMS|Raw|Transfer|Local|Oracle|Cosine|
|---|---:|---:|---:|---:|---:|---:|
|Hot|0.25|.54598|.46961|.46290|.46284|.8863|
|Hot|1|.55057|.47249|.46460|.46456|.8853|
|Hot|4|.53188|.46827|.46589|.46496|.8851|
|Cold|0.25|.62412|.43787|.41884|.41873|.9081|
|Cold|1|.63228|.44140|.41927|.41923|.9078|
|Cold|4|.56671|.42615|.42457|.41994|.9075|

Local gain improved both formats for every test expert at every RMS. Calibrated cold beat calibrated hot in all 15 test pairs and also the 3 L0/E0 cases. Local gain ranged 0.719–0.805 hot and 0.598–0.754 cold over the five. Scalar correction cannot change cosine, hence the remaining error needs a different representation or encoder. This compares **two different quantization heuristics**, not an intrinsic benefit of fewer bits. Consider expanding the cold codes offline into ordinary Metalium BFP2_B tiles as a control (no DRAM savings there); reserve compressed storage for a separate device-expansion path. Results do not cover mixed-type layers, actual activations or quality.
