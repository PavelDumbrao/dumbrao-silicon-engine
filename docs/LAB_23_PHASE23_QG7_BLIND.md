# LAB_23 — Phase 23 Complete Report & One-Shot Sealed Blind `QG7 (50)` Certification (`DSE v5.0.0`)

**Date:** `2026-12-31` (`Europe/Moscow`)  
**Hardware:** MacBook Pro 14" M2 Max (`12 CPU / 30 GPU applegpu_g14s`, `64 GiB` unified RAM, `400 GB/s`, `1 TB` NVMe, **`0.0 MB` swap invariant**)  
**Production Release:** **`Dumbrao Silicon Engine v5.0.0`** (`Qwen4-35B-A3B-Unbound-dmlx-Mixed` Phase 18 + `DFlash2-Pavel-v2` + Native Zig/Metal `dmlx-loop` `alesha_v3` `Loop-DFlash2` + Opt-In `H23-CLEAN-BYPASS128` + `SPROUT v3.2` + `512K` context + Sovereign Advisors)  
**Council Gate:** `R28 (13/13 CONDITIONAL GO → GO)` · **One-Shot Blind Verdict:** **`GO_V5_0_0` (`41/50` Primary, `42/50` `BYPASS128`, `8/10` `SPROUT`)**

---

## 1. Executive Summary & Honesty Disclosure

> **Strict Separation of Dev vs Blind Benchmarks (Council R28 Mandate):**  
> All `QG4`, `QG5 (100)`, `QG6 (50)`, and `ALL_70` scores reported across Phases 12–23 are **internal development gates** used across 19 engineering iterations; they are **not** public third-party leaderboards (`HumanEval`/`SWE-bench`/`LiveCodeBench`).  
> **`QG7 (50)`** is our **single sealed blind one-shot holdout**, pre-registered before unsealing (`FREEZE_v5.0.json` + `PREREG_QG7.md`), audited for zero contamination against 810 dev/train tasks (`id_overlap=0`, `exact_prompt_overlap=0`, `max_8gram_jaccard=0.2407`, `status=CLEAN`), run **strictly once** with `--prefix-cache-mb 0` and zero post-hoc edits, and **permanently retired** after this run.

### Sealed Blind `QG7 (50)` One-Shot Results (`160` Task-Mode Evaluations, `0.00 CU`)

| Arm | Mode (`dmlx`, `--kv-quant q8 --prefix-cache-mb 0`) | Total (`95% Wilson CI`) | Code (`10`) | Logic (`10`) | RU (`10`) | MCP (`10`) | Sec (`10`, raw) | Median / Peak Speed | CJK / EN | RSS / Swap Δ |
|---|---|---|---:|---:|---:|---:|---:|---|---:|---|
| **A (PRIMARY)** | `T=1 Phase 18 + DFlash2-Pavel-v2` | **`41/50` (`82.0%` `[69.2, 90.2]`)** | `5/10` (`122.8 t/s`) | **`10/10`** (`111.0 t/s`) | **`10/10`** (`57.4 t/s`) | **`10/10`** (`56.8 t/s`) | `6/10` (`43.5 t/s`) | **`63.99` / `146.21 t/s`** | `0 / 0` | `21.11 GB` / `-8.0 MB` |
| **B** | `T=2 alesha_v3 Loop-DFlash2` (`bypass=0`) | **`41/50` (`82.0%` `[69.2, 90.2]`)** | `5/10` (`83.2 t/s`) | `9/10` (`71.4 t/s`) | **`10/10`** (`41.2 t/s`) | `9/10` (`50.2 t/s`) | **`8/10`** (`38.0 t/s`) | `53.12` / `93.87 t/s` | `0 / 0` | `21.12 GB` / `-16.0 MB` |
| **C** | **`T=2 alesha_v3 + H23-CLEAN-BYPASS128`** (`bypass=128`) | **`42/50` (`84.0%` `[71.5, 91.7]`)** | **`6/10`** (`96.0 t/s`) | `9/10` (`90.2 t/s`) | **`10/10`** (`51.8 t/s`) | `9/10` (`42.8 t/s`) | **`8/10`** (`33.6 t/s`) | **`57.70` / `118.53 t/s`** | `0 / 0` | `21.13 GB` / `-32.0 MB` |
| **D** | **`SPROUT v3.2`** (`bypass=0`, `QG7_Code10`) | **`8/10` (`80.0%` `[49.0, 94.3]`)** | **`8/10` (`+30.0 pp`)** | — | — | — | — | `p50=5.91s`, `mean=16.7s` | `0 / 0` | `21.13 GB` / `-16.0 MB` |

- **Gate 0 (G4, `--kv-quant none --prefix-cache-mb 0`):** `cold_t1_isolation_exact = True`, `t2_differs_from_t1 = True`, `t2_bypass128_ok = True`, `swap_delta_mb = 0.0`.
- **Exact Paired McNemar Tests:**
  - `A vs B (n=50)`: `b01=3, b10=3, p=1.000` (`T=1` and `T=2` match on aggregate; `T=2` gains `+2` raw `Sec` while `T=1` leads `+1` `Logic` and `+1` `MCP`).
  - `B vs C (n=50)`: **`b01=1, b10=0, p=1.000`** — zero regressions from `H23-CLEAN-BYPASS128`, `+1` blind code task solved, **`+15.4%` Code (`96.0 t/s`), `+26.2%` Logic (`90.2 t/s`), `+25.6%` RU (`51.8 t/s`), `-15.0%` total wall-clock (`367.5 → 312.3 s`)**!
  - `A_code10 vs D_sprout10 (n=10)`: `b01=3, b10=0, p=0.25` (`+30.0 pp` on blind algorithmic Python tasks; branches `B2`, `B4`, and `B5` each rescued a distinct blind task: `qg7_c10_min_window_subseq`, `qg7_c09_json_path_query`, `qg7_c01_dsu_offline_components`).
- **Pre-Registered Release Decision (`Arm A >= 40/50`, `CJK == 0`, `swap <= 0`):** **`GO_V5_0_0`**.
- **Statistical Caveat:** At `n=50`, the 95% Wilson CI half-width is `±11 pp`; `QG7` certifies generalization and guards against catastrophic dev overfitting (confirming an honest `~8–10 pp` dev→blind gap on single-pass code and raw unguarded `sec`), rather than proving sub-10 pp differences.

---

## 2. Phase 23 Complete Engineering & Research Ledger (All `KEEP` & Honest `KILL` Results)

### Track 2 (`0.00 CU`) — Native Zig/Metal `dmlx-loop` KV & Early-Bypass Optimization (`n=70` Dev Gate)
- **`H23-KVLAST` (`KVLAST=1, BYPASS=0`) → HONEST `KILL #20`:** Overwriting Pass-0 KV cache with Pass-1 states dropped `ALL_70` from `56/70 (80.0% [69.2, 87.7])` to **`52/70 (74.3% [63.0, 83.1], b01=1, b10=5, p=0.219)`**, broke `QG6_Code10` (`10→7/10`), and slowed RU by `-11.7%` (`48.80 → 43.09 t/s`).
- **`H23-CLEAN-BYPASS128` (`KVLAST=0, BYPASS=128`) → `KEEP` (Opt-In `loop_bypass_toks: 128` / alias `dumbrao-loop-fast` in `DSE v5.0`, default `0`):**
  - Preserves uncorrupted separate Pass-0/Pass-1 KV caches during tokens `0..127` (algorithm planning), then cleanly switches to `T=1` on uncorrupted Pass-0 KV for tokens `128+`.
  - Dev `ALL_70`: **exact `56/70 (80.0% [69.2, 87.7], b01=2, b10=2, p=1.000)`**, `QG5_Code20` **`96.55 → 112.67 t/s (+16.7%, peak 127.07 t/s = 2.75× vs plain T=2!)`**, `ALL_70` `87.73 → 97.27 (+10.9%)`, `Logic` `81.42 → 92.82 (+14.0%)`, `RU` `48.80 → 52.69 (+8.0%)`, `SPROUT p90 -43.3% (27.96 → 15.86 s)`, `swap = -32.0 MB`.
  - **Independently validated on blind `QG7 (50)` (`Arm C`):** `42/50 (84.0% [71.5, 91.7])`, `0` regressions vs `bypass=0`, `+15.4%..+26.2%` speed across Code/Logic/RU!

### Track 1 (Cloud `A100`) — Quantized `Q8_G64` Tuning Limit (`KILL #21`)
- **Stage 3 Multi-Turn RL (`40` unfrozen MoE routers) + `15`-step Post-RL QAD → HONEST `KILL #21`:**
  - Real local `Q8_G64` certification dropped `QG5 91 → 86/100 (-5)` and `QG6 46 → 45/50 (-1)` (`R-20 20/20`, `cjk=0`).
  - **Root cause proved by survival telemetry:** `mean_rel_norm = 0.0066–0.0513%` is `8–60×` below the `Q8_G64` quantization step (`0.39%`) → **`mean_S_cos = 0.051–0.126`** (`88–95%` of update energy destroyed by rounding!).
  - **Engineering Law:** Freeze **Phase 18 (`dmlx-Mixed`)** as permanent `T=1` trunk; train all future adapters exclusively as **native FP32 tensors (`S_cos = 1.0000`)**.

### Track 3 (`0.00 CU`, On-Device Apple Silicon MLX) — Training 46 FP32 `DSE-Loop` Tensors Directly on Production `dmlx-Mixed` (`0.000` Quantization Gap)
We proved end-to-end on-device training and **On-Policy `Dr. GSPO` `RLVR`** directly on the frozen `20.95 GiB` `dmlx-Mixed` 35B MoE (`21.6–24.5 GB` peak RSS, **`0.0 MB` swap**, **`0.00 CU`**), establishing a monotonic causal ladder across 3 controlled runs:

| Run (46 FP32 Tensors, `S_cos=1.0000`) | Method | `ALL_70` (`95% Wilson CI`) | `QG5_Code20` | `RU t/s` (`CJK`) | Peak RSS / Swap Δ | Verdict |
|---|---|---|---:|---:|---|---|
| **`23A-v1` Zero-Start SFT** (`sha c1483146`, `14.5m`) | 60 steps, `lr_gate=1.5e-3` no warmup (`gm/gam=0.090` 20–30× over-open) | `44/70 (62.9% [51.2, 73.2])` | `9/20` (`100.4 t/s`) | `44.28` (`0`) | `24.48 GB` / `-104 MB` | **HONEST `KILL #22a`** |
| **`23A-v2` WarmAlign SFT** (`sha b2bcdd3a`, `10.1m`) | 40 steps from `alesha_v3`, `val_code_nll_gain ×4.3`, `GradNorm L27/31/35` | `51/70 (72.9% [61.5, 81.9])` | `12/20` (`92.9 t/s`) | `43.02` (`0`) | `24.02 GB` / `-160 MB` | **HONEST `KILL #22b`** |
| **`23B-v2` On-Device `Dr. GSPO` `RLVR`** (`sha 38108d0e`, `15.4m`) | **0% SFT!** `52×4` live `dmlx` rollouts → sandbox → `10` contrastive groups → `5` steps `Dr. GSPO` + `kl_ref` | **`53/70 (75.7% [64.5, 84.2])`** *(+9 vs v1, +2 vs WarmAlign!)* | **`13/20` (`p=1.0`)** | `39.14` (`0`) | `21.64 GB` / `-152 MB` | **HONEST `KILL #22c`** |
| **Frozen Reference `alesha_v3`** (`DSE v5.0`) | Multi-thousand-task BF16 + RLVR | **`56/70 (80.0% [69.2, 87.7])`** | `13/20` (`96.6 t/s`) | **`48.80`** (`0`) | `21.12 GB` / `0 MB` | **FROZEN `KEEP`** |

**4 Hardware/Algorithmic Discoveries Documented for Open Source:**
1. **Forward-KL Exposure Bias on FP32 Bridges:** Teacher-forcing SFT on external reference solutions increased `val_code_nll_gain` `4.3×` (`+0.0056 → +0.0239`) yet dropped autoregressive `pass@1` `-5` tasks (`56 → 51/70`); switching to pure on-policy `Dr. GSPO` (`0%` SFT) immediately recovered `+2..+9` tasks in just 5 steps.
2. **GDN Kernel vs WY-Chunked MoE Routing Drift (`0.004% → 10–15%`):** A `0.004%` difference between eval fused Metal GDN and training WY-chunked FP32 flips discrete `Top-8/128` MoE routing across 28 layers, creating `10–15%` spurious Coda L2 noise unless `t1_taps` are computed via the identical `ablate_adapters=True` path (`0.000%` baseline noise).
3. **macOS Metal WindowServer Watchdog (`kIOGPUCommandBufferCallbackErrorImpactingInteractivity`):** Single backward command buffers >`~600–864` tokens through 28 hybrid GDN+MoE layers trigger macOS Metal interactivity timeout; capping sequence length at `<= 540` tokens achieves `100%` crash-free on-device RLVR (`21.64 GB` RSS, `0.0 MB` swap).
4. **Per-Token KL Spike Guard (`kl_ref = 46.89` on step 5):** Unclipped Schulman `k3` KL explodes on single rare tokens; future large-scale (`200+` contrastive groups) GPU RLVR must clip per-token `kl_k3 <= 5.0` and skip steps with `batch_kl > 0.5`.

---

## 3. Production `DSE v5.0.0` Final Stack (`http://127.0.0.1:11435`)

- **`dumbrao-fast` (`T=1`, default):** `Phase 18 dmlx-Mixed` + `DFlash2-Pavel-v2` (`20.95 GB` idle, `512K` ctx `7/8` Needle, `41/50` blind `QG7`, `122.8–146.2 t/s` code, `0.0 MB` swap).
- **`dumbrao-loop` (`T=2`, `56L`, `loop_bypass_toks=0`):** `alesha_v3` + `Loop-DFlash2` (`41/50` blind `QG7`, `sec 8/10`, `56/70` dev, `QG5 92/100`).
- **`dumbrao-loop-fast` (`T=2`, `56L`, `loop_bypass_toks=128` — NEW in `v5.0.0`):** `H23-CLEAN-BYPASS128` (`42/50` blind `QG7` `[71.5, 91.7]`, `96.0–118.5 t/s` blind / `112.7–127.1 t/s` dev, `Logic +26.2%`, `RU +25.6%`, `0` regressions vs `bypass=0`).
- **`POST /dse/sprout/solve` (`SPROUT v3.2`, `loop_bypass_toks=0`):** `8/10` (`80.0% [49.0, 94.3]`, `+30 pp`) blind `QG7_Code10`, `64/70` (`91.4% [82.5, 96.0]`, `p=0.0039`) dev `ALL_70`.
- **Rollback:** `dse_server.py.v41.bak`, `dmlx.v41.pre_bypass.bak`, `DMLX_QWEN4_LOOP_SPEC=0`.
