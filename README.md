# Dumbrao Silicon Engine (`DSE v4.0`)

> **Running a `21.5 GiB` `98–136 tok/s` Qwen4-35B-A3B (`dmlx-Mixed v4` + `DFlash2-Pavel-v2` + Native Zig/Metal `dmlx-loop` 56-Layer Recurrent Depth @ `43.5 tok/s` + `SPROUT v3` `90%` Hard Coding + `502K` `7/8` Needle @ `26.41 GiB`) AND a `552B` DeepSeek-V4.1 at `34.5 tok/s` (`2.9×` over stock) with `0.0 MB` Swap and Native OpenAI + Anthropic `/v1/messages` Tool-Calling on a Single 14" MacBook Pro M2 Max 64 GB.**

[![Platform](https://img.shields.io/badge/Apple%20Silicon-M2%20Max%2064GB%20(Apple8)-black?logo=apple)]()
[![Zero Swap](https://img.shields.io/badge/NVMe%20Swap%20Delta-0.0%20MB%20Verified-brightgreen)]()
[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)
[![Clean-Room OSS](https://img.shields.io/badge/Weights%20%26%20Secrets-0%20Committed%20(gitleaks%20clean)-success)]()

**[🇷🇺 Русская версия README (README_RU.md)](README_RU.md)** · **[Architecture](docs/ARCHITECTURE.md)** · **[Apple8 Metal Physics](docs/APPLE8_METAL_PHYSICS.md)** · **[Complete Benchmarks](docs/BENCHMARKS_COMPLETE.md)** · **[KEEP / KILL Ledger](docs/LEDGER_KEEP_KILL.md)** · **[Qwen4 RL & 512K Roadmap](docs/QWEN4_RL_512K_ROADMAP.md)** · **[Reproducibility](docs/REPRODUCIBILITY.md)**

---

## Why We Built This

Most Apple Silicon LLM showcases assume either a **128–512 GB Mac Studio** or an **M5 Max with NAX matrix units**. We wanted to know how far we could push a real everyday **14" MacBook Pro M2 Max 64 GB** (`applegpu_g14s`, 30 GPU cores, `400 GB/s`, **no NAX**, `51.84 GiB` Metal working set) — while keeping browser, IDE, Zoom, and Telegram open with **zero swap thrashing** and **zero cloud bills**.

Across **21 experimental phases**, we benchmarked 10 models, profiled Apple8 Metal hardware limits down to the register-spill cliff, wrote custom Zig/Metal kernels for both `zouyee/dmlx` (including native 56-layer Recurrent Depth `dmlx-loop`!) and `beamivalice/sushi`, trained custom BF16 RL / on-policy speculative drafters & A100 recovery LoRAs, and recorded **every win AND every dead end** in full transparency.

---

## Headline Verified Results (MacBook Pro 14" M2 Max 64 GB)

| Local Engine / Profile | Model & Innovation | Active RAM | Cold Load | Coding & Quality Gate | Long Context | Decode Speed | Swap Delta |
|---|---|---:|---:|---|---|---:|---:|
| **`fast` (24/7 Default, `T=1`)** | **`Qwen4-35B-A3B-Unbound`** — `dmlx-Mixed v4` (`Oracle-A` 162 Q8 + `BF16-MMA WK=8`) + Phase 18 BF16 RL + `DFlash2-Pavel-v2` | **`21.56 GiB`** *(`-12 GiB` vs oMLX, `64%` RAM free!)* | **`2.89–3.54 s`** *(`5.9×` faster!)* | **`QG5 91/100`** (`CI [83.8, 95.2]`, `ru 20/20`, `mcp 20/20`, `logic 19/20`); Blind **`QG6 46/50`** (`CI [81.2, 96.8]`, `code 9/10`, `logic 10/10`, `mcp 10/10`) | **`200K` `3/3`** (`23.6 GiB`); **`502,477 tok` 8-Needle `7/8 (87.5%)`** @ **`26.41 GiB` & `41.02 t/s`!** | **`98.2–103.9 t/s`** 5-axis med / **`133.8–135.6 t/s`** code (peak `152.2 t/s`) | **`0.0 MB`** |
| **`dumbrao-loop` (Native `dmlx-loop` `T=2`, 56L)** | **Zero-LoRA Recurrent-Depth Bridge** (`44.5 MiB` resident FP32, 6 fused Metal kernels, `0 ms` switch on same model!) | **`21.58 GiB`** *(`+0.02 GiB` over `T=1`!)* | **`0 ms`** *(same resident weights)* | Single-pass **`QG5 92/100`** (`CI [85.0, 95.9]`, **`code 15/20`**, `-6.9%` tok/solved!); Blind `QG6` `45/50` (`CI [78.6, 95.7]`) | `100%` bit-exact `T=1` state isolation verified across `>256`-tok chunks | **`43.47 t/s`** med (**`101.4%`** of `40/56` roofline; `+48%` vs Python MLX!) | **`0.0 MB`** |
| **`fast + SPROUT v3`** (`POST /dse/sprout/solve`) | 3-Stage Verifier Escalation (`T=1 → Clean T=2 → Diagnosed T=2`) + Workspace/Git Rollback | `21.58 GiB` | Instant (`23×` `OfficePack` warm TTFT: **`0.329s`**) | Hard `QG5_Code20`: `14/20` → **`18/20 (90.0%, +20.0 pp!)`**; Blind `QG6_Code10`: **`10/10 (100.0%)`** on 2-branch / `27/30 (90.0%)` combined 3-branch (`$0`) | Zero swap, `0%` thermal throttle over **`36.4 min`** continuous load | **`3.00–3.42 s`** med wall / task | **`0.0 MB`** |
| **`deepseek-turbo`** *(On-Demand + `Idle Fallback`)* | **`DeepSeek-V4.1-Flash-1214` (552B MoE)** — `DSV41X-Sushi v2.0` (`STQ-1.75bpw` + A100 LoRA v2 + Metal 3 + Non-NAX `SMAT` + `MARKOV_Q8` + `LRU` + Joint Slot-Bias Duality) | **`51.3 GiB`** *(auto-unloads back to `20.9 GiB` after 15m idle)* | `11.8 s` (`35.8s` switch) | **`QG2 17/17 (100% ALL_OK, code 4/4 > stock 3/4)`**; upstream 1.75bpw card: **`100%` MATH-500**, **`83.3–85%` LCB v6**, **`83%` MMLU-Pro**, uncensored | **`262K` ctx**, **`114K` (`1.35s` warm) & `232,917 tok` `5/5 PASS`**, `H14` Hysteresis | **`34.51 tok/s`** (**`2.85×`** vs stock `12.1`!) | **`0.0 MB`** |
| **`fast-omlx`** *(Rollback Anchor)* | `Qwen4-35B-A3B-Unbound-Mixed48-ple3b-mtpRU` (`oMLX`) | `33.66 GiB` | `17.0 s` | `QG5 88/100 (91/100 w/ SG)`, `QG6 46/50`, Native Local Vision | **`245,156 tok` `5/5 PASS`** (`affine8`) | `85–115 tok/s` (`N=8` `126.5`) | **`0.0 MB`** |

---

## System Architecture (`DSE v3.1`)

```mermaid
flowchart LR
    Agent["Coding Agents (Claude Code / OpenCode / Hermes)"] --> Router["DSE v3.1 Gateway (:11435) — OpenAI & Anthropic /v1/messages"]
    Router -->|"Default 24/7 (20.95 GiB)"| Fast["Qwen4-35B dmlx-Mixed v4 + DFlash2-v2 + OfficePack 23x"]
    Fast -->|"Hard Code -> SPROUT Rollback"| Sprout["SPROUT Verifier Loop (2/6 to 5/6..6/6 Local)"]
    Sprout -->|"Heavy Escalation"| Deep["DeepSeek-V4.1 552B DSV41X-Sushi v2.0 (34.5 t/s)"]
    Deep -->|"15m Idle Fallback"| Fast
    Router -->|"Image / Audio / Video (no secrets)"| Media["Auto-Media Proxy (Gemini 4 Helium -> Local Fallback)"]
    Router -->|"Top-5% Frontier Escalation"| Adv["Cloud Advisors: Opus 5.6 (Code) & Gemini 4 Neon (1M+ / UI)"]
```

---

## Seven Engineering Breakthroughs Inside This Repo

0. **Native Zig/Metal `dmlx-loop` (`T=2`, 56-Layer Recurrent Depth) + `SPROUT v3` (`patches/dmlx_v4_oracle_a_and_native_loop_t2.patch`):**
   Adds 6 fused Apple Metal kernels (`q4_loop_*`) and a `44.5 MiB` resident Zero-LoRA recurrence bridge (`L12..27` looped twice -> `56` effective layers) directly inside `dmlx` with **zero edits to stock `T=1` kernels** and **100% bit-exact `T=1 -> T=2 -> T=1` state isolation**. Runs at **`43.47 tok/s`** (`101.4%` of theoretical `40/56` layer roofline, `+48%` faster than Python MLX `28.0 t/s`), lifts `QG5` to **`92/100`** (`-6.9%` tokens/solved), and inside **`SPROUT v3`** (`T=1 → Clean T=2 → Diagnosed T=2`) jumps local `QG5_Code20` from `14/20` to **`18/20 (90.0%, +20.0 pp)`** (and `10/10` on blind `QG6_Code10` in 2-branch mode) with `0 ms` reload and `0%` thermal throttling across `36.4 min` of continuous GPU load!

1. **Oracle-A Minimal `Q8_G64` Mask (`+0.71 GiB`) + Apple8 `BF16-MMA WK=8` (`patches/dmlx_mixed_oracle_a_v4.patch`):**
   Plain 1-shot 4-bit `Qwen4-35B` dropped blind coding from `9/10` to `3/10`. Upgrading ONLY **162 dense matrices** (`self_attn`, `linear_attn/GDN`, `shared_expert`, `ple`) fetched selectively via HTTP-Range (`2.774 GiB` out of `56.62 GiB`) and writing custom `BF16-MMA WK=8` Metal kernels restored **`9/10` blind coding (`23/30` combined)** at **`20.95 GiB` RAM** (`-13 GiB` vs `oMLX`) — beating `FP16-MMA` (`20/30`), which silently clipped Qwen4 BF16 spikes even after `2^10` dyadic scale shifting!
2. **552B `DeepSeek-V4.1` `2.9×` Speedup Without M5 NAX (`patches/dsv41x_sushi_v2.patch`):**
   Hardware X-Ray proved MLA Attention/Indexer (`35.8%`), NOT NVMe SSD I/O (`0.0%` stall), was the bottleneck on M2 Max. Combining Metal 3 (`SUSHI_METAL4=0`), FP32 non-NAX `SMAT`, `MARKOV_Q8`, dead-stock layer release (`100 → 119` expert slots), pure `LRU` + Joint Slot-Bias Duality, `H14` Hysteresis (`ON>16384 / OFF<12288`), zero-Xcode Runtime MSL JIT, and an A100 `k5-recovery-v2` folded LoRA jumped `12.1 → 34.51 tok/s` while achieving **`17/17` (`100%`)** on our executable Quality Gate v2.
3. **On-Policy `DFlash2-Pavel-v2` Speculative Drafter (`scripts/train_dflash2_v2.py`):**
   Trained directly on 720 leak-free trajectories from frozen `dmlx-Mixed v4` (`49,152` active vocab, exact `[19, 23, 27, 31, 35]` taps): **`+16.03%`** live paired A/B speedup (`+35.1%` logic, `+8.4%` JSON, `+14.8%` Russian acceptance).
4. **SPROUT Paired Context + Workspace/Git Checkpointing (`engine/dse_v2/sprout_agent.py`):**
   Rolls back failed workspace edits AND discards bloated tracebacks while preserving the clean KV prefix — jumping our hard Python suite from **`2/6` → `5/6` (`+50.0 pp`, `6/6` locally solvable)** at `0 ₽`.
5. **Persistent `OfficePack v3.0` + `ENGRAM 3-Store` (`<= 512 tok`) + `Secret Guard v3.0`:**
   `23.0×` warm TTFT (`7.553s → 0.329s` on `4,409` tokens), orthogonal temporal memory capped at `<= 512` tokens, `0/10` secret exfiltration leaks, and strict `X-DSE-Local-Only: 1` cloud-egress block (`HTTP 403`).
6. **Honest Negative-Results Ledger (`docs/LEDGER_KEEP_KILL.md`):**
   Full documentation of **15 verified dead ends** (double requantization, `FP16-MMA` clipping, 2-branch tree verify on 30-GPU Apple8, merging LoRA into quantized `dmlx`, `TensorFold` vs `oMLX` `-45%`, `SUSHI_METAL4=1` `-2.5×` regression, `0/240` GDN LoRA target bug, vanilla GRPO `pass^4` collapse, etc.).

---

## Quickstart

Full reproduction instructions (build flags, Zig versions, selective HTTP-Range Q8 downloader, and verification commands) are in **[docs/REPRODUCIBILITY.md](docs/REPRODUCIBILITY.md)**.

```bash
# 1. Patch & build dmlx v4 (Oracle-A Q8 + BF16-MMA WK=8 + Native dmlx-loop T=2 56L, Zig 0.16.0)
git clone https://github.com/zouyee/dmlx && cd dmlx
git apply /path/to/patches/dmlx_v4_oracle_a_and_native_loop_t2.patch
zig build -Doptimize=ReleaseFast

# 2. Build 1-shot Oracle-A checkpoint (pulls only 2.77 GiB of Q8 tensors!)
python3 scripts/fetch_q8_selective.py
python3 scripts/convert_nokeepai_to_dmlx.py
python3 scripts/build_dmlx_mixed_oracle_a.py

# 3. Launch DSE v4.0 Sovereign Meta-Router (OpenAI + Anthropic /v1/messages + dumbrao-loop + SPROUT v3)
DSE_PRELOAD=fast DSE_IDLE_FALLBACK_SEC=900 python3 engine/dse_server.py
```

---

## Repository Map

- [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md) — `DSE v3.1` topology, SPROUT sequence flow, 3-tier cascade, Privacy Guard.
- [`docs/APPLE8_METAL_PHYSICS.md`](docs/APPLE8_METAL_PHYSICS.md) — M2 Max `applegpu_g14s` micro-architecture X-Ray & FP64 Metal kernel table.
- [`docs/BENCHMARKS_COMPLETE.md`](docs/BENCHMARKS_COMPLETE.md) — Full Phase 1–17 verified benchmarks & December 2026 cloud comparison.
- [`docs/LEDGER_KEEP_KILL.md`](docs/LEDGER_KEEP_KILL.md) — Complete KEEP vs. KILL / Rejected experiments ledger.
- [`docs/QWEN4_RL_512K_ROADMAP.md`](docs/QWEN4_RL_512K_ROADMAP.md) — Deep R&D roadmap (`OPSD` + `GSPO + BDRL`, GDN LoRA pitfalls, `512K` QSA physics).
- [`patches/`](patches/) — Clean `git diff` patches for `zouyee/dmlx` (`v4`) and `beamivalice/sushi` (`v2.0`).
- [`engine/`](engine/) — Portable `DSE v3.1` meta-router (`dse_server.py` + `dse_v2/`).
- [`scripts/`](scripts/) & [`benchmarks/`](benchmarks/) — Conversion, drafter training, blind `QG6`, `200K`/`512K` Needle, and Phase 15–17 certification suites.
- [`results/`](results/) — Raw JSON benchmark evidence directly backing every claim.

*MIT License — see [LICENSE](LICENSE) and [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md). Zero model weights, zero private keys, `gitleaks` verified.*
