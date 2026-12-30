# Complete Scientific KEEP / KILL Ledger (Phases 1–17, Apple M2 Max 64 GB)

> **Policy:** Every hypothesis in this project was either **KEPT** based on reproducible end-to-end live measurements (`QG2` / `QG4` / `QG5` / locked blind `QG6` / `200K–512K` Needle / `swap_delta_mb == 0.0`) or **KILLED** with exact evidence so future Apple Silicon engineers never waste weeks repeating dead ends.

---

## KEEP — Verified Production Wins

| # | Innovation | Phase | Measured Gain on M2 Max 64 GB | Raw Evidence |
|---:|---|---:|---|---|
| 1 | **Oracle-A Selective `Q8_G64` (`162` dense matrices = `+0.71 GiB`) + `BF16-MMA WK=8` (`dmlx-Mixed v4`) + Native `512K` Lazy PagedKvStore** | P13/17 | **`20.95 GiB` RSS (`-13 GiB` vs oMLX)**, **`2.89–3.54s` load (`5.9×`)**, `QG5 88/100` (`~91` est. w/ SG), blind **`QG6 code 9/10 @ 109–132 tok/s`**, `mcp 10/10`, **`200K` `3/3` (`23.6 GiB`)**, **`502,477`-tok 8-Needle `7/8 (87.5%)` @ `26.41 GiB` & `41.02 tok/s`** (`0` Draft-KV Tax, `0.0 MB` swap) | `results/phase13_*.json`, `results/phase17_512k_needle.json` |
| 2 | **HTTP-Range Selective Q8 Fetcher (`fetch_q8_selective.py`)** | P13 | Pulls `2.774 GiB` (`1,818` tensors) from `56.62 GiB` HF checkpoint (**`-95.1%` bandwidth**, `0 CU`) | `scripts/fetch_q8_selective.py` |
| 3 | **`DFlash2-Pavel-v2` On-Policy Drafter** (720 leak-free trajectories from frozen `dmlx-Mixed v4`, `49,152` active vocab, taps `[19, 23, 27, 31, 35]`) | P14.1 | Offline `248K val E_k8 3.926 → 4.319` (`ru +14.8%`); live paired A/B **`+16.03%`** overall (`logic +35.1%`, `json +8.4%`, `code -0.3%`, `ru -2.7%`, `exact 2/20`), `0.0 MB` swap | `results/phase14_dflash2_v2_ab.json` |
| 4 | **`SPROUT` Paired Context + Workspace/Git Checkpointing (`sprout_agent.py`)** | P17 | Hard Python coding suite: greedy Pass@1 **`2/6 (33.3%)` → `5/6 (83.3%)` (`+50.0 pp`)** locally (`0 ₽`), plus 6th task (`LFUCache`) solved locally on 2-branch retry; live workspace bugfix PASS in `1.78s` | `results/phase17_dse_v31_cert.json`, `results/phase17_cascade_verify.json` |
| 5 | **Persistent `OfficePack v3.0` on `dmlx-Mixed v4` + `ENGRAM 3-Store` (`<= 512 tok` cap)** | P17 | Cold TTFT **`7.553s` → Warm `0.329s` (`23.0×` speedup)** on `4,409` tokens (`H4` fingerprint bound); `ENGRAM` strictly capped at `436–484` tok (`<= 512`) | `results/phase17_dse_v31_cert.json` |
| 6 | **Sovereign Advisor Bridge (`Opus 5.6` / `Gemini 4 Neon`) + Auto-Media Proxy (`Gemini 4 Helium`) + Privacy Guard** | P17 | Live `advisor-opus` `200 OK`, `advisor-neon` `200 OK`, Auto-Media PNG proxy `200 OK` (`0 MB` local Vision RAM), `X-DSE-Local-Only: 1` strictly `403 BLOCKED` | `results/phase17_dse_v31_cert.json`, `results/phase17_cascade_verify.json` |
| 7 | **DSE v3.0 Meta-Router: `Idle Fallback` Daemon, `tool_choice` Shim, `Secret Guard v3.0`, `H4` Fingerprint** | P15–16 | Live 552B → `20.9 GiB` auto-unload (`0.0 MB` swap); Anthropic `/v1/messages` `3/3` coding agents E2E in `19.4s`; `0/10` exfil leaks, `0` benign FP | `results/phase15_*.json`, `results/phase16_*.json` |
| 8 | **`DSV41X-Sushi v2.0` (`552B` DeepSeek-V4.1): Metal 3 + Non-NAX `SMAT` + `MARKOV_Q8` + `LAYER_TOPK=5` + Joint Slot-Bias Duality + Pure `LRU` + A100 `k5-recovery-v2-folded` + `H14` Hysteresis** | P1–12 | **`12.1 → 34.51 tok/s` (`2.85×` vs stock!)**, **`17/17 (100% ALL_OK, code 4/4 > stock 3/4)`**, GOLD `KLD 0.030`, `262K` ctx (`232,917`-tok Needle `5/5`), `--vision-dynamic` (`0 B` at rest), `0.0 MB` swap | `patches/dsv41x_sushi_v2.patch` |
| 9 | **Zero-Xcode Runtime MSL JIT Build (`Zig 0.17.1`, `-Dno-metallib=true`)** | P2 | Compiles custom Sushi fork on macOS without Xcode.app (`0 B` overhead after PSO warmup) | `patches/dsv41x_sushi_v2.patch` |
| 10 | **Preserved Rollback Anchor `oMLX Mixed48` (`fast-omlx`)** | P10–12 | `33.66 GiB`, `88/100 (91/100 w/ SG)` `QG5`, `46/50` `QG6`, `245K` 5-depth Needle (`affine8`), native local Vision | `engine/dse_server.py` |

---

## KILL / REJECTED — Verified Dead Ends (Do NOT Repeat!)

| # | Rejected Hypothesis | Phase | Exact Measured Failure Mode | Lesson Learned |
|---:|---|---:|---|---|
| 1 | **Double Requantization (`BF16 → Mixed48 → Q4_G64`)** | P12 | Dropped `QG5` `88 → 82/100`, `QG6 code` `9/10 → 3–5/10` | Always quantize **1-shot directly from BF16** |
| 2 | **`FP16-MMA` for Qwen4 Q8 dense layers (even with `2^10` dyadic scale shift)** | P13 | Fast (`144 t/s`), but `half` activation clipping dropped blind `QG6 code` `9/10 → 6/10` | Qwen4 dense projections require **`BF16-MMA WK=8`** |
| 3 | **Merging OPD LoRA directly into Quantized `dmlx` (`14.3`)** | P14 | Re-introduces double-requant loss (`dequant → +BA → requant`) | Train LoRA **strictly on native BF16** (`lora_merge_aware: bf16`), then 1-shot quantize |
| 4 | **2-Branch Tree Speculative Verify (`14.2`) on 30-GPU Apple8 (`NO NAX`)** | P14 | Memory-bandwidth bound; extra verify rows hurt net `tok/s` | Stay single-chain speculative (`DFlash2`) on 30-GPU Apple8 |
| 5 | **Dropping Early Tap `L19` in `DFlash2` (`L38` experiment)** | P14 | Better offline loss, **`-5% to -12%` worse live `tok/s`** | Keep exact taps **`[19, 23, 27, 31, 35]`** |
| 6 | **Vanilla `GRPO` without `BDRL` / 4-bit QLoRA on `Qwen4-35B-A3B`** | P17 | Literature + community proof: 4-bit QLoRA kills `76–86%` of RL deltas; vanilla GRPO drops `pass^4` by `-12.5 to -14.5 pp` | Use `BF16` + `OPSD` + `GSPO + BDRL (N=8)` + `MoE-Sieve` |
| 7 | **Standard Transformer LoRA targets (`q/k/v/o`) on `Qwen4-35B-A3B`** | P17 | Hits **`0 / 240`** Gated DeltaNet (`linear_attn`) projections; `.indexer.*` gets zero gradient | Must target `in_proj_qkv, in_proj_z, in_proj_a, in_proj_b, out_proj` + freeze `.indexer.*` & `PLE` |
| 8 | **Answer-First SFT LoRA (`H3`/`H11`, Colab A100 `5.42 CU`)** | P10 | Dropped `QG3` `47/50 → 42/50` (off-policy guessing trap + brevity collapse) | Never SFT-warm-up strong Qwen4 models; use `Derive-First` + `OPSD`/`RLVR` |
| 9 | **`TensorFold` vs `oMLX` on Apple8 (`NO NAX`)** | P10 | `oMLX` beat `TensorFold` by **`+44.9%`** (`86.19` vs `58.41 tok/s`) on identical Mixed48 weights | Benchmark on target silicon; M5 NAX results don't transfer to M2 Max |
| 10 | **Qwen4 `2-bit ALS PLE` & `mtp_adaptive_max_depth >= 4`** | P8–9 | `2-bit PLE` triggered factual self-doubt loops; `d=4/5` dropped `75.7 → 69.8/62.7 tok/s` | Use `3-bit g64 ALS PLE` + default `d=3` (or `dmlx` `DFlash2`) |
| 11 | **Apple8 `SUSHI_METAL4=1`, `NSG=8/16` Fused Kernels, `HC_FN_F16=1`** | P1–7 | Metal 4 slowed DSpark `2.5×`; `NSG=8/16` lost `-2.65..-3.19 tok/s`; `HC_FN_F16` degraded Sinkhorn KLD `+0.021` | Keep `SUSHI_METAL4=0`, stock `NSG=4`, FP32 Sinkhorn |
| 12 | **DeepSeek `DSPARK_ROWS=8`, `PREFILL_TOP_P`, `dsk=1`, Flat `bias=max` (`preview3`), `DSpark R4 King v4`** | P3–9 | `ROWS=8` crashed `-30%`; `PREFILL_TOP_P` spiked KLD `2.4–4.7×`; `bias=max` broke `json_tools`; `King v4` honest confidence reduced draft rounds under `SURV_CUTOFF` | Use adaptive rows + `SURV=0.45` + `dsk=2` + numeric U-curve `bias_dual_safe` |
| 13 | **`Looped-Qwen3.8` (`--loop-depth 2/3`) & `Qwen3.8 --mtp-min-depth 4`** | P1 | `-28.2%` speed, `131K → 64K` ctx, tools `8/8 → 6/8`; `w5` verify-width cliff (`16.3 → 45.5 ms/tok`) | Keep `--no-loop` and adaptive MTP on `Qwen3.8` |
| 14 | **`GLM-5.4-Uncensored-GSQ-RCO` (`185 GB`) on 64 GB Mac** | P9 | High quantization distortion (`KL 0.538`) + unverified offload on 64 GB UMA | Stick to `Qwen4-35B` (`21 GiB`) + `DeepSeek-V4.1` (`51.3 GiB`) |
| 15 | **Global `sysctl iogpu.wired_limit_mb` override on 64 GB** | P1 | Starves macOS `mmap`/SSD page cache; degrades streaming throughput | Keep macOS default `51.84 GiB` Metal limit |
