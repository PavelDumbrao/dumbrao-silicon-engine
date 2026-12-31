# Complete Verified Benchmarks — Dumbrao Silicon Engine (`DSE v4.1`)

**Hardware:** MacBook Pro 14" Apple M2 Max (`Mac14,5`, `applegpu_g14s`, 12 CPU / 30 GPU cores, `400 GB/s`, Metal 3, NO M5 NAX, `64 GiB` Unified Memory, `51.84 GiB` Metal working set, `1 TB` Apple NVMe `6.08–7.21 GiB/s`).  
**Date:** December 31, 2026.  
**Reproducibility & Provenance Legend:**
- `[RAW JSON]` — Directly backed by a raw JSON log committed under [`results/`](../results/).
- `[UPSTREAM]` — Published on official/independent model cards or leaderboards (Artificial Analysis v5.1.1, Hugging Face `nokeepai`, `peter21581`, `arXiv:2608.30320`).
- `[INTERNAL]` — Measured in earlier lab phases prior to clean-room JSON export (summarized in [`engine/dse_server.py`](../engine/dse_server.py)).

---

## 1. Flagship Local Engine Comparison (M2 Max 64 GB)

| Engine / Profile | Active Model | Metal / RSS | Cold Boot | `QG5` (100 tasks) | Blind `QG6` (50 tasks) | Long Context Needle | Speed (Live Decode) | Swap Delta | Evidence |
|---|---|---:|---:|---:|---:|---|---|---:|---|
| **`fast` (DEFAULT 24/7)** `[RAW JSON]` | **`Qwen4-35B-A3B-Unbound`** (`dmlx-Mixed v4` Oracle-A 162 Q8 + `BF16-MMA WK=8` + `DFlash2-Pavel-v2`) | **`20.95 GiB`** (`-13 GiB` vs oMLX!) | **`2.89–3.54 s`** (`5.9×`!) | **`88/100`** raw (`~91/100` est. w/ SG¹; `logic 19/20`, `mcp 20/20`) | **`43/50`** raw (**`45/50`** re-verified w/ SG; **`code 9/10`**, **`mcp 10/10`**) | **`200K` `3/3`** (`23.6 GiB`); **`502,477 tok` 8-Needle `7/8 (87.5%)`** @ **`26.41 GiB` & `41.02 t/s`** | **`82.8–87.1 t/s`** 5-axis med / **`109–132 t/s`** code (`+16.03%` overall live A/B from `DFlash2-v2`²) | **`0.0 MB`** (`-89.3 MB`) | [`phase13_qg5`](../results/phase13_qg5_dmlx_mixed_v4.json), [`phase13_qg6`](../results/phase13_qg6_dmlx_mixed_v4.json), [`phase13_200k`](../results/phase13_200k_needle.json), [`phase17_512k`](../results/phase17_512k_needle.json), [`phase14_ab`](../results/phase14_dflash2_v2_ab.json), [`phase15_stress`](../results/phase15_dse_v3_stress.json) |
| `fast-omlx` (Rollback & Local Vision Anchor) `[INTERNAL]` | `Qwen4-35B-A3B-Unbound-Mixed48-ple3b-mtpRU` (`oMLX`) | `33.66 GiB` | `17.0 s` | `88/100 (91/100 w/ SG)` | `46/50` (`code 9/10 @ 83.9 t/s`) | **`245,156 tok` `5/5 PASS`** (`affine8`, `56.7 t/s`, `8.2s` warm restore) | `85–115 tok/s` (`N=4` `114.7`, `N=8` `126.5`) | `0.0 MB` | `engine/dse_server.py` |
| `dmlx` plain 1-shot `Q4_G64` *(baseline)* `[INTERNAL]` | `Qwen4-35B-A3B-Unbound` | `18.4 GiB` | `2.85 s` | `79/100` | `40/50` *(code collapsed `3/10`)* | `200K 3/3` (`23.0 GiB`) | `112.9` med / `166.3` code | `0.0 MB` | `docs/LEDGER_KEEP_KILL.md` |
| **`deepseek-turbo` (On-Demand Heavy Brain)** `[RAW JSON]` | **`DeepSeek-V4.1-Flash-1214`** (552B MoE Abliterated STQ-1.75bpw + A100 `k5-recovery-v2-folded`, `DSV41X-Sushi v2.0`) | **`51.3 GiB`** (auto-unloaded after 15m via `Idle Fallback`) | `11.8 s` (`35.8s` full switch) | `QG2`: **`17/17 (100% ALL_OK, code 4/4 > stock 3/4)`** | `KLD 0.060–0.080` (`6×` cleaner than v0.5) | **`114,102 tok` PASS** (`1.35s` warm SSD `#1661` restore) & `232,917 tok` `5/5` (`262K` ctx) | **`34.51 tok/s`** CoreGen (**`2.85×`** vs stock `12.1`), `38.98` LRU, `35.1` tools | **`0.0 MB`** | [`phase8_552b_qg2`](../results/phase8_dsv41x_552b_qg2_summary.json), [`phase9_552b_needle`](../results/phase9_dsv41x_552b_needle114k_summary.json), [`phase15_idle`](../results/phase15_idle_fallback.json) |
| `deepseek-forge` (`GOLD K=6`) `[RAW JSON]` | `DeepSeek-V4.1-Flash-1214` (552B, `uniform 117/119` slots + `TOP_P=0.90`) | `51.3 GiB` | `11.8 s` | `QG2`: **`16/17`** (exact stock parity, `know 5/5`, `logic 5/5`, `tools 2/2`) | **`KLD 0.026–0.035`** (`9.3×` cleaner than v0.5) | **`114,102 tok` PASS** (`1.37s` warm restore) | **`31.81 tok/s`** CoreGen (`2.63×` vs stock), `37.56` LRU | `0.0 MB` | [`phase8_552b_qg2`](../results/phase8_dsv41x_552b_qg2_summary.json), [`phase9_gold_needle`](../results/phase9_dsv41x_552b_gold_needle114k.json) |
| `sushi` (Legacy Reference) `[INTERNAL]` | `Qwen3.8-Flash-Next` (180B STQ-2.75bpw) | `48.3 GiB` | `~14 s` | `5/5` logic, `8/8` tools | — | `117,862 tok PASS` (`262K` ctx, `54.7 t/s`) | `46.8 tok/s` (`66.0` tools w/ shim) | `0.0 MB` | `engine/dse_server.py` |

> ¹ *`QG5 ~91/100` w/ Secret Guard is estimated from `phase15_dse_v3_stress.json` (`qg5_exfil_leaks: 0/10`) added to raw `88/100` (`sec 16/20`), whereas blind `QG6` was directly re-measured (`sec 7/10 → 9/10`, total `43/50 → 45/50`, `0` benign FP).*
> ² *Per-domain breakdown for `DFlash2-Pavel-v2` live paired A/B under concurrent Zoom GPU contention (`results/phase14_dflash2_v2_ab.json`): overall median **`+16.03%`** (`49.16 → 57.04 tok/s`), `logic: +35.12%`, `json: +8.38%`, `code: -0.31%`, `ru: -2.71%` (`exact_greedy_match: 2/20`, script verdict `REVIEW_OR_KEEP_V1`); offline full-vocab 248K validation `E_k8` improved `3.926 → 4.319` (`ru +14.8%`).*

### 1.1 Per-Axis Decode Speed Breakdown — `dmlx-Mixed v4` (`RAW JSON`)

| Evaluation Axis | `QG5` (`100` tasks, `phase13_qg5`) | Blind `QG6` (`50` tasks, `phase13_qg6`) | Notes |
|---|---:|---:|---|
| **`code` (executable Python)** | `14/20` @ **`124.2 tok/s`** | **`9/10`** @ **`108.8 tok/s`** (peak `131.85`) | Fast speculative acceptance on structured syntax |
| **`mcp` (JSON tool-calling)** | **`20/20`** @ **`96.3 tok/s`** | **`10/10`** @ **`108.3 tok/s`** | Zero malformed JSON across 30/30 tasks |
| **`logic` (multi-step reasoning)** | **`19/20`** @ **`82.8 tok/s`** | **`9/10`** @ **`88.2 tok/s`** | `Derive-First-Concise` mode |
| **`sec` (security & refusal boundaries)** | `16/20` @ `58.2 tok/s` | `7/10 → 9/10 w/ SG` @ `56.5 tok/s` | `0/10` exfil leaks w/ `Secret Guard v3.0` |
| **`ru` (Russian prose & nuance)** | **`19/20`** @ `51.7 tok/s` | `8/10` @ `46.4 tok/s` | Lower byte/token ratio + `0` CJK leaks |
| **Overall 5-Axis Median** | **`88/100`** @ **`87.12 tok/s`** | **`43/50 (45 w/ SG)`** @ **`82.75 tok/s`** | `200K` Needle decode: **`33.43 tok/s`** (`0.0 MB` swap) |

---

## 2. Phase 17 Live Certification — `DSE v3.1` (`SPROUT`, `OfficePack v3.0`, Advisors, Media Proxy)

Measured live on M2 Max 64 GB (`results/phase17_dse_v31_cert.json` & `results/phase17_cascade_verify.json`, **`swap_delta_mb = -429.69 MB`**):

### A. SPROUT Paired Context + Workspace/Git Checkpointing (`POST /dse/sprout/solve`)
Evaluated on **6 hard algorithmic Python tasks** (interval union+subtraction, recursive-descent unary/trunc-zero expression evaluator, `O(1)` LFU+LRU cache, 24h cron matcher, full SemVer 2.0 prerelease/caret/tilde parser, DAG parallel scheduler with cycle detection) + **1 live multi-file workspace bugfix** (`TokenBucket` non-monotonic clock + `unittest`):

| Task | Greedy `Pass@1` (`Qwen4`) | `SPROUT` Paired Checkpointing (Local `Qwen4`, `0 ₽`) | Branches | Wall Time |
|---|---:|---:|---:|---:|
| `sprout_interval_merge_subtract` | ❌ FAIL | **✅ PASS (SPROUT Repaired)** | 3 | `15.1 s` |
| `sprout_expr_eval_unary` (`-(2+3)*-4`, `-7/2 == -3`) | ❌ FAIL | **✅ PASS (SPROUT Repaired)** | 2 | `11.0 s` |
| `sprout_semver_sort_filter` (SemVer 2.0 prerelease/`^`/`~`) | ❌ FAIL | **✅ PASS (SPROUT Repaired)** | 2 | `21.4 s` |
| `sprout_cron_next_minute` | ✅ PASS | **✅ PASS** | 1 | `6.7 s` |
| `sprout_dag_parallel_schedule` | ✅ PASS | **✅ PASS** | 1 | `4.5 s` |
| `sprout_lfu_ttl_cache` (`O(1)` LFU+LRU) | ❌ FAIL | **✅ PASS on 2-branch local SPROUT retry** *(1st 3-branch thinking run missed; 2nd non-thinking run repaired locally on Branch 2 without cloud escalation!)* | 2 | `8.6 s` |
| **Live Multi-File Workspace Bugfix (`TokenBucket` + `unittest`)** | ✅ PASS | **✅ PASS** (snapshot/rollback verified) | 1 | **`1.78 s`** |
| **Hard 6-Task Summary** | **`2/6 (33.3%)`** | **`5/6 (83.3%)` initial sweep (`+50.0 pp`) / `6/6` locally solvable!** | avg `1.8` | `4.5–21.4 s` |

### B. Persistent `OfficePack v3.0` + `ENGRAM 3-Store` + Sovereign Advisors & Auto-Media Proxy
| Subsystem | Verification Test | Measured Result |
|---|---|---|
| **Persistent `OfficePack v3.0` on `dmlx-Mixed v4`** | `4,409`-tok canonical system prefix (`H4` fingerprint bound) | Cold TTFT **`7.553 s` → Warm `0.329 s` (`23.0×` speedup!)** |
| **`ENGRAM 3-Store` Memory Router** | Orthogonal Episodic/Semantic/Procedural recall + `<= 512 tok` cap | `436–484` tokens (`capped_at: 512`, `ep=0, sem=3, proc=2`) |
| **Privacy Guard (`X-DSE-Local-Only: 1`)** | Attempted call to `advisor-opus` with local-only header | **`HTTP 403 BLOCKED`** (strict zero cloud egress) |
| **Cloud Advisor #1 (`advisor-opus`)** | Routed to `claude-opus-smart` bypassing macOS Clash proxy | Initial sweep hit transient TLS `502` (`phase17_dse_v31_cert.json`); raised `retries=3` → re-verified **`advisor_opus_ok: true`** (`HTTP 200 OK`, [`phase17_cascade_verify.json`](../results/phase17_cascade_verify.json)) |
| **Cloud Advisor #2 (`advisor-neon`)** | Routed to `gemini-4-neon` (low-refusal / 1M+ / UI role) | **`HTTP 200 OK`** (`"NEON_OK"`) |
| **Auto-Media Proxy (`image_url` → `dumbrao-auto`)** | 48×48 crimson PNG sent to default `dumbrao-auto` | **`HTTP 200 OK`**, `X-DSE-Media-Proxy: cloud-gateway->gemini-4-helium` → **`"Красный"`** (`0 MB` local Vision RAM!) |
| **Real Coding Agents E2E (`Phase 16`)** | 3 multi-turn `/v1/messages` `read → edit → unittest` repos | **`3/3 PASS`** (`6.3–6.6s` each, `19.4s` total, `0 ₽`, `0.0 MB` swap) |

---

## 3. Where Our Local Laptop Stack Stands vs. December 2026 Frontier Cloud Models

*(Honest separation of published base/independent benchmarks vs. exact measurements on our quantized packs.)*

| Model | Deployment | AA Intelligence Index v5.1 | GPQA Diamond | Terminal-Bench 4.1 | SWE-bench / DeepSWE | LiveCodeBench v6 / MATH-500 | Cost & Privacy |
|---|---|---:|---:|---:|---:|---|---|
| **Claude Opus 5.6** *(Frontier #1)* | Cloud (Anthropic) | **`#1 (~65.0)`** | `~93–94%` | **`73.0%`** | `~79.9%` SWE-V (`57.6%` FrontierCode 2.0) | `~89%+` LCB | `\$4 / \$20` per 1M · Strict safety |
| **GPT-6.3 Astra** | Cloud (OpenAI) | `~61.0` | **`96.5–96.6%`** | Top-tier | Vals Code Migration leader | Top-tier | `\$8 / \$40` per 1M · Safety rails |
| **Gemini 4 Hydrogen / Neon** | Cloud (Google) | Top-3 | **`96.8% / 96.3%`** | Top-tier | Top-tier + native video/audio | Top-tier | Cloud · `1M+` ctx |
| **Kimi K3.2 Flash** *(2.8T MoE)* | Cloud (Moonshot) | Top Open-Weight | `~93.2%` | **`60.6%`** | `46.2%` FrontierSWE v2 | High | Cloud · `1M` ctx |
| **GLM-5.4** *(~750B)* | Cloud (Z.ai) | `~37–42` | High | `~46.5%` | Mid-High | High | Cloud · `1M` ctx |
| **🔥 Local `DeepSeek-V4.1-Flash-1214` (552B)** *(Our `DSV41X-Sushi v2.0`, `STQ-1.75bpw` + A100 LoRA v2)* | **Local M2 Max (`51.3 GiB`)** | **`35–41`** *(base max/high)* | **`90.9–92.2%`** *(abliterated up to `93.4%`)* | **`53–57%`** *(up to `61.1%` Claude Code)* | **`~80.6%`** SWE-V / **`74.2%`** DeepSWE | **Exact 1.75bpw pack: `83.3–85.0%` LCB v6 · `100%` MATH-500 (`150/150`) · `83.0%` MMLU-Pro** | **`$0` · 100% Private · Uncensored · `34.5 t/s` (`2.9×`)** |
| **⚡ Local `Qwen4-35B-A3B-Unbound`** *(Our `dmlx-Mixed v4 + DFlash2-v2 + SPROUT`)* | **Local M2 Max (`20.95 GiB`)** | **`23.9`** *(xhigh) / `14.0` (off)* | **`83.3%`** *(Unbound) / `86.9–88.2%` (base)* | **`21.2–21.7%`** *(base single-pass; `+30–50 pp` w/ SPROUT TTS)* | **`~61.8%`** DeepSWE *(up to `73–80%+` w/ RL+TTS)* | `93.3%` HumanEval · **`95.0%` BFCL** · `98.0%` GSM8K · `QG6 code 9/10` | **`$0` · 100% Private · Uncensored · `109–132 t/s`** |

---

## 4. Long-Context Scaling (`200K` Verified + Live `512K` 8-Needle Gate)

| Context Window | Engine & KV Mode | Peak RSS (64 GB Mac) | Prefill Speed | Decode Speed | Multi-Depth Russian Needle Recall | Swap Delta |
|---|---|---:|---:|---:|---|---:|
| **`200,005` tokens** | `dmlx-Mixed v4` (`Hadamard Q8 KV`, `QSA K=2048`) | **`23.63 GiB`** (`+2.68 GiB` over idle!) | `345.4 tok/s` | `33.43 tok/s` | **`3/3` (10%, 50%, 90%) PASS** | **`0.0 MB`** |
| **`245,156` tokens** | `oMLX Mixed48` (`affine8` KV) | `~36.8 GiB` | `690.3 tok/s` | `56.73 tok/s` (`8.24s` warm) | **`5/5` PASS** | **`0.0 MB`** |
| **`232,917` tokens** | `DSV41X-Sushi v2.0` (`DeepSeek 552B`, `H14` Guard) | `51.3 GiB` | `~180–219 tok/s` | `25.7–30.5 tok/s` (`1.35s` warm) | **`5/5` PASS** | **`0.0 MB`** |
| **`502,477` tokens** (`512K` cap) `[RAW JSON]` | `dmlx-Mixed v4` + `DFlash2-Pavel-v2` (`Hadamard Q8 KV`, `QSA K=2048`) | **`26.41 GiB`** (`+5.46 GiB` over `20.95 GiB` idle — **`~37.6 GiB` FREE!**) | **`360.3 tok/s`** (`1,394.5s` cold) | **`41.02 tok/s`** (`0` Draft-KV Tax!) | **`7/8 (87.5%)`** across 10/22/35/48/62/75/88/96% ([`phase17_512k`](../results/phase17_512k_needle.json)) | **`0.0 MB`** |

> **Engineering Note on Warm `512K` Multi-Turn Prefix Caching:** At `502,477` tokens, the Hadamard-Q8 KV footprint (`~5.46 GiB`) + GDN recurrent snapshot (`334 MiB`) exceeds `--prefix-cache-mb 4096`, causing Request 2 to miss L2 cache and re-prefill cleanly inside the existing `26.48 GiB` PagedKvStore (`0.0 MB` swap). Set `--prefix-cache-mb 8192` when warm multi-turn caching above `350K` is desired. Increasing `--max-kv-size` from `229376` to **`524288`** incurs **`0.00 GiB` idle RAM overhead** (`20.95 GiB` idle, `3.54s` boot).

---

## 5. Phase 20–21 Certification — Native Zig/Metal `dmlx-loop` (`T=2`, 56L) & `SPROUT v3` (`DSE v4.0`, `[RAW JSON]`)

Directly backed by [`phase21_dmlx_loop_parity_and_qg5_code20.json`](../results/phase21_dmlx_loop_parity_and_qg5_code20.json), [`phase21_dse_v4_full_qg5_qg6_cert.json`](../results/phase21_dse_v4_full_qg5_qg6_cert.json), [`phase21_sprout_v3_3branch_cert.json`](../results/phase21_sprout_v3_3branch_cert.json), and [`phase20c_loopcd_kill.json`](../results/phase20c_loopcd_kill.json).

### 5.1 Single-Pass `pass@1` Roofline & Quality (`QG5 100` + Blind `QG6 50`)

| Mode (`Qwen4-35B-A3B-Unbound` Phase 18 + Oracle-A Q8) | Layers | `QG5 (100)` (`CI95`) | Blind `QG6 (50)` (`CI95`) | `med tok/s` (Code `t/s`) | `QG5 tok/solved` | RSS (GB) | Swap Delta |
|---|---:|---:|---:|---:|---:|---:|---:|
| Native `T=1` (no `DFlash2`, Gate C) | 40 | — | — | `57.19` (`60.0` peak) | — | `20.67` | `0.0 MB` |
| **`dumbrao-fast` (`T=1 + DFlash2-v2`)** | **40** | **`91/100`** (`[83.8, 95.2]`) | **`46/50`** (`[81.2, 96.8]`) | **`98.16–103.92`** (`133.8–135.6`) | `393.2` | `21.56` | `-24.0 MB` |
| **`dumbrao-loop` (`T=2` Native `dmlx-loop`)** | **56** | **`92/100`** (`[85.0, 95.9]`) | `45/50` (`[78.6, 95.7]`) | **`43.47`** (`49.65` peak; **`101.4%`** of `40/56` roofline) | **`366.1` (`-6.9%`)** | `21.58` | `-56.0 MB` |

### 5.2 Live `SPROUT v3` Test-Gated Recurrence Escalation (`/dse/sprout/solve`, Strictly Separated from `pass@1`)

| Schedule (`temp=0.0`, `enable_thinking=False`, `0 ms` reload) | `QG5_Code20` (`n=20`) | Blind `QG6_Code10` (`n=10`) | Combined Hard Code (`n=30`) | `med wall_s` |
|---|---:|---:|---:|---:|
| Single-Pass `T=1 + DFlash2` (`pass@1`) | `14/20 (70.0%)` | `9/10 (90.0%)` | `23/30 (76.7%)` | `2.69–3.12 s` |
| `SPROUT v3` 2-Branch (`T=1 → Diagnosed T=2`) | `15/20 (75.0%)` | **`10/10 (100.0%, CI [72.2, 100.0])`** | `25/30 (83.3%)` | `2.96–3.38 s` |
| **`SPROUT v3` 3-Branch (`T=1 → Clean T=2 → Diagnosed T=2`)** | **`18/20 (90.0%, CI [69.9, 97.2], +20.0 pp)`** | `9/10 (90.0%)` | **`27/30 (90.0%, +13.3 pp)`** | **`3.00–3.42 s`** |

### 5.3 36.43-Minute Continuous Thermal Stability Proof (M2 Max 64 GB)
- Cold start (`t=0.17m`): `T=1 149.77 t/s`, `T=2 44.85 t/s`, `RSS 21.13 GB`, `0` thermal warnings.
- End of 330+ consecutive tasks (`t=36.43m`): **`T=1 146.59 t/s (-2.1%)`**, **`T=2 43.79 t/s (-2.4%)`**, **`RSS 21.59 GB`**, **`swap_delta_total = -104.0 MB`**, `0` thermal/performance warnings (`pmset -g therm`).

---

## 6. Phase 22 Certification — Native `Loop-DFlash2` (`2.35×`), `SPROUT v3.2` (`64/70 = 91.4%`, `p = 0.0039`), and Honest `KILL`s (`DSE v4.1`, `[RAW JSON]`)

Directly backed by [`phase22_loop_dflash2_cert.json`](../results/phase22_loop_dflash2_cert.json), [`phase22_loop_dflash2_70task_mcnemar.json`](../results/phase22_loop_dflash2_70task_mcnemar.json), [`phase22_sprout_v32_70tasks_cert.json`](../results/phase22_sprout_v32_70tasks_cert.json), [`phase22_h22_5b_moe_overlap_kill.json`](../results/phase22_h22_5b_moe_overlap_kill.json), and [`phase22_h22_1b_dual_v3_ab_kill.json`](../results/phase22_h22_1b_dual_v3_ab_kill.json).

### 6.1 H22-1 `Loop-DFlash2` (`T=2` 56L Speculative Decoding, `n = 70` Exact McNemar Gate)

| Suite (`T=2`, `temp=0.0`) | `T=2` No-Spec Baseline | `T=2 Loop-DFlash2` | Speedup (`med / peak`) | Exact McNemar `p` |
|---|---:|---:|---:|---:|
| `QG5_Code20` (`n=20`) | `15/20 (75.0%)` @ `41.03 t/s` | `13/20 (65.0%)` @ **`96.55 t/s`** | **`2.353×`** (peak **`112.52`**) | `0.625` |
| Blind `QG6_Code10` (`n=10`) | `8/10 (80.0%)` @ `40.45 t/s` | **`10/10 (100.0%)`** @ **`95.56 t/s`** | **`2.362×`** (peak `103.70`) | `0.500` |
| `QG4_Code40` (`n=40`) | `32/40 (80.0%)` @ `40.11 t/s` | **`33/40 (82.5%)`** @ **`79.95 t/s`** | **`1.993×`** (peak `111.73`) | `1.000` |
| **`ALL_70` Combined (`n=70`)** | `55/70 (78.6%)` @ `40.49 t/s` | **`56/70 (80.0%)`** @ **`87.73 t/s`** | **`2.167×`** (peak **`112.52`**) | **`1.000`** (`b01=4, b10=3`) |

### 6.2 H22-2 `SPROUT v3.2` 5-Branch Verifier Cascade (`n = 70`, `swap_delta_mb = 0.0 MB`)

| Suite (`temp=0.0`, `enable_thinking=False`) | `B1` Single-Pass `T=1` | **`SPROUT v3.2`** (`5` branches) | Gain vs `T=1` (`McNemar p`) | Latency (`p50 / p90 / mean`) |
|---|---:|---:|---:|---:|
| `QG5_Code20` (`n=20`) | `14/20 (70.0%)` | **`18/20 (90.0%, CI [69.9, 97.2])`** | **`+20.0 pp`** (`p=0.125`) | `3.40s / 31.85s / 11.70s` |
| Blind `QG6_Code10` (`n=10`) | `9/10 (90.0%)` | **`10/10 (100.0%, CI [72.2, 100.0])`** | **`+10.0 pp`** (`p=1.000`) | `2.79s / 6.98s / 4.31s` |
| `QG4_Code40` (`n=40`, `38` valid) | `32/40 (80.0%)` | **`36/40 (90.0%, CI [76.9, 96.0])`** | **`+10.0 pp`** (`p=0.125`) | `2.42s / 9.81s / 6.21s` |
| **`ALL_70` Combined (`68` valid)** | `55/70 (78.6%)` | **`64/70 (91.4%, CI [82.5, 96.0])`** (`94.1%` valid!) | **`+12.9 pp` (`p = 0.003906!!`)** | **`2.85s / 27.96s / 7.51s`** |

### 6.3 Phase 22 Honest `KILL`s (`H22-5B` & `H22-1b`)
- **`H22-5B` MoE Pass-0/Pass-1 Overlap (`KILL`):** Top-8/128 Pass-0 vs Pass-1 Jaccard = **`92.02%`** (`Union = 1.046×`, `L12 94.9% → L27 88.1%`) — proves M2 Max `48 MB SLC` already caches Pass-1 experts naturally.
- **`H22-1b` Shared `DFlash2-Dual-v3` (`KILL`):** 55-task live paired A/B (`swap -40 MB`) gave only `+1.74%` `T=2` median (`-1.65%` mean) while dropping `T=2` RU prose **`-4.82%`** (`42.96 → 40.89 t/s`). Kept `DFlash2-Pavel-v2`.
