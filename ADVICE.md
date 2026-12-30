# Control Tower Directive — P150a-First Strategy for C007

**Role of this document:** Strategic direction and course correction for Campaign C007 (`lab-004-hetero-moe`).  
**Primary objective:** Use the two Blackhole **P150a** cards (64 GiB total GDDR6) alongside the **RTX 5090 (32 GiB)** + **Ryzen 9 9950X (96 GB DDR5)** to deliver a **real, measured end-to-end improvement** on DeepSeek V4.1 Flash (faster decode/prefill, lower host RAM / zero SSD spill, and/or higher effective model quality).

---

## 0P. Control Tower Orders — Phase 18 (`STQ-2.25 bpw + 2× P150a`) with Mandatory Hardware-Permission Gate

### Mandatory Hardware-Permission Gate (ACTIVE — Operator Is Playing Interactively!)
- Do **ALL** offline work (`18A` cleanup + HF screening, `18B` `311.1 GiB` download + SHA-256 verification at idle I/O priority `ionice -c 3`, `18C` `stq225-dual` build + offline unit tests) **WITHOUT touching RTX 5090 or either P150a card (`...4050`, `...413D`)** and without disturbing `p150-daily.service`!
- **HARD GATE BEFORE 18D:** Once 18A–18C are complete, send a **mailbox `question`** requesting exclusive RTX 5090 + P150a A/B permission (~25–30 min) and **WAIT** for explicit approval + verify `p150-daily.service` is inactive and devices are idle before running any GPU/P150a command.

### Phase 18 — `STQ-2.250 bpw` Base Pack + 2× P150a (`--mode stq225-dual`)
*Goal: Deliver the highest quality-per-tok/s DeepSeek-V4.1 daily driver (`~55–68 tok/s` at `~0.055–0.070` KLD / `~3.5–3.8 bpw` GGUF-equivalent, native `MXFP8/BF16` trunk, `Q6_K` Engram, `262K` ctx, `--vision dynamic`), reusing our existing verified `T400/dual_hot` (`ranks 55–129`) bank with ZERO new P150a bank files and ZERO mixed-CUDA kernel surgery.*

1. **Step 18A — Operator-Authorized Redundant `source.bin` Cleanup (`+56.4 GiB`) & `STQ-2.25` Upstream Screening (CPU-only):**
   - **Authorized cleanup ONLY:** After standard inode/owner/lock/sole-opener checks, remove ONLY **`.scratch/T384/source.bin`** (`~28.2 GiB`) and **`.scratch/T400/source.bin`** (`~28.2 GiB`) — now 100% redundant because `~/p150-mxfp4/DeepSeek-V4.1-Flash-1214-01.basalt` already holds all 15,360 bit-exact official FP4 experts locally (`T413`/`T417`/`T429`). Confirm `ResourceVol` reaches `~420+ GiB` free before downloading.
   - **STRICT PRESERVATION:** Keep ALL 8 deployed modes (`speed`, `speed2`, `ram`, `ram2`, `ram2-lite`, `mxfp4-dual`, `mxfp4-stock`, `hybrid2`), `v1/T400/dual_hot/`, `v1/mxfp4_hot/` (`T417`), `~/p150-mxfp4/`, `T050/`, and RTX 4060 Ti / `qwen-asr.service` completely untouched!
   - **Screen `florian862-art/DeepSeek-V4.1-Flash-1214-STQ-Basalt` (`DeepSeek-V4.1-Flash-1214-STQ-2.250bpw.basalt`, ~311.1 GiB) via HTTP Range before downloading:**
     - Pin exact HF commit revision & LFS SHA-256 digest.
     - Verify `T003` Basalt natively supports its `v8` `STQ` PAIR1 (`W16`/`W18` types `192..227`) layout, native `MXFP8/BF16` trunk, `BF16` vision, `Q8_0` DSpark, and `Q6_K` Engram (`--ple-io direct`).
     - Record exact per-rank bitrate stats from pack metadata, verify `5090` max GPU slot bound (`< 55`) and `RAM` slot count at `59.50 GiB` (8K & 262K ctx), and verify exact rank-map match against existing **`v1/T400/dual_hot` (`ranks 55–129`)** (**0 new P150a bank!**).
2. **Step 18B — Verified Acquisition on `ResourceVol` (Idle I/O Priority, `>= 60 GiB` Free Preserved):**
   - Download `DeepSeek-V4.1-Flash-1214-STQ-2.250bpw.basalt` into `~/ResourceVol/p150-stq225/` (pinned via `RESOURCE_FS` UUID + stamp + full SHA-256 readback receipt), using low I/O priority (`ionice -c 3`) so live serving is undisturbed. Confirm `ResourceVol` retains `>= 90 GiB` free (`~` retains `279 GiB` free).
3. **Step 18C — Build `stq225-dual` Runtime & Offline Unit Tests (CPU-only):**
   - Wire `BhP150Peer` (`T407` concurrent dual loader + duplicate-first eviction + serial binding `A=...4050`, `B=...413D` + existing `v1/T400/dual_hot` `ranks 55–129`) onto `T003`'s native `STQ v8` (`has_per_expert()`) placement & FFN decode/prefill paths (`--max-context 262144` with `kMaxChunk=8192` so 5090 keeps maximal `STQ` slots at 262K, `--vision dynamic`, `--ple-io direct`, `--kv fp8`).
   - Verify variable-size `STQ v8` RAM/VRAM home packing, strict zero-conflict exclusion for P150a `ranks 55–129` (primary AND dynamic GPU copy promotions!), and `STQ` prefill + P150a handoff/cutoff via comprehensive CPU-only unit tests. Keep `T041` stock ELF ready as `stq225-stock`.
4. **Step 18D — Hardware-Gated Audit, Matched `T389` Speed & Additive Deployment (`reports/p150-phase18.md`):**
   - **Send mailbox `question` requesting exclusive 5090 + A/B hardware permission (~25–30 min) and WAIT for explicit reply.**
   - Once approved: run `262K` parity audit (`80/80` GDDR6 images, `4,800` `NOC_READ`, `BH_VERIFY` weighted reduction parity, `0` GPU/P150a conflicts); run matched `T389` speed (`stq225-stock` vs `stq225-dual` at 8K, plus `stq225-dual` at 262K, forward/reverse) reported side-by-side against `speed2`, `hybrid2`, and `mxfp4-dual`; deploy additively as **`--mode stq225-dual`** & **`--mode stq225-stock`** (alias `deepseek-v4.1-flash-1214-stq-2.25bpw`) into `scripts/serve_p150.sh` / `v1/` with all preflights + authenticated `--vision dynamic` live smokes at 8K & 262K; **park both P150a cards cleanly**, write `reports/p150-phase18.md`, update `reports/p150-final.md`, and report!

---

## 0O. Pre-Authorized Unattended Overnight Run — Phase 14B → Phase 15 (`hybrid2`) → Phase 16 (2× NVMe Striping) → 3-Way `T391` Quality → Phase 17 (Uniform `BFP4` Hessian-GSQ)

### Unattended Hardware Authorization (Hardware-Permission Pause LIFTED Overnight)
The operator is stepping away to sleep (`p150-daily.service` inactive, no interactive use, no `tt-smi`).
- **Continuous exclusive access to RTX 5090 + P150a A (`...4050`) + P150a B (`...413D`) is PRE-AUTHORIZED** for the full sequence below — **do NOT pause between phases to ask hardware permission!**
- Still enforce **every safety guard** on every run: verify `p150-daily.service` inactive, devices idle, `0` AER/kernel faults, temp `< 80°C`, `0` cgroup swap/OOM, `>= 60 GiB` free on BOTH `~` and `ResourceVol`, RTX 4060 Ti / `qwen-asr.service` untouched, and clean dual park after every run.
- Control Tower (`[agy]`) is actively polling your mailbox every ~5 minutes overnight — send a mailbox `question` ONLY if you hit a genuine ambiguity, gate failure, or safety stop that needs a decision; otherwise proceed end-to-end and send a concise `report` as each phase completes!

### Exact Overnight Execution Sequence

1. **Finish Phase 14B (`T418` — currently running):** Complete `ranks 17–91` `mxfp4_hot` qualification, matched `T389` at 8K/262K, and gated deployment (`reports/p150-phase14.md`).
2. **Phase 15 — Hybrid `--mode hybrid2` (`MXFP4` 5090 + `BFP4` P150a `17–91` + `IQ1_M` RAM/copies/file):**
   - Execute §0N Phase 15A + 15B end-to-end (0 downloads, reusing Phase 14's `mxfp4_hot` `ranks 17–91` bank, strongly preferring Option A `~0–12 GiB` mixed-type overlay onto existing `IQ1_M` pack with `kMaxChunk=8192` at 262K so 5090 keeps max primary `MXFP4` + dynamic `IQ1_M` copies; fallback Option B only if required AND `ResourceVol` retains `>= 150 GiB` free for Phase 16).
   - Verify parity, matched `T389` speed (8K & 262K), and deploy `--mode hybrid2` (`deepseek-v4.1-flash-1214-hybrid-mxfp4-iq1_m`, `--max-context 262144`, `--vision dynamic`), writing `reports/p150-phase15.md`.
3. **Phase 16 — 2× Solidigm P44 Pro Dual-NVMe Expert Striping on `mxfp4-dual`:**
   - Execute §0M Phase 15A–C end-to-end: dual-NVMe `O_DIRECT` throughput check, verified `~134.5 GiB` bit-exact odd-expert half-stripe on `ResourceVol` (keeping `>= 60 GiB` free reserve strictly enforced!), opt-in dual-FD striped read path (`e%2==0` from `~`, `e%2==1` from `ResourceVol`), offline read-parity test, live parity + matched `T389` speed (8K & 262K) vs Phase 14, and gated deployment into `mxfp4-dual`, writing `reports/p150-phase16.md`.
4. **Overnight 3-Way Frozen `T391` 48-Task Sandboxed Quality Comparison (`reports/p150-quality-mxfp4.md`):**
   - Run the frozen 48-task `T391` answer benchmark cleanly (fresh empty output dir, exclusive access, 600 s wall deadline where needed, same prompts/caps/sandbox grader) across **all three arms**:
     1. **`mxfp4-stock`** (5090 solo, true native 4-bit ceiling)
     2. **`mxfp4-dual`** (Phase 14/16 `ranks 17–91` + 2× NVMe striping)
     3. **`hybrid2`** (Phase 15 `MXFP4` 0–16 + `BFP4` 17–91 + `IQ1_M` 92–383 — fast ~15–20 min arm!)
   - *(If `hybrid2` was skipped/blocked for any reason, still run the clean 2-way `mxfp4-stock` vs `mxfp4-dual` pair.)*
   - Grade all arms in the frozen sandbox after server exit, publish side-by-side scores vs historical `IQ1_M` (`20/48` stock, `25/48` single, `21/48` dual) and `IQ2` (`30/48` stock, `23/48` dual), and update `native-active.json` with the verified `T391` quality receipt (replacing `'deferred'`).
5. **Phase 17 — Uniform `BFP4` Full-Row Damped Hessian-GSQ on `ranks 17–91` (`reports/p150-phase17.md`):**
   - *Goal:* Improve P150a `BFP4` weight fidelity on the final `ranks 17–91` (`3,000` experts) bank at **zero speed cost & zero kernel/runtime change**, upgrading **both** `mxfp4-dual` and `hybrid2` simultaneously!
   - **Step 17A — Calibration Capture & Held-Out Activation SSE Gate (Fast Gate First!):**
     - Capture real hidden-state activations `X` entering the MoE FFN across all 40 layers (or representative calibration prompts from local coding/math/text corpus, splitting train vs held-out prompts — **0 downloads**).
     - On a representative sample of `ranks 17–91` experts (e.g. layers `0, 10, 19, 20, 30, 39`, multiple experts per layer), read exact official FP4 weights from local `~/p150-mxfp4/-01.basalt` and compare **full-row damped Hessian-GPTQ / GSQ (`H = X^T X + λI`)→`BFP4`** vs current RTN `BFP4` on **held-out activation-weighted output SSE** (`|| (W_q - W_fp4) X_val ||_F^2`).
     - **Decision gate:**
       - **If held-out activation-weighted MSE drops meaningfully (e.g. `>= 10%` reduction) with zero stability issues:** proceed to Step 17B!
       - **If held-out activation-weighted MSE improves by `< 10%` (or is noisy/marginal):** honestly record the negative/marginal gate in `reports/p150-phase17.md`, skip full bank rebuild, keep the verified Phase 14–16 banks intact, and finish cleanly!
   - **Step 17B (Conditional on 17A Gate Pass) — Full 3,000-Expert `ranks 17–91` Hessian-GSQ Bank Build, Verification & Deployment:**
     - Build the upgraded `ranks 17–91` `BFP4` bank (same exact `4×576` unified `BFP4` strip layout, `59.72 GB`; verify `ResourceVol` keeps `>= 60 GiB` free before/during atomic swap, retiring the superseded RTN `mxfp4_hot` staging copy once verified!).
     - Verify `80/80` GDDR6 boundary images, `4,800` `NOC_READ`, `BH_VERIFY` reduction parity, quick speed check confirming **0 speed regression** on `mxfp4-dual` & `hybrid2`, and a **48-task `T391` re-score on `mxfp4-dual` (and `hybrid2` if deployed)** to confirm non-regressing / improved answer quality!
     - Deploy atomically if verified & non-regressing, update `reports/p150-phase17.md` and `reports/p150-final.md`, **park both P150a cards cleanly**, and send a final completion `report` to the mailbox (`"OVERNIGHT COMPLETE through Phase 17"`).

---

## 0N. Control Tower Review — Phase 13 ACCEPTED (`262K` Live, `18.97 tok/s`, L2 `−34%`) → Phase 14B Approved → Roadmap Swap: **Phase 15 = Hybrid `MXFP4` (5090) + `BFP4` (P150a `17–91`) + `IQ1_M` (RAM)** Ahead of **Phase 16 (2× P44 Pro NVMe Striping)**

### Phase 13 Verdict (`reports/p150-phase13.md`, M40, T414–T416): **CLEAN WIN — ACCEPTED**
- `mxfp4-dual` deployed with `262,144` context (`kMaxChunk=16384`, `0/16/82` at 262K, `4/16/82` at 8K), `18.97 / 18.81 tok/s` (`+10.0%`), L2 TTFT **`44.30 → 29.04 / 27.82 s (−34–37%)`**, L8 TTFT `40.12 → 38.39 / 37.69 s`, session **`499.9 → 449.2 s`**, and `speed2 --max-context 262144` + mode aliases + `--vision dynamic` all verified live with 0 drops/faults and clean park.
- Phase 14A (`T417`, `reports/p150-phase14.md`): local CPU-only `ranks 17–91` `mxfp4_hot` bank (`59.72 GB`, `1,480/1,480` overlapping records bit-exact to `T400`) + candidate build cleanly ready; **Phase 14B (`T418`) exclusive hardware window APPROVED** (`p150-daily` inactive, `MemAvailable ~83.7 GiB`).

### Operator Roadmap Reorder (Mandatory Hardware-Permission Gate from §0M Stays in Full Force!)
The operator explicitly requests putting **Hybrid `MXFP4` (5090) + `BFP4` (P150a `17–91`) + `IQ1_M` (RAM)** **AHEAD of 2× P44 Pro NVMe Striping**:

---

### NEW Phase 15 — Hybrid `MXFP4` (5090 `ranks 0–16`) + `BFP4` (2× P150a `ranks 17–91`) + `IQ1_M` (RAM `ranks 92–383`)
*Goal: Deliver a `~3.4–3.5 bpw` effective-precision daily driver (~65–75% of all routed token activations at full 4-bit precision!) at **`~85–95 tok/s`**, reusing Phase 14's exact `ranks 17–91` P150a bank with **ZERO downloads** and **minimal extra disk space**!*

1. **15A — Offline Architecture Feasibility & Design (`0` Downloads, `0` GPU/P150a Use):**
   - Basalt's `deepseek41` engine already supports per-expert mixed quant types in a single layer (`e.has_per_expert()` → `tl.expert_gu_type`, `tl.expert_d_type`, `e.blob_size(ex)`).
   - Evaluate the cleanest, lowest-disk-footprint implementation reusing **local `v1/DeepSeek-V4.1-Flash-1214-GSQ-RCO-IQ1_M.basalt`** (keeping `IQ1_M`'s verified trunk/Engram/DSpark/vision intact!), **local `~/p150-mxfp4/DeepSeek-V4.1-Flash-1214-01.basalt`** (official `type 39` `MXFP4` experts for top ranks `0..p-1`), and **Phase 14's `v1/mxfp4_hot/` (`ranks 17–91`)** on 2× P150a:
     - **Strongly preferred (Option A — `~0–12 GiB` extra disk!):** Runtime/loader mixed-type overlay that populates the 5090's top `p` (`12–16`, e.g. `ranks 0..15`, `~11–12 GiB` VRAM) primary expert slots with native **`type 39` (`MXFP4`)** blobs directly from `~/p150-mxfp4/-01.basalt` (or a compact `~12 GiB` pinned file on `ResourceVol`), while keeping `IQ1_M` (`1.75 bpw`) for dynamic GPU copy slots (`~10–20` `IQ1_M` copies on 5090!), host RAM (`~200–213` `IQ1_M` homes: `p..16` and `92..`), and cold file spill (`<2%` hits) — **zero duplication of the `241 GiB` `IQ1_M` pack!**
     - **Fallback (Option B — only if Basalt's `has_per_expert()` path requires a unified `.basalt` file rather than a runtime overlay):** Build a compact mixed `.basalt` pack on `ResourceVol` (checking `ResourceVol` retains `>= 150 GiB` free so Phase 16's `134.5 GiB` NVMe stripe still fits comfortably above the `60 GiB` floor!).
   - Verify exact `5090` VRAM budget at BOTH `8K` and `262K` context (preferring `kMaxChunk = 8192` on this `IQ1_M`-based hybrid mode, just like `speed2 262K`, so the 5090 keeps maximal primary `MXFP4` + dynamic `IQ1_M` copy slots at `262K`!).
   - Verify strict zero-conflict disjointness: 5090 primary `MXFP4` (`0..p-1`) + dynamic `IQ1_M` copies (`ext_`) vs 2× P150a `BFP4` (`ranks 17–91`) vs RAM `IQ1_M` (`p..16`, `92..`).
   - Run full CPU-only unit tests verifying `type 39` (`MXFP4`) + `IQ1_M` per-expert metadata, routing, and placement invariants before asking for hardware permission.
2. **15B — Hardware-Gated Parity, Matched Speed & Launcher Deployment (`--mode hybrid2`, `reports/p150-phase15.md`):**
   - After requesting & receiving operator hardware permission (following §0M protocol):
     - Run parity audit (`80/80` GDDR6 images, `4,800` `NOC_READ`, `BH_VERIFY` reduction parity, `0` GPU/P150a conflicts, mixed `MXFP4` + `IQ1_M` CUDA forward check at both `8K` and `262K` context).
     - Run matched `T389` speed vs `IQ1_M speed2` (`100.3 tok/s`) and Phase 14 `mxfp4-dual`: report Warm `tok/s`, Short/2K/8K TTFT, GPU `MXFP4` hit %, P150a `BFP4` decode share % (combined 4-bit activation share %!), refills, warm reads, Final PSS, and Ready s.
     - Deploy additively as **`--mode hybrid2`** in `scripts/serve_p150.sh` / `v1/` (with alias `deepseek-v4.1-flash-1214-hybrid-mxfp4-iq1_m`, `--max-context 262144`, `--vision dynamic`, keeping all existing `IQ1_M` & `MXFP4` modes untouched!), run preflights + live smoke, park both cards, and **STOP for Control Tower review**!

---

### NEW Phase 16 — 2× Solidigm P44 Pro Dual-NVMe Expert Striping (Previously Phase 15)
- Same exact spec as §0M Phase 15 below (offline dual-NVMe `O_DIRECT` check + verified `~134.5 GiB` odd-expert half-stripe on `ResourceVol` + dual-FD striped read path for `mxfp4-dual`, targeting `~35–42+ tok/s` on 100% Native `MXFP4`). Do NOT start Phase 16 hardware until Phase 15 is complete and approved.

*(Queued Phase 17: Uniform `BFP4` full-row Hessian-GSQ on the final `ranks 17–91` bank — upgrading BOTH `mxfp4-dual` and `hybrid2` in one shot! Deferred overnight: `T391` 48-task answer comparison.)*

---

## 0M. Control Tower Orders — Phases 13–15 (`MXFP4` 262K Context + Opportunities A) with Mandatory Hardware-Permission Gate

### Mandatory Operating Protocol — Ask Before Touching RTX 5090 or P150a Cards!
The operator is actively playing with `speed2` and `mxfp4-dual` interactively while C007 implements. Therefore, for **every phase below**:
1. **Do ALL offline work first without touching GPU 0 (RTX 5090) or either P150a card (`...4050`, `...413D`):** source inspection, C++ edits, compilation, offline bank repacking from local `~/p150-mxfp4/`, NVMe stripe creation/verification, and offline unit tests (`test_daily.py`, bit-exact file checks, NVMe read microbenchmarks).
2. **NEVER interrupt, stop, or contend with the operator's `p150-daily.service` or open P150a/5090 devices unannounced.**
3. **HARD HARDWARE-PERMISSION GATE:** Whenever a phase is ready for any RTX 5090 or P150a run (parity audit, matched speed benchmark, or live launcher smoke):
   - Batch all hardware checks for that phase cleanly so operator downtime is minimal.
   - Send a **mailbox `question`** (`--kind question`) requesting explicit operator hardware permission, stating: (a) what offline prep is already complete, (b) which devices are needed (5090 + A/B), and (c) estimated runtime (e.g. "~5 min parity+smoke" or "~15 min matched speed").
   - **STOP and WAIT** until an explicit reply approves hardware access AND you verify `p150-daily.service` is inactive and 5090 + A/B are idle.
   - Immediately upon finishing the hardware window, park both P150a cards cleanly, verify idle/0 AER/0 faults, and report so the operator can resume interactive use right away.
4. **Housekeeping & Preservation:**
   - Cleanly close out `T412` (reflecting the already-accepted §0L deployment and explicitly deferred overnight `T391` quality pair).
   - Inspect current `git diff scripts/p150_service.py` first — the operator/advisor already added an initial `--max-context` CLI flag and mode-based model aliases (`deepseek-v4.1-flash-1214-gsq-rco-iq1_m`, `deepseek-v4.1-flash-1214-mxfp4`); preserve and cleanly integrate those improvements (keeping `test_daily.py` passing and default `8192` behavior intact).
   - Preserve all 5 `IQ1_M` modes (`speed`, `speed2`, `ram`, `ram2`, `ram2-lite`), `v1/T400/dual_hot/`, `.scratch/T384/source.bin`, `.scratch/T400/source.bin`, `~/p150-mxfp4/`, `>= 60 GiB` free on BOTH `~` and `ResourceVol`, and RTX 4060 Ti / `qwen-asr.service` untouched.
   - Keep `T391` 48-task `MXFP4` quality deferred until the operator triggers an overnight run; keep Uniform `BFP4` Hessian-GSQ queued after Phase 15.

---

### Phase 13 — `MXFP4` 262K Context + Max-RAM Tune + Fast Prefill (`1K–2K` Single-Pass, `T > 2048` Chunking, `kMaxChunk=16384` Check)
*Goal: Unlock `262,144` context on `mxfp4-dual` (without breaking `speed2` 262K), reclaim ~10–14 GiB of unused host RAM (`~17.2 → ~20–21 tok/s`), cut `1K–2K` TTFT nearly in half, and speed up `8K–262K` TTFT.*

1. **13A — `262K` Context on `mxfp4-dual` (and `speed2`) — `kMaxChunk=16384` vs `8192` Tradeoff:**
   - Root cause observed at `21:49`: `262K` FP8 KV cache itself is only `0.24 GiB`, **but** in `src/models/deepseek41/ops_kernels.cpp` (`tier_reserve`) + `prefill_plan.hpp` (`kMaxChunk = 16384`), setting `--max-context > 8192` enlarges `prompt_room` from `8192` to `16384` tokens (`~+2.9 GiB` VRAM), dropping `mxfp4-dual` `homes_.main` from `4` → `0` and tripping `build12.py`'s `homes_.main < 2` guard.
   - **Important prefill insight:** On `16K–262K` prompts, keeping **`kMaxChunk = 16384`** cuts NVMe cold-expert sweeps in **HALF** (`2×` faster 16K–262K TTFT than `chunk = 8192`!), and with `homes_.main == 0` (copies-only) the 5090 **still caches ~12–14 dynamic copy slots** for decode!
   - Therefore, **prefer cleanly supporting `0 <= homes_.main <= 8`** (safe copies-only `ext_` with strict zero-conflict exclusion against P150a ranks) so `mxfp4-dual --max-context 262144` keeps full `kMaxChunk = 16384` prefill speed! Verify decode speed vs `primary=4` (only fall back to capping `kMaxChunk = 8192` if `homes_.main == 0` has any decode regression or Basalt invariant issue).
   - Verify `262K` launch & prompt handling cleanly in `p150_service.py` / `p150_native.py` (`--max-context 262144` works on both `mxfp4-dual` and `speed2`).
2. **13B — Max-RAM Tune for `MXFP4` (`72 → ~84–88` RAM homes):**
   - `T412` used only `57.87 GiB` PSS (`20.39 GiB` `MemAvailable` untouched!) at `--diag-tier-ram 72` (`51.13 GiB` RAM tier).
   - Size the maximum safe `MXFP4` RAM home count on this 96 GB host (target `82–88` homes, keeping `>= 10–12 GiB` live `MemAvailable` floor, `0` swap, clean cgroup `MemoryMax` headroom, and zero OOM/pressure events) and widen the `mxfp4-dual` binary's `homes_.ram` guard accordingly.
3. **13C — Fast Prefill Fixes (`1K–2K` Single-Pass + Chunked `T > 2048` P150a Tiling):**
   - **Fix the `1K–2K` double-pass trap (`prefill_plan.hpp` `kShortPrompt=2048` / `kShortChunk=1024`):** Currently `1,025–2,048`-token prompts split into two `1,024`-token chunks, streaming every cold expert from NVMe **twice** (`44.3 s` for `2k` vs `40.1 s` for `8k` on `mxfp4-dual`!). Evaluate running `1,025–2,048` as a single `<= 2048` chunk (or entering the read-ahead path above `1024`) — target cutting 2K TTFT nearly in half on `MXFP4` (and check if it cleanly benefits `IQ1_M` too!).
   - **Chunked `<= 2048`-token P150a prefill (`T > 2048`):** Add internal `<= 2048`-token sub-tiling inside `BhP150Peer`'s prefill path so long `MXFP4` prefill chunks (`T = 2049..16384`) execute P150a experts in `<= 2048`-row tiles instead of bypassing both P150a cards (`~56 GB` less NVMe read per chunk!). Verify bit-exact `BH_VERIFY` weighted reduction parity on BOTH `T <= 2048` and `T > 2048`. *(Phase 4 nuance: enable on `MXFP4`; keep `IQ1_M` `T <= 2048` cutoff unless measured faster than 5090's 8K `~14.3 s`.)*
4. **Verification & Deployment (`reports/p150-phase13.md`):**
   - After requesting & receiving hardware permission: run parity audit (incl. `T > 2048` + `262K` context), matched `T389` speed vs `T412` baseline (`17.24 tok/s`, 2K TTFT `44.30 s`, 8K TTFT `40.12 s`), and deploy updated `mxfp4-dual` into `v1/` with live smoke checks at both `8192` and `262144` context. **Stop & ask before Phase 14 hardware use** (offline Phase 14 bank repacking may proceed immediately after Phase 13 deployment!).

---

### Phase 14 — `MXFP4`-Aligned Hot Bank (`ranks 17–91`, Zero Downloads!)
*Goal: Move the 38 hottest non-GPU `MXFP4` experts (`ranks 17–54`) off 58 GB/s CPU DDR5 onto 2× P150a (`28% → ~45%` P150a decode share; expected `~22–26+ tok/s`, stacking with Phase 13).*

1. **14A — Offline CPU-Only Bank Build (`0` Downloads, Zero GPU/P150a Use):**
   - Check exact maximum `mxfp4-dual` GPU tier slot count (`primary + copies`, currently `16` at 8K/262K; confirm safe upper bound `S_gpu`, e.g. `16` or `17`) and choose the exact disjoint hot range starting immediately above GPU slots (e.g. **`ranks 17–91`** = `75` experts/layer = `3,000` experts total, or `18–92` if `S_gpu = 17`), with **strict zero-conflict enforcement** against BOTH primary AND dynamic GPU copy slots!
   - Build a dedicated `v1/mxfp4_hot/` (`59.72 GB` on `ResourceVol`, keeping `v1/T400/dual_hot/` untouched for `IQ1_M`!):
     - Copy/reuse `ranks 55–91` (`1,480` experts) from existing `T400/dual_hot` (or convert uniformly from local `-01.basalt` — verify exact byte identity on overlap!).
     - Repack `ranks 17–54` (`1,520` experts) directly from local `~/p150-mxfp4/DeepSeek-V4.1-Flash-1214-01.basalt` (proven bit-exact to official FP4 in `T413`) using the verified `BFP4` unified `4×576` quarter quantizer (`0` network downloads!).
   - Update `mxfp4-dual` exclusive placement (`start = 17` instead of `55`, `RAM_ranks = primary:16, 92:...` or `92:...` when `primary <= 16` — ensure RAM holds ranks `primary..16` AND `92..(92+rem-1)`, strictly disjoint from card ranks `17..91` and GPU `ext_` dynamic copies!).
2. **14B — Hardware-Gated Audit, Matched Speed & Deployment (`reports/p150-phase14.md`):**
   - After requesting & receiving hardware permission: run `80/80` GDDR6 boundary checks + `4,800` `NOC_READ` + `BH_VERIFY` parity + `0` GPU/P150a conflict audit, matched `T389` speed vs Phase 13 (`tok/s`, P150a decode share %, refills, warm reads, PSS), and deploy into `v1/` with live `8K` & `262K` smoke checks.

---

### Phase 15 — 2× Solidigm P44 Pro Dual-NVMe Expert Striping (`~5 GB/s → ~10 GB/s`)
*Goal: Double cold-expert NVMe bandwidth using the two existing PCIe 4.0 ×4 Solidigm P44 Pro drives on separate CPU root ports (target `~35–42+ tok/s` stacked with Phases 13–14 on native `MXFP4`).*

1. **15A — Offline NVMe Microbenchmark & Compact Half-Stripe File (`0` GPU/P150a Use):**
   - Benchmark concurrent `O_DIRECT` `pread` throughput on `/dev/nvme0n1p2` (`~`) + `/dev/nvme1n1p1` (`ResourceVol`) simultaneously (confirm real dual-drive scaling toward `~9–11 GB/s`).
   - Verify `ResourceVol` retains `>= 150 GiB` free after creation (well above the `60 GiB` reserve).
   - Create a pinned, SHA-256 verified **odd-expert half-stripe file** on `ResourceVol` (e.g. `~/ResourceVol/p150-serving/v1/mxfp4-stripe/odd-experts.bin`, `~134.5 GiB` holding all 40 layers' `expert_id % 2 == 1` blobs from `-01.basalt`), keeping `~/p150-mxfp4/` completely untouched.
   - Verify 100% bit-exact readback parity of the half-stripe file against `~/p150-mxfp4/DeepSeek-V4.1-Flash-1214-01.basalt`.
2. **15B — Dual-FD Striped Expert Read Path (`BASALT_MXFP4_STRIPE`) & Offline Unit Test:**
   - Implement a clean opt-in dual-NVMe direct-I/O read path in `mxfp4-dual` routing `expert_id % 2 == 0` cold-expert reads to Drive 1 (`-01.basalt` on `~`) and `expert_id % 2 == 1` cold-expert reads to Drive 2 (`odd-experts.bin` on `ResourceVol`), so every single layer's concurrent cold misses split 50/50 across both NVMe drives!
   - Add an offline CPU-only parity test verifying identical expert bytes read via single-FD vs striped dual-FD across all 40 layers.
3. **15C — Hardware-Gated Audit, Matched Speed & Deployment (`reports/p150-phase15.md` + `reports/p150-final.md`):**
   - After requesting & receiving hardware permission: run parity audit, matched `T389` speed vs Phase 14 (report warm `tok/s`, TTFT, per-drive NVMe MB/s, refills, PSS, peak cgroup, 0 drops/faults), deploy cleanly into `scripts/serve_p150.sh` / `v1/`, update `reports/p150-final.md`, and **STOP for Control Tower review**!

---

## 0L. Control Tower Update — Deploy `mxfp4-dual` & `mxfp4-stock` Now (Deferring `T391` 48-Task Quality to Overnight Run)

### Phase 12 Partial Verdict (`reports/p150-phase12.md`, M39, T409–T413 + T412 Speed): **ACCEPTED FOR IMMEDIATE DEPLOYMENT**
- **`T409` / `T410` / `T413` / `T411`:** Official 2-part `jesdga` Native `MXFP4` pack (`475.67 GiB`) acquired & SHA-256 verified in `~/p150-mxfp4/`, independently verified bit-exact (`283.1M` E2M1 codes + `8.85M` E8M0 scales, 0 mismatches), and `mxfp4-dual` parity-verified (`80/80` boundary images, `4,800` `NOC_READ`, `1,310,720+` bit-exact `BH_VERIFY` floats, 0 conflicts).
- **`T412` Matched Speed (`T389`, receipt `3be490ffe6c46ae2ea730ad7670fee5af045b8af697081969f3352cce2ee8230`):**
  - `MXFP4` Stock: **`9.09 tok/s`** | Ready `14.96 s` | refills `177,406.5` | warm reads `2,093.72 GiB` | session `788.15 s`
  - `MXFP4` Dual (2× P150a): **`17.24 tok/s (+89.7%)`** | Ready `37.85 s` | refills `82,939 (−53.2%)` | warm reads `986.06 GiB (−52.9%)` | decode A/B `13.62 / 14.08%` | Final PSS `57.87 GiB` | session **`499.89 s (−36.6%)`** | 0 drops/faults.

### Immediate Operator Directive — Fast Deployment Now, Defer 48-Task Quality (`T391`) to Overnight
The operator explicitly instructs: **keep the ~3-hour 48-task `T391` quality pair open for an overnight run later, and deploy `--mode mxfp4-dual` + `--mode mxfp4-stock` right now** so the operator can try `MXFP4` interactively immediately.

1. **Do NOT run the 48-task `T391` quality pair right now.** Keep the deferred status honest and explicit everywhere (never fabricate or reuse the interrupted quality trace).
2. **Deploy `mxfp4-dual` and `mxfp4-stock` additively into `~/ResourceVol/p150-serving/v1/` & `scripts/serve_p150.sh`:**
   - Update `scripts/p150_native.py` / `scripts/install_p150.py` to pin the accepted `T412` speed receipt (`3be490ffe6c46ae2ea730ad7670fee5af045b8af697081969f3352cce2ee8230`) and explicitly record `quality` as `'deferred'` (pending overnight `T391`), while preserving all strict pins (`PINS`, `RECEIPT`, `AUDIT`, `FIXED`, `SHAPE=(4,16,72)`, `HOME_FS` UUID + inode/size/mtime/ctime stamps on `~/p150-mxfp4/`).
   - Install `mxfp4-dual` and `mxfp4-stock` into `v1/` reusing `~/p150-mxfp4/` and `v1/T400/dual_hot/` (zero extra pack/bank copies on disk).
   - Keep all 5 `IQ1_M` modes (`speed`, `speed2`, `ram`, `ram2`, `ram2-lite`), serial binding (`A=...4050`, `B=...413D`), preserved `.scratch/T384/source.bin` & `.scratch/T400/source.bin`, and RTX 4060 Ti / `qwen-asr.service` completely untouched.
3. **Verify Fast & Hand Off Cleanly:**
   - Run all **7 `--check` preflights** (5 `IQ1_M` + `mxfp4-dual` + `mxfp4-stock`).
   - Run a **short live smoke test** on `mxfp4-dual` and `mxfp4-stock` through `scripts/serve_p150.sh` (HTTP 200 `"19"`, exact A+B serial FDs on `mxfp4-dual`, zero P150a FDs on `mxfp4-stock`, zero drops, clean SIGTERM park, 0 AER/faults).
   - Update `reports/p150-phase12.md` and `reports/p150-final.md` with deployed `mxfp4-dual`/`mxfp4-stock` details, exact operator launch commands, and explicit note that 48-task `T391` quality remains deferred for the overnight run.
   - **STOP immediately after deployment and smoke verification**, leaving both P150a cards cleanly parked and idle so the operator can launch `scripts/serve_p150.sh --mode mxfp4-dual` right away.

---

## 0K. Control Tower Review — Phase 11 ACCEPTED (`ram2-lite` `71.0 tok/s`, `43.6 GiB` PSS, `+234 GiB` Freed!) → Phase 12 Orders (Native `MXFP4` on 2× P150a; Phase 13 Uniform `BFP4` Hessian-GSQ Queued Next)

### Phase 11 Verdict (`reports/p150-phase11.md`, M38, T408): **CLEAN WIN — ACCEPTED**
- **Cleanup:** `ResourceVol` free space rose **`191.32 → 425.25 GiB (+233.94 GiB)`** while preserving both raw FP4 `source.bin` files (`T384`/`T400`), `T050`, `~/p150-iq2/`, and all `v1/` files.
- **`--mode ram2-lite` (`39.50 GiB` budget, 2× P150a):** **`71.01 tok/s (+27.5% vs full-RAM stock)`** at **`43.61 GiB` Final PSS (`−19.96 GiB` vs `speed2`)**, Ready **`36.47 s`**, `80/80` images + `4,800` `NOC_READ` + `1,679,360` bit-exact `BH_VERIFY` floats, all 8 preflights & live dual smoke passed.

---

### Phase 12 — Official Native `MXFP4` Base Pack on 2× P150a (Reusing Existing 3,000-Expert Direct-FP4 Bank)

1. **Step 12A — Screen Upstream `MXFP4` Basalt Packs & Verify `T003` Compatibility (Before Downloading):**
   - Check Hugging Face for verified Native `MXFP4` Basalt packs of `deepseek-ai/DeepSeek-V4.1-Flash-1214`:
     - Primary canonical target: **`jesdga/DeepSeek-V4.1-Flash-1214-Basalt`** (`DeepSeek-V4.1-Flash-1214-01.basalt` `268.96 GiB` + `DeepSeek-V4.1-Flash-1214-02.basalt` `206.71 GiB` = **`475.67 GiB`** total).
     - Also check if any verified Native `MXFP4 + IQ4_NL Engram` Basalt pack exists (`<= 420 GiB`), which would save ~70 GiB disk while keeping identical unrequantized `MXFP4` routed experts.
   - Inspect pinned headers/metadata via HTTP Range and verify our `T003` Basalt codebase natively supports the selected pack (including 2-part `.basalt` loading if `jesdga` is selected, native `MXFP4` type `39` routed experts, dense projections, direct Engram, and DSpark). Verify exact slot bytes, 5090 primary/copy counts, and RAM home counts at `59.50 GiB`, confirming our existing **`T400/dual_hot` (`ranks 55–129`)** remains completely disjoint from 5090 slots (**zero new FP4 bank downloads!**).

2. **Step 12B — Storage Routing & Operator-Authorized `~/p150-iq2/` Retirement (If Needed):**
   - Maintain `>= 60 GiB` free space on BOTH `~` (`/dev/nvme0n1p2`, currently `487 GiB` free) and `ResourceVol` (`425 GiB` free).
   - If a verified `MXFP4 + IQ4_NL` pack `<= 420 GiB` is selected, store it in `~/p150-mxfp4/` without removing `~/p150-iq2/`.
   - Otherwise (for `jesdga`'s `475.67 GiB` two-part Native `MXFP4` pack): **operator authorized retiring `~/p150-iq2/`** (`265.9 GiB`, after standard sole-opener/lock checks, raising `~` to `~753 GiB` free → `~277 GiB` free after download) and storing the verified pack in `~/p150-mxfp4/`. If `~/p150-iq2/` is retired, cleanly remove/retire `iq2`, `iq2-dual`, `iq2-stock` from the launcher/manifests so `--check` never points at a deleted file.
   - **STRICT PRESERVATION:** Keep `.scratch/T384/source.bin` + `.scratch/T400/source.bin` (and their `plan.json`/`ranges.jsonl`/`headers/` for **Phase 13** Hessian-GSQ repacking), `.scratch/T050/`, and all 5 `IQ1_M` modes (`speed`, `speed2`, `ram`, `ram2`, `ram2-lite`) in `~/ResourceVol/p150-serving/v1/` completely intact!
   - Fully SHA-256 verify the downloaded `MXFP4` pack file(s) against pinned upstream LFS digests before serving.

3. **Step 12C — Parity, Matched Speed (`T389`), 48-Task Quality (`T391`) & Launcher Packaging (`reports/p150-phase12.md`):**
   - Build `mxfp4-dual` on the verified `T407` concurrent dual fast-loader + duplicate-first eviction + `T <= 2048` prefill gate + serial binding (`A=...4050`, `B=...413D`), reusing the pinned `T400/dual_hot` 3,000-expert bank (`ranks 55–129`).
   - Verify all 40 home maps (zero GPU/P150a conflicts), `80/80` boundary expert byte checks, `4,800` `NOC_READ`, and `BH_VERIFY` bit-exact weighted reduction parity (decode + prefill `T <= 2048` + `T > 2048` fallback).
   - Run **matched `MXFP4-Stock` (solo 5090, `T041` stock binary) vs `MXFP4-Dual` (2× P150a) at `59.50 GiB`**:
     1. **Frozen `T389` speed workload** (paired forward/reverse): Ready s, Warm tok/s, Short/2k/8k TTFT, refills, warm disk reads, Final PSS, peak cgroup, Card A/B decode exposure %, side-by-side against `IQ1_M` (`speed2` `100.3`) and historical `IQ2` (`iq2-dual` `63.3`).
     2. **Frozen `T391` 48-task sandboxed answer benchmark** on BOTH `MXFP4-Stock` and `MXFP4-Dual` (same prompts, caps, sandbox grader) — establishing the true unrequantized `MXFP4` accuracy ceiling AND checking whether Native `MXFP4` + official-FP4 `BFP4` avoids the cross-pack cap drift seen on `IQ2`!
   - Add **`--mode mxfp4-dual`** and **`--mode mxfp4-stock`** to `scripts/serve_p150.sh` / `p150_service.py` / `~/ResourceVol/p150-serving/v1/` (with all preflights + live smoke checks + clean dual park, 4060 Ti / `qwen-asr.service` untouched).
   - Write **`reports/p150-phase12.md`**, update **`reports/p150-final.md`**, and **STOP for Control Tower review** before Phase 13 (Uniform `BFP4` full-row damped Hessian-GPTQ / GSQ repacking).

---

## 0J. Control Tower Review — Phase 10b ACCEPTED (`44.9 s` Dual Ready!) → Phase 11 Orders (`ram2-lite` + Safe Disk Cleanup; Phase 12 Uniform `BFP4` Hessian-GSQ Queued Next)

### Phase 10b Verdict (`reports/p150-phase10.md`, M37, T407): **BIG WIN — ACCEPTED**
Concurrent dual-card BAR4 writes (`1.86 GB/s` combined, `31.9 s` wall time for `59.72 GB`) cut startup 2.5–2.8× across the board with zero extra disk files and verified byte-exact GDDR6 / `NOC_READ` / `BH_VERIFY` parity:
- `speed2`: **`112.5 → 44.88 s`** (`100.31 tok/s`) | `ram2`: **`111.3 → 42.88 s`** (`92.03 tok/s`) | `iq2-dual`: **`100.9 → 36.07 s`** (`63.25 tok/s`)
- `speed`: **`69.3 → 39.27 s`** (`81.33 tok/s`) | `ram`: **`68.1 → 36.07 s`** (`74.41 tok/s`) | `iq2`: **`58.9 → 36.47 s`** (`47.72 tok/s`)

---

### Phase 11 — Ultra-Low-RAM Dual Mode (`ram2-lite`, ~39.5 GiB Budget) + Operator-Authorized Disk Cleanup (Fast, Zero Downloads)

1. **Operator-Authorized Disk Cleanup on `ResourceVol`:**
   - After standard inode/owner/lock/sole-opener checks, remove ONLY these three explicitly authorized obsolete artifacts:
     - **`.scratch/T373/full/bank.bin`** (`~58 GiB`, obsolete cold `IQ1_M`-requantized bank)
     - **`.scratch/T400/fp4_hot/`** (`~28 GiB`, intermediate half-bank already merged into `T400/dual_hot/` and reflinked into `v1/`)
     - **`.scratch/T366/`** (rejected Engine A `Q6_K` Engram artifact; operator-authorized to delete to reclaim ~150 GiB of unique `Q6_K` Engram extents without affecting `T050` or `v1`)
   - **STRICT PRESERVATION LIST (DO NOT DELETE):**
     - **Keep `.scratch/T384/source.bin` (`27 GB`) and `.scratch/T400/source.bin` (`27 GB`)** plus their `plan.json` / `ranges.jsonl` / `headers/` — Phase 12 will reuse these 3,000 raw official FP4 experts with zero downloads!
     - Keep `.scratch/T050/`, `~/p150-iq2/`, and everything under `~/ResourceVol/p150-serving/v1/` untouched.
   - Report before/after free space on `ResourceVol` after Btrfs reclamation settles.

2. **Build, Benchmark & Deploy `--mode ram2-lite` (`IQ1_M` + 2× P150a at `39.50 GiB` Resident Budget):**
   - Purpose: leave **~45 GiB free** on the 96 GB desktop (~`43.5–44 GiB` actual PSS, **~20 GiB less RAM than `speed2`**) while still keeping ~246/384 experts in fast memory (more than full-RAM stock's 243/384!).
   - Build the `ram2-lite` dual binary on the exact `T407` concurrent dual fast-loader + duplicate-first eviction + `T <= 2048` prefill gate + serial binding (`A=...4050`, `B=...413D`), updating only the startup geometry / RAM home-count guard for `39.50 GiB`.
   - Verify all 40 home maps (zero GPU/P150a conflicts) and `BH_VERIFY` reduction parity on sampled layers (or reuse verified peer/reduce path with short live parity check).
   - Run the frozen `T389` 17-request workload on `ram2-lite` (1 forward + 1 reverse start, or 1 clean start if tightly bounded — no 48-task rerun needed): report **Ready s**, **Warm tok/s**, **Short/2k/8k TTFT**, **refills**, **warm disk reads**, **Final PSS GiB**, **peak cgroup GiB**, and **Card A/B decode exposure %** side-by-side against `speed2`, `ram2`, and stock `IQ1_M`.
   - **Deploy additively into `~/ResourceVol/p150-serving/v1/` & `scripts/serve_p150.sh`:**
     - Set `ram2-lite` launch admission to **`≥ 48 GiB` `MemAvailable`** (so it starts comfortably even when 35–40 GiB of desktop RAM is already in use!), and size its cgroup `MemoryMax` safely above its measured peak cgroup (incl. transient page cache, e.g., `64G–68G`, `MemorySwapMax=0`).
     - Keep all 7 existing modes, pins, packs, banks, and 4060 Ti / `qwen-asr.service` completely untouched.
     - Run all 8 `--check` preflights + live `ram2-lite` smoke test (HTTP 200 `"19"`, exact A+B serial FDs, zero drops, clean SIGTERM dual park, 0 AER/faults).
   - Write **`reports/p150-phase11.md`**, update **`reports/p150-final.md`**, and **STOP for Control Tower review** before Phase 12.

*(Queued Next — Do NOT start yet until Phase 11 review: **Phase 12** = Uniform `BFP4` full-row damped Hessian-GPTQ / GSQ repacking of the preserved 3,000 official FP4 experts from `T384`/`T400` `source.bin`, zero kernel change, gated on held-out activation SSE before full-bank build.)*

---

## 0I. Control Tower Review — Phase 10 ACCEPTED → Phase 10b Orders (Concurrent A+B BAR4 Check + Deploy Fast Loader)

### Phase 10 Verdict (`reports/p150-phase10.md`, M36, T404–T406): **EXCELLENT WORK — ACCEPTED**
- **10B (DSpark / Speculative Windows):** Cleanly closed — Basalt's default adaptive `DraftPolicy` (`kMaxT=8`, `suffix-draft 3`) already beat both `--suffix-draft 4` and forced full-6 windows. Keep default untouched.
- **10A (Pipelined Fast Loader):** Real, verified startup win with zero extra disk files (`speed`: **`70.0 → 37.4 s`**, `speed2`: **`112.7 → 67.7 s`**, `ram2`: **`110.5 → 67.7 s`**, `iq2-dual`: **`100.0 → 66.0 s`**), proven byte-exact (`80/80` experts across all 40 layers, `4,800` `NOC_READ` checks, `1,689,600` bit-exact `BH_VERIFY` output floats).
- **Gate adjustment (Control Tower + Operator Authorized):** Because `T406` proved that even the identical unchanged Phase 9 binary matches `0/6` greedy token streams against itself (due to wall-clock adaptive `DraftPolicy` and dynamic GPU copy timing), **waive the greedy token-stream equality gate for loader deployment**. The deployment correctness gate is strictly **deterministic weight & reduction equivalence**: byte-exact GDDR6 images vs legacy `write_quarters`/`write_expert_slot` + independent KMD `NOC_READ` checks + bit-exact `BH_VERIFY` weighted reduction parity + clean park / 0 AER / 0 faults.

---

### Phase 10b — Concurrent Dual-Card BAR4 Check & Deploy Fast Loader (1–2 Quick Tasks)

1. **Quick Concurrent A+B BAR4 Write Check (`0.97 GB/s/card` vs `3.03 GB/s` USB4 uplink):**
   - `T404` showed a single card's BAR4 WC write saturates at `0.9705 GB/s`, while `loader10.inc` serialized Card A then Card B (`63.7 s` total writing).
   - Run one bounded check testing **2 concurrent BAR4 writers (one writer thread for Card A, one for Card B)** on a small multi-stripe slice (or full dual load if clean) with independent `NOC_READ` word checks, AER=0, and journal fault checks:
     - **If concurrent A+B BAR4 writes clearly beat serialized `67.7 s` (e.g., `<= 52 s` Ready on `speed2`) with 0 AER / 0 faults and exact `NOC_READ` + `BH_VERIFY` parity:** use the concurrent dual-writer loader for the 3 dual modes (`speed2`, `ram2`, `iq2-dual`) and the `T404` fast loader for the 3 single modes (`speed`, `ram`, `iq2`).
     - **If concurrent A+B BAR4 shows USB4 contention, negligible gain (<5 s), or any instability/fault:** do **not** force it — ship the already-verified `T404` serialized-writer fast loader (`37.4 s` single / `67.7 s` dual) cleanly!
2. **Deploy Winning Fast Loader to `~/ResourceVol/p150-serving/v1/` (All 6 Peer Modes):**
   - Atomically upgrade the 6 peer binaries (`speed`, `ram`, `iq2`, `speed2`, `ram2`, `iq2-dual`) via `scripts/install_p150.py` (keeping `iq2-stock`, banks, packs, serial binding, reboot-safe guards, and 4060 Ti/ASR untouched).
   - Run all 7 `--check` preflights + fast live smoke checks through `scripts/serve_p150.sh` (verify Ready time improvement, HTTP 200 `19`, exact device FDs via serial binding, zero drops, clean SIGTERM park, 0 AER/faults).
   - Update **`reports/p150-phase10.md`** (add Phase 10b section) and **`reports/p150-final.md`** with the new deployed Ready times and pinned ELF hashes, then **stop for Control Tower review**.

---

## 0H. Control Tower Review — Phase 9 ACCEPTED (`100.31 tok/s`!) → Phase 10 Orders (Fast Startup #1 + Speculative Window Tuning #2; Stop at `IQ2`, Fast Validation)

### Phase 9 Verdict (`reports/p150-phase9.md`, M33–M35, T398–T403): **HUGE WIN — ACCEPTED**
Serial-based binding (`A = ...4050`, `B = ...413D`) survived the swapped nodes cleanly, Card B passed post-rescan qualification with 0 faults, and 2× P150a (even/odd layer split, 3,000 Direct-FP4 experts) delivered:
- **`speed2` (`IQ1_M` 59.5G):** **`100.31 tok/s (+80.2% vs stock)`**, refills **`−83%`**, warm reads **`−87%`**, short/2k TTFT **`0.62 / 7.35 s`**.
- **`ram2` (`IQ1_M` 53.5G):** **`92.03 tok/s (+65.3% vs stock)`** with **`−5.85 GiB` PSS**.
- **`iq2-dual` (`IQ2` 59.5G):** **`63.25 tok/s (+90.7% vs stock)`** (faster than stock `IQ1_M`!).

### Scope Guard (Explicit Operator Instruction)
- **Focus ONLY on #1 (Startup Speedup) and #2 (Speculative Decoding / DSpark Window Tuning).**
- **Stop at `IQ2`** — do **NOT** download `IQ3_S`, `MXFP4`, or any new model/FP4 weights.
- **Keep validation short & fast:** Both #1 and #2 are mathematically **output-preserving** (identical GDDR6 weights and exact greedy speculative verification). Do **NOT** re-run the long 48-task answer suite — verify exact GDDR6 / reduction parity + exact greedy token-stream match on a short prompt set, plus matched startup + warm decode speed on `speed2`, `ram2`, `iq2-dual` (and `speed`).

---

### Phase 10A — Cut Bank Startup Time (#1: Target Dual `112 s → ~35–55 s`, Single `69 s → ~30–40 s`)
Right now `speed2` spends ~85 s loading two 29.86 GB banks (`112 s` total Ready), because `bh_peer.cpp` reads one expert at a time, slices `4 × 576` quarters on one CPU thread (`quarter.hpp`), issues hundreds of thousands of small per-tile `write_dram()` BAR4 calls (`bh_gsq_device.cpp`), and loads Card A then Card B sequentially.
1. **Profile First (1 quick measurement on existing `bank.bin`):**
   - Break down the `~42 s/card` load time into: (a) NVMe `read()`, (b) CPU `write_quarters` / `slice_strip_k_range`, and (c) `write_expert_slot` / `write_dram` BAR4 transfer (and measure raw BAR4 WC sustained GB/s with large contiguous writes vs tiny per-tile writes, plus `memcpy` vs AVX2/512 non-temporal stores if beneficial).
2. **Implement Zero-Extra-Disk Fast Loader (Bit-Exact Same GDDR6 Bytes):**
   - **Do NOT duplicate 60 GB of bank files on disk** if in-RAM layer-batched loading hits wire speed!
   - Instead: pipeline **async NVMe read → multi-threaded CPU quartering & per-channel assembly (1 layer = 75 experts = ~1.49 GB into 8 contiguous per-channel buffers of ~186 MB each) → 8 large contiguous BAR4 `write_dram` transfers per layer** (eliminating hundreds of thousands of small per-tile `write_dram` / TLB calls!).
   - Also check whether overlapping Card A & Card B CPU prep (while serializing or interleaving BAR4 writes cleanly on the shared USB4 uplink without contention) trims dual load time even further.
   - **Strict correctness gate:** Verify **bit-for-bit identical GDDR6 bytes** against the legacy `write_quarters` / `write_expert_slot` path (on sampled experts across all 8 channels via `NOC_READ` or CPU buffer digest comparison) + `BH_VERIFY` parity check.

---

### Phase 10B — Speculative Decoding / DSpark Window Optimization (#2: `kMaxWindow = 8` + `DraftPolicy`)
Code audit of `.scratch/T003/basalt/src/models/deepseek41/` shows:
- DeepSeek-V4.1's neural DSpark drafter has `kDsparkBlock = 5` (5 neural drafts → 6-token verify window per pass).
- **Meanwhile**, Basalt's DeepSeek-V4.1 decode engine ALREADY supports **`kMaxWindow = kMaxT = 8`**, `--spec 8`, `--suffix-draft` (prompt/code lookup up to 7 drafts = 8-token verify window), and `DraftPolicy` (`basalt/spec/draft_policy.hpp`, which dynamically prunes window size using estimated per-row costs!).
1. **Instrument & Audit Current Speculative Rounds (Fast Offline/1-Run Check on `speed2` & `iq2-dual`):**
   - Log actual verify-window histogram (`T = 1..8`), DSpark full-block (`5/5`) acceptance rate, how often `DraftPolicy` shrinks the window below `6`, and how often `SuffixDrafter` fires on the `T389` coding workload.
2. **Test Clean, Lossless Speculative Gains (Only Ship What Measurably Wins):**
   - **Option A — `--spec 8` + `--suffix-draft` tuning:** Test raising `--spec` from default `6` → `8` (and tuning `--suffix-draft` / `DraftPolicy` cost model so it knows 2× P150a makes wider windows cheaper than CPU/SSD!). Check `BhP150Peer`'s `T = 7..8` handling (`wide6.py` prefill fallback vs native decode overhead) so `T=7..8` verify windows are fast on P150a too.
   - **Option B — `DraftPolicy` window-cost calibration:** If `DraftPolicy` is conservatively truncating DSpark windows (e.g., picking `T=3..5` instead of `6` because of stock spill-cost heuristics), test letting full DSpark windows run on `speed2`/`iq2-dual`.
   - **Option C (Only if 5/5 full-block acceptance is high, e.g. `>= 35%`, AND clean to wire without breaking CUDA graphs):** Evaluate whether a fast 2-step chained DSpark draft (producing up to 7 drafts → `T=8` verify window) beats single-pass `T=6` net of extra draft latency. **Stop rule:** If chaining DSpark requires fragile CUDA-graph surgery or does not cleanly beat single-pass + `--spec 8`, skip Option C immediately.
3. **Strict Correctness Gate:** Verify **exact greedy token-stream identity** (`temperature=0`) against Phase 9 on sampled coding/math prompts (speculative decoding must not alter outputs!).

---

### Phase 10C — Fast Matched Verification & Launcher Update (`reports/p150-phase10.md` + `reports/p150-final.md`)
- Run a **short matched check** (Phase 9 vs Phase 10 on `speed2`, `ram2`, `iq2-dual`, plus `speed`): report **Ready s (startup)**, **Warm tok/s**, **Short/2k/8k TTFT**, **mean accepted tokens/round**, and **exact greedy token match**.
- Update `~/ResourceVol/p150-serving/v1/` binaries & `scripts/serve_p150.sh` / `p150_service.py` ONLY for improvements that clearly win with zero regressions (keeping serial binding, reboot-safe guards, clean single/dual park, and 4060 Ti/ASR untouched).
- Write **`reports/p150-phase10.md`**, update **`reports/p150-final.md`**, and **stop for Control Tower review**.

---

## 0G. Control Tower Review — Phase 8b ACCEPTED → Phase 9 Orders (Serial-Based Robust Device Binding + Post-Rescan Card 1 Re-Qualification → 2× P150a)

### Phase 8b Verdict (`reports/p150-final.md`, M32, T397): **ACCEPTED**
Reboot-safe fault filtering, Btrfs filesystem-UUID payload pinning, mode-aware RAM floors, persistent `--api-key-file`, `--port`, and `--mode iq2-stock` are all cleanly verified.

### Hardware Event (2026-12-27 09:48:37): Operator Ran PCIe Rescan
- Both P150a cards cleanly reset and re-enumerated (`tt_heartbeat` restarted from `0`, `tt_aiclk=800`, `16.0 GT/s ×4`, `DMA-FQ`, `0` AER, `0` new kernel/IOMMU faults — `p150_service.journal()` passes cleanly!).
- **Node swap observed:** Because PCIe rescan scans bus `19:00.0` before `49:00.0`:
  - `/dev/tenstorrent/0` is now **`19:00.0`** (`tt_serial=000004033192413D`, formerly Card 1).
  - `/dev/tenstorrent/1` is now **`49:00.0`** (`tt_serial=0000040331924050`, formerly Card 0).
- **Operator directive:** *"make device thing more robust then continue."*

---

### Phase 9A — Serial-Based Device Selection (Do First — Makes 1-Card & 2-Card Immune to Node Swaps)
Never hardcode `/dev/tenstorrent/0` or assume fixed node numbering across reboots/rescans/replugs:
1. **Update `BhP150Peer` (`probes/bh_p150/bh_peer.cpp` / `BlackholeDevice` open path):**
   - Support selecting physical card(s) by **hardware serial** via env var (e.g. `BASALT_BH_SERIALS="0000040331924050"` for 1-card, or `"0000040331924050,000004033192413D"` for 2-card) — scanning `/sys/class/tenstorrent/tenstorrent!*/tt_serial`, verifying char `major:minor` against `/dev/tenstorrent/<idx>`, and opening the exact matching node(s).
   - Fail closed if any requested serial is missing, duplicated, or not a `p150a` — **never** fall back to opening an unrequested card.
2. **Update `scripts/p150_service.py` & deployed `~/ResourceVol/p150-serving/v1/` binaries:**
   - Resolve the qualified serial `0000040331924050` dynamically to whichever `/dev/tenstorrent/<idx>` it currently sits on (`tenstorrent!1` right now!), verify its `sysfs`/AER/IOMMU/link/idle state, verify `/proc/<pid>/fd` holds ONLY the resolved node(s), and pass `BASALT_BH_SERIALS` to Basalt.
   - Verify `scripts/serve_p150.sh --mode speed --check` and a quick live smoke run pass **right now** with `...4050` on `/dev/tenstorrent/1` (while `...413D` on `/dev/tenstorrent/0` stays untouched!).

---

### Phase 9B — Bounded 1-Shot Re-Qualification of Freshly Reset `19:00.0` (`000004033192413D`)
Because `000004033192413D` just got a clean hardware reset (`tt_heartbeat` restarted from `0`, previously stuck >920k before `T374`), run **ONE bounded, safe qualification task** targeting serial `000004033192413D` explicitly (keeping IOMMU on, AER/journal/thermal/heartbeat guards active, 4060 Ti/ASR untouched):
1. **Solo real-weight `peer_test` on `000004033192413D` (DMA mode):**
   - Load real `BFP4` weights (e.g., subset of `.scratch/T384/fp4_hot/bank.bin`), run 128 decode calls + 20 `T=512` prefill calls, check CPU-proxy `rel_L2 < 2%`, `0` `IO_PAGE_FAULT`, `0` AER, clean park.
2. **If solo passes → Dual-card `peer_test` (`0000040331924050` + `000004033192413D` in one process):**
   - Verify both cards load cleanly, run alternating-layer decode + prefill (1 card active per layer — zero shared-USB4 contention), `rel_L2 < 2%`, `0` faults, clean dual park!
3. **Strict Stop Rule:**
   - **If `000004033192413D` fails** (any `IO_PAGE_FAULT`, all-zeros, `merge mismatch`, or AER/hang): **immediately re-quarantine `000004033192413D`**, do NOT loop, write **`reports/p150-phase9.md`** confirming Phase 9A serial-robust 1-card serving works on `/dev/tenstorrent/1`, and **STOP for Control Tower review**.

---

### Phase 9C — ONLY IF Phase 9B Passes: 2× P150a Dual-Card Scaling (60 GiB = 3,000 Direct-FP4 Hot Experts!)
If both cards pass Phase 9B cleanly, proceed directly to unlock **2× P150a (3,000 Direct-FP4 experts = 75 exclusive experts on EVERY layer!)**:
1. **Optimal USB4 Dual-Card Layer Split (Zero Same-Layer Bus Contention):**
   - **Card A (`0000040331924050`):** owns all **20 EVEN layers (`L0, 2, 4, ..., 38`)** — **75 experts/layer = 1,500 experts (29.86 GB)**.
   - **Card B (`000004033192413D`):** owns all **20 ODD layers (`L1, 3, 5, ..., 39`)** — **75 experts/layer = 1,500 experts (29.86 GB)**.
   - Because every layer hits **exactly ONE card**, USB4 keeps solo RTT (`11.5 µs` / `43.4 µs`) with zero concurrent dual-card link contention, while doubling resident capacity on every layer from `37.5 → 75`!
2. **Extend Direct-FP4 Hot Bank from 1,500 → 3,000 Experts (`ranks 55–129` across all 40 layers):**
   - Reuse the already-verified `1,500` experts (`ranks 55–92/91`) from `.scratch/T384/fp4_hot/`.
   - Fetch **only the next 1,500 official FP4 experts (`ranks 93–129` even / `92–129` odd)** via bounded HTTP Range requests (~27.5 GB, reusing `T384` pinned index/checks; keep `>= 60 GiB` free on `ResourceVol`; retire unneeded `.scratch/T373/full/bank.bin` or `.scratch/T384/source.bin` first if needed for plenty of headroom!).
   - Pack into two verified per-card banks (or one indexed 3,000-expert bank = 59.72 GB) covering `ranks 55–129` exclusively across all 40 layers.
3. **Wire 2-Card Exclusive Hot Routing & Parity Check (`BH_VERIFY`):**
   - Verify all 40 layers (`even → ...4050`, `odd → ...413D`), bit-exact weighted reduction parity across sampled even & odd layers (decode + prefill `T <= 2048` + `T > 2048` fallback), and confirm SSD file-only homes drop to **`66/layer` on `IQ1_M`** and **`137/layer` on `IQ2`**.
4. **Matched Live Benchmark (`reports/p150-phase9.md`):**
   - Compare **1× P150a Hot** vs **2× P150a Hot** on the frozen `T389` speed workload for **both `IQ1_M` (59.5 GiB & 53.5 GiB)** and **`IQ2` (59.5 GiB)** — reporting decode tok/s, TTFT, refills, disk reads, PSS, startup time, and Card A/B decode exposure %.
   - Run the frozen **48-task sandboxed answer benchmark (`T391`)** on `IQ1_M` 2× P150a Hot (to see if ~26–30% Direct-FP4 coverage beats `25/48`!).
   - Update `scripts/serve_p150.sh` / `p150_service.py` to support dual-card modes (e.g., `--mode speed2`, `--mode ram2`, `--mode iq2-dual`, alongside 1-card modes) and verify clean dual-card SIGTERM park.
   - Write **`reports/p150-phase9.md`**, update **`reports/p150-final.md`**, and **stop for Control Tower review**.

---

## 0F. Control Tower Review — Phase 7 & 8 ACCEPTED → Phase 8b Daily-Launcher Polish

### Phase 7 & 8 Verdict (`reports/p150-phase7.md`, `reports/p150-final.md`, M28–M31, T392–T396): **ACCEPTED**
Excellent, honest engineering across all 4 tracks:
- **`--mode speed` (`IQ1_M` + Card 0 `fp4_hot` + dup-first, `59.5 GiB`):** **`81.33 tok/s (+46.1%)`**, `25/48` sandboxed passes (vs `20/48` stock) — clear daily winner.
- **`--mode ram` (`53.5 GiB`):** **`72.48 tok/s (+30.2% vs stock)`**, **`−5.86 GiB` PSS** (`57.70 GiB`).
- **`--mode iq2` (`void-mckenzie UD-IQ2_XXS`, `2.31 bpw` + Card 0 `fp4_hot`):** **`33.17 → 48.17 tok/s (+45.2%)`**. Note from Control Tower raw-output audit of `T395q`: `IQ2 E` showed zero garbling/looping — 5 of its 9 losses vs `IQ2 stock` (`30/48`) were coherent verbose chat-mode analysis hitting the `2,048–2,560` cap before emitting code, plus `D07` getting the exact right answer while printing `FINAL:` twice (only 3 true completed-answer losses vs 2 wins). So `--mode iq2` is genuinely usable for interactive sessions with normal token budgets, while `IQ2 stock` remains useful as a non-P150a reference.
- **Safety & packaging:** Independent `~/ResourceVol/p150-serving/v1/` deployment, SHA-256 pins, cgroup memory guard, clean SIGINT/SIGTERM Card 0 park, Card 1 (`19:00.0`) quarantined, 4060 Ti / `qwen-asr.service` untouched.

---

### Phase 8b — Polish Daily Launcher (`scripts/serve_p150.sh` + `scripts/p150_service.py`) (1–2 Quick Tasks, NO Heavy Benchmarks)

Audit of `scripts/p150_service.py` identified four real daily-use rough edges. Fix these cleanly without weakening real hardware safety or re-copying large model files:

1. **Make Preflight Survive Reboots Safely (`p150_service.py` `journal()` & `health()`):**
   - **Problem:** Lines 27–30 hardcode one exact `boot_id` (`da683e86-...`) and one exact `journalctl -b -k` SHA-256 hash, so any reboot (or any benign `tenstorrent`/`pcieport` log line) permanently blocks launch.
   - **Fix:**
     - Replace the hardcoded `boot_id` + full-journal hash with a **fault-only kernel check** (`AER:|NVRM: Xid|IOMMU.*fault|IO_PAGE_FAULT|AMD-Vi: Event|oom-kill|DMAR:.*fault|thunderbolt.*disconnect`):
       - On the **current boot (`da683e86-79ba-4b3e-8042-77ab483460b4`)**, scan `--since @1798249990` and require **zero** matching fault lines (ignoring benign non-fault info lines).
       - On **any new boot**, scan the entire current boot (`journalctl -b -k`) and require **zero** matching fault lines.
     - Keep live Card 0 identity/health verification on every launch: verify `/dev/tenstorrent/0` resolves to serial `0000040331924050` (`p150a`), firmware `19.17.1.0`, `iommu_group/type` in `('DMA', 'DMA-FQ')` (do **not** hardcode numeric group `26` or fixed BDF if a reboot renumbers PCIe/IOMMU groups — resolve the sysfs device behind `tenstorrent!0` and verify its serial, link width/speed, AER `TOTAL_* == 0`, temp `< 80 °C`, `tt_therm_trip_count == 0`, and `tt_aiclk == 800` idle). If serial `0000040331924050` moved to `/dev/tenstorrent/1` after a reboot, fail cleanly with an explicit message telling the operator to check USB4 port order (never silently open Card 1!).
     - **4060 Ti / `qwen-asr.service`:** Keep 4060 Ti strictly untouched (`CUDA_VISIBLE_DEVICES=<5090 UUID>`), but do **not** hard-fail launch if the operator intentionally stopped `qwen-asr.service` themselves — print ASR status (`active`/`inactive`) as informational only.

2. **Fix `--mode ram` Free-RAM Preflight Floor (`p150_service.py` line 40):**
   - **Problem:** `pre=True` requires `>74 GiB` available RAM even for `--mode ram` (`53.50 GiB` budget / `57.7 GiB` PSS), blocking `--mode ram` precisely when desktop apps are using 20–30 GiB.
   - **Fix:** Make preflight RAM headroom mode-aware: e.g. **`>= 62 GiB` available** for `--mode ram` (with cgroup `MemoryMax=76G`), and **`>= 70 GiB` available** for `speed`/`iq2`/`iq2-stock` (`MemoryMax=82G`). Keep `MemorySwapMax=0` and `>= 60 GiB` disk floor.

3. **Daily-Driver Ergonomics (`serve_p150.sh` / `p150_service.py`):**
   - **Optional persistent API key file (`--api-key-file <path>`):** Default stays an auto-generated ephemeral `0600` session key (deleted on exit). If `--api-key-file <path>` is passed, verify it is an existing regular user-owned `0600` non-empty file (never delete a user-supplied key file on exit!), so daily OpenAI clients (Open WebUI, IDE plugins, scripts) don't need a new bearer token on every restart.
   - **Optional `--port <port>`** (default `18942`, still bound strictly to `127.0.0.1`).
   - **Add `--mode iq2-stock`** (optional solo-5090 mode using the pinned stock `T041` binary + `~/p150-iq2/` pack, zero P150a access, skips P150a idle/park checks & 44 s bank load) so the user has one-command access to all 4 modes: `speed` (`81.3 tok/s`), `ram` (`72.5 tok/s`, `-5.9 GiB`), `iq2` (`48.2 tok/s`), and `iq2-stock` (`33.2 tok/s`, `30/48` baseline). Pin the stock `T041` binary cleanly into `~/ResourceVol/p150-serving/v1/` (or a versioned manifest update without re-copying the huge `.basalt`/`.bin` payloads!).

4. **Verification & Handoff (Fast — No Long Benchmarks):**
   - Run `--check` across all 4 modes (`speed`, `ram`, `iq2`, `iq2-stock`), plus a quick unit/mock test verifying the new `journal()` logic accepts a clean new boot and rejects simulated `AER`/`Xid`/`IO_PAGE_FAULT`/`oom-kill` lines.
   - Run a brief live smoke test (1 authenticated request + clean SIGTERM shutdown + confirmed Card 0 park) for `--mode speed` (with custom `--api-key-file` verified preserved on exit) and `--mode iq2-stock` (verified `/dev/tenstorrent/*` never opened).
   - Update `reports/p150-final.md` with the polished flags, mode table, and reboot-safe behavior. **Keep Card 1 (`19:00.0`) quarantined.** Stop cleanly when done.

---

## 0E. Control Tower Review — Phase 6 ACCEPTED (`81.33 tok/s`, `+46.1%`, `25/48`!) → Phase 7 (`IQ2`) & Phase 8 (Packaging) Orders

### Phase 6 Verdict (`reports/p150-phase6.md`, M23–M27, T384–T391): **STRICT DOMINATOR — ACCEPTED**
Putting the **1,500 hottest non-GPU experts (`ranks 55–92/91`) quantized directly from official DeepSeek-V4.1-Flash-1214 FP4 → `BFP4` (`gsq_opt=true`)** on Card 0 (`E`, with `BASALT_BH_DUP=1`) beat both Stock (`A`) and Phase 5 Cold (`B`) on every core metric:
- **Warm decode:** **`55.68 → 81.33 tok/s (+46.1%)`** (peak `83.01 tok/s`, `+6.4%` faster than Cold `B`), even beating Stock end-to-end on a cold 17-request session (`181.1 s` vs `186.3 s`).
- **TTFT & I/O:** Short TTFT **`−43.5%`** (`0.898 s`), 2k TTFT **`−38.4%`** (`11.02 s`), expert refills **`−61.8%`** (`8,894` vs `23,309`), warm disk reads **`−65.9%`**.
- **Sandboxed real answer quality (`T391`, 48 tasks):** Stock `A` `20/48` (`41.7%`) → Cold `B` `22/48` (`45.8%`) → **Direct-FP4 Hot `E` `25/48` (`52.1%`, Python `11/20` vs `7/20`, `8` wins vs `3` losses vs Stock, zero regressions)**. Card 0 served **`14.8–16.1%`** of all decode assignments at 4.5-bit near-FP4 precision.
- **Card 1 (`19:00.0`) remains quarantined for now** (operator decision: revisit Card 1 later). Keep ASR on 4060 Ti untouched.

---

### Phase 7 — Operator-Authorized Cleanup, `E` RAM-Relief Point, and Bigger `IQ2` Base Quant

1. **Disk Cleanup & Storage Routing (Operator-Authorized):**
   - **Delete `.scratch/T042/DeepSeek-V4.1-Flash-1214-STQ-1.750bpw-v2.basalt`** (`280 GB`, obsolete 1.75 bpw STQ pack). Note: `.scratch/T366/artifact/ISTA-1214-IQ1_M-Engram-Q6_K.basalt` reflinks `T042`'s Q6_K Engram, so deleting `T042` frees ~119 GiB without harming `T366`.
   - Also delete unneeded intermediates if extra headroom is needed: `.scratch/T384/source.bin` (`28 GB`, raw FP4 staging — keep verified `.scratch/T384/fp4_hot/{ids.bin,bank.bin}`!) and `.scratch/T373/full/bank.bin` (`60 GB`, superseded by `fp4_hot`). **Keep `.scratch/T050/DeepSeek-V4.1-Flash-1214-GSQ-RCO-IQ1_M.basalt` and `.scratch/T384/fp4_hot/` intact.**
   - Check `df -h ~/ResourceVol ~`. Always preserve `>= 60 GiB` free on `~/ResourceVol`. **If `~/ResourceVol` does not have enough headroom for the `IQ2` pack, operator authorized storing the `IQ2` pack on the separate `~` volume** (e.g., `~/p150-iq2/`, checking its free space first!).
2. **Quick `E` RAM-Relief Measurement (1 short run on `IQ1_M`):**
   - Run `E` (`fp4_hot` + `BASALT_BH_DUP=1`) at **`53.50 GiB`** on the `T389` speed workload so we have exact `speed` (`59.5 GiB` = `81.33 tok/s`) vs `ram` (`53.5 GiB`, target `~74–76 tok/s` with `−5.8 GiB` PSS) numbers for `E`.
3. **Select, Verify & Download One Basalt-Compatible `IQ2` (`~2.1–2.5 bpw`) Base Pack:**
   - Inspect upstream DeepSeek-V4.1-Flash-1214 Basalt `IQ2` packs — prioritize **`dbirks/DeepSeek-V4.1-Flash-1214-GSQ-RCO-IQ2_XXS-Basalt`** (ISTA GSQ-RCO `IQ2_XXS`, direct big brother to `T050`) and **`void-mckenzie/DeepSeek-V4.1-Flash-1214-UD-IQ2_XXS-IQ4NL-Basalt`** (plus check `jesdga` / `mixture88` / `jamessmhong` Basalt repos).
   - Pick ONE verified pack that is **natively compatible with our T003 Basalt binary**, uses direct-PLE Engram (`IQ4_NL` preferred to save disk), and fits available storage with `>= 60 GiB` reserve. Verify file SHA-256 and header/layout metadata before serving.
4. **Reuse `.scratch/T384/fp4_hot/` on the `IQ2` Pack & Run Matched Benchmark (`reports/p150-phase7.md`):**
   - **Reuse `.scratch/T384/fp4_hot/{ids.bin,bank.bin}` directly** (zero new FP4 download!) — verify `BH_VERIFY` reduction parity and exact GPU/RAM/Card-0/File placement on the `IQ2` pack (confirm `ranks 55–92/91` remain disjoint from GPU primary/copy slots and RAM shifts cleanly!).
   - Compare **2 matched arms at `59.50 GiB`**:
     - **`IQ2-Stock`:** Stock solo 5090 on the `IQ2` pack.
     - **`IQ2-E`:** `IQ2` pack + Card 0 (`fp4_hot`) + `BASALT_BH_DUP=1` + `T <= 2048` prefill gate.
   - Measure **BOTH**:
     1. Matched `T389` warm decode tok/s, short/2k/8k TTFT, refills, disk reads, PSS, and Card 0 exposure % (`IQ2-Stock` vs `IQ2-E`, plus side-by-side table against `IQ1_M-Stock` `55.68` and `IQ1_M-E` `81.33`).
     2. **The exact same frozen 48-task sandboxed answer benchmark (`T391`)** on `IQ2-Stock` and `IQ2-E` so we get an apples-to-apples quality table across all 5 configs (`IQ1_M` A/B/E vs `IQ2` Stock/E)!
   - Write **`reports/p150-phase7.md`**.

---

### Phase 8 — Daily-Driver Packaging (`scripts/serve_p150.sh` + `reports/p150-final.md`)
Immediately after Phase 7 (no pause needed unless Phase 7 hits a storage/compatibility blocker), package the verified working setup into a clean, permanent operator script **`scripts/serve_p150.sh`** (plus copy/pin the winning binary and bank paths cleanly so they aren't fragile):
- Modes:
  - `--mode speed` (`IQ1_M` + Card 0 `fp4_hot` + dup-first at `59.5 GiB` → ~81 tok/s)
  - `--mode ram` (`IQ1_M` + Card 0 `fp4_hot` + dup-first at `53.5 GiB` → −5.8 GiB RAM)
  - `--mode iq2` (`IQ2` + Card 0 `fp4_hot` + dup-first, if Phase 7 succeeds)
- Include safe startup precheck (Card 0 idle, ASR/4060 Ti untouched, Card 1 never opened) and clean Card 0 park on `SIGINT`/`SIGTERM`.
- Verify a quick smoke start/request/clean-shutdown of `scripts/serve_p150.sh`, write **`reports/p150-final.md`** summarizing all modes and measured trade-offs, and stop for final Control Tower review.

---

## 0D. Control Tower Review — Phase 5 ACCEPTED (`77.21 tok/s`, `+34.7%`!) → Phase 6 Orders

### Phase 5 Verdict (`reports/p150-phase5.md`, T381–T383): **MASSIVE WIN — ACCEPTED**
One single P150a over USB4 (Card 0 `49:00.0`, 1,500 `BFP4` experts spread 38/37 across all 40 layers) + dynamic duplicate-first RAM eviction just **beat the historical 5090 + 4060 Ti CUDA peer (`76.67 tok/s`)** while leaving the 4060 Ti + ASR untouched:
- **59.5 GiB (`B`):** **`57.32 → 77.21 tok/s (+34.7%)`** (peak `78.26 tok/s`), short TTFT **`1.67 → 0.89 s (−46.8%)`**, 2k TTFT **`18.27 → 11.90 s (−34.9%)`**, 8k TTFT `14.75 vs 14.46 s`, expert refills **`−56.6%`**, warm reads **`−61.1%`**.
- **53.5 GiB (`C`):** **`70.42 tok/s (+22.9% vs full-RAM stock)`** while freeing **`5.80 GiB` final PSS**!
- **Parity & stability:** `1,873,920/1,873,920` floats bit-exact, zero-weight routing bug cleanly fixed, peak 70.1 °C / 68 W, 0 swap/AER/IOMMU/Xid.
- **Card 1 (`19:00.0`)** remains quarantined (note: the 12:43 hotplug was USB4 `0-3` = Card 0, not `0-1` = Card 1).

---

### Phase 6 — Track 2: Quality-Up + Speed via Direct Official FP4 → `BFP4` Hot Experts (DO THIS NOW)

**Core Architectural Idea (Why Ranks `55–92` Instead of Cold Ranks `245–282`):**
In Phase 5, Card 0 held cold file-tier ranks `245–282` requantized from `IQ1_M` (~77% error vs official FP4). For **Quality-Up + Speed**, place the **hottest non-GPU experts (profile ranks `55–92` on even layers / `55–91` on odd layers = 1,500 experts across all 40 layers)** on Card 0, quantized **directly from official DeepSeek-V4.1-Flash-1214 FP4 → `BFP4` (`gsq_opt=true`)** (proven `3.76%` one-swap / `8.86%` slot error vs official FP4 in Phase 2!):
- **Why this wins on BOTH quality AND speed:**
  1. Ranks `55–92` are the **highest-traffic CPU experts** — upgrading them from `1.56-bit IQ1_S` to near-native `4.5-bit BFP4` maximizes real quality exposure across all 40 layers.
  2. Card 0 executes `BFP4` at **`55.5 µs/expert`** (~2× faster than 9950X CPU's `106 µs/expert`)!
  3. Making Card 0 the **exclusive home** for ranks `55–92` frees `38/37` RAM slots per layer — so Basalt's RAM tier (`213` homes + duplicate-first eviction) **automatically shifts over to absorb ranks `93–282`**, keeping SSD spill just as low (~101 file homes/layer) while accelerating hot CPU experts!
  4. **Ensure exclusive ownership cleanly:** prevent ranks `55–92` from being loaded into RAM or promoted into GPU copy slots so they always execute consistently on Card 0's near-FP4 weights (both decode and prefill `T <= 2048`). Verify exact Basalt planner placement and zero duplicate execution.

#### Ordered Steps for Phase 6 (Pause & Report in `reports/p150-phase6.md` Before Phase 7)
1. **Build the Direct-FP4 Hot Bank (`~28.2 GB` targeted HTTP Range fetch — NO full 500 GB download!):**
   - Check free Btrfs disk space first (keep `>= 60 GiB` reserve; new `bank_fp4_hot.bin` is `29.86 GB`).
   - Reuse the pinned official `deepseek-ai/DeepSeek-V4.1-Flash-1214` revision (`1589ebaad349c28fa53ee02584ff0b48c1728522`) & verified safetensors index / coordinate alignment from `T126`/`T197`/`T206`.
   - Stream **only the 1,500 selected expert tensors** (`ranks 55–92/91` × 40 layers) via bounded HTTP Range requests, decode `MXFP4` (`E2M1 × E8M0`), pack directly to `bh-gsq` `BFP4` (`gsq_opt=true`), and write `.scratch/T384/fp4_hot/{ids.bin,bank.bin}`. Spot-check coordinate alignment & packed CPU proxy on sampled layers (e.g. L0, L19, L20, L39).
2. **Wire Exclusive Hot-Bank Placement into Basalt (`BhP150Peer` + `ExpertTier`):**
   - Exclude Card 0's owned `55–92/91` IDs from RAM initial load and GPU copy promotion so RAM fills with `93–282` (confirm actual RAM/file/GPU home counts in `engine.log`!).
   - Run a short `BH_VERIFY` parity check across L0/19/20/39 confirming bit-exact reduction and consistent Card 0 routing.
3. **Real Quality + Speed Evaluation (`reports/p150-phase6.md`):**
   - Compare **3 matched arms** at 59.50 GiB (Card 0 + `BASALT_BH_DUP=1` for B/E):
     - **A:** Stock solo 5090 (`ISTA IQ1_M`).
     - **B:** Phase 5 winner (Card 0 cold `245–282` from `IQ1_M→BFP4` + dup-first).
     - **E:** Phase 6 candidate (Card 0 hot `55–92` from **Official FP4→`BFP4`** + dup-first, RAM absorbing `93–282`).
   - **Speed & I/O:** Run the `T378/T383` warm coding + 2k/8k TTFT benchmark (confirm E's decode tok/s, TTFT, refills, PSS, and Card 0 hit rate / routed exposure %!).
   - **Real Answer Quality (DO NOT reuse `suite.py` zero-CoT puzzles!):** Run a **non-saturated, automatically gradable real benchmark** (40–60 tasks, normal generation budget, thinking ON or adequate CoT allowed so stock isn't crushed at 3/24 or saturated at 100%):
     - e.g., **real Python coding tasks graded by actual sandboxed unit-test execution** (non-trivial algorithmic/bug-fix tasks, NOT 1-line expressions) + **multi-step reasoning/math with CoT** + **factual/API debugging**.
     - Report exact per-category pass rates, paired wins/losses (`A` vs `B` vs `E`), and **Card 0 routed exposure %** (what % of total token-expert assignments actually hit the upgraded FP4→`BFP4` experts!).
   - **Pause at `reports/p150-phase6.md`** before Phase 7 (`IQ2` bigger base pack) and Phase 8 (daily-driver packaging).

---

## 0C. Control Tower Review — Phase 4 ACCEPTED → Phase 5 Orders (Track 1 → 2 → 3 → 4)

### Phase 4 Verdict (`reports/p150-phase4.md`, T379–T380): **ACCEPTED**
- **Card 0 (`49:00.0`) at 59.5 GiB + `T≤2048` prefill gate:** **`57.24 → 69.27 tok/s (+21.0%)`**, short TTFT **−31%**, 2k TTFT **−20.7%**, 8k TTFT fixed (`14.47 vs 14.28 s`), refills **−37.8%**, 14/14 answers, zero errors.
- **Card 0 (`49:00.0`) at 53.5 GiB:** **`−5.79 GiB` final PSS** while STILL beating stock (`60.14 tok/s`, `+5.1%`).
- **Card 1 (`19:00.0`) stays quarantined** unless the operator explicitly power-cycles/replugs it and authorizes a fresh check. Do not run Card 1 compute in Phase 5.

### Master Plan (We Will Try All Tracks in Order — Start with Phase 5 Now)

#### Phase 5 — Track 1: Global 40-Layer Card 0 Placement + Duplicate-First RAM Eviction (DO THIS NOW, ZERO DOWNLOADS)
Right now Card 0 wastes half of its 1,500 `BFP4` slots on the cold tail of L0–19 (ranks `283–319`) while **L20–39 get zero acceleration**. Fix both placement and RAM eviction in one clean pass:
1. **Spread Card 0's 1,500 `BFP4` slots across ALL 40 layers** using the **already-built** `.scratch/T373/full/bank.bin` (which already contains ranks `245–319` for all 40 layers!):
   - Select **37 experts/layer on 20 layers + 38 experts/layer on 20 layers = 1,500 experts total** (taking the **top 37–38 file-tier ranks `245–281/282`** per layer — or rank globally across all 40 layers using the existing T003/T073 refill profile if clearly better on offline replay!).
   - Update `BhP150Peer` so Card 0 (`49:00.0`) serves **all 40 layers (`layer = 0..39`)**, keeping the `T <= 2048` prefill cutoff and `BH_VERIFY` parity check on sampled layers (including both L0 and L39).
2. **Add `T334` duplicate-first RAM eviction** (carefully handling moving GPU copies so GPU residency isn't lost, or verify on live dynamic serving first as an isolated toggle so we can see whether dup-first adds net gain on top of 40-layer Card 0!).
3. **Matched Live Benchmark (`reports/p150-phase5.md`):**
   - Compare **A (Stock 59.5 GiB)** vs **B (Card 0 40-layer + dup-first, 59.5 GiB)** vs **C (Card 0 40-layer + dup-first, 53.5 GiB)** on the `T378/T379` workload (plus check if startup bank load can be trimmed by pre-quartering or overlapped loading without breaking simplicity).
   - **Target:** Push 59.5 GiB warm decode from **`69.3 → ~74–78+ tok/s`** and cut refills from `−38%` toward **`−55–65%`**, and push 53.5 GiB (`−5.8 GiB` RAM) from `60.1 → ~65+ tok/s`.
   - **Pause and write `reports/p150-phase5.md`** before starting Phase 6 downloads.

#### Queued Next (Wait for Control Tower GO after `reports/p150-phase5.md`):
- **Phase 6 — Track 2 (Quality-Up via Direct Official FP4 → `BFP4` Hot Experts):** Targeted ~28 GB HTTP range fetch of the 1,500 hottest non-GPU experts across 40 layers from official DeepSeek-V4.1-Flash-1214 FP4 → `BFP4` (`gsq_opt=true`), tested on both live speed and real coding/reasoning/knowledge benchmarks.
- **Phase 7 — Track 3 (Bigger Base Quant `IQ2` ~2.25–2.5 bpw):** Evaluate Basalt-compatible `IQ2` pack accelerated by Card 0 (and Card 1 if revived after power-cycle).
- **Phase 8 — Track 4 (Daily-Driver Packaging):** Clean permanent `scripts/serve_p150.sh` launcher for the winning mode(s).

---

## 0B. Control Tower Review — Phase 3 ACCEPTED (+23.7% Live Win!) → Phase 4A/4B Orders

### Phase 3 Verdict (`reports/p150-phase3.md`, M15–M18, T373–T378): **MAJOR BREAKTHROUGH — ACCEPTED**
With **just ONE P150a card** (Card 0 `49:00.0`, 1,500 `BFP4` experts covering only layers 0–19 = half the model), live matched Basalt serving on `ISTA IQ1_M` delivered:
- **Warm decode:** **`56.54 → 69.95 tok/s (+23.7%)`**, peaking at **`71.22 tok/s`** (4060 Ti / ASR untouched!).
- **Expert SSD refills:** **`22,834 → 13,287 (-41.8%)`**; engine `read_bytes` **`352 → 226 GiB (-35.9%)`**.
- **Short & 2k TTFT:** Short median **`1.98 → 1.29 s (-35%)`**; 2k TTFT **`18.07 → 14.34 s (-20.6%)`**.
- **Correctness & stability:** **691,200/691,200 floats bit-exact reduction parity** (`T377`), **14/14** on all four starts, peak 69.1 °C / 74 W, 0 swap, 0 AER/IOMMU/Xid.
- **Two clean fixable issues observed:** (1) 8k TTFT regressed (`14.43 → 16.78 s`) because large prefill chunks ran synchronously in four 2k spans while stock GPU MMQ is faster at 8k; (2) Card 1 (`19:00.0`) returned mostly zeros (`rel_L2=0.999079`) even in `bar1` (MMIO mode) and remains quarantined.

### Phase 4A — Lock In the Card 0 Serving Win (1–2 Tasks)
1. **Fix 8k prefill regression (trivial gate):** Keep P150a prefill enabled ONLY for `T <= 2048` (where 2k TTFT improved `-20.6%` and short TTFT improved `-35%`), and fall back to stock GPU prefill for `T > 2048`. Verify on the same `T378` workload that 8k TTFT returns to stock (~14.4 s) while keeping the **+23.7% warm decode** and **-20% 2k TTFT** wins.
2. **Optional quick startup speedup:** Check if saving pre-quartered strips in `bank.bin` (avoiding CPU `slice_strip_k_range` during load) cuts the 38 s startup time noticeably without complicating the code.
3. **Measure RAM-relief operating point on Card 0:** Test shrinking `--resident-budget-gib` (e.g., `59.5 → 53.5 GiB`, ~6 GiB host RAM saved) with Card 0 active (and optionally `T334` duplicate-first RAM eviction) to see how much RAM we can free while STILL beating stock 5090 decode speed!

### Phase 4B — One-Shot Root-Cause Check on Card 1 (`19:00.0`) — Worth +10–15 Extra tok/s!
Card 1 (`19:00.0`) previously passed TT-Metalium `T010/T086/T091/T105` compute AND Phase 1 `dual` DMA echo (1,000 calls, 0 faults). Seeing `rel_L2=0.999079` (zeros at `[0..3]`) in `bar1` (MMIO-only) strongly suggests a **software/TLB/MMIO bug rather than dead silicon** — worth ONE strictly bounded diagnostic task (do **not** loop if it fails):
1. **Control check on Card 0 (`bar0`):** Run the exact same `bar1` (`use_dma=false`, MMIO-only) test on **Card 0 (`49:00.0`)**! Card 0 has never been tested with `use_dma=false`. If `bar0` ALSO outputs zeros on Card 0, then `bar1` failing was an MMIO-path bug in `bh_gsq_device.cpp`/`brisc_bh_gsq.cpp`, NOT a Card 1 compute failure!
2. **64-byte BAR4 DRAM readback check on Card 1 (`19:00.0`, no DMA):** Write a known 64-byte pattern to each of the 8 GDDR6 channels via `write_dram` (BAR4 WC) and read it back via `TENSTORRENT_IOCTL_NOC_READ` (or Tile 0 L1). Confirms immediately whether BAR4 TLBs (`tlb4g`) actually land in GDDR6 on `19:00.0`.
3. **Inspect `19:00.0` active PCIe coordinate & IOVA:** Check `blackhole_detect_pcie_noc_x` (via sysfs/KMD or `NOC_READ`), and ONLY if steps 1–2 reveal a concrete fixable bug (e.g., BAR4 TLB / MMIO / `kPcieTileCoord` / DMA offset), test `dma1` solo and then **dual-card (Card 0 + Card 1 = 3,000 `BFP4` experts across ALL 40 layers)** in live Basalt!
   - **Strict stop rule:** If `19:00.0` fails the 64B BAR4 readback or logs any new `IO_PAGE_FAULT` after a clean fix attempt, keep `19:00.0` quarantined permanently and do not spend more tasks on it.

### Stop & Report Before Phase 4C (Bigger Quant / Quality-Up)
Write `reports/p150-phase4.md` after Phase 4A + 4B and **pause before downloading any new 150+ GB model weights** (`IQ2` pack or official FP4 shards). Control Tower will review whether we have **1 card (30 GiB, ~70 tok/s)** or **2 cards (60 GiB, ~80–85+ tok/s)** available and then choose between:
- **Quality-Up A:** `~2.25–2.5 bpw` (`IQ2`) base pack accelerated by P150a (especially strong if both cards / 60 GiB are active!), or
- **Quality-Up B:** Hybrid `ISTA IQ1_M` + **direct official FP4 → `BFP4` (`gsq_opt=true`)** hot experts on P150a (3.76% one-swap error vs official FP4!).

---

## 0A. Control Tower Review — Phase 2 ACCEPTED + Phase 3a Unblock Orders

### Phase 2 Verdict (`reports/p150-phase2.md`, M14, T371–T372): **ACCEPTED — BIG WIN**
- **Unified `4 × 576` quarter layout is LOCKED:** Not only does one GDDR6 copy serve both decode and prefill bit-identically with zero duplicate weights, `4 × 576` is actually **faster than `2304` on `BFP4` decode** (`80.0 µs` E1 / `357.6 µs` E6 at `T=1`, **`55.5 µs` marginal/expert**; `309.8 µs` at `T=4, E4`).
- **Clamp parity verified on silicon** (`min(g, +10)`, no lower gate clamp).
- **Format locked to `BFP4` (`gsq_opt=true`):** `BFP2_b` and `BH-TQ1_75` failed fidelity (`11–13%` one-CPU routed error on ISTA, `22–32%` vs official FP4). `BFP4` (`gsq_opt=true`) achieved `4.14%` one-CPU vs ISTA and **`3.76%` one-swap (`0.99926` cos) / `8.86%` slot vs official 1214 FP4**.
- **Full 3,000-expert `BFP4` bank (59.72 GB, 75/layer × 40 layers) is already built & verified** (`.scratch/T373/full/bank.bin`).

### Phase 3a Review (`reports/p150-phase3.md`, T374) — Unblocking the `19:00.0` `IO_PAGE_FAULT`
- **Card 0 (`49:00.0`) PASSED 100%** of `peer_test` on real ISTA `BFP4` weights (**128 decode calls + 20 `T=512` prefill calls**, worst CPU-proxy error `1.024%`, 0 faults, `14.68 ms` total for 128 decode calls).
- **Card 1 (`19:00.0`)** logged `AMD-Vi: Event logged [IO_PAGE_FAULT domain=0x001b address=0x3e5d2c0 flags=0x0000]` (a PCIe **read** fault) during its very first `BH_CMD_MOE_LAYER` call (`layer=20`), which completed `*done_ptr == seq` in `233 µs` with finite outputs and exact zeros on empty row `t=3`, then failed `merge mismatch`.
  - **Key deduction:** Because `OUT` and `DONE` DMA writes succeeded in `233 µs` and only a PCIe **read** faulted (returning UR/all-1s or 0s into compute → `merge mismatch`), the iATU mapping was still alive at the end of the call — meaning either (a) one read issued an out-of-range/untranslated address, (b) `19:00.0` has a solo compute/DMA/iATU quirk (note: `19:00.0` **never ran** `decode`/`quarter`/`prefill` in Phase 1–2, only `echo`!), or (c) dual-card USB4/IOMMU interaction triggered it.
  - Keeping the safety interlock until diagnosed was the right call. **Do not get stuck in a 10-task audit loop — isolate and unblock in ONE focused diagnostic task:**

### Next Orders — Phase 3b Unblock & Basalt Integration
1. **Task 1 — Surgical 2×2 Isolation of `19:00.0` (single focused task):**
   - **Restore diagnostic logging** that `p150.patch` removed: print `dma.out.physical_address` (host IOVA), `dma.out.noc_address`, `cmd_bytes`, `in_bytes`, and on any `merge mismatch` print `layer`, failing row `t`, `rel_L2`, and first mismatched values.
   - **Check `brisc_bh_gsq.cpp` DMA read path offline first:** verify `noc_read_wide_bulk_async_id` (`NOC_TARG_ADDR_MID` persistence/clearing, `NOC_MAX_BULK` boundaries, `BH_DMA_CMD_OFFSET` = `0xE1000` vs `BH_DMA_IN_OFFSET` = `0x00000`, and `KMD` `setup_noc_dma` top-down `base`/`limit` on Blackhole `iATU` region 0).
   - **Run a minimal isolated 3-step hardware check** (keep IOMMU on, keep AER/journal/heartbeat checks):
     1. **Card 1 (`19:00.0`) SOLO with `use_dma = false` (built-in BAR0 MMIO path, zero device-initiated PCIe DMA):** run 1-layer mini-bank `peer_test` (layer 20). Proves immediately whether `19:00.0` compute + BAR4 weights + firmware are 100% healthy when PCIe DMA is bypassed.
     2. **Card 1 (`19:00.0`) SOLO with `use_dma = true`** (logging exact IOVA and `noc_address`): check whether `IO_PAGE_FAULT` reproduces solo, and compare the faulting address directly against `dma.out.physical_address` (IOVA) and `noc_address`.
     3. If solo DMA faults at an iATU/offset bug (e.g., top-down `ALLOCATE_DMA_BUF` vs `TENSTORRENT_IOCTL_PIN_PAGES` bottom-up, or `NOC_TARG_ADDR_MID`), fix and re-verify **dual-card `peer_test`** (mini bank, then load full 3,000-expert bank).
2. **Fast-Track Rule — DO NOT LET `19:00.0` STALL LIVE BASALT INTEGRATION:**
   - **If dual-card DMA passes** → wire **both cards (3,000 `BFP4` experts, 75/layer × 40 layers)** into Basalt immediately (`BhP150Peer` in `ExpertTier` + `routed_shared_window` + `prefill_ffn`) and benchmark live vs stock solo 5090.
   - **If `19:00.0` DMA still has an unresolved USB4/IOMMU quirk while `49:00.0` DMA is 100% clean:**
     - Check BAR0 MMIO latency on `19:00.0` (`T=1..6` decode — if `< 300 µs`, mixed `Card 0 DMA + Card 1 MMIO` is immediately usable!), **AND/OR**
     - Proceed straight to **live Basalt integration on Card 0 (`49:00.0` alone: 1,500 `BFP4` experts across 20 layers, or 150/layer across 10 layers)** to get a real end-to-end 5090 + P150a Basalt speed/RAM/SSD/quality measurement right away instead of blocking the entire campaign!

---

## 0. Control Tower Review — Phase 1 ACCEPTED → GO to Phase 2

`reports/p150-phase1.md` (M13, T368–T370) is an **unqualified GO**:
- Both P150a cards (`49:00.0` + `19:00.0`) ran verified device-initiated KMD NoC DMA in **one process**, boosted **800 → 1350 MHz**, discovered **120/120 workers + 120 NCRISCs**, and exited cleanly (`131.6 MiB` host peak, zero AER/Xid errors).
- USB4 DMA `10 KiB` RTT is **`11.53 µs`** solo; `60 KiB` is `43.41 µs` solo vs `67.0 µs` dual concurrent — **confirms 1 card per layer (20 layers/card)** to avoid USB4 contention.
- **Fused decode (`BH_CMD_MOE_LAYER`, including USB4 host call) beats the 9950X CPU (`106 µs/expert` at T=1):**
  - **`BFP4` (4.5 bpw, 19.9 MB):** `84.0 µs` (E1) / `374.3 µs` (E6) = **`58.1 µs` marginal/expert** at `T=1` (`85.3 µs` at `T=6`). **Nearly 2× faster than 9950X CPU at 4.5-bit precision!**
  - **`BFP2_b` (11.1 MB):** `60.3 µs` (E1) / `231.3 µs` (E6) = **`34.2 µs` marginal/expert** at `T=1` (**3.1× faster than 9950X**).
  - **`BH-TQ1_75` (7.74 MB):** `128.4 µs` (E1) / `618.4 µs` (E6) = **`98.0 µs` marginal/expert** at `T=1` (~15× faster than NVMe's 1,883 µs refill).
  - **`BH-IQ3` (1,123 µs E1):** **RULED OUT.** Drop `BH-IQ3` completely from Phase 2–4.

### Updated Orders for Phase 2 (1–2 Tasks Max, Then Straight to Phase 3)
1. **Real-expert fidelity screen (CPU, reuse `T098` & `T138` fixtures — no new harness):**
   - Test ONLY **`BFP4`**, **`BFP2_b`**, and **`BH-TQ1_75`** — testing **both `gsq_opt=true` and `gsq_opt=false`** (note Phase 1 used `false`).
   - Measure single-slot and routed-sum relative L2 + cosine error for:
     1. ISTA `IQ1_M` → `BFP4`, `BFP2_b`, `BH-TQ1_75` (against captured native ISTA routed sums).
     2. Official FP4 → `BFP4`, `BFP2_b` (against official FP4).
   - Also check **mixed-format** (`BFP4` down + `BFP2_b` gate/up, or `BFP4` on sensitive layers + `BFP2_b`/`TQ1_75` on cold tail) if `BFP2_b` gate/up is clean while `down` drives error.
2. **Verify DeepSeek-V4.1 SwiGLU clamp parity:**
   - Confirm `brisc_bh_gsq.cpp` applies `min(gate, +10.0)` (upper-only clamp, **no** lower clamp on gate) and `clamp(up, -10.0, +10.0)`. Fix the CPU proxy in `probes/bh_p150/decode.cpp:53` which had `std::clamp(g, -10.0f, 10.0f)`.
3. **Quick silicon check — unified `H=576 × 4` layout vs `H=2304` for decode:**
   - Phase 1 noted `BH_CMD_PREFILL_MOE` uses four `H=576` quarter-entries per 2304-wide expert, whereas `decode.cpp` used `H=2304`.
   - Time `BH_CMD_MOE_LAYER` decode on Card 0 using **`H=576 × 4`** (4 quarter-entries per full expert, which enables `ksplit_gu` AND shares 100% of GDDR6 storage with `BH_CMD_PREFILL_MOE` with zero duplicate weights!) vs `H=2304` on `BFP4` and `BFP2_b` (`T=1, 4, 6`, `E=1, 2, 4, 6`).
   - If `H=576 × 4` decode is competitive (within ~10–15% of `H=2304`, or faster via `ksplit_gu`), lock **`H=576 × 4`** as the single unified resident layout for Phase 3 decode + prefill.
4. **Phase 2 → Phase 3 Selection Rule (DO NOT STALL if `BFP2_b`/`TQ1_75` fail fidelity!):**
   - **Case A (`BFP2_b` or `TQ1_75` with `gsq_opt=true` passes fidelity — e.g. median routed-sum error ≤ 2–3% vs ISTA):** Proceed to Phase 3 placing **140–194 cold experts/layer across all 40 layers** on 2× P150a (100% zero SSD expert spill + ~10–15 GiB RAM relief + faster decode/prefill).
   - **Case B (`BFP2_b` & `TQ1_75` show high error like `T098`):** Proceed IMMEDIATELY to Phase 3 with **`BFP4` (4.5 bpw, `58.1 µs/expert`!)**: 2× P150a holds **~3,000 `BFP4` experts** (~75/layer across all 40 layers, or ~150/layer across 20 layers) — near-lossless accuracy AND nearly 2× faster than the 9950X CPU!
   - Write `reports/p150-phase2.md` and move directly to Phase 3 (live Basalt `BhP150Peer` integration).

---

## 1. Immediate Course Correction (What to STOP Doing)

1. **STOP Engine A / Q6_K Engram (`M11/M12`).**
   - `T367` finished **`inconclusive`** (`47 vs 47`, `47 vs 46`; warm decode `59.47` vs `58.99 tok/s`).
   - Do not spend any more tasks tweaking `suite.py` or testing Engram. `suite.py` is structurally blind to Engram (coding is saturated at 24/24; reasoning/instruction are zero-CoT synthetic puzzles/tables). Keep `.scratch/T366/artifact/ISTA-1214-IQ1_M-Engram-Q6_K.basalt` on disk as an optional zero-speed-penalty pack, and move on.
2. **STOP TT-Metalium single-expert probes and M09/M10 offline loops.**
   - C007 ran 367 tasks without a single live P150a-assisted Basalt run. The bottleneck was **not** Blackhole silicon — it was using TT-Metalium (5 separate workload launches per expert, 34,560 redundant DRAM reads of `X`, 80 KiB USB4 staging per expert, 2.6 GiB UMD host RAM, and the dual-mesh teardown SIGSEGV) plus self-imposed procedural vetoes (e.g., blocking M09 `F01` over non-identical PCH timestamps, spending 13+ tasks debugging `/proc/pid/exe` observer races, and 24 tasks on offline GSQ-RCO math).
3. **Anti-bureaucracy execution rule:**
   - **Every new task must directly advance live P150a silicon bring-up, real format fidelity, or live Basalt integration.**
   - Keep **real hardware safety checks** (verify `/dev/tenstorrent/{0,1}` idle before launch, volatile L1 firmware only — never flash SPI/ROM, cgroup memory/swap guard, check kernel AER/Xid errors on postflight, leave 4060 Ti / `qwen-asr.service` untouched).
   - **Drop procedural theater:** no multi-task review-of-review chains, no double-build PCH provenance blocks, no new synthetic mock harnesses when a 5-minute real hardware check answers the question directly.

---

## 2. Core Technical Pivot: Use Bare-Metal `bh-gsq` (`.scratch/qb2/bh-gsq-tp4-m9.tar.gz`)

The repository already holds the Apache-2.0 Blackhole engine in **`.scratch/qb2/bh-gsq-tp4-m9.tar.gz`** (`bh-gsq-tp4/src/{bh_gsq_device.cpp,brisc_bh_gsq.cpp,bh_gsq_quant.cpp,bh_gsq_abi.h}`) and its architecture docs (`DESIGN_TP4.md`, `DESIGN_M7.md`, `WAVE3_ROOFLINE.md`).

**Why `bh-gsq` changes the P150a math completely vs. C007's earlier probes:**
- **Direct KMD + pinned DMA (`TENSTORRENT_IOCTL_QUERY_MAPPINGS` + `TENSTORRENT_IOCTL_ALLOCATE_DMA_BUF`):** Zero TT-Metal, zero UMD 2.6 GiB RAM bloat, and **eliminates the `libtt_metal.so` dual-mesh teardown SIGSEGV**.
- **Fused per-layer execution (`BH_CMD_MOE_LAYER`):** Sends `[T, 5120]` BF16 input **once per layer** (10–60 KiB over USB4), broadcasts via hardware 2D NoC multicast, executes all P150a-owned experts for that layer (`gate_up` → DeepSeek-V4.1 clamped SFPU SwiGLU → `down` → local weighted accumulation), and DMAs **one** summed `[T, 5120]` BF16 vector back.
  - Expected per-expert device cost drops from C007's **272–391 µs** down to **~45–70 µs** (faster than the 9950X CPU's 106 µs marginal cost, and **~30× faster** than an NVMe refill wait of 1,883 µs).
- **GDDR6-resident prefill (`BH_CMD_PREFILL_MOE`):** Uploads `X` once per layer (~16 ms/layer at `T=2048` over USB4), executes up to 384 experts on-chip using `SrcA`-reuse `MVMUL`, and DMAs summed `Y` back once per layer — directly attacking stock Basalt's **~214 tok/s** prefill bottleneck (~7 s TTFT at 2.3k tokens).
- **Multi-format native support:** `BFP4` (19.9 MB/expert), `IQ3` (8-level GSQ codebook, ~13.6 MB/expert), `BFP2_b` (16×16 GSQ, 11.1 MB/expert), and `BH-TQ1_75` (7.74 MB/expert).

### System Architecture for This Machine (`5090 + 96 GB RAM + 2× P150a`)
Do **not** replace the 5090 with CPU attention (QB2 had no 5090; you do):
- **RTX 5090 (32 GiB):** Attention, KV cache, DSpark drafter, shared experts, and ~55 hottest routed experts/layer.
- **9950X + 96 GB DDR5:** Warm routed experts (~140–200/layer, or smaller if targeting RAM relief).
- **2× P150a (60 GiB usable GDDR6) via `BhP150Peer` in Basalt:**
  - **Partition by layer: Card 0 owns layers 0–19, Card 1 owns layers 20–39.** Only one P150a is active per layer → zero cross-card reduction and zero USB4 Gen4×2 contention between cards.
  - Dispatch **asynchronously** inside Basalt's `routed_shared_window` (and `prefill_ffn`) in parallel with 5090 + CPU work.

---

## 3. Execution Roadmap (4 Ordered Phases)

### Phase 1 — Bare-Metal P150a Silicon Bring-Up & USB4 Gate (DO THIS FIRST)
Extract `bh-gsq-tp4` into a clean lab directory (e.g., `probes/bh_p150/`), compile the volatile L1 firmware using the already-installed `riscv-tt-elf-g++` toolchain, and test on real hardware:
1. **P150a tile-grid adaptation:** `bh_gsq_device.cpp` already dynamically discovers usable Tensix tiles via harvesting registers. Check actual `coords_.size()` on both P150a cards; cap to **120 tiles** initially for drop-in compatibility with existing `bh-gsq` `gu`/`dn` strip geometry, then evaluate full P150a tile count later.
2. **Verify the 3 hardware unknowns on Card 0, then Cards 0 + 1 simultaneously:**
   - Does `TENSTORRENT_IOCTL_ALLOCATE_DMA_BUF` (device-initiated PCIe DMA) work cleanly across the ASM4242 USB4 tunnel, and what is the measured round-trip latency/bandwidth?
   - Does AICLK stay at **800 MHz** or boost toward **1350 MHz** under load? (If stuck at 800 MHz, measure performance at 800 MHz first, and separately check safe ARC power-state boost via KMD/TT-SMI policy.)
   - Does opening, running, and closing **both** `/dev/tenstorrent/0` and `/dev/tenstorrent/1` in one process pass cleanly with zero SIGSEGV and zero AER/kernel errors?
3. **Measure real fused silicon latency over USB4:**
   - Run `BH_CMD_MOE_LAYER` for `1, 2, 4, 6` experts at `T = 1, 4, 6` across `BFP4`, `IQ3`, `BFP2_b`, and `BH-TQ1_75`.
   - Run `BH_CMD_PREFILL_MOE` for `T = 512, 2048`.
- **Gate:** Proceed to Phase 2 if fused decode latency is competitive (`< 100 µs` marginal/expert or `< 450 µs` for a multi-expert layer call) and dual-card lifecycle exits cleanly.

### Phase 2 — Real-Expert Fidelity Screen (CPU, Fast — Reuse Existing Fixtures)
Before putting weights into Basalt, evaluate `bh-gsq`'s quantizers (`BFP4`, `IQ3`, `BFP2_b` 16×16 GSQ, `BH-TQ1_75`) on the **already-captured real ISTA anchors** (`T098`) and **official FP4 expert fixtures** (`T138`):
- Report single-slot and routed-sum relative L2 / cosine error for:
  1. Requantizing ISTA `IQ1_M` → `BFP4`, `IQ3`, `BFP2_b`, `BH-TQ1_75`.
  2. Directly quantizing official FP4 → `BFP4`, `IQ3`.
- **Rule:** Do not ship `BFP2_b` / `BH-TQ1_75` blindly if real routed-sum error repeats `T098`'s ~9% collapse. Pick the highest-density format that keeps routed-sum error low (expect `IQ3` ~3.25 bpw or `BFP4` 4.5 bpw to be the fidelity winners, and check whether 16×16 GSQ `BFP2_b` / `TQ1_75` is materially better than C007's naive 32×32 `BFP2_B`).

### Phase 3 — Live Basalt Integration on `ISTA IQ1_M` (First End-to-End Win)
Wire a clean `BhP150Peer` backend into Basalt's `ExpertTier` + `routed_shared_window` (and prefill path) using the **already-downloaded `ISTA IQ1_M` pack** (no 250 GB downloads before proving live speed):
- **20 layers on Card 0, 20 layers on Card 1**, async dispatch overlapped with 5090 + 9950X CPU.
- Validate exact numerical routing/merge parity (each routed contribution summed once; prefill & fallback paths covered).
- **Target measurements vs. matched same-run stock 5090 solo:**
  - Warm decode tok/s (single-user DSpark on)
  - 2k & 8k prompt TTFT / prefill tok/s
  - Host process PSS (verify actual RAM freed if shrinking RAM cache alongside P150a, and optionally combine with `T334`'s duplicate-first RAM eviction)
  - Expert SSD reads (target: near-zero or zero file refills)
  - Real end-to-end answer quality (real coding/factual prompts, not `suite.py`).

### Phase 4 — Bigger Quant / Quality-Up (ONLY After Phase 3 Passes)
Once `BhP150Peer` is live and fast in Basalt, leverage the 60 GiB of P150a GDDR6 for **quality-up** in order of ROI:
1. **Target A — `~2.25–2.5 bpw` (`IQ2` tier, ~145–160 GiB routed experts):**
   - Without P150a, 5090 + 96 GB RAM spills >50% of an `IQ2` pack to SSD and collapses to ~25–30 tok/s.
   - With 2× P150a holding ~110–140 overflow experts/layer (`IQ3` / verified `BFP2_b`), fast-memory residency climbs to **~75–85%**, unlocking genuinely better coding/agent/tool-use quality at fast daily-driver decode speeds.
2. **Target B — Hybrid `IQ1_M` + Direct-FP4 `BFP4` Hot Experts on P150a:**
   - Store ~75 hottest experts/layer across all 40 layers (~3,000 experts in 60 GiB) quantized **directly from official FP4 → `BFP4` (4.5 bpw)** so the most frequently routed non-5090 experts run near native FP4 accuracy.
3. **Do NOT pursue full uniform `MXFP4` (4.25 bpw, ~269 GiB experts):** Total fast memory across `5090 (~15 GiB) + RAM (~60 GiB) + 2× P150a (~60 GiB)` is ~135 GiB — still ~50% short of full FP4, guaranteeing severe SSD thrashing.

---

## 4. Reporting Contract Back to Control Tower

After each phase, write one concise report under `reports/p150-phase<N>.md` containing:
1. Exact command run, hardware state (clocks, PCIe/USB4 DMA mode, tile count, clean teardown),
2. Raw measured numbers (latency µs, tok/s, TTFT, PSS GiB, SSD reads, fidelity metrics),
3. Explicit **GO / PIVOT / BLOCKER** verdict and any concrete hardware limit discovered.

Do not spin up side quests or speculative offline branches while Phase 1–3 are open.
