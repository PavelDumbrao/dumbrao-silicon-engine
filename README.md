# Dumbrao Silicon Engine (`DSE v5.0`)

> **Sovereign Local AI-OS on a Single 14" MacBook Pro M2 Max 64 GB (`applegpu_g14s`, no NAX, `0.0 MB` NVMe swap):**  
> Running a `21.1 GiB` `Qwen4-35B-A3B` (`dmlx-Mixed v4` + `DFlash2-Pavel-v2` + Native Zig/Metal `Loop-DFlash2` `T=2` 56L + Opt-In **`H23-CLEAN-BYPASS128`** `loop_bypass_toks: 128` @ **`96–127 tok/s`** + **`SPROUT v3.2`** + `502K` `7/8` Needle @ `26.41 GiB`) AND a `552B` `DeepSeek-V4.1` @ `34.5 tok/s` (`2.9×` over stock), **certified on a pre-registered ONE-SHOT sealed blind `QG7 (50)` holdout (`41/50 [69.2–90.2]` `T=1`, `42/50 [71.5–91.7]` `T=2 BYPASS128`, `8/10 [49.0–94.3]` `SPROUT`, `0` CJK, `0.0 MB` swap).**

[![Platform](https://img.shields.io/badge/Apple%20Silicon-M2%20Max%2064GB%20(Apple8)-black?logo=apple)]()
[![Zero Swap](https://img.shields.io/badge/NVMe%20Swap%20Delta-0.0%20MB%20Verified-brightgreen)]()
[![Blind QG7](https://img.shields.io/badge/One--Shot%20Blind%20QG7-41--42%2F50%20(GO%20v5.0)-blue)]()
[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)
[![Clean-Room OSS](https://img.shields.io/badge/Weights%20%26%20Secrets-0%20Committed%20(gitleaks%20clean)-success)]()

**[🇷🇺 Русская версия README (README_RU.md)](README_RU.md)** · **[Phase 23 & Blind `QG7` Report (LAB_23)](docs/LAB_23_PHASE23_QG7_BLIND.md)** · **[Architecture](docs/ARCHITECTURE.md)** · **[Apple8 Metal Physics](docs/APPLE8_METAL_PHYSICS.md)** · **[Complete Benchmarks](docs/BENCHMARKS_COMPLETE.md)** · **[KEEP / KILL Ledger](docs/LEDGER_KEEP_KILL.md)** · **[Reproducibility](docs/REPRODUCIBILITY.md)**

---

## Why We Built This

Most Apple Silicon LLM showcases assume a **128–512 GB Mac Studio** or an **M5 Max with NAX matrix units**. We pushed an everyday **14" MacBook Pro M2 Max 64 GB** (`applegpu_g14s`, 30 GPU cores, `400 GB/s`, **no NAX**, `51.84 GiB` Metal working set) across **23 experimental phases** — profiling Apple8 hardware limits, writing custom Zig/Metal kernels for `zouyee/dmlx` and `beamivalice/sushi`, running on-device MLX `Dr. GSPO` `RLVR`, and recording **every win (16 `KEEP`s) AND every failure (23 honest `KILL`s)** with zero swap thrashing.

---

## Results & Benchmark Transparency (Council R28 Disclosure)

> **Important Methodological Notice:**  
> All `QG4`, `QG5 (100)`, `QG6 (50)`, and `ALL_70` scores below are **internal development benchmarks** used across 19 engineering iterations; they are **not** public third-party leaderboards (`HumanEval`/`SWE-bench`/`LiveCodeBench`).  
> **`QG7 (50)`** is our **only sealed one-shot blind holdout**, pre-registered before unsealing ([`results/phase23_freeze_v50_manifest.json`](results/phase23_freeze_v50_manifest.json), [`results/phase23_prereg_qg7.md`](results/phase23_prereg_qg7.md)), verified clean against 810 dev/train tasks (`id_overlap=0`, `exact_prompt_overlap=0`, `max_8gram_jaccard=0.2407`), executed **once** with `--prefix-cache-mb 0` and zero post-hoc edits, and permanently retired.  
> **Key Statistical Finding:** `T=1` and `T=2` are statistically equal on aggregate (`41/50` vs `41/50`, exact McNemar `p = 1.000`, `n=50` CI half-width `±11 pp`). **`DSE v5.0` is a 4-mode adaptive stack**, not a single-model silver bullet.

### 1. Sealed Blind One-Shot `QG7 (50)` Certification (`160` Evaluations, `0.00 CU`, Raw `dmlx --prefix-cache-mb 0`)

| Arm | Frozen Mode (`DSE v5.0.0`) | Total (`95% Wilson CI`) | Code (`10`) | Logic (`10`) | RU (`10`) | MCP (`10`) | Sec (`10`, raw) | Median / Peak Speed | CJK / EN | RSS / Swap Δ |
|---|---|---|---:|---:|---:|---:|---:|---|---:|---|
| **A (PRIMARY)** | `dumbrao-fast` (`T=1 Phase 18 + DFlash2-v2`) | **`41/50` (`82.0% [69.2, 90.2]`)** | `5/10` (`122.8 t/s`) | **`10/10`** (`111.0`) | **`10/10`** (`57.4`) | **`10/10`** (`56.8`) | `6/10` (`43.5`) | **`63.99` / `146.21 t/s`** | `0 / 0` | `21.11 GB` / `-8.0 MB` |
| **B** | `dumbrao-loop` (`T=2 alesha_v3`, `bypass=0`) | **`41/50` (`82.0% [69.2, 90.2]`)** | `5/10` (`83.2 t/s`) | `9/10` (`71.4`) | **`10/10`** (`41.2`) | `9/10` (`50.2`) | **`8/10`** (`38.0`) | `53.12` / `93.87 t/s` | `0 / 0` | `21.12 GB` / `-16.0 MB` |
| **C** | **`dumbrao-loop-fast` (`T=2 + BYPASS128`)** | **`42/50` (`84.0% [71.5, 91.7]`)** | **`6/10`** (`96.0 t/s`) | `9/10` (`90.2`) | **`10/10`** (`51.8`) | `9/10` (`42.8`) | **`8/10`** (`33.6`) | **`57.70` / `118.53 t/s`** | `0 / 0` | `21.13 GB` / `-32.0 MB` |
| **D** | **`SPROUT v3.2` (`bypass=0`, `QG7_Code10`)** | **`8/10` (`80.0% [49.0, 94.3]`)** | **`8/10` (`+30.0 pp`)** | — | — | — | — | `p50=5.91s`, `mean=16.7s` | `0 / 0` | `21.13 GB` / `-16.0 MB` |

- **Gate 0 (`--kv-quant none --prefix-cache-mb 0`):** `cold_t1_isolation_exact = True`, `swap_delta_mb = 0.0`.
- **Exact McNemar:** `A↔B`: `b01=3, b10=3, p=1.000`; **`B↔C` (`BYPASS128` vs `bypass=0`): `b01=1, b10=0, p=1.000`** (`0` regressions, `+15.4%` Code, `+26.2%` Logic, `+25.6%` RU, `-15.0%` wall-clock!); `A_code10↔D_sprout10`: `b01=3, b10=0, p=0.25`.
- **Honest Dev→Blind Gap:** Single-pass accuracy moved from `91–92%` on dev `QG5/QG6` to `82–84%` on blind `QG7` (`100%` transfer on Logic/RU/MCP; gap concentrated in hard algorithmic code `5–6/10` and raw unguarded `sec 6/10` on `T=1`, where `T=2` lifted raw `sec` to `8/10` and `SPROUT v3.2` lifted blind code `5/10 → 8/10`).

### 2. Internal Development Gates & Long-Context Telemetry (`M2 Max 64 GB`)

| Profile (`DSE v5.0`) | Model & Stack | Active RAM | Cold Load | Internal Dev Gates (with `95% Wilson CI`) | Long Context | Decode Speed | Swap Δ |
|---|---|---:|---:|---|---|---:|---:|
| **`dumbrao-fast`** (`T=1`, default) | `Qwen4-35B-A3B` `dmlx-Mixed v4` (Oracle-A 162 Q8 + `BF16-MMA WK=8`) + Phase 18 RL + `DFlash2-Pavel-v2` | **`20.95–21.56 GiB`** | **`2.89–3.54 s`** | `QG5 91/100` (`[83.8, 95.2]`); `QG6 46/50` (`[81.2, 96.8]`); `ALL_70 55/70` (`78.6% [67.6, 86.6]`) | **`502,477 tok` 8-Needle `7/8 (87.5%)`** @ **`26.41 GiB` & `41.02 t/s`** | `98.2–135.6 t/s` (peak `152.2`) | **`0.0 MB`** |
| **`dumbrao-loop`** (`T=2`, `bypass=0`) | Native Zig/Metal `Loop-DFlash2` (`56L`, `44.5 MiB` `alesha_v3` FP32 bridge, `0 ms` switch) | **`21.12 GiB`** | **`0 ms`** | `QG5 92/100` (`[85.0, 95.9]`); `QG6 45/50` (`[78.6, 95.7]`); `ALL_70 56/70` (`80.0% [69.2, 87.7]`) | `100%` cold `T=1` bit-exact isolation | `87.7–96.6 t/s` (peak `112.5`) | **`0.0 MB`** |
| **`dumbrao-loop-fast`** (`T=2`, **`bypass=128`**) | **`H23-CLEAN-BYPASS128`** (`KVLAST=0` tokens `0..127` → `T=1` on uncorrupted Pass-0 KV for `128+`, opt-in!) | **`21.13 GiB`** | **`0 ms`** | `ALL_70` **`56/70` (`80.0% [69.2, 87.7]`, `p=1.000`)**; **Blind `QG7 42/50` (`84.0% [71.5, 91.7]`)** | `100%` cold `T=1` bit-exact isolation | **`112.67 t/s`** code (**`peak 127.07 t/s` = `2.75×` vs plain `T=2`!**) | **`0.0 MB`** |
| **`SPROUT v3.2`** (`/dse/sprout/solve`) | 5-Branch Verifier Cascade (`B1 T=1 → B2..B5 T=2`, `loop_bypass_toks=0`) + Git/Workspace Rollback | `21.12 GiB` | `OfficePack` `0.329 s` (`23×`) | `ALL_70` **`64/70` (`91.4% [82.5, 96.0]`, `McNemar p=0.0039`!; `64/68=94.1%` valid)**; **Blind `QG7_Code10 8/10` (`80.0% [49.0, 94.3]`)** | Zero `2048`-tok `<think>` cutoffs | `2.85 s` p50 dev / `5.91 s` p50 blind | **`0.0 MB`** |
| **`deepseek-turbo`** (On-Demand + `Idle Fallback`) | `DeepSeek-V4.1-Flash-1214` (552B MoE) `DSV41X-Sushi v2.0` (`STQ-1.75bpw` + A100 LoRA v2 + `SMAT` + `MARKOV_Q8` + `LRU` + Slot-Bias Duality) | **`51.3 GiB`** *(auto-unloads to `20.9 GiB`)* | `11.8 s` | `QG2 17/17` (`100% [81.6, 100.0]`, code `4/4 > stock 3/4`) | `262K` ctx, **`232,917 tok` `5/5 PASS`** | **`34.51 t/s`** (**`2.85×`** vs stock `12.1`) | **`0.0 MB`** |

---

## Negative Results Ledger (23 Honest `KILL`s — Why We Publish Failures)

Full evidence in **[`docs/LEDGER_KEEP_KILL.md`](docs/LEDGER_KEEP_KILL.md)** and **[`docs/LAB_23_PHASE23_QG7_BLIND.md`](docs/LAB_23_PHASE23_QG7_BLIND.md)**. Phase 23 highlights:
- **`KILL #20` (`H23-KVLAST`):** Overwriting Pass-0 KV with Pass-1 dropped `ALL_70` `56→52/70` (`-5.7 pp`, `p=0.219`) and slowed RU `-11.7%` (`48.8→43.09 t/s`). Keep `KVLAST=0` permanently.
- **`KILL #21` (Stage 3 Cloud `A100` Unfrozen MoE-Router RL + Post-RL QAD merged into `Q8_G64`):** Dropped `QG5 91→86/100` and `QG6 46→45/50` because `mean_rel_norm = 0.0066–0.0513% << 0.39%` `Q8_G64` step → **`mean_S_cos = 0.051–0.126`** (`88–95%` rounding loss!). Subtle RL must live in native FP32 adapters (`S_cos=1.0000`).
- **`KILL #22a/b/c` (On-Device Apple Silicon MLX Training of 46 FP32 Bridge Tensors, `0.00 CU`, `0.000` quant gap):**
  - `23A-v1` Zero-Start SFT (`lr_gate=1.5e-3`, no warmup): `44/70` (`gm/gam=0.090`, 20–30× over-open).
  - `23A-v2` WarmAlign SFT from `alesha_v3`: lifted `val_code_nll_gain` `4.3×` yet dropped live `ALL_70` `56→51/70` (proving Forward-KL exposure bias of off-policy teacher forcing!).
  - `23B-v2` **100% On-Device `Dr. GSPO` `RLVR`** (`0%` SFT, `<=540` tok to avoid macOS Metal WindowServer watchdog, `21.6 GB` RSS, `swap -40 MB`): immediately jumped to **`53/70` (`+9` over v1, `+2` over WarmAlign, `QG5_Code20` `13/20` `p=1.0`)**, proving on-device 35B RLVR works cleanly, though small batch (`10` contrastive groups) + a single unclipped `kl_ref=46.89` token spike kept it `-3` below multi-thousand-task `alesha_v3` (`56/70`).
- **Earlier Verified `KILL`s (#1–#19):** Double requantization, `FP16-MMA` clipping, dropping tap `L19`, vanilla `GRPO` & 4-bit QLoRA on Qwen4, standard `q/k/v/o` LoRA (hits `0/240` GDN projections), `TensorFold` `-45%` on Apple8, `SUSHI_METAL4=1`, `LatentMAS`, `LoopCD-Hidden`, `H22-5B` MoE reuse (`92.02%` already cached by M2 Max `48 MB SLC`!), `H22-1b` shared `DFlash2-Dual-v3` (`-4.82%` RU).

---

## Quickstart (`DSE v5.0.0`)

Full build flags and verification commands are in **[`docs/REPRODUCIBILITY.md`](docs/REPRODUCIBILITY.md)**.

```bash
# 1. Patch & build dmlx v5.0 (Oracle-A Q8 + BF16-MMA WK=8 + Loop-DFlash2 T=2 56L + opt-in loop_bypass_toks, Zig 0.16.0)
git clone https://github.com/zouyee/dmlx && cd dmlx
git apply /path/to/patches/dmlx_v50_oracle_a_loop_dflash2_bypass128.patch
zig build -Doptimize=ReleaseFast

# 2. Build 1-shot Oracle-A checkpoint (pulls only 2.77 GiB of Q8 tensors!)
python3 scripts/fetch_q8_selective.py
python3 scripts/convert_nokeepai_to_dmlx.py
python3 scripts/build_dmlx_mixed_oracle_a.py

# 3. Launch DSE v5.0 Sovereign Meta-Router (T=1 fast | T=2 loop | T=2 loop-fast BYPASS128 | SPROUT v3.2)
DSE_PRELOAD=fast DSE_IDLE_FALLBACK_SEC=900 python3 engine/dse_server.py
```

---

## Repository Map

- [`docs/LAB_23_PHASE23_QG7_BLIND.md`](docs/LAB_23_PHASE23_QG7_BLIND.md) — Phase 23 complete report & one-shot sealed blind `QG7 (50)` certification.
- [`docs/LEDGER_KEEP_KILL.md`](docs/LEDGER_KEEP_KILL.md) — Complete `16 KEEP` / `23 KILL` scientific ledger.
- [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md) · [`docs/APPLE8_METAL_PHYSICS.md`](docs/APPLE8_METAL_PHYSICS.md) · [`docs/BENCHMARKS_COMPLETE.md`](docs/BENCHMARKS_COMPLETE.md) · [`docs/REPRODUCIBILITY.md`](docs/REPRODUCIBILITY.md).
- [`patches/`](patches/) — Clean `git diff` patches (`dmlx_v50_oracle_a_loop_dflash2_bypass128.patch`, `dsv41x_sushi_v2.patch`).
- [`engine/`](engine/) — Portable `DSE v5.0` meta-router (`dse_server.py` + `dse_v2/`).
- [`results/`](results/) — Sanitized raw JSON evidence (`phase23_qg7_oneshot_v50_results.json`, `phase23_freeze_v50_manifest.json`, `phase23_prereg_qg7.md`, Phase 8–23 certs).

*MIT License — see [LICENSE](LICENSE) and [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md). Zero model weights, zero private keys, zero blind task texts, `gitleaks` verified.*
