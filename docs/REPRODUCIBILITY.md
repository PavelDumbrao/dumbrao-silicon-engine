# Reproducibility & Verification Guide

This guide documents how to reproduce every kernel patch, quantized checkpoint, speculative drafter, and benchmark result reported for **Dumbrao Silicon Engine (`DSE v3.1`)** on Apple Silicon 64 GB — with **zero proprietary weights or private credentials**.

---

## 1. Exact Reference Environment

| Component | Version / Spec |
|---|---|
| **Hardware** | MacBook Pro 14" Apple M2 Max (`Mac14,5`, `applegpu_g14s`, 12 CPU / 30 GPU, `400 GB/s`, NO NAX, `64 GiB` UMA, `1 TB` NVMe) |
| **OS** | macOS 26.2+ / Metal 3 (`SUSHI_METAL4=0` on Apple8) |
| **Toolchains** | Zig `0.16.0` (for `dmlx-Mixed v4`), Zig `0.17.1` (for `DSV41X-Sushi v2.0`, zero-Xcode Runtime MSL JIT), Python `3.12+` (Homebrew) |
| **Upstream Base Commits** | `zouyee/dmlx` (`40045e4`) + `patches/dmlx_mixed_oracle_a_v4.patch`; `beamivalice/sushi` (`2.0.0-preview3` / `3cb5ba6`) + `patches/dsv41x_sushi_v2.patch` |
| **Public Base Checkpoints** | `nokeepai/Qwen4-35B-A3B-Unbound-MLX-4bit` + selective Q8 HTTP-Range from `nokeepai/Qwen4-35B-A3B-Unbound-MLX-8bit`; `peter21581/DeepSeek-V4.1-Flash-1214-Abliterated-Sushi-STQ-1.75bpw` |

---

## 2. Step-by-Step Build & Setup

### Step A — Build `dmlx-Mixed v4` (Oracle-A Q8_G64 + BF16-MMA WK=8)
```bash
git clone https://github.com/zouyee/dmlx && cd dmlx
git apply /path/to/dumbrao-silicon-engine/patches/dmlx_mixed_oracle_a_v4.patch
zig build -Doptimize=ReleaseFast
# Binary: ./zig-out/bin/dmlx
```

### Step B — Build 1-Shot Oracle-A Checkpoint (`20.95 GiB` RSS, `-95%` Download)
```bash
# 1. Download 1-shot Q4 base
hf download nokeepai/Qwen4-35B-A3B-Unbound-MLX-4bit --local-dir ./q4-base

# 2. Download ONLY 2.774 GiB (1,818 Q8 dense tensors) out of 56.62 GiB via HTTP-Range
python3 scripts/fetch_q8_selective.py

# 3. Repack Q4 base to dmlx format and splice 162 Oracle-A Q8 matrices
python3 scripts/convert_nokeepai_to_dmlx.py
python3 scripts/build_dmlx_mixed_oracle_a.py
```

### Step C — Train On-Policy `DFlash2-Pavel-v2` Drafter (Optional, `+16.0%` Live Speedup)
```bash
python3 scripts/build_dflash2_v2_prompts.py
python3 scripts/train_dflash2_v2.py
python3 scripts/bench_dflash2_v2_ab.py
```

### Step D — Build `DSV41X-Sushi v2.0` (Zero-Xcode Runtime MSL JIT, 552B @ `34.5 tok/s`)
```bash
git clone https://github.com/beamivalice/sushi && cd sushi
git apply /path/to/dumbrao-silicon-engine/patches/dsv41x_sushi_v2.patch
zig build -Doptimize=ReleaseFast -Dno-metallib=true
```
> **552B Tuning Profiles vs. Optional Recovery LoRA:** All non-weight cache & U-curve bias profiles (`bias_u_balanced.txt`, `bias_u_turbo_safe.txt`, `bias_dual_safe.txt`, `cache_profile_l2039_balanced.json`) are committed under [`profiles/`](../profiles/) and work out-of-the-box with the public `peter21581/DeepSeek-V4.1-Flash-1214-Abliterated-Sushi-STQ-1.75bpw` checkpoint (`profile: "deepseek"`). The `deepseek-forge` / `deepseek-turbo` profiles additionally mount an optional folded `k5-recovery-v2` LoRA (`1.35 GB`, trained on Colab A100 — not included in this zero-weights repo); omit `--loop` to run stock 552B with our Metal 3 / SMAT / MARKOV_Q8 / LRU / H14 optimizations directly.

### Step E — Launch `DSE v3.1` Sovereign Meta-Router
See [`config.example.env`](../config.example.env) for all portable environment variables (`DSE_HOME`, `DSE_MODELS_DIR`, `DSE_DMLX_BIN`, `DSE_SUSHI_BIN`, `DSE_PROFILES_DIR`).
```bash
cp config.example.env ~/.dse.env && source ~/.dse.env
python3 engine/dse_server.py
# OpenAI API:    http://127.0.0.1:11435/v1/chat/completions
# Anthropic API: http://127.0.0.1:11435/v1/messages
# SPROUT Solve:  http://127.0.0.1:11435/dse/sprout/solve
# Doctor HUD:    http://127.0.0.1:11435/dse/doctor
```

---

## 3. Running Verification Suites & Claim-to-Artifact Map

| Claim | Benchmark Script | Raw Recorded Artifact |
|---|---|---|
| `QG5` `88/100` raw (`~91` w/ SG), `0 MB` swap | `benchmarks/run_qg6.py` (pattern) | [`results/phase13_qg5_dmlx_mixed_v4.json`](../results/phase13_qg5_dmlx_mixed_v4.json) |
| Locked Blind `QG6` `43/50` (`45/50` w/ SG, `code 9/10`, `mcp 10/10`) | `benchmarks/run_qg6.py` + `benchmarks/qg6_tasks.py` | [`results/phase13_qg6_dmlx_mixed_v4.json`](../results/phase13_qg6_dmlx_mixed_v4.json) |
| `200,005`-tok Russian Needle `3/3` @ `23.63 GiB`, `0.0 MB` swap | `benchmarks/test_dmlx_mixed_200k_needle.py` | [`results/phase13_200k_needle.json`](../results/phase13_200k_needle.json) |
| `DFlash2-Pavel-v2` `+16.03%` paired 1-vs-1 A/B | `scripts/bench_dflash2_v2_ab.py` | [`results/phase14_dflash2_v2_ab.json`](../results/phase14_dflash2_v2_ab.json) |
| `N=2/N=4` concurrency, `Secret Guard v3.0`, Anthropic `tool_use` | `benchmarks/test_phase15_dse_v3_stress.py` | [`results/phase15_dse_v3_stress.json`](../results/phase15_dse_v3_stress.json) |
| Live `552B → 20.9 GiB` `Idle Fallback` (`0.0 MB` swap; tested at `12s` threshold, prod default `900s`) | `benchmarks/test_phase15_idle_fallback.py` | [`results/phase15_idle_fallback.json`](../results/phase15_idle_fallback.json) |
| `DSV41X-Sushi v2.0` `552B` `QG2 17/17` & `114K` Needle (`0.0 MB` swap) | `patches/dsv41x_sushi_v2.patch` + `profiles/` | [`results/phase8_dsv41x_552b_qg2_summary.json`](../results/phase8_dsv41x_552b_qg2_summary.json), [`results/phase9_dsv41x_552b_needle114k_summary.json`](../results/phase9_dsv41x_552b_needle114k_summary.json) |
| `3/3` Multi-turn Coding Agents E2E (`19.4s`, `0 ₽`) | `benchmarks/test_phase16_coding_agents_e2e.py` | [`results/phase16_coding_agents_e2e.json`](../results/phase16_coding_agents_e2e.json) |
| `SPROUT` (`2/6→5/6`, `6/6` retry), `OfficePack 23×`, Advisors & Media Proxy | `benchmarks/test_phase17_dse_v31.py` | [`results/phase17_dse_v31_cert.json`](../results/phase17_dse_v31_cert.json), [`results/phase17_cascade_verify.json`](../results/phase17_cascade_verify.json) |
| **`502,477`-tok 8-Needle Russian MRCR** (`7/8 = 87.5%`, `41.02 tok/s`, `26.41 GiB`, `0.0 MB` swap) | `benchmarks/test_dmlx_mixed_512k_needle.py` | [`results/phase17_512k_needle.json`](../results/phase17_512k_needle.json) |
| **Native `Loop-DFlash2` (`T=2` 56L `96.6 t/s`, `2.35×`, `n=70` McNemar `p=1.000`)** | `patches/dmlx_v41_oracle_a_and_loop_dflash2.patch` | [`results/phase22_loop_dflash2_cert.json`](../results/phase22_loop_dflash2_cert.json), [`results/phase22_loop_dflash2_70task_mcnemar.json`](../results/phase22_loop_dflash2_70task_mcnemar.json) |
| **`SPROUT v3.2` 5-Branch Cascade (`64/70 = 91.4%`, `94.1%` valid, `McNemar p=0.003906`, `p50=2.85s`)** | `engine/dse_v2/sprout_agent.py` | [`results/phase22_sprout_v32_70tasks_cert.json`](../results/phase22_sprout_v32_70tasks_cert.json) |
| **Honest `KILL`s (`H22-5B` `92.02%` SLC overlap & `H22-1b` `DFlash2-Dual-v3` `-4.82%` RU)** | `docs/LEDGER_KEEP_KILL.md` | [`results/phase22_h22_5b_moe_overlap_kill.json`](../results/phase22_h22_5b_moe_overlap_kill.json), [`results/phase22_h22_1b_dual_v3_ab_kill.json`](../results/phase22_h22_1b_dual_v3_ab_kill.json) |

---

## 4. Security & Zero-Leak Verification
```bash
gitleaks detect --source . --no-git --config .gitleaks.toml
python3 -m py_compile engine/dse_server.py engine/dse_v2/*.py scripts/*.py benchmarks/*.py
```
