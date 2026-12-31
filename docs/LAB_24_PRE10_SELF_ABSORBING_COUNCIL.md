# LAB_24 — Phase 24–25 (`PRE-10`): World Benchmarks, Self-Absorbing Scientific Council (`I1–I10`) & One-Shot Blind `QG8 (50)` Certification (`DSE v6.0.0`)

**Date:** `2027-01-01` (`Europe/Moscow`)  
**Hardware:** MacBook Pro 14" M2 Max (`12 CPU / 30 GPU applegpu_g14s`, `64 GiB` unified RAM, `400 GB/s`, `1 TB` NVMe, **`0.0 MB` NVMe swap invariant**)  
**Production Release:** **`Dumbrao Silicon Engine v6.0.0`** (`Qwen4-35B-A3B-Unbound-dmlx-Mixed` + `DFlash2-Pavel-v2` + Multi-Bridge `46-FP32` Registry [`default` `alesha_v3` / `icpc_hard` `I4` / `critic` `I6`] + `SPROUT v4.0` Differential Oracle & AST Mutation-Kill Gate + Live Self-Absorbing `/dse/council/ask` & `/dse/council/solve` + `512K` ctx)  
**One-Shot Blind `QG8 (50)` Verdict:** **`GO_V6_0_0` (`45/50 = 90.0%` `T=2 default`, `44/50 = 88.0%` `T=2 I4`, `43/50 = 86.0%` `T=1`, `0` CJK, `0.0 MB` swap)**

---

## 1. Public World Benchmarks on a 14" MacBook Pro (`408` Tasks / `1,224` Runs, `0` Hidden-Test Leakage)

To complement our sealed blind holdouts (`QG7`, `QG8`), we evaluated `DSE` on three public third-party coding benchmarks (`21.5 GiB` RSS, `0` CJK, `0.0 MB` swap delta):

| Public Benchmark | `T=1` (`no-think`) | `T=2 BYPASS128` (`no-think`) | **`SPROUT v4.0`** (Differential Oracle + Boundary Fuzzer + AST Mutation-Kill) | Statistical Gain & Telemetry |
|---|---:|---:|---:|---|
| **EvalPlus `HumanEval+` (`164`, 80× tests)** | `145/164` (`88.41%`) @ **`139.14 t/s`** (peak `175.12`) | `144/164` (`87.80%`) @ `105.69 t/s` | **`145/164` (`88.41% [82.6, 92.5]`)** | `esc 6.7%`, `p50=3.32s`, `0` swap |
| **BigCode `HumanEvalFix` (`164`)** | `156/164` (`95.12%`) | `156/164` (`95.12%`) | **`157/164` (`95.73% [91.5, 97.9]`)** | `esc 4.9%`, `p50=2.46s`, `0` regressions |
| **`LiveCodeBench v6 Fresh` (`80`, 37 Hard)** | `25/80` (`31.25%` \| Hard `5.4%`) | `24/80` (`30.00%`, `-5.2%` tok/solved) | **`40/80` (`50.00% [39.3, 60.7]` \| Med `60.0%`, Hard `24.3% [4.5×!]`)** | **`+15` tasks (`b01=15, b10=0`), McNemar exact `p = 0.00006`!!** |

---

## 2. Self-Absorbing Scientific Council Architecture (`PRE-10`: `I1` → `I10`)

Instead of off-policy teacher-forcing SFT on foreign code (which caused Forward-KL exposure bias in `KILL #22b`), `PRE-10` implements **Zero-Code Strategy-Card Self-Absorption**:
1. **Local First (`0` cloud cost):** `Qwen4-35B` attempts the task alone.
2. **Conceptual-Only Escalation (`/dse/council/ask` & `/dse/council/solve`):** On verified local failure (when `X-DSE-Local-Only` is not set), DSE scrubs all secrets/paths/code and requests a **5-line conceptual Strategy Card (`<= 90` words, `0` code snippets)** from a multi-architecture frontier Council (`algorithm_family`, `key_invariant`, `state_or_structure`, `critical_edge_cases`, `complexity_target`).
   - **Sham Control (`I3a-SHAM`):** Same-task card **`8/8 (100%)`** vs shuffled wrong card of identical 5-line schema **`2/8 (25%)`** = **`+75.0 pp` pure causal effect of the algorithmic insight**.
3. **100% Own-Student Local Solve & Flywheel Logging:** `Qwen4` writes the solution strictly in its **own weights**, verifies via sandboxed execution, and logs `(bare_fail, own_win, strategy_card)` to `dse_flywheel_council_owngold.jsonl`.
4. **Zero-Quantization-Gap Absorption into `46 FP32` Bridge Tensors (`S_cos = 1.0000`, `49 MB`, `0` GPU cloud cost on Apple Silicon MLX):**
   - **`I4` (`RLCSD Bridge-VD-OPSD L23..27 + SODA-OwnGold`, 48 steps, `250s` on M2 Max):** Distills the card-guided `L23..27` hidden representations directly into the unhinted `T=2` bridge (`0` cards at inference).
   - **`I6` (`BREAD + OC-GRPO + LUFFY-GSPO + 20% Critique RL`, 60 steps, `347s` on M2 Max):** Trains a dedicated bug-hunting Critic bridge.

### Controlled `PRE-10` Ablation & Certification Table (`0` Strategy Cards at Eval Time, `0.0 MB` Swap, `0` CJK)

| Candidate (`46 FP32` Bridge, `49 MB`) | `DEV-UNSEEN-36` (`eval_ab` 1-shot) | `DEV-UNSEEN-36` (`I9` identical `H31B + ast.parse` SS) | `I7` Critique Auditor (`80` unseen `LCB v6`) | `HumanEvalFix 30` (`no-think`) | **ONE-SHOT Sealed Blind `QG8 (50)`** | Verdict |
|---|---:|---:|---:|---:|---:|---|
| **`T=1 Base`** (`Phase 18 + DFlash2-v2`) | — | **`15/36`** (`41.7%`, Hard `6/20`, `74.2 t/s`) | — | — | **`43/50` (`86.0%`, `code 7/10`, `sec 6/10`, `85.9 t/s`)** | **PRIMARY `T=1`** |
| **`T=2 alesha_v3`** (`default` role) | `9/36` (`25.0%`, Hard `2/20`) | `13/36` (`36.1%`, Hard `6/20`, `50.9 t/s`) | Acc `77.5%`, Bug Recall `72.7%`, Bal `80.3%` | `30/30` (`49.6 t/s`) | **🥇 `45/50` (`90.0%`, `code 9/10!`, `sec 6/10`, `59.8 t/s`)** | **KEEP (`default`)** |
| **🥇 `I4` (`RLCSD Bridge-VD-OPSD`)** | **🥇 `13/36` (`36.1%`, Hard `6/20 = 3.0×!`)** | **🥇 `14/36` (`38.9%`, Hard `7/20 > T=1!`, Union w/ `T=1` = `21/36 = 58.3%`)** | — | **🥇 `30/30` (`53.1 t/s`, `+7.0%`)** | **🥈 `44/50` (`88.0%`, `code 7/10`, **`sec 7/10 #1!`**, `53.9 t/s`)** | **KEEP (`icpc_hard`)** |
| **`I5` (`HINT-SD` no `L23..27`)** | `10/36` (`27.8%`, Hard `3/20`) | — | — | — | — | **Ablation Ref** |
| **🥇 `I6` (`20% Critique RL`)** | `10/36` (`27.8%`, `52.64 t/s`, `ET/1k=8.35`) | — | **🥇 Acc `83.8% (+6.3pp)`, Bug Recall `83.6% (+10.9pp, -40% missed!)`, Bal `83.8%`** | — | — | **KEEP (`critic`)** |
| **`I8` (Naive Joint from `I4`)** | Early-stopped `2/12` Hard | — | — | — | — | **KILL #24** |
| **`I8b` (`Zero-Init + PCGrad`)** | `10/36` (Hard `1/20`, Med `9/16`; `16` conflicts resolved) | — | **COLLAPSE: Acc `31.2%`, Bug Recall `0.0%` (`-30.3 pp`)** | — | — | **KILL #25** |
| **`PRE10_SOUP (65/20/15)`** | — | `12/36` (Hard `3/20`, Med `9/16`) | — | — | — | **KILL #26a** |
| **`SOUP_I4_I6 (75/25)`** | — | `13/36` (Hard `4/20`, Med `9/16`) | — | — | — | **KILL #26b** |

---

## 3. Sealed Blind One-Shot `QG8 (50)` Breakdown (`SHA-256 b6b4d29f...`, `0` Overlap, Permanently Retired)

- **All 3 arms achieved `10/10` on `logic_math`, `10/10` on `ru_json_mcp`, `10/10` on `systems_debug`, `0` CJK, and `0.0 MB` swap delta!**
- **`Arm A (T=1)`:** `43/50 (86.0%)` — `code_hard 7/10`, `security_adv 6/10` raw @ **`85.92 t/s`**.
- **`Arm B (T=2 alesha_v3)`:** **`45/50 (90.0%)`** — **`code_hard 9/10`**, `security_adv 6/10` raw @ **`59.78 t/s`** (`+4.0 pp` over `T=1`).
- **`Arm C (T=2 PRE-10 I4)`:** **`44/50 (88.0%)`** — `code_hard 7/10`, **`security_adv 7/10` (`#1`)** @ `53.92 t/s` (`McNemar C vs A: b01=2, b10=1, p=1.0`; `C vs B: b01=1, b10=2, p=1.0`).

### Why `DSE v6.0` Adopts a 3-Bridge Modular Specialist Architecture (`GET /dse/bridges`)
`I8`, `I8b`, and both linear weight soups (`65/20/15` & `75/25`) proved empirically that **solver gradients (`L23..27` depth transfer) and critic gradients (`L39` binary bug verdict) conflict on `42%` of steps**, and averaging bridge tensors dilutes `Hard` solving (`7/20 → 3..4/20`). Keeping three compact `49 MB` FP32 specialists (`default: alesha_v3`, `icpc_hard: I4`, `critic: I6`) preserves peak performance in every role with zero interference and zero quantization loss (`S_cos = 1.0000`).

---

## 4. Tunnel-Vision Collapse Sensor Discovery (`0` Trained Parameters, `0.0 MB` Swap)
Out-of-sample probing on `DEV-UNSEEN-36` revealed that single-layer `H_L27` entropy fails on Hard tasks (`AUROC = 0.3690`) because Hard tasks exhibit **anti-entropy (`-H_L23 AUROC = 0.9286`!)** — confident tunnel vision precedes failure. The parameter-free **`Bridge-Expansion Jump = (H_L27 - H_L19) + 0.5 * H_L39`** achieves **`ALL-36 AUROC = 0.7875`** (`Med 0.8333`, `Hard H_L39 - H_L23 = 0.8095`) as a zero-overhead escalation trigger.
