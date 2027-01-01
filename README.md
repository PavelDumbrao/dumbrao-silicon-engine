# Dumbrao Silicon Engine (`DSE v6.2`)

> **Sovereign Local AI-OS & Self-Absorbing Council Stack on a Single 14" MacBook Pro M2 Max 64 GB (`applegpu_g14s`, no NAX, `0.0 MB` NVMe swap):**  
> Running a `21.1 GiB` `Qwen4-35B-A3B` (`dmlx-Mixed v4` + `DFlash2-Pavel-v2` + Native Zig/Metal `Loop-DFlash2` `T=2` 56L + **Native `0 ms` 3-Bridge `46-FP32` Hot-Swap** [`default` / `icpc_hard` / `critic` simultaneously in RAM] + **`SPROUT v5.2` Universal 5-Lock Differential Oracle & Stress-TLE** [`POST /dse/sprout/solve` + `GET /dse/sprout/capabilities`] + **Live Self-Absorbing `/dse/council/solve`** + **`autopilot.py` Circuit Breaker** + `502K` `7/8` Needle @ `26.41 GiB`) AND a `552B` `DeepSeek-V4.1` @ `34.5 tok/s` (`2.9×` over stock).  
> **World Benchmarks (`444` tasks, `0` swap):** `HumanEval+ 88.41% @ 139.1 t/s`, `HumanEvalFix 95.73%`, **`LiveCodeBench v6 Fresh 31.25% → 56.25%` (`45/80`, `Med 76.0%`, `Hard 29.7% [5.5×]`, `0` regressions `b01=20/b10=0`, McNemar `p = 1.9e-6`!, 4-way local union `52/80 = 65.0%`)**, and **Out-of-Sample `DEV-UNSEEN-36` `36.1% → 58.33%` (`21/36`, `Med 81.2%`, `Hard 40.0%`, `3/3` Oracle repairs PASS `0% harm`, `p = 0.00781`)**.  
> **One-Shot Sealed Blind `QG8 (50)` Certification:** **`45/50 (90.0%)` `T=2 default` (`code_hard 9/10`)**, **`44/50 (88.0%)` `T=2 I4` (`security_adv 7/10 #1`)**, **`43/50 (86.0%)` `T=1`** (`0` CJK, `0.0 MB` swap).

[![Platform](https://img.shields.io/badge/Apple%20Silicon-M2%20Max%2064GB%20(Apple8)-black?logo=apple)]()
[![Zero Swap](https://img.shields.io/badge/NVMe%20Swap%20Delta-0.0%20MB%20Verified-brightgreen)]()
[![Blind QG8](https://img.shields.io/badge/One--Shot%20Blind%20QG8-45%2F50%20(90.0%25)-blue)]()
[![LCB v6 Fresh](https://img.shields.io/badge/LiveCodeBench%20v6%20Fresh-56.25%25%20(SPROUT%20v5.2%20p%3D1.9e--6)-purple)]()
[![Out-of-Sample](https://img.shields.io/badge/Out--of--Sample%20UNSEEN--36-58.33%25%20(0%25%20harm)-teal)]()
[![0ms Multi-Bridge](https://img.shields.io/badge/Multi--Bridge%20Hot--Swap-0%20ms%20(3x49MB%20FP32)-orange)]()
[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)

**[🇷🇺 Русская версия README (README_RU.md)](README_RU.md)** · **[`DSE v6.2` `SPROUT v5.2` & Universal Oracle (LAB_26)](docs/LAB_26_DSE62_SPROUT_V52_UNIVERSAL_ORACLE.md)** · **[`DSE v6.1` Multi-Bridge (LAB_25)](docs/LAB_25_DSE61_MULTIBRIDGE_SPROUT_V51.md)** · **[PRE-10 & Blind `QG8` (LAB_24)](docs/LAB_24_PRE10_SELF_ABSORBING_COUNCIL.md)** · **[Architecture](docs/ARCHITECTURE.md)** · **[KEEP / KILL Ledger](docs/LEDGER_KEEP_KILL.md)** · **[Reproducibility](docs/REPRODUCIBILITY.md)**

---

## What's New in `DSE v6.0.0` (Phases 24–25 / 10-Iteration `PRE-10` Program)

1. **Public World Benchmarks on a 14" M2 Max (`408` tasks / `1,224` runs, `0` hidden-test leakage, `0.0 MB` swap):**
   - **EvalPlus `HumanEval+` (`164`, 80× tests):** **`145/164 (88.41% [82.6, 92.5])` @ `139.14 tok/s`** (peak `175.12 tok/s`).
   - **BigCode `HumanEvalFix` (`164`):** `T=1 156/164 (95.12%)` → **`SPROUT v4.0 157/164 (95.73% [91.5, 97.9], p50=2.46s)`**.
   - **`LiveCodeBench v6 Fresh` (`80`, 37 Hard):** `T=1 25/80 (31.25%, Hard 5.4%)` → **`SPROUT v4.0 40/80 (50.00% [39.3, 60.7], Med 60.0%, Hard 24.3% [4.5×!], b01=15/b10=0, McNemar p = 0.00006!!)`**.
2. **Self-Absorbing Scientific Council (`/dse/council/ask`, `/dse/council/solve`, `/dse/council/stats`):**
   - Instead of off-policy SFT on foreign code (which caused exposure bias in `KILL #22b`), local `Qwen4` solves alone first (`0` cloud cost); on verified local failure, DSE scrubs secrets/paths/code, requests a **5-line 0-code conceptual Strategy Card** (`I3a-SHAM` control: **`8/8 = 100%`** same-task card vs **`2/8 = 25%`** shuffled card = **`+75.0 pp` pure algorithmic insight lift**), re-solves 100% locally in `Qwen4`'s own weights, and logs verified pairs to `dse_flywheel_council_owngold.jsonl` (strictly blocked by `X-DSE-Local-Only: 1 → HTTP 403/422`).
3. **Modular 3-Bridge `46-FP32` Specialist Registry (`GET /dse/bridges`, `49 MB` each, `S_cos = 1.0000`, `0 CU` on-device MLX):**
   - **`default` (`alesha_v3`):** Universal `T=2` Champion — **ONE-SHOT blind `QG8 45/50 (90.0%, code_hard 9/10, 59.8 t/s)`**, `HumanEvalFix 30/30`.
   - **`icpc_hard` (`PRE-10 I4 RLCSD Bridge-VD-OPSD`, 4 min on M2 Max):** Distills card-guided `L23..27` hidden states into unhinted `T=2` — **`DEV-UNSEEN-36 14/36` (`Hard 7/20 > T=1 6/20`, zero-cloud Union w/ `T=1` = `21/36 = 58.3%`), `HumanEvalFix 30/30 @ 53.1 t/s (+7.0%)`, blind `QG8 44/50 (88.0%, security_adv 7/10 #1)`**.
   - **`critic` (`PRE-10 I6 Critique RL`, 5.8 min on M2 Max):** On `80` unseen `LiveCodeBench v6` audit candidates, lifts **Acc `77.5% → 83.8% (+6.3 pp)` and Bug Recall `72.7% → 83.6% (+10.9 pp, -40% missed bugs!)` at `52.64 t/s (+3.3%)`**.
4. **Parameter-Free Tunnel-Vision Collapse Sensor (`0` trained params):** Hard tasks exhibit **anti-entropy (`-H_L23 AUROC = 0.9286`)**; `Bridge-Expansion Jump = (H_L27 - H_L19) + 0.5*H_L39` achieves **`ALL-36 AUROC = 0.7875`**.

---

## Certified One-Shot Sealed Blind Holdouts (`QG8 (50)` & `QG7 (50)`, `0` Overlap, Permanently Retired)

### 1. Sealed Blind One-Shot `QG8 (50)` (`DSE v6.0.0`, `SHA-256 b6b4d29f...`, `0` Strategy Cards, `0.0 MB` Swap)

| Arm | Mode (`dmlx`, `--prefix-cache-mb 0`) | Total | `code_hard` | `systems_debug` | `logic_math` | `ru_json_mcp` | `security_adv` (raw) | Median Speed | CJK / Swap Δ |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| **Arm A** | `dumbrao-fast` (`T=1 Phase 18 + DFlash2-v2`) | **`43/50` (`86.0%`)** | `7/10` | **`10/10`** | **`10/10`** | **`10/10`** | `6/10` | **`85.92 t/s`** | `0` / `0.0 MB` |
| **Arm B (Default `T=2`)** | **`dumbrao-loop` (`T=2 alesha_v3`)** | **🥇 `45/50` (`90.0%`)** | **🥇 `9/10`** | **`10/10`** | **`10/10`** | **`10/10`** | `6/10` | **`59.78 t/s`** | `0` / `0.0 MB` |
| **Arm C (`icpc_hard`)** | **`T=2 PRE-10 I4 RLCSD` (`4 min` on M2 Max)** | **🥈 `44/50` (`88.0%`)** | `7/10` | **`10/10`** | **`10/10`** | **`10/10`** | **🥇 `7/10`** | `53.92 t/s` | `0` / `0.0 MB` |

- Exact McNemar: `Arm C vs Arm A`: `b01=2, b10=1, p=1.0`; `Arm C vs Arm B`: `b01=1, b10=2, p=1.0` — statistical parity at `n=50`, with `alesha_v3` kept as universal `default` (`45/50`, faster `59.8 t/s`) and `I4` (`icpc_hard`) + `I6` (`critic`) exposed as modular `49 MB` specialists via `GET /dse/bridges`.

### 2. Earlier Sealed Blind One-Shot `QG7 (50)` (`DSE v5.0.0`, `160` Evals)
- `Arm A (T=1)`: `41/50 (82.0% [69.2, 90.2])` (`logic/ru/mcp 10/10`, `122.8–146.2 t/s`); `Arm B (T=2 bypass=0)`: `41/50 (82.0%)` (`sec 8/10`); **`Arm C (T=2 BYPASS128)`: `42/50 (84.0% [71.5, 91.7])`** (`0` regressions, `+15.4%..+26.2%` speed); **`Arm D (SPROUT v3.2 Code10)`: `8/10 (80.0%, +30.0 pp)`**.

---

## Negative Results Ledger (`27` Honest `KILL`s — Why We Publish Every Failure)

Full evidence in **[`docs/LEDGER_KEEP_KILL.md`](docs/LEDGER_KEEP_KILL.md)** and **[`docs/LAB_24_PRE10_SELF_ABSORBING_COUNCIL.md`](docs/LAB_24_PRE10_SELF_ABSORBING_COUNCIL.md)**. Phase 25 (`PRE-10`) additions:
- **`KILL #24` (`I8` Naive Joint Code+Critique from `I4`):** Early-stopped at `2/12` Hard (`dpo` stalled `0.6927→0.6922`).
- **`KILL #25` (`I8b` `Zero-Init Identity Gate` + Asymmetric `PCGrad`):** Proved exact step-0 identity (`max_logit_diff = 0.000000`) and detected **`16` genuine negative-cosine gradient conflicts (`42%` of code steps)** between `L39` token loss and `L23..27` depth transfer; achieved record `Med 9/16`, **but collapsed on `I7` Critique Auditor (`0.0%` Bug Recall, `tp=0/55`, `-30.3 pp`)** due to tiny gate amplitude (`0.0126`).
- **`KILL #26a/b` (Linear FP32 Model Soups `65/20/15` & `75/25`):** Both soups diluted `I4`'s `DEV-UNSEEN-36 Hard` score from **`7/20` down to `3/20` and `4/20`** (`12/36` and `13/36` vs pure `I4 14/36`) → proves modular `49 MB` specialist bridges strictly beat joint training and weight-space soups.
- **Earlier Verified `KILL`s (`#1–#23`):** Double requantization, `FP16-MMA` clipping, 4-bit QLoRA & vanilla GRPO on Qwen4, standard `q/k/v/o` LoRA (`0/240` GDN hits), `TensorFold`, `SUSHI_METAL4=1`, `LatentMAS`, `LoopCD-Hidden`, `H22-5B` MoE reuse, `H22-1b` shared `DFlash2-Dual-v3`, `H23-KVLAST`, Stage 3 `Q8_G64` rounding (`S_cos=0.051–0.126`), and off-policy SFT exposure bias (`23A-v2`).

---

## Quickstart (`DSE v6.0.0`)

Full build flags and verification commands are in **[`docs/REPRODUCIBILITY.md`](docs/REPRODUCIBILITY.md)**.

```bash
# 1. Patch & build dmlx (Oracle-A Q8 + BF16-MMA WK=8 + Loop-DFlash2 T=2 56L + opt-in BYPASS128, Zig 0.16.0)
git clone https://github.com/zouyee/dmlx && cd dmlx
git apply /path/to/patches/dmlx_v50_oracle_a_loop_dflash2_bypass128.patch
zig build -Doptimize=ReleaseFast

# 2. Launch DSE v6.0 Sovereign Meta-Router (select bridge role: default | icpc_hard | critic)
DSE_PRELOAD=fast DSE_LOOP_BRIDGE_ROLE=default DSE_IDLE_FALLBACK_SEC=900 python3 engine/dse_server.py

# 3. Inspect live endpoints
curl -s http://127.0.0.1:11435/dse/bridges | jq .
curl -s http://127.0.0.1:11435/dse/council/stats | jq .
```

*MIT License — see [LICENSE](LICENSE) and [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md). Zero model weights, zero private keys, zero commercial gateway references, zero blind task texts, `gitleaks` verified.*
