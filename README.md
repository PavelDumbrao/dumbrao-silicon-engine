# Dumbrao Silicon Engine (`DSE v4.1`)

> **Running a `21.1 GiB` `98–136 tok/s` Qwen4-35B-A3B (`dmlx-Mixed v4` + `DFlash2-Pavel-v2` + Native Zig/Metal `Loop-DFlash2` 56-Layer Speculative Recurrent Depth @ `87.7–96.6 tok/s` [peak `112.5 t/s`, `2.35×`!] + `SPROUT v3.2` `64/70 = 91.4%` [`94.1%` valid, `McNemar p = 0.0039`!] + `502K` `7/8` Needle @ `26.41 GiB`) AND a `552B` DeepSeek-V4.1 at `34.5 tok/s` (`2.9×` over stock) with `0.0 MB` Swap and Native OpenAI + Anthropic `/v1/messages` Tool-Calling on a Single 14" MacBook Pro M2 Max 64 GB.**

[![Platform](https://img.shields.io/badge/Apple%20Silicon-M2%20Max%2064GB%20(Apple8)-black?logo=apple)]()
[![Zero Swap](https://img.shields.io/badge/NVMe%20Swap%20Delta-0.0%20MB%20Verified-brightgreen)]()
[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)
[![Clean-Room OSS](https://img.shields.io/badge/Weights%20%26%20Secrets-0%20Committed%20(gitleaks%20clean)-success)]()

**[🇷🇺 Русская версия README (README_RU.md)](README_RU.md)** · **[Architecture](docs/ARCHITECTURE.md)** · **[Apple8 Metal Physics](docs/APPLE8_METAL_PHYSICS.md)** · **[Complete Benchmarks](docs/BENCHMARKS_COMPLETE.md)** · **[KEEP / KILL Ledger](docs/LEDGER_KEEP_KILL.md)** · **[Qwen4 RL & 512K Roadmap](docs/QWEN4_RL_512K_ROADMAP.md)** · **[Reproducibility](docs/REPRODUCIBILITY.md)**

---

## Why We Built This

Most Apple Silicon LLM showcases assume either a **128–512 GB Mac Studio** or an **M5 Max with NAX matrix units**. We wanted to know how far we could push a real everyday **14" MacBook Pro M2 Max 64 GB** (`applegpu_g14s`, 30 GPU cores, `400 GB/s`, **no NAX**, `51.84 GiB` Metal working set) — while keeping browser, IDE, Zoom, and Telegram open with **zero swap thrashing** and **zero cloud bills**.

Across **22 experimental phases**, we benchmarked 10 models, profiled Apple8 Metal hardware limits down to the register-spill cliff, wrote custom Zig/Metal kernels for both `zouyee/dmlx` (including native 56-layer Speculative Recurrent Depth `Loop-DFlash2`!) and `beamivalice/sushi`, trained custom BF16 RL / on-policy speculative drafters & A100 recovery LoRAs, and recorded **every win AND every dead end (19 honest `KILL`s)** in full transparency.

---

## Headline Verified Results (MacBook Pro 14" M2 Max 64 GB)

| Local Engine / Profile | Model & Innovation | Active RAM | Cold Load | Coding & Quality Gate | Long Context | Decode Speed | Swap Delta |
|---|---|---:|---:|---|---|---:|---:|
| **`fast` (24/7 Default, `T=1`)** | **`Qwen4-35B-A3B-Unbound`** — `dmlx-Mixed v4` (`Oracle-A` 162 Q8 + `BF16-MMA WK=8`) + Phase 18 BF16 RL + `DFlash2-Pavel-v2` | **`21.56 GiB`** *(`-12 GiB` vs oMLX, `64%` RAM free!)* | **`2.89–3.54 s`** *(`5.9×` faster!)* | **`QG5 91/100`** (`CI [83.8, 95.2]`, `ru 20/20`, `mcp 20/20`, `logic 19/20`); Blind **`QG6 46/50`** (`CI [81.2, 96.8]`, `code 9/10`, `logic 10/10`, `mcp 10/10`) | **`200K` `3/3`** (`23.6 GiB`); **`502,477 tok` 8-Needle `7/8 (87.5%)`** @ **`26.41 GiB` & `41.02 t/s`!** | **`98.2–103.9 t/s`** 5-axis med / **`133.8–135.6 t/s`** code (peak `152.2 t/s`) | **`0.0 MB`** |
| **`dumbrao-loop` (Native `Loop-DFlash2` `T=2`, 56L)** | **Speculative 56-Layer Recurrent Depth** (`44.5 MiB` Zero-LoRA bridge + `DFlash2` + `ReplaySSM` Pass-0/Pass-1 atomic rollback, `0 ms` switch!) | **`21.12 GiB`** *(`+0.12 GiB` over `T=1`!)* | **`0 ms`** *(same resident weights)* | Single-pass **`QG5 92/100`** (`-6.9%` tok/solved); **`n=70` Exact McNemar `p = 1.000`** (`56/70 = 80.0%`, Blind **`QG6_Code10 10/10 = 100%`**!) | `100%` bit-exact `T=1 → T=2(spec) → T=1` state isolation | **`87.7–96.6 t/s`** code (**`2.17×–2.35×`**, peak **`112.52 t/s`!**) | **`0.0 MB`** |
| **`fast + SPROUT v3.2`** (`POST /dse/sprout/solve`) | 5-Branch Verifier Cascade (`T=1 → Clean T=2 → Error-Only T=2 → Surgical Debug-Patch T=2 → Bounded Plan→Code T=2`) + Workspace/Git Rollback | `21.12 GiB` | Instant (`23×` `OfficePack` warm TTFT: **`0.329s`**) | **`ALL_70`: `55/70 (78.6%)` → `64/70 (91.4%, CI [82.5, 96.0], +12.9 pp, McNemar p = 0.0039!!)`** (`64/68 = 94.1%` valid!); `QG5_Code20` **`18/20 (90%)`**, Blind `QG6_Code10` **`10/10 (100%)`**, `QG4_Code40` **`36/40 (90%)`** (`$0`) | Zero swap, `0%` thermal throttle, zero `2048`-tok `<think>` cutoffs | **`2.85 s` p50** / `7.51 s` mean wall / task (`QG4 p90 9.81s`, `-53%`!) | **`0.0 MB`** |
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

0. **Native Zig/Metal `Loop-DFlash2` (`T=2`, 56-Layer Speculative Recurrent Depth) + `SPROUT v3.2` (`patches/dmlx_v41_oracle_a_and_loop_dflash2.patch`):**
   Wires `DFlash2` speculative decoding + `ReplaySSM` atomic Pass-0/Pass-1 `GDN+Conv+KV` rollback directly on top of our 6 fused `q4_loop_*` Metal kernels (`44.5 MiB` resident Zero-LoRA bridge, **zero edits to stock `T=1` shaders**). Accelerates 56-layer `T=2` from `41.03 tok/s` to **`96.55 tok/s` (`2.353×`, peak `112.52 tok/s`!)** on hard code (`87.73 tok/s` / `2.167×` across `n=70`, **`McNemar exact p = 1.000`**, **`10/10` on Blind `QG6_Code10`**) at `+0.12 GB` RSS and `0.0 MB` swap! Paired with our 5-branch **`SPROUT v3.2`** cascade (`B1 T=1 → B2 Clean T=2 → B3 Error-Only T=2 → B4 Surgical Debug-Patch T=2 → B5 Bounded Plan→Code T=2`), local coding jumps from `55/70 (78.6%)` to **`64/70 (91.4%, McNemar p = 0.003906!!; 64/68 = 94.1% mathematically valid)`** with **`p50 = 2.85s`**, **`10/10` Blind `QG6_Code10`**, and **`0.0 MB` swap**!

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
   Full documentation of **19 verified dead ends** (double requantization, `FP16-MMA` clipping, 2-branch tree verify on 30-GPU Apple8, merging LoRA into quantized `dmlx`, `TensorFold` vs `oMLX` `-45%`, `SUSHI_METAL4=1` `-2.5×`, `LatentMAS`, `LoopCD-Hidden`, `H22-5B` Pass-1 MoE reuse [`92.02%` SLC overlap already natural!], `H22-1b` shared `DFlash2-Dual-v3` [`-4.82%` `T=2` RU], etc.).

---

## Quickstart

Full reproduction instructions (build flags, Zig versions, selective HTTP-Range Q8 downloader, and verification commands) are in **[docs/REPRODUCIBILITY.md](docs/REPRODUCIBILITY.md)**.

```bash
# 1. Patch & build dmlx v4.1 (Oracle-A Q8 + BF16-MMA WK=8 + Native Loop-DFlash2 T=2 56L, Zig 0.16.0)
git clone https://github.com/zouyee/dmlx && cd dmlx
git apply /path/to/patches/dmlx_v41_oracle_a_and_loop_dflash2.patch
zig build -Doptimize=ReleaseFast

# 2. Build 1-shot Oracle-A checkpoint (pulls only 2.77 GiB of Q8 tensors!)
python3 scripts/fetch_q8_selective.py
python3 scripts/convert_nokeepai_to_dmlx.py
python3 scripts/build_dmlx_mixed_oracle_a.py

# 3. Launch DSE v4.1 Sovereign Meta-Router (OpenAI + Anthropic /v1/messages + Loop-DFlash2 + SPROUT v3.2)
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
