# LAB 26 — `DSE v6.2` (`I15`): `SPROUT v5.2` + Universal 5-Lock Small-N Differential Brute-Force & Stress-TLE Oracle

**Date:** `2027-01-01`  
**Platform:** Single 14" MacBook Pro M2 Max 64 GB (`applegpu_g14s`, no NAX, `0.00 MB` NVMe swap, `0` CJK, `0.00 CU` cloud compute)  
**Engine:** Live `DSE v6.2` (`dmlx v6.1` `0-ms` 4-slot Multi-Bridge Hot-Swap: `default` `alesha_v3`, `icpc_hard` `I4`, `critic` `I6` simultaneously resident in `21.09 GiB` RAM)

---

## 1. Forensic Diagnosis of `SPROUT v5.1` (`41/80` vs `50/80` Local Union)

A strict zero-leakage failure breakdown of the `39` misses in `SPROUT v5.1` (`I14`, `41/80 = 51.25%`) identified three independent graph defects rather than a weight ceiling:
1. **Fast-layer regression (`5/9` misses vs Union):** starting from `T=2 BYPASS128` instead of full `T=2 default` (`alesha_v3`, `bypass=0`).
2. **Truncated thinking + anchoring bias (`4/9` Hard misses):** compressing `<think>` from `3072 → 2048` tokens and conditioning `H2` on a failed `H1` draft anchored deep reasoning onto faulty ideas.
3. **Blind early `return` after `public_pass` (`18/39` total misses):** branches `B3–B6` returned immediately upon passing 2–3 sample cases without running `I6 Critic`, a `Stress-TLE` check, or a small-N differential oracle.

---

## 2. `SPROUT v5.2` Architecture (`engine/dse_v2/sprout_v52_oracle.py`, `sprout_v52_api.py`)

### A. 5-Lock Asymmetric `UniversalOracle` (Stdin + Functional, Zero Hidden-Test Leakage)
Generated once per problem (`T=1 no-think` `1280` tok, cached by SHA-256 of the statement; at most `1` technical retry on `T=2 default` if self-validation fails):
- **Lock 0 (Non-Unique Guard):** Auto-disables differential equality (`oracle_status="off"`) on `"print any"`, `"any valid"`, `"any order"`, `"multiple solutions"`, `"interactive"`, or empty `public_tests`.
- **Lock 1 (AST Security Sandbox):** Static `ast.walk` blocks `os`, `subprocess`, `socket`, `urllib`, `open`, `eval`, `exec`, `__import__`, and dunder escapes; all executions run in isolated `python3 -I` workers with `RLIMIT_AS` and `RLIMIT_CPU`.
- **Lock 2 (100% Public-Test Calibration):** `brute` MUST pass `100%` of `public_test_cases`; otherwise discarded (`oracle_status="discarded"`).
- **Lock 3 (Determinism & Fast Small-N):** `gen_small(1)` and `brute` must produce byte-identical outputs across two runs and yield fast (`<0.65 s/case`) primary seeds (`1..12`) plus `8` fresh anti-hardcode seeds (`101..108`).
- **Lock 4 (0-ms `I6 Critic` Counterexample Arbiter):** On candidate-vs-brute mismatch, both are re-run in clean processes (`repro`), then `0-ms` `dumbrao-critic` (`I6`) traces the tiny input (`VERDICT: BRUTE_RIGHT` vs `CANDIDATE_RIGHT`) to filter out buggy brute-force oracles (`harm_rate → 0%`).
- **Lock 5 (2× Stress-TLE Confirmation):** `gen_stress()` runs ONLY on the candidate; parse/runtime crashes are discarded as generator defects (`gen_invalid`), while `CONFIRMED_TLE` requires `2/2` consecutive timeouts (`>2.5 s`, `>2.8 s`).

### B. Conservative Dominance Replacement + Unanchored Multi-Bridge Graph
- **Graph (zero dataset `difficulty` labels used):**
  - `F1`: `T=1 no-think` (`1024`) → Post-Public Gate (`I6 Critic` + `UniversalOracle` + `Stress-TLE`)
  - `F2`: `T=2 default` (`alesha_v3`, **`bypass=0`**, unanchored `think=1536` + `ast.parse` SS) → Gate
  - `H1`: Unanchored `T=1 Deep-Think` (`3072` + `ast.parse` SS) → Gate
  - `H2`: Unanchored `T=2 icpc_hard` (`I4`, `3072` + `ast.parse` SS) → Gate
  - `H3`: Unanchored `alesha_v3 Blueprint → Code` (`1280` `no-think`, only when `pub_pool` is empty) → Gate
- **Dominance Replacement Rule:** A 1-shot `I4 icpc_hard` (`2048`-think) repair replaces an existing `public_pass` candidate ONLY if it passes `100%` public tests, the confirmed counterexample, all `8` fresh unseen seeds (`101..108`), avoids `CONFIRMED_TLE`, and clears Critic/Oracle; otherwise it strictly rolls back (`REP_ROLLBACK`).

---

## 3. Frozen Certification Results (1 Frozen Codebase, 2 Independent Benchmarks, `116` Fresh LCB v6 Tasks)

### A. Strict Out-of-Sample Non-Overfit Control — `DEV-UNSEEN-36` (`20 Hard + 16 Med`, `0` overlap with `LCB-80`)

| System | Total (`36`) | Medium (`16`) | Hard (`20`) | Exact Paired McNemar vs `SPROUT v5.2` |
|---|---:|---:|---:|---|
| `I9 Arm B`: `T=2 alesha_v3` (single pass) | `13/36 (36.1%)` | `7/16 (43.8%)` | `6/20 (30.0%)` | **`b01=8, b10=0` (`+8`, `p = 0.00781`)** |
| `I9 Arm C`: `T=2 I4 icpc_hard` (single pass) | `14/36 (38.9%)` | `7/16 (43.8%)` | `7/20 (35.0%)` | `b01=10, b10=3` (`+7`, `p = 0.0923`) |
| `I9 Arm A`: `T=1` (single pass) | `15/36 (41.7%)` | `9/16 (56.3%)` | `6/20 (30.0%)` | `b01=8, b10=2` (`+6`, `p = 0.1094`) |
| **🥇 `I15 SPROUT v5.2` (Frozen, Zero-Leakage)** | **`21/36 (58.33%)`** | **`13/16 (81.2%)`** | **`8/20 (40.0%)`** | **Oracle valid `66.7% (16/24)`, `3/3 (100%)` accepted repairs PASS (`0% harm`), `0` CJK, `0.0 MB` swap** |

### B. World Benchmark — `LiveCodeBench v6 Fresh (80)` (`18 Easy + 25 Med + 37 Hard`, `0` hidden-test leakage)

| System | Total (`80`) | Easy (`18`) | Medium (`25`) | Hard (`37`) | Exact Paired McNemar vs `SPROUT v5.2` |
|---|---:|---:|---:|---:|---|
| `Arm A`: `T=1` (`no-think`) | `25/80 (31.25%)` | `15/18` | `8/25 (32.0%)` | `2/37 (5.4%)` | **`b01=20, b10=0` (`+20`, `p = 1.9e-6`)** |
| `SPROUT v4.0` (Phase 24) | `40/80 (50.00%)` | `16/18` | `15/25 (60.0%)` | `9/37 (24.3%)` | `b01=7, b10=2` (`+5`, `p = 0.1797`) |
| `SPROUT v5.0` (`I12`) | `40/80 (50.00%)` | `18/18` | `15/25 (60.0%)` | `7/37 (18.9%)` | `b01=10, b10=5` (`+5`, `p = 0.3018`) |
| `SPROUT v5.1` (`I14`) | `41/80 (51.25%)` | `16/18` | `18/25 (72.0%)` | `7/37 (18.9%)` | `b01=6, b10=2` (`+4`, `p = 0.2891`) |
| **🥇 `I15 SPROUT v5.2` (Frozen)** | **`45/80 (56.25%)`** | `15/18 (83.3%)` | **`19/25 (76.0%)`** | **`11/37 (29.7%, 5.5×)`** | **Oracle valid `70.0% (42/60)`, `4/5 (80%)` accepted repairs PASS, `11` rollbacks, `0` CJK, `0.0 MB` swap** |

- **Combined Across All `116` Fresh LCB v6 Tasks (`57 Hard + 41 Med + 18 Easy`):** **`66/116 (56.90%)`**, **`Medium 32/41 (78.0%)`**, **`Hard 19/57 (33.3%)`**, **Oracle Trust Rate `58/84 (69.0%)`**, **Accepted Repairs `7/8 (87.5%)` Hidden PASS**.
- **4-Way Local Oracle Union on `LCB-80` (`v4 ∪ v5 ∪ v5.1 ∪ v5.2`):** **`52/80 (65.00%)`**, including brand-new Hard rescue `3777` (`F2_ALESHA_FULL__REPAIR_I4`, caught by UniversalOracle + repaired by `I4`).

---

## 4. Production HTTP Integration (`DSE v6.2`)
- **`GET /dse/sprout/capabilities`:** Advertises supported modes, bridges, and oracle locks (`api_version: "6.2"`, `sprout_version: "5.2"`).
- **`POST /dse/sprout/solve` (100% Backwards-Compatible):**
  - Omitted `mode` / `mode="legacy"` / `workspace_dir` set → preserves legacy `sprout_agent` unchanged (`0.62 s` live smoke PASS).
  - `mode="fast"` → `F1 → F2 (alesha_v3 bypass=0)` + `I6 Critic` (oracle off, soft cap `35 s`).
  - `mode="v5_multibridge"` / `mode="auto"` → full `SPROUT v5.2` + 5-Lock Universal Oracle + Stress-TLE (`14.6 s` live smoke PASS with `oracle_agreed=True`, `stress=ok_0.04s`, `0.00 MB` swap).
