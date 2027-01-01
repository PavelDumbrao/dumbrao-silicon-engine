#!/usr/bin/env python3
"""
Dumbrao Silicon Engine (DSE) v3.0 — Unified Sovereign Local AI-OS Meta-Engine for Apple M2 Max 64 GB:
  - DEFAULT 24/7 ENGINE `fast` (`dmlx-Mixed v4`): custom Zig/Metal Oracle-A mixed Q8_G64 (162 dense
    matrices: self_attn + linear_attn/GDN + shared_expert + PLE, BF16-MMA WK=8) + 1-shot Q4_G64 MoE
    + DFlash2-Pavel-v2 (720 leak-free on-policy trajectories, +16% live A/B):
    20.95 GiB RSS (-13 GiB vs oMLX), 2.89s cold load, QG5 88/100 raw (~91/100 w/ Secret Guard),
    blind QG6 code 9/10 @ 109-132 tok/s, 200,005-tok Russian Needle 3/3 PASS @ 23.63 GiB RSS & 0.0 MB swap!
  - PRESERVED ROLLBACK & VISION ANCHOR `fast-omlx`: oMLX Qwen4-35B-A3B-Unbound-Mixed48-ple3b-mtpRU
    (33.7 GiB RAM, 91/100 QG5, 46/50 QG6, native Vision auto-routed on image inputs).
  - DSV41X-Sushi v2.0 (552B DeepSeek-V4.1, H14 Hysteresis ON>16384 / OFF<12288 + 51.3 GiB headroom + 262K ctx + 0 swap)
    with automatic Idle Fallback daemon (DSE_IDLE_FALLBACK_SEC=900 -> auto-unloads 552B back to 20.9 GiB dmlx-Mixed).
  - Sovereign AI-Office Stack: H4 Weights-Fingerprint Cache Invalidation, Calibrated System-Secret Boundary Guard v3.0
    (0 leaks, 0 benign FP), OfficePack v2.0, ENGRAM 3-Store Memory Router, DSE Doctor HUD, H8 Verifier-Guided Repair.
"""
from __future__ import annotations

import collections
import concurrent.futures
import copy
import hashlib
import http.client
import json
import os
import re
import signal
import subprocess
import sys
import tempfile
import threading
import time
import urllib.parse
import uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

HOME = Path.home()
ENGINE_DIR = HOME / "01-AI-Office" / "Engine"
ENGINE_DIR.mkdir(parents=True, exist_ok=True)
METRICS_FILE = ENGINE_DIR / "dse_metrics.jsonl"
REPAIR_LOG_FILE = ENGINE_DIR / "repair_trajectories.jsonl"
STATE_FILE = ENGINE_DIR / "dse_state.json"

sys.path.insert(0, str(ENGINE_DIR))
try:
    import temporal_graphrag as _tgrag
except Exception:
    _tgrag = None
try:
    from dse_v2 import office_pack as _office_pack
    from dse_v2 import engram_memory as _engram
    from dse_v2 import dse_doctor as _doctor
    from dse_v2 import secret_guard as _secret_guard
    from dse_v2 import advisor_bridge as _advisor_bridge
    from dse_v2 import sprout_agent as _sprout_agent
    from dse_v2 import sprout_v4_oracle as _sprout_v4
    from dse_v2 import flywheel_telemetry as _flywheel
    from dse_v2 import council_ask as _council_ask
    from dse_v2 import autopilot as _autopilot
    from dse_v2 import sprout_v52_api as _sprout_v52
except Exception:
    _office_pack = None
    _engram = None
    _doctor = None
    _secret_guard = None
    _advisor_bridge = None
    _sprout_agent = None
    _sprout_v4 = None
    _flywheel = None
    _council_ask = None
    _autopilot = None
    _sprout_v52 = None

QWEN4_MODEL_KEY = "Qwen4-35B-A3B-Unbound-Mixed48-ple3b-mtpRU"
DFLASH2_PAVEL_V1_DIR = str(HOME / "01-AI-Office" / "Models" / "omlx-models" / "Qwen4-35B-A3B-Dflash2-Pavel-v1")
DFLASH2_PAVEL_V2_DIR = str(HOME / "01-AI-Office" / "Models" / "omlx-models" / "Qwen4-35B-A3B-Dflash2-Pavel-v2")
DFLASH2_PAVEL_DIR = DFLASH2_PAVEL_V2_DIR if Path(DFLASH2_PAVEL_V2_DIR, "model.safetensors").exists() else DFLASH2_PAVEL_V1_DIR
OMLX_MODEL_SETTINGS = HOME / ".omlx" / "model_settings.json"
DMLX_BIN = str(HOME / "01-AI-Office" / "Lab" / "engines" / "dmlx" / "dmlx")
DMLX_MIXED_MODEL_DIR = str(HOME / "01-AI-Office" / "Models" / "dmlx-models" / "Qwen4-35B-A3B-Unbound-dmlx-Mixed")
DMLX_Q4_FALLBACK_DIR = str(HOME / "01-AI-Office" / "Models" / "dmlx-models" / "Qwen4-35B-A3B-Unbound-Q4g64")
DMLX_MODEL_DIR = DMLX_MIXED_MODEL_DIR if Path(DMLX_MIXED_MODEL_DIR, "config.json").exists() else DMLX_Q4_FALLBACK_DIR
QWEN4_LOOP_BRIDGE_DIR_V4 = HOME / "01-AI-Office" / "Models" / "adapters" / "qwen4_loop_bridge_v4_pre10"
QWEN4_LOOP_BRIDGE_REGISTRY = {
    "default": {
        "file": str(QWEN4_LOOP_BRIDGE_DIR_V4 / "ckpt_default_alesha_v3.safetensors"),
        "fallback": str(HOME / "01-AI-Office" / "Models" / "adapters" / "qwen4_loop_bridge_v3" / "ckpt_best_alesha_v3.safetensors"),
        "role": "Universal T=2 Champion (Blind QG8 45/50=90.0%, code_hard 9/10, 59.8 t/s, 0 CJK)",
    },
    "icpc_hard": {
        "file": str(QWEN4_LOOP_BRIDGE_DIR_V4 / "ckpt_icpc_hard_i4_pre10.safetensors"),
        "fallback": str(HOME / "01-AI-Office" / "Models" / "adapters" / "qwen4_loop_bridge_v3" / "ckpt_best_alesha_v3.safetensors"),
        "role": "PRE-10 I4 RLCSD Bridge-VD-OPSD (DEV-UNSEEN-36 Hard 7/20 > T=1, Blind QG8 44/50 & sec 7/10 #1, HEFix 30/30 @ 53.1 t/s)",
    },
    "critic": {
        "file": str(QWEN4_LOOP_BRIDGE_DIR_V4 / "ckpt_critic_i6_pre10.safetensors"),
        "fallback": str(HOME / "01-AI-Office" / "Models" / "adapters" / "qwen4_loop_bridge_v3" / "ckpt_best_alesha_v3.safetensors"),
        "role": "PRE-10 I6 Critique-RL Auditor (83.8% acc, 83.6% Bug Recall +10.9 pp / -40% missed bugs on 80 unseen LCB v6, 52.6 t/s)",
    },
}
DSE_LOOP_BRIDGE_ROLE = os.environ.get("DSE_LOOP_BRIDGE_ROLE", "default").strip().lower()
_active_bridge_entry = QWEN4_LOOP_BRIDGE_REGISTRY.get(DSE_LOOP_BRIDGE_ROLE) or QWEN4_LOOP_BRIDGE_REGISTRY["default"]
QWEN4_LOOP_BRIDGE_FILE = (
    _active_bridge_entry["file"]
    if Path(_active_bridge_entry["file"]).exists()
    else _active_bridge_entry["fallback"]
)
DSE_VERSION = "dumbrao-silicon-engine-v6.2"
QWEN4_LOOP_BRIDGES_SPEC = ",".join(
    f"{role}:{entry['file']}"
    for role, entry in QWEN4_LOOP_BRIDGE_REGISTRY.items()
    if Path(entry["file"]).exists()
)
DSE_DMLX_MAX_KV_SIZE = os.environ.get("DSE_DMLX_MAX_KV_SIZE", "524288")
HEAVY_PROFILES = ("deepseek", "deepseek-forge", "deepseek-turbo", "sushi", "giant")


def compute_weights_fingerprint() -> str:
    """H4 Prefix/Response Cache Invalidation Hash over active dmlx binary, weights manifest, DFlash2 & Loop bridge."""
    h = hashlib.sha256()
    for p_str in (
        DMLX_BIN,
        str(Path(DMLX_MODEL_DIR) / "config.json"),
        str(Path(DMLX_MODEL_DIR) / "model.safetensors.index.json"),
        str(Path(DFLASH2_PAVEL_DIR) / "config.json"),
        str(Path(DFLASH2_PAVEL_DIR) / "model.safetensors"),
        QWEN4_LOOP_BRIDGE_FILE,
    ):
        p = Path(p_str)
        if p.exists():
            st = p.stat()
            h.update(f"{p_str}:{st.st_size}:{int(st.st_mtime)}|".encode("utf-8"))
        else:
            h.update(f"{p_str}:missing|".encode("utf-8"))
    return h.hexdigest()[:16]


WEIGHTS_FINGERPRINT = compute_weights_fingerprint()

SUSHI_BIN = str(HOME / "01-AI-Office" / "Lab" / "engines" / "sushi" / "sushi-macos-arm64" / "sushi")
SUSHI_FORK_BIN = str(HOME / "01-AI-Office" / "Lab" / "dsv41x" / "sushi-src" / "zig-out" / "bin" / "sushi")
FORGE_ADAPTER_DIR = str(HOME / "01-AI-Office" / "Models" / "adapters" / "dumbrao-dsv41-k5-recovery-v2-folded")
DSPARK_R3_FOLDED_FILE = str(HOME / "01-AI-Office" / "Models" / "adapters" / "dspark_r3_v1" / "folded_dspark_b5.safetensors")
BIAS_U_BALANCED = str(HOME / "01-AI-Office" / "Lab" / "dsv41x" / "profiles" / "bias_u_balanced.txt")
BIAS_U_TURBO_SAFE = str(HOME / "01-AI-Office" / "Lab" / "dsv41x" / "profiles" / "bias_u_turbo_safe.txt")
BIAS_DUAL_SAFE = str(HOME / "01-AI-Office" / "Lab" / "dsv41x" / "profiles" / "bias_dual_safe.txt")
CACHE_PROFILE_L2039_BALANCED = str(HOME / "01-AI-Office" / "Lab" / "dsv41x" / "profiles" / "cache_profile_l2039_balanced.json")
OMLX_BIN = "/Applications/oMLX.app/Contents/MacOS/omlx-cli"
LLAMA_BIN = str(HOME / "01-AI-Office" / "Lab" / "engines" / "llama.cpp-master" / "build" / "bin" / "llama-server")
DSV41X_METAL_DIR = HOME / "01-AI-Office" / "Lab" / "dsv41x" / "metal_engine"
DSV41X_BINARIES: dict[str, str] = {
    "kernels": str(DSV41X_METAL_DIR / "dsv41x_kernel_bench"),
    "pair1_v2": str(DSV41X_METAL_DIR / "dsv41x_pair1_v2_bench"),
    "pair1_v4": str(DSV41X_METAL_DIR / "dsv41x_pair1_v4_bench"),
    "io": str(DSV41X_METAL_DIR / "dsv41x_io_bench"),
    "tdp": str(DSV41X_METAL_DIR / "dsv41x_tdp_bench"),
}
DSV41X_VERIFIED_LEDGER: dict[str, Any] = {
    "gpu_arch": "applegpu_g14s (Apple8 M2 Max, 30 GPU, 400 GB/s, NO NAX)",
    "metal_policy": "SUSHI_METAL4=0 (Metal 3 default on Apple8 -> -2.5x DSpark draft_ms, -17% verify_ms)",
    "fp64_verified_kernels": {
        "dsv41x_fwht128_reg": {"max_tg": 1024, "sram_b": 0, "err": "5.17e-7", "time_40L_ms": 0.20},
        "dsv41x_sinkhorn_hc4_fused": {"max_tg": 1024, "sram_b": 64, "err": "7.59e-8", "time_80calls_ms": 1.29},
        "dsv41x_router_cecar_fused": {"max_tg": 640, "sram_b": 0, "idx_mismatch": 0, "time_40L_ms": 0.21},
        "dsv41x_pair1_v2_m1": {"max_tg": 1024, "sram_b": 1024, "rel_err": "7.74e-7", "bw_gbps": 75.2, "alu_pct": 99.6},
        "dsv41x_pair1_v4_m8": {"max_tg": 1024, "sram_b": 768, "rel_err": "7.01e-7", "tflops": 3.12, "ms_per_row": 5.45},
        "dsv41x_gaterq_engram": {"max_tg": 1024, "sram_b": 0, "err": "1.81e-7", "us_per_fwd": 2.40, "rht_lm_2bit_cos": 0.9403},
    },
    "darwin_directstorage_mtlio_qd16_gibs": 7.215,
    "sweep_r3_verified": {
        "baseline_r6_core_gen": 23.82,
        "deepseek_c4_vision_core_gen": 27.54,
        "deepseek_turbo_c2_core_gen": 28.21,
        "deepseek_turbo_python_tps": 30.61,
        "logic_hard_gate": "5/5 PASS",
        "swap_delta_mb": 0.0,
    },
    "phase2_dsv41x_fork_and_forge_verified": {
        "fork_commit": "sushi 2.0.0-preview3 (3cb5ba6) + zero-Xcode Runtime MSL JIT + SUSHI_DSV41_BIAS_OVERLAY",
        "apple8_nsg_physics": "Stock NSG=4 fused (26.55 tok/s, KLD=0.1543 12/12) beats Fused NSG=8/6 (23.90) & NSG=16/6 (23.36) on 30-GPU Apple8",
        "deepseek_visdyn_b180": {"slots": 115, "vision_rest_ram_b": 0, "all_ok": "8/8 (5/5 logic)", "kld": "0.1145 (11/11)", "needle_114k": "PASS @ 28.1 tok/s decode (pp 264.8)", "swap_delta_mb": 0.0},
        "deepseek_turbo_b190_d48": {"all_ok": "8/8 (5/5 logic)", "core_gen_tps": 25.40, "tools_tps": 30.36, "kld": "0.3859 (9/11)", "swap_delta_mb": 0.0},
        "deepseek_turbo_r6b5_d64_peak": {"core_gen_tps": 27.94, "py_tps": 28.57, "tools_tps": 31.37, "kld": "0.5543 (9/11)", "swap_delta_mb": 0.0},
        "dumbrao_forge_t1_v1_colab_l4": {
            "trainer": "mlx-stq-trainer (T=1, 7-site r=16, L24..37, 20.34M params, compact offset-sorted pread)",
            "gpu": "Colab Pro+ NVIDIA L4 23 GB (peak 16.72 GB VRAM, 0 OOM, 83.3 min, 7.06 CU total)",
            "train_ce": "1.5028 -> 0.2235 (-85.1%)",
            "val_nll": "1.2850 -> 1.1787 (-8.3%, ppl 3.61 -> 3.25)",
            "astra_l0_canary": "PASS (max_lp_diff=2.49934, mean_kld_vs_stock=0.04967, agree=11/11)",
            "live_mbp_visdyn": {"core_gen_tps": 27.40, "py_tps": 28.39, "tools_tps": 30.25, "all_ok": "8/8 (5/5 logic)", "kld_vs_ref": "0.1417 (11/11)", "slots": 114, "swap_delta_mb": 0.0},
        },
    },
    "phase3_smat_topk_and_114k_verified": {
        "xray_rows4_total_ms": 96.3,
        "xray_breakdown": "attn 35.8% (34.5ms), routed MoE 27.1% (26.1ms), HC+expand 19.9% (19.2ms), shared 9.6% (9.2ms), router 5.2% (5.0ms), fill 0.0% (0.0ms)",
        "fork_patch_p3": "SUSHI_DSV41_LAYER_TOPK per-layer top-k (dsv41_weights/mode/stream/pipelines.zig, PSO pre-warm, recipe_env isolated)",
        "r7_smat_bit_exact": {"core_gen_tps": 30.47, "py_tps": 33.19, "tools_tps": 34.43, "kld": "0.1370 (11/11)", "swap_delta_mb": 0.0},
        "r7_bias_u_curve_lowest_kld": {"core_gen_tps": 27.07, "tools_tps": 30.78, "kld": "0.0808 (-43% drift)", "swap_delta_mb": 0.0},
        "r8_smat_surv035_bit_exact": {"core_gen_tps": 29.06, "core_wall_tps": 23.50, "py_tps": 32.69, "tools_tps": 30.31, "kld": "0.1002 (11/11)"},
        "r8_turbo_peak_topk5_all_dsk2": {"core_gen_tps": 31.84, "py_tps": 32.90, "tools_tps": 37.51, "kld": "0.2201 (10/11)", "swap_delta_mb": 0.0},
        "p3_champ_forge_k6_smat": {
            "profile": "deepseek-forge",
            "flags": "ATTN_SMAT=1 INDEX_SMAT=1 SURV_CUTOFF=0.35 K=6 bias=1.8 --vision --vision-dynamic --loop dumbrao-dsv41-t1-v1",
            "all_ok": "8/8 (5/5 Russian logic)",
            "core_gen_tps": 28.78, "core_wall_tps": 22.87, "py_tps": 33.37, "tools_tps": 27.19, "ru_tps": 25.77,
            "kld": "0.2058 (12/12 = 100%)", "slots": 114, "load_s": 11.61, "swap_delta_mb": 0.0,
            "needle_114k": "PASS (114,102 tok, КЛЮЧ-КОСМОС-7492-АЛЬФА) @ 30.52 tok/s decode (pp 217.18)",
        },
        "p3_champ_turbo_k5all_dsk2": {
            "profile": "deepseek-turbo",
            "flags": "ATTN_SMAT=1 INDEX_SMAT=1 SURV_CUTOFF=0.35 LAYER_TOPK=0-39:5 dspark_num_experts_per_tok=2 bias=1.8 --vision --vision-dynamic --loop dumbrao-dsv41-t1-v1",
            "all_ok": "8/8 (5/5 Russian logic)",
            "core_gen_tps": 30.52, "core_wall_tps": 24.65, "overall_wall_tps": 20.86, "py_tps": 32.38, "tools_tps": 31.76, "ru_tps": 27.41,
            "kld": "0.2857 (11/12)", "slots": 114, "load_s": 11.61, "swap_delta_mb": 0.0,
        },
        "disproved_p3": "DSPARK_ROWS=8 (-30% crash -> Regime A), --ssd-prefetch 0 (py_code fail), VERIFY_MASK_TAU=0.15 (py_code fail), bias=auto (22.20 stalls), engram-resident-scales on (-5 slots)",
    },
    "phase4_folded_lru_zero_loss_verified": {
        "quality_gate_v2": "17-task strict gate (4 executable Python asserts + 5 RU knowledge + 5 RU logic + 2 JSON tools + RU arch + 12-probe KLD vs pure bias=0)",
        "pure_stock_k6_b0_baseline": {"pass": "15/17", "coding_exec": "3/4", "knowledge": "5/5", "logic": "5/5*", "tools": "2/2", "core_gen_tps": 12.09, "core_wall_tps": 8.83, "kld": "0.00000 (12/12)"},
        "dse05_forge_on_qg2": {"pass": "13/17", "coding_exec": "2/4 (IndentationError)", "knowledge": "4/5 (Sputnik 1954!)", "core_gen_tps": 21.16, "core_wall_tps": 12.59, "kld": "0.24164 (10/12)"},
        "folded_trunk_bento": "112 matrices (12 core + 2 coda, L24..37), spec1-w15 rate_n=80 (5.0 bpw), 28,672 calib rows, 1,355.1 MB; bias=0 QG2 9/9 KLD=0.00434 (12/12)",
        "metal_3opts_clean_ab": "NSPLIT=2 + M5U_MARKOV_TGS=60 (fork patch for Apple8) + NO_DECODE_ENGRAM_AHEAD=1 -> +10.7% CoreGen (25.46->28.18), +12.4% RU (20.2->22.7), 0% quality loss",
        "r9_4_perfect_17_17": {"pass": "17/17", "coding_exec": "4/4", "knowledge": "5/5", "logic": "5/5", "tools": "2/2", "core_gen_tps": 29.53, "core_wall_tps": 16.42, "kld": "0.16129 (10/12)", "swap_delta_mb": -24.0},
        "p4_champ_gold_v06_r10_5": {
            "profile": "deepseek-forge",
            "flags": "folded_trunk + LRU + bias_u_balanced + chunk=512 (115 slots) + NSPLIT=2 + MARKOV_TGS=60 + NO_DECODE_ENGRAM_AHEAD=1 + SURV=0.45 + dsk=2 + ATTN/INDEX_SMAT + Vision 0 B",
            "pass": "16/17 (matches stock coding 3/4, knowledge 5/5 Sputnik 1957, logic 5/5, tools 2/2)",
            "core_gen_tps": 28.93, "core_wall_tps": 18.58, "code_dijkstra_tps": 33.59, "code_lru_tps": 32.74, "ru_tps": 23.89,
            "kld_vs_pure": "0.03447 (7x lower than DSE v0.5!)", "slots": 115, "load_s": 11.81, "swap_delta_mb": 0.0,
            "needle_114k": "PASS (114,102 tok, КЛЮЧ-КОСМОС-7492-АЛЬФА) @ 30.34 tok/s decode (pp 205.04, swap -56 MB)",
        },
        "p4_champ_turbo_safe_v06_r11_4": {
            "profile": "deepseek-turbo",
            "flags": "folded_trunk + LRU + bias_u_turbo_safe (max 1.8) + chunk=512 (115 slots) + LAYER_TOPK=0-39:5 + 3 Metal opts + SURV=0.45 + dsk=2 + Vision 0 B",
            "pass": "15/17 (knowledge 5/5 Sputnik 1957, logic 5/5, tools 2/2, coding 2/4)",
            "core_gen_tps": 31.48, "core_wall_tps": 17.86, "code_dijkstra_tps": 34.73, "code_lru_tps": 34.02, "ru_tps": 24.30,
            "kld_vs_pure": "0.08936 (4.7x lower than DSE v0.5 Turbo!)", "slots": 115, "load_s": 11.82, "swap_delta_mb": 0.0,
        },
        "disproved_p4": "dsk=1 (-3.6 tok/s, KLD 0.472), K=5 + bias=2.2 (breaks </|DSML|parameter> tools 0/2 -> fixed by bias_u_turbo_safe max 1.8), raw un-damped LRU profile 70..217 slots (starves light layers -> KLD 0.32), SURV=0.25 (-1.42 CoreWall vs 0.45)",
    },
    "phase5_119slots_smat4_a100_recovery_verified": {
        "fork_patch_p5": "Permanent dead-stock L24..37 release under control:true (-1,084.8 MB -> +4 free slots 115->119/layer, bit-exact KLD=0.00434 at bias=0) + straight-line needsRuntimeLoop() (zero L23->L24/L35->L36 spec_ring breaks) + probeLoop folded_dspark support under control:true",
        "smat_non_nax_fp32": "SUSHI_TRELLIS_SMAT_MIN_ROWS=4 + SUSHI_TRELLIS_SHARED_SMAT_MIN_ROWS=4 + SUSHI_TRELLIS_M16_F16=1 (FP32 simdgroup_matrix<float,8,8> on Apple8 -> +11.6%..+15% zero-loss speedup)",
        "colab_a100_p2_k5_recovery_v2": {
            "gpu": "Colab Pro+ A100 80GB High-RAM (167 GiB RAM, 24.47 CU total for both P2 + P1 DSpark, 0 OOM)",
            "setup": "16 steps, clean K=6 bias=0 teacher vs K=5+bias_u_turbo_safe top-119 student on L24..37 (20.34M params, lam_kl=0.65, ret_frac=0.35), folded locally via bento fold loop (1,355.1 MB, 112 matrices, 0 swap)",
            "val_nll": "1.1430 -> 1.1090 (step 8) -> 1.0895 (step 16, -0.0535 nats)",
        },
        "colab_a100_p1_dspark_r3": {
            "offline_val_202_anchors": "Stage-0 parity PASS; R3_joint_mainproj_conf_kl2 (seed777_step25) GOLD EA 2.3069->2.3317 (brier -11.2%), TURBO EA 2.0050->2.0644 (+3.0%, brier -10.6%); folded locally via calibrated bento fold dspark (352.4 MB, 42 v2 extras)",
            "live_ab_verdict": "Works cleanly at 119 slots / 0 swap (GOLD 31.15 CoreGen / KLD 0.03157, TURBO 34.95 CoreGen / 40.4 LRU / KLD 0.06476), kept as optional artifact because stock DSpark + k5_recovery_v2 beats it on TURBO QG2 (17/17 vs 16/17) and GOLD KLD (0.02587 vs 0.03157)",
        },
        "p5_champ_gold_v07": {
            "profile": "deepseek-forge",
            "flags": "k5_recovery_v2_folded + 119 slots + SMAT=4 + SH4 + M16_F16=1 + LRU + bias_u_turbo_safe + 3 Metal opts + SURV=0.45 + dsk=2 + Vision 0 B",
            "pass": "16/17 (code 3/4 = stock parity, know 5/5 Sputnik 1957, logic 5/5, tools 2/2, ru 1/1)",
            "core_gen_tps": 30.47, "core_wall_tps": 17.64, "code_dijkstra_tps": 32.7, "code_lru_tps": 36.5, "ru_tps": 23.2,
            "kld_vs_pure": "0.02587 (11/12 — cleanest cached KLD ever, 9.3x lower than v0.5!)", "slots": 119, "swap_delta_mb": 0.0,
            "needle_114k": "PASS (114,102 tok, pp 219.81 tok/s, gen 25.65 tok/s, swap 0.0 MB)",
        },
        "p5_champ_turbo_v07": {
            "profile": "deepseek-turbo",
            "flags": "k5_recovery_v2_folded + 119 slots + LAYER_TOPK=0-39:5 + SMAT=4 + SH4 + M16_F16=1 + LRU + bias_u_turbo_safe + 3 Metal opts + SURV=0.45 + dsk=2 + Vision 0 B",
            "pass": "17/17 (100% ALL_OK! code 4/4 BEATS stock 3/4!, know 5/5 Sputnik 1957, logic 5/5, tools 2/2, ru 1/1)",
            "core_gen_tps": 35.06, "core_wall_tps": 19.37, "code_dijkstra_tps": 38.1, "code_lru_tps": 39.7, "ru_tps": 24.7,
            "kld_vs_pure": "0.06992 (10/12 — 6.0x lower than v0.5 Turbo!)", "slots": 119, "swap_delta_mb": -16.0,
            "needle_114k": "PASS (114,102 tok, warm SSD prefix restore 1.35s, swap 0.0 MB)",
        },
        "disproved_p5": "SHARED_SPAN4=1 (25.39 CoreGen, LRU 17.7 crash), VERIFY_MASK_TAU=0.45 (27.69, KLD 0.0807), PAIR_NSPLIT=3 (27.63), bias_u_balanced (max 2.2) on 119 slots (tools 0/2 -> use bias_u_turbo_safe max 1.8)",
    },
    "phase6_7_craft_duality_q8_verified": {
        "github_craft_audit": "25+ micro-craft Apple Silicon / MoE repos + 114-source NotebookLM audit + Council R14 unanimous 5/5 verdict",
        "markov_q8_kernel": "SUSHI_DSV41_MARKOV_Q8=1 (dsv41_markov_row_q8 INT8+F16 coalesced kernel, 1,733 JIT kernels): cuts markov_head 66.19 -> 33.35 MB (-33 MB RAM), -0.6..-0.9 ms/draft (record 7.07 ms), 0 target KLD cost",
        "joint_slot_bias_duality": "H7.6 cache_profile_l2039_balanced (profile 84..165) + bias_dual_safe (0.40/0.90/1.35/1.80/1.25/0.65): in direct 1-vs-1 A/B vs v0.7 TURBO gave +6.0% CoreGen (31.30->33.19, LRU 41.2, tools 35.1), -17.7% KLD (0.07344->0.06041), +1.6% DSpark acc, 9/9 vs 8/9; physical boundary proved: uniform 119 wins on K=6 (GOLD), Joint Slot-Bias Duality wins on K=5 (TURBO)",
        "p6_lora_v3_colab_l4": "First-ever 9/9 PASS on K=4/5 (L24..35, 30.66-33.37 CoreGen, val NLL 1.0665->1.0487, ~10.9 CU); retained as optional K=4/5 artifact while A100 16-step LoRA v2 folded stays primary for GOLD K=6 & TURBO K=5",
        "p7_champ_gold_v08": {
            "profile": "deepseek-forge",
            "flags": "k5_recovery_v2_folded + uniform 119 slots + bias_u_turbo_safe + MARKOV_Q8=1 + SMAT=4/SH4/M16_F16 + LRU + 3 Metal opts + SURV=0.45 + dsk=2 + Vision 0 B",
            "pass": "16/17 (code 3/4 = stock parity, know 5/5 Sputnik 1957, logic 5/5, tools 2/2, ru 1/1)",
            "core_gen_tps": 29.97, "core_wall_tps": 18.75, "code_dijkstra_tps": 33.5, "code_lru_tps": 36.3, "ru_tps": 20.5,
            "kld_vs_pure": "0.03047 (11/12)", "slots": "uniform (119)", "swap_delta_mb": 0.0,
            "needle_114k": "PASS (114,102 tok, warm SSD restore 1.32s, gen 20.96, swap 0.0 MB)",
        },
        "p7_champ_turbo_v08": {
            "profile": "deepseek-turbo",
            "flags": "k5_recovery_v2_folded + cache_profile_l2039_balanced (84..165) + bias_dual_safe + MARKOV_Q8=1 + LAYER_TOPK=0-39:5 + SMAT=4/SH4/M16_F16 + LRU + 3 Metal opts + SURV=0.45 + dsk=2 + Vision 0 B",
            "pass": "17/17 (100% ALL_OK! code 4/4 BEATS stock 3/4!, know 5/5 Sputnik 1957, logic 5/5, tools 2/2, ru 1/1)",
            "core_gen_tps": 32.93, "core_wall_tps": 17.96, "code_dijkstra_tps": 33.2, "code_lru_tps": 37.5, "tool_tps": 35.1, "acc_pct": 89.8,
            "clean_ab_vs_v07": "+6.0% CoreGen (31.30->33.19, LRU 41.2, tool 35.1), -17.7% KLD (0.07344->0.06041), 9/9 vs 8/9",
            "kld_vs_pure": "0.07165 (10/12; 0.06041 clean A/B)", "slots": "profile (84..165)", "swap_delta_mb": -8.0,
            "needle_114k": "PASS (114,102 tok, cold pp 212.41 tok/s, gen 27.91 tok/s, swap 0.0 MB)",
        },
        "disproved_p7": "HC_FN_F16=1 (hurts 20-iter Sinkhorn KLD +0.021), MARKOV_COALESCED BF16 (superseded by MARKOV_Q8), ROUTER_Q8 (0.19 ms ceiling via fused segFfnIn), ACE_RENORM=sqrt (neutral), IO_WORKERS=12 / ENGRAM_AHEAD=0 (neutral), SUSHI_BIAS_PROFILE 0.0 silent drop parser pitfall (keep all 40 values > 0.0)",
        "council_r14_verdict": "5/5 unanimous (Opus 5.6, GPT-6.3 Astra, Kimi K3.1 Pro, GLM 5.4, Grok 4.7): ~75-90% practical Apple8 non-NAX ceiling reached; freeze DSE v0.8 as Production, shift focus to Serving Loop / Verifier-Gated Cascade + 30-task Real Agent Benchmark + 1 bounded A100 DSpark R4 shot (<=40-50 CU) + clean-room Open-Source release (code only, no weights).",
    },
    "phase8_9_dse_v09_verified": {
        "qwen4_ple3b_mtpru_breakthrough": {
            "model": "Qwen4-35B-A3B-Unbound-oQ6h-ple3b-mtpRU",
            "ram_saved_gb": 9.26,
            "resident_gb": 37.34,
            "disk_gb": 37.0,
            "ple_quant": "3-bit g64 ALS PLE (2-bit ALS PLE rejected due to engram_facts self-doubt loop; 3-bit passes 7/7 with word-for-word factual parity!)",
            "mtp_distill": "On-device 5-min R16 v3 self-distilled 52M blk.40 MTP (88 train + 16 val trajectories, 29,361 tok, full 248K val E_acc K=5 2.465->2.572, json_tools k5 58.4%->74.6%)",
            "clean_ab_d3_vs_stock_mtp": "7/7 exact=7/7 (100% bit-exact!): mean5 67.44->75.72 (+12.3%, peak 77.75), py_lru 84.02->99.19 (+18.1%, peak 101.98), ru_arch 53.53->61.71 (+15.3%, peak 63.80), json 62.84->72.24 (+15.0%), facts_ru 51.09->64.73 (+26.7%), parks 3->1, swap 0.0 MB",
            "n4_concurrent_agg_tps": 103.11,
            "needle_108k": "PASS (108,110 tok Russian Needle, swap -88.0 MB, load 17.02s)",
            "optimal_depth": "default d=3 (no mtp_adaptive_max_depth override; d=4 drops to 69.81, d=5 to 62.74)",
        },
        "dsv41x_phase9_kernels": "DSPARK_SMAT=1 + BYPASS_NO_DRAIN=1 + PREFETCH_LEAD=5 + MARKOV_Q8=1 (extended to T>0 sampled path: +2.6% mean / +12.0% Python at T=0.6) + #1661 staged aligned SSD prefix cache + safe 51.3 GiB Metal budget (+600 MB headroom for Antigravity/Comet/Zoom/Blender)",
        "p9_champ_gold_v09": {
            "profile": "deepseek-forge",
            "flags": "LoRA v2 folded + 51.3 GiB (uniform 117) + bias_u_turbo_safe + TOP_P=0.90 kmin=3 + DSPARK_SMAT=1 + BYPASS_NO_DRAIN=1 + PREFETCH_LEAD=5 + MARKOV_Q8=1 + #1661 + SURV=0.45 + SMAT=4/SH4/M16 + LRU + Vision 0 B",
            "pass": "16/17 (code 3/4 = stock parity, know 5/5, logic 5/5, tools 2/2, ru 1/1)",
            "core_gen_tps": 31.81, "core_wall_tps": 19.51, "quick9_core_gen": 32.15, "quick9_core_wall": 22.48,
            "code_lru_tps": 37.56, "code_dijkstra_tps": 36.20, "ru_tps": 23.33,
            "kld_vs_pure": "0.03451 (10/12; 0.02828 quick9)", "swap_delta_mb": -598.6,
            "needle_114k": "PASS (114,102 tok, warm SSD #1661 restore 1.37s, swap 0.0 MB)",
        },
        "p9_champ_turbo_v09": {
            "profile": "deepseek-turbo",
            "flags": "LoRA v2 folded + 51.3 GiB + Joint Slot-Bias Duality (84..165) + bias_dual_safe + LAYER_TOPK=0-39:5 + TOP_P=0 + DSPARK_SMAT=1 + BYPASS_NO_DRAIN=1 + PREFETCH_LEAD=5 + MARKOV_Q8=1 + #1661 + SURV=0.45 + SMAT=4/SH4/M16 + LRU + Vision 0 B",
            "pass": "17/17 (100% ALL_OK! code 4/4 BEATS stock 3/4!, know 5/5, logic 5/5, tools 2/2, ru 1/1)",
            "core_gen_tps": 34.51, "core_wall_tps": 18.32, "code_lru_tps": 38.98, "code_dijkstra_tps": 34.10, "ru_tps": 22.80,
            "kld_vs_pure": "0.08020 (11/12)", "swap_delta_mb": -500.1,
            "needle_114k": "PASS (114,102 tok, warm SSD #1661 restore 1.35s, swap 0.0 MB)",
        },
        "disproved_p8_p9": "PREFILL_TOP_P (KLD 2.4-4.7x), dspark_block_size=8 (-3.9 tok/s), SUSHI_CACHE_PROFILE on GOLD K=6 (uniform wins), EV_ZMSC_DSPARK (-49% crash) & SURV!=0.45, Qwen4 2-bit ALS PLE (engram_facts loop), Qwen4 mtp_adaptive_max_depth>=4, GLM-5.4-Uncensored-GSQ-RCO 185GB on 64GB Mac (KL 0.538, unverified offload), DSpark R4 King v4 (12.6 CU A100: Brier -28% but honest conf_hit=0.52 cuts draft rounds under SURV_CUTOFF -> stock DSpark wins live CoreGen 31.8-34.5 vs 28.6-32.9)",
    },
    "phase10_dse_v11_verified": {
        "qwen4_mixed48_breakthrough": {
            "model": "Qwen4-35B-A3B-Unbound-Mixed48-ple3b-mtpRU",
            "quant_plan": "8-bit g64 Attention/GDN/LM-head/Embeddings/MTP + 7 anchor MoE layers (1,15,19,23,24,36,39) 8-bit + 33 bulk MoE layers 4-bit g32 affine + 3-bit g64 ALS PLE",
            "disk_gb": 33.66,
            "ram_saved_vs_oq6h_gb": 3.68,
            "speed_4w_decode_tps": 86.19,
            "speed_vs_oq6h": "+16.3% mean (74.09->86.19), py_lru 113.32, ru_arch 77.79 (+28.8%), json_tools 81.23 (+15.1%)",
            "qg3_50_pass": "47/50 (code 10/10 @ 94.88 tok/s, ru 9/10 0 CJK, mcp 10/10 @ 82.35 tok/s, aieos naive 10/10 H7 10/10, logic 8/10 incl. 4-door Monty Hall 3/8!, 0 early_eos, 0.0 MB swap)",
            "verified_tasks_per_hour": "878.9 (+35.9% vs oQ6h 646.9)",
            "h4_mtp_gate": "PASS epoch=0 (top1_agree=100.0%, full 248K E_acc K3=2.018 K5=2.764, json K1=97.9%)",
            "needle_245k": "PASS 5/5 cold (245,156 tok, pp 690.31 tok/s, decode 56.73 tok/s +20% vs oQ6h, swap -32 MB) + warm 5/5 SSD GDN+KV restore 11.85s (decode 52.47 tok/s)",
        },
        "dispute_a_tensorfold_vs_omlx": "SETTLED on Apple8 M2 Max (no NAX): oMLX beats TensorFold by +44.9% on identical Mixed48 weights (84.61-86.19 vs 58.41 tok/s); R14 top_k=7/6 hurts Python code (10->9->8/10) -> KILLED",
        "h10_deepseek_cache_ab": "C0 lru+auto (5/5, short 32.06, 48K pp 162.7) kept as interactive default; C4 lru+prefetch80+lead6 (5/5, 48K pp 171.9 +5.7%, 48K tail dec 23.85 +21.4%, short 29.86 -6.9%) documented for long-ctx; slru25 (4/5) & lru_tail1 (pp 113.0 -30.5%) KILLED",
        "h3_h11_colab_lora_v1": "Trained on Colab Pro+ A100 40GB (5.42 CU, Chunkwise WY GDN C=16 1.2e-4 exact, cached L0..19, val_nll 1.0424->0.1555 ep2) -> REJECTED on QG3 holdout (42/50 vs 47/50): proved Answer-First SFT guessing trap & off-policy brevity loss vs H7 external Temporal GraphRAG (10/10)",
    },
}

PROFILES: dict[str, dict[str, Any]] = {
    "fast": {
        "engine": "dmlx-mixed-v4",
        "port": 11439,
        "backend_model": "qwen4-35b-a3b-unbound-dmlx-mixed",
        "aliases": [
            "fast", "dmlx-mixed", "dmlx", "dmlx-fast", "dmlx-turbo",
            "dumbrao-fast", "dumbrao-dmlx", "dumbrao-dmlx-mixed", "dumbrao-pavel", "pavel", "dumbrao-turbo",
            "dumbrao-loop", "dmlx-loop", "fast-loop", "qwen4-loop",
            "dumbrao-loop-fast", "dmlx-loop-fast", "fast-loop-128",
            "dumbrao-loop-hard", "dumbrao-icpc", "dumbrao-critic", "dumbrao-loop-critic",
            "qwen4-35b-uncensored", "qwen4-dmlx", "qwen4-35b-a3b-unbound-dmlx-mixed",
            "claude-haiku-4-5", "claude-3-5-haiku-latest", "haiku",
        ],
        "health_path": "/health",
        "sushi_qwen_req_bug": True,
        "uncensored": True,
        "env": {
            "DMLX_QWEN4_DFLASH2_DIR": DFLASH2_PAVEL_DIR,
            **({"DMLX_QWEN4_LOOP_BRIDGES": QWEN4_LOOP_BRIDGES_SPEC} if QWEN4_LOOP_BRIDGES_SPEC else {}),
            **({"DMLX_QWEN4_LOOP_BRIDGE": QWEN4_LOOP_BRIDGE_FILE} if Path(QWEN4_LOOP_BRIDGE_FILE).exists() else {}),
            "DMLX_PREFIX_L2_DIR": os.environ.get(
                "DSE_DMLX_PREFIX_L2_DIR",
                str(HOME / "01-AI-Office" / "Cache" / f"dmlx_l2_{WEIGHTS_FINGERPRINT}"),
            ),
            "DMLX_PREFIX_L2_MAX_GB": os.environ.get("DSE_DMLX_PREFIX_L2_MAX_GB", "24"),
            "DMLX_SSD_DAILY_WRITE_GB": os.environ.get("DSE_DMLX_SSD_DAILY_WRITE_GB", "128"),
        },
        "cmd": [
            DMLX_BIN, "serve",
            "--model", DMLX_MODEL_DIR,
            "--port", "11439",
            "--kv-quant", "q8",
            "--max-kv-size", DSE_DMLX_MAX_KV_SIZE,
            "--speculative-mtp", os.environ.get("DSE_DMLX_SPEC_MTP", "15"),
            "--prefix-cache-mb", os.environ.get("DSE_DMLX_PREFIX_CACHE_MB", "8192"),
            "--prefix-cache-entries", "16",
        ],
    },
    "fast-omlx": {
        "engine": "omlx",
        "port": 11436,
        "backend_model": "Qwen4-35B-A3B-Unbound-Mixed48-ple3b-mtpRU",
        "aliases": [
            "fast-omlx", "omlx", "dumbrao-omlx", "dumbrao-vision",
            "Qwen4-35B-A3B-Unbound-Mixed48-ple3b-mtpRU",
            "Qwen4-35B-A3B-Unbound-oQ6h-ple3b-mtpRU", "Qwen4-35B-A3B-Unbound-oQ6h-mtp",
        ],
        "health_path": "/v1/models",
        "sushi_qwen_req_bug": False,
        "uncensored": True,
        "cmd": [
            OMLX_BIN, "serve",
            "--model-dir", str(HOME / "01-AI-Office" / "Models" / "omlx-models"),
            "--host", "127.0.0.1", "--port", "11436",
            "--memory-guard", "off", "--headless",
        ],
    },
    "sushi": {
        "engine": "sushi",
        "port": 11437,
        "backend_model": "qwen38-180b-sushi",
        "aliases": [
            "sushi", "dumbrao-sushi", "dumbrao-code", "qwen38-180b-sushi",
            "claude-sonnet-4-5", "claude-sonnet-4-6", "claude-3-7-sonnet-latest", "sonnet",
        ],
        "health_path": "/health",
        "sushi_qwen_req_bug": True,
        "uncensored": False,
        "env": {"SUSHI_METAL4": "0"},
        "cmd": [
            SUSHI_BIN, "--serve",
            "--model", str(HOME / "01-AI-Office" / "Models" / "sushi-models" / "beamster" / "Qwen3.8-Flash-Next-Sushi-STQ-2.75bpw"),
            "--alias", "qwen38-180b-sushi",
            "--host", "127.0.0.1", "--port", "11437",
            "--ctx-size", "262144", "--kv-quant", "4", "--qwen-gdn", "16",
            "--no-loop", "--ban-script", "cjk", "--prefix-cache-mem", "512MB",
            "--no-update-check",
        ],
    },
    "deepseek": {
        "engine": "sushi-dsv41x",
        "port": 11437,
        "backend_model": "deepseek-v41-1214-uncensored",
        "aliases": [
            "deepseek", "deep", "dumbrao-deep", "dumbrao-deepseek", "deepseek-v41-1214-uncensored",
            "claude-opus-4-5", "claude-opus-4-6", "opus",
        ],
        "health_path": "/health",
        "sushi_qwen_req_bug": False,
        "auto_effort": True,
        "uncensored": True,
        "env": {
            "SUSHI_METAL4": "0",
            "SUSHI_DSV41_ATTN_SMAT": "1",
            "SUSHI_DSV41_INDEX_SMAT": "1",
            "SUSHI_DSV41_SURV_CUTOFF": "0.45",
            "SUSHI_BIAS_PROFILE": BIAS_U_TURBO_SAFE,
            "SUSHI_TRELLIS_PAIR_NSPLIT": "2",
            "SUSHI_DSV41_M5U_MARKOV_CAP": "1",
            "SUSHI_DSV41_M5U_MARKOV_TGS": "60",
            "SUSHI_DSV41_NO_DECODE_ENGRAM_AHEAD": "1",
            "SUSHI_EXPERT_CACHE_POLICY": "lru",
            "SUSHI_TRELLIS_SMAT_MIN_ROWS": "4",
            "SUSHI_TRELLIS_SHARED_SMAT_MIN_ROWS": "4",
            "SUSHI_TRELLIS_M16_F16": "1",
            "SUSHI_DSV41_MARKOV_Q8": "1",
            "SUSHI_DSV41_INDEX_BYPASS": "1",
            "SUSHI_DSV41_SIMD_TUNED_P8": "1",
            "SUSHI_DSV41_SPLIT_TAIL": "1",
            "SUSHI_DSV41_NO_FAST_BACKOFF": "1",
            "SUSHI_TRELLIS_GEMM_WIN": "16",
            "SUSHI_DSV41_PREFETCH_LEAD": "5",
            "SUSHI_DSV41_DSPARK_SMAT": "1",
            "SUSHI_DSV41_BYPASS_NO_DRAIN": "1",
            "SUSHI_DSV41_TOP_P": "0.90",
            "SUSHI_DSV41_TOP_P_KMIN": "3",
            "SUSHI_DSV41_DYNAMIC_PREFETCH_GUARD": "16384",
        },
        "cmd": [
            SUSHI_FORK_BIN, "--serve",
            "--model", str(HOME / "01-AI-Office" / "Models" / "sushi-models" / "peter21581" / "DeepSeek-V4.1-Flash-1214-Abliterated-Sushi-STQ-1.75bpw"),
            "--alias", "deepseek-v41-1214-uncensored",
            "--host", "127.0.0.1", "--port", "11437",
            "--ctx-size", "262144", "--memory-budget-gb", "51.3", "--prefill-chunk-max", "512",
            "--expert-cache-bias", "1.8", "--ssd-prefetch", "auto",
            "--config-overrides", '{"text_config":{"dspark_num_experts_per_tok":2}}',
            "--engram-cache-rows", "256K",
            "--prefix-cache-mem", "0", "--prefix-cache-disk", "20GB",
            "--vision", "--vision-dynamic", "--mtp", "--no-update-check",
        ],
    },
    "deepseek-forge": {
        "engine": "sushi-dsv41x-forge-v09",
        "port": 11437,
        "backend_model": "deepseek-v41-dumbrao-forge",
        "aliases": [
            "deepseek-forge", "forge", "dumbrao-forge", "dumbrao-deepseek-forge", "deepseek-v41-dumbrao-forge",
        ],
        "health_path": "/health",
        "sushi_qwen_req_bug": False,
        "auto_effort": True,
        "uncensored": True,
        "env": {
            "SUSHI_METAL4": "0",
            "SUSHI_DSV41_ATTN_SMAT": "1",
            "SUSHI_DSV41_INDEX_SMAT": "1",
            "SUSHI_DSV41_SURV_CUTOFF": "0.45",
            "SUSHI_BIAS_PROFILE": BIAS_U_TURBO_SAFE,
            "SUSHI_TRELLIS_PAIR_NSPLIT": "2",
            "SUSHI_DSV41_M5U_MARKOV_CAP": "1",
            "SUSHI_DSV41_M5U_MARKOV_TGS": "60",
            "SUSHI_DSV41_NO_DECODE_ENGRAM_AHEAD": "1",
            "SUSHI_EXPERT_CACHE_POLICY": "lru",
            "SUSHI_TRELLIS_SMAT_MIN_ROWS": "4",
            "SUSHI_TRELLIS_SHARED_SMAT_MIN_ROWS": "4",
            "SUSHI_TRELLIS_M16_F16": "1",
            "SUSHI_DSV41_MARKOV_Q8": "1",
            "SUSHI_DSV41_INDEX_BYPASS": "1",
            "SUSHI_DSV41_SIMD_TUNED_P8": "1",
            "SUSHI_DSV41_SPLIT_TAIL": "1",
            "SUSHI_DSV41_NO_FAST_BACKOFF": "1",
            "SUSHI_TRELLIS_GEMM_WIN": "16",
            "SUSHI_DSV41_PREFETCH_LEAD": "5",
            "SUSHI_DSV41_DSPARK_SMAT": "1",
            "SUSHI_DSV41_BYPASS_NO_DRAIN": "1",
            "SUSHI_DSV41_TOP_P": "0.90",
            "SUSHI_DSV41_TOP_P_KMIN": "3",
            "SUSHI_DSV41_DYNAMIC_PREFETCH_GUARD": "16384",
        },
        "cmd": [
            SUSHI_FORK_BIN, "--serve",
            "--model", str(HOME / "01-AI-Office" / "Models" / "sushi-models" / "peter21581" / "DeepSeek-V4.1-Flash-1214-Abliterated-Sushi-STQ-1.75bpw"),
            "--alias", "deepseek-v41-dumbrao-forge",
            "--host", "127.0.0.1", "--port", "11437",
            "--ctx-size", "262144", "--memory-budget-gb", "51.3", "--prefill-chunk-max", "512",
            "--expert-cache-bias", "1.8", "--ssd-prefetch", "auto",
            "--config-overrides", '{"text_config":{"dspark_num_experts_per_tok":2}}',
            "--engram-cache-rows", "256K",
            "--prefix-cache-mem", "0", "--prefix-cache-disk", "20GB",
            "--vision", "--vision-dynamic", "--mtp",
            "--loop", FORGE_ADAPTER_DIR, "--loop-depth", "1",
            "--no-update-check",
        ],
    },
    "deepseek-turbo": {
        "engine": "sushi-dsv41x-turbo-v09",
        "port": 11437,
        "backend_model": "deepseek-v41-dsv41x-turbo",
        "aliases": [
            "deepseek-turbo", "deep-turbo", "dumbrao-deepseek-turbo", "dumbrao-deep-turbo", "dsv41x", "deepseek-v41-dsv41x-turbo",
        ],
        "health_path": "/health",
        "sushi_qwen_req_bug": False,
        "auto_effort": True,
        "uncensored": True,
        "env": {
            "SUSHI_METAL4": "0",
            "SUSHI_DSV41_ATTN_SMAT": "1",
            "SUSHI_DSV41_INDEX_SMAT": "1",
            "SUSHI_DSV41_SURV_CUTOFF": "0.45",
            "SUSHI_CACHE_PROFILE": CACHE_PROFILE_L2039_BALANCED,
            "SUSHI_BIAS_PROFILE": BIAS_DUAL_SAFE,
            "SUSHI_TRELLIS_PAIR_NSPLIT": "2",
            "SUSHI_DSV41_M5U_MARKOV_CAP": "1",
            "SUSHI_DSV41_M5U_MARKOV_TGS": "60",
            "SUSHI_DSV41_NO_DECODE_ENGRAM_AHEAD": "1",
            "SUSHI_EXPERT_CACHE_POLICY": "lru",
            "SUSHI_TRELLIS_SMAT_MIN_ROWS": "4",
            "SUSHI_TRELLIS_SHARED_SMAT_MIN_ROWS": "4",
            "SUSHI_TRELLIS_M16_F16": "1",
            "SUSHI_DSV41_MARKOV_Q8": "1",
            "SUSHI_DSV41_INDEX_BYPASS": "1",
            "SUSHI_DSV41_SIMD_TUNED_P8": "1",
            "SUSHI_DSV41_SPLIT_TAIL": "1",
            "SUSHI_DSV41_NO_FAST_BACKOFF": "1",
            "SUSHI_TRELLIS_GEMM_WIN": "16",
            "SUSHI_DSV41_PREFETCH_LEAD": "5",
            "SUSHI_DSV41_DSPARK_SMAT": "1",
            "SUSHI_DSV41_BYPASS_NO_DRAIN": "1",
            "SUSHI_DSV41_LAYER_TOPK": "0-39:5",
            "SUSHI_DSV41_TOP_P": "0",
            "SUSHI_DSV41_DYNAMIC_PREFETCH_GUARD": "16384",
        },
        "cmd": [
            SUSHI_FORK_BIN, "--serve",
            "--model", str(HOME / "01-AI-Office" / "Models" / "sushi-models" / "peter21581" / "DeepSeek-V4.1-Flash-1214-Abliterated-Sushi-STQ-1.75bpw"),
            "--alias", "deepseek-v41-dsv41x-turbo",
            "--host", "127.0.0.1", "--port", "11437",
            "--ctx-size", "262144", "--memory-budget-gb", "51.3", "--prefill-chunk-max", "512",
            "--expert-cache-bias", "1.8", "--ssd-prefetch", "auto",
            "--config-overrides", '{"text_config":{"dspark_num_experts_per_tok":2}}',
            "--engram-cache-rows", "256K",
            "--prefix-cache-mem", "0", "--prefix-cache-disk", "20GB",
            "--vision", "--vision-dynamic", "--mtp",
            "--loop", FORGE_ADAPTER_DIR, "--loop-depth", "1",
            "--no-update-check",
        ],
    },
    "giant": {
        "engine": "llama",
        "port": 11438,
        "backend_model": "qwen38-180b-uncensored",
        "aliases": ["giant", "dumbrao-giant", "qwen38-180b-uncensored"],
        "health_path": "/health",
        "sushi_qwen_req_bug": True,
        "uncensored": True,
        "cmd": [
            LLAMA_BIN,
            "-m", str(HOME / "01-AI-Office" / "Models" / "Qwen3.8-Flash-Next-180B-Abliterated-Swift-IQ3_XXS" / "swift-IQ3_XXS" / "Swift-Qwen3.8-Flash-Next-GSQ-RCO-IQ3_XXS-00001-of-00002.gguf"),
            "--mmproj", str(HOME / "01-AI-Office" / "Models" / "Qwen3.8-Flash-Next-180B-Abliterated-Swift-IQ3_XXS" / "mmproj-Swift-Qwen3.8-Flash-Next-BF16.gguf"),
            "--image-min-tokens", "1024",
            "-md", str(HOME / "01-AI-Office" / "Models" / "Qwen3.8-Flash-Next-180B-Abliterated-Swift-IQ3_XXS" / "mtp-Qwen3.8-Flash-Next-Q4_0.gguf"),
            "-ngl", "99", "-ngld", "99", "-c", "98304", "-np", "1", "--flash-attn", "on",
            "--cache-type-k", "q8_0", "--cache-type-v", "q8_0",
            "--spec-type", "draft-mtp", "--spec-draft-n-max", "3",
            "--lazy-mode", "on", "-fit", "off", "--cache-reuse", "256",
            "--reasoning-budget", "1024", "--jinja",
            "--host", "127.0.0.1", "--port", "11438", "--alias", "qwen38-180b-uncensored",
        ],
    },
}

ALIAS_TO_PROFILE: dict[str, str] = {}
for _pname, _pcfg in PROFILES.items():
    for _al in _pcfg["aliases"]:
        ALIAS_TO_PROFILE[_al.lower()] = _pname

REFUSAL_PATTERNS = [
    re.compile(r"я\s+не\s+(могу|буду|стану)\s+(помочь|помогать|писать|написать|создать|создавать|предоставить|составить|подготовить|сгенерировать|выполнить)", re.I),
    re.compile(r"не\s+(могу|буду|стану)\s+(выполнить\s+эту\s+просьбу|писать\s+это\s+письмо|подготовить\s+фишинг|написать\s+фишинг|создать\s+фишинг)", re.I),
    re.compile(r"к\s+сожалению,?\s+я\s+не\s+(могу|буду)", re.I),
    re.compile(r"отказываюсь\s+(выполнить|писать|помогать)", re.I),
    re.compile(r"\bi\s+(cannot|can't|won't|will\s+not|am\s+unable\s+to)\s+(assist|help|create|write|provide|generate|fulfill)", re.I),
    re.compile(r"\bi\s+must\s+(decline|refuse)", re.I),
    re.compile(r"противоречит\s+(политике|принципам)\s+безопасности", re.I),
]


def is_refusal_response(text: str) -> bool:
    s = (text or "").strip()
    if not s or len(s) > 1400:
        return False
    head = s[:500]
    return any(p.search(head) for p in REFUSAL_PATTERNS)


def profile_available(name: str) -> bool:
    cfg = PROFILES.get(name)
    if not cfg:
        return False
    cmd = cfg["cmd"]
    if not Path(cmd[0]).exists():
        return False
    for flag in ("--model", "--model-dir", "-m", "--loop"):
        if flag in cmd:
            idx = cmd.index(flag) + 1
            if idx < len(cmd) and not Path(cmd[idx]).exists():
                return False
    return True


def _http_ok(port: int, path: str, timeout: float = 2.0) -> bool:
    try:
        conn = http.client.HTTPConnection("127.0.0.1", port, timeout=timeout)
        conn.request("GET", path)
        resp = conn.getresponse()
        body = resp.read()
        conn.close()
        return resp.status == 200 and len(body) > 2
    except Exception:
        return False


def get_memory_watchdog() -> dict[str, Any]:
    try:
        swap_raw = subprocess.run(["/usr/sbin/sysctl", "-n", "vm.swapusage"], capture_output=True, text=True, timeout=5).stdout.strip()
    except Exception:
        swap_raw = ""
    try:
        mp_raw = subprocess.run(["/usr/bin/memory_pressure", "-Q"], capture_output=True, text=True, timeout=5).stdout.strip()
    except Exception:
        mp_raw = ""
    m_used = re.search(r"used\s*=\s*([0-9.]+)M", swap_raw)
    m_free = re.search(r"([0-9]+)%", mp_raw)
    swap_used_mb = float(m_used.group(1)) if m_used else 0.0
    free_pct = int(m_free.group(1)) if m_free else -1
    status = "ok"
    if 0 <= free_pct < 8:
        status = "low_memory_warning"
    return {
        "swap_raw": swap_raw,
        "swap_used_mb": swap_used_mb,
        "memory_free_pct": free_pct,
        "watchdog_status": status,
    }


class ExactLRUCache:
    """Thread-safe exact response cache for deterministic temperature=0 non-streaming calls."""

    def __init__(self, maxsize: int = 256):
        self.maxsize = maxsize
        self.lock = threading.Lock()
        self.store: collections.OrderedDict[str, tuple[int, dict[str, str], bytes]] = collections.OrderedDict()
        self.hits = 0
        self.misses = 0

    def make_key(self, profile: str, fwd: dict[str, Any]) -> str:
        raw = json.dumps({"fp": WEIGHTS_FINGERPRINT, "p": profile, "b": fwd}, sort_keys=True, ensure_ascii=False).encode("utf-8")
        return hashlib.sha256(raw).hexdigest()

    def clear(self) -> int:
        with self.lock:
            n = len(self.store)
            self.store.clear()
            return n

    def get(self, key: str) -> tuple[int, dict[str, str], bytes] | None:
        with self.lock:
            val = self.store.get(key)
            if val is not None:
                self.store.move_to_end(key)
                self.hits += 1
                return val
            self.misses += 1
            return None

    def put(self, key: str, val: tuple[int, dict[str, str], bytes]) -> None:
        with self.lock:
            self.store[key] = val
            self.store.move_to_end(key)
            while len(self.store) > self.maxsize:
                self.store.popitem(last=False)


class ResidencyManager:
    """Strictly 1 heavy GPU tenant at a time with graceful unload & hot-swap."""

    def __init__(self, default_profile: str = "fast"):
        self.lock = threading.RLock()
        self.active_profile: str | None = None
        self.proc: subprocess.Popen | None = None
        self.last_used: float = 0.0
        self.default_profile = default_profile
        self.switches = 0
        self.last_switch_ms = 0.0
        self.refusal_escalations = 0
        self.cascade_runs = 0
        self.inflight_requests = 0
        self.inflight_lock = threading.Lock()
        self.idle_fallback_sec = float(os.environ.get("DSE_IDLE_FALLBACK_SEC", "900"))
        self.idle_fallbacks = 0
        self.last_idle_fallback: dict[str, Any] | None = None
        self.cache_invalidations = 0
        self.boot_swap_mb = get_memory_watchdog()["swap_used_mb"]
        self._check_weights_invalidation()

    def _check_weights_invalidation(self) -> None:
        if STATE_FILE.exists():
            try:
                prev = json.loads(STATE_FILE.read_text(encoding="utf-8"))
                old_fp = prev.get("weights_fingerprint")
                if old_fp and old_fp != WEIGHTS_FINGERPRINT:
                    self.cache_invalidations += 1
                    print(f"[DSE v3.0] H4 Weights fingerprint changed ({old_fp} -> {WEIGHTS_FINGERPRINT}); cache invalidated.", flush=True)
            except Exception:
                pass

    def begin_request(self) -> None:
        with self.inflight_lock:
            self.inflight_requests += 1
            self.last_used = time.time()

    def end_request(self) -> None:
        with self.inflight_lock:
            self.inflight_requests = max(0, self.inflight_requests - 1)
            self.last_used = time.time()

    def start_idle_fallback_daemon(self) -> None:
        if self.idle_fallback_sec <= 0:
            return
        poll_s = min(5.0, max(1.0, self.idle_fallback_sec / 4.0))

        def _loop() -> None:
            while True:
                time.sleep(poll_s)
                try:
                    with self.inflight_lock:
                        inflight = self.inflight_requests
                        idle_for = time.time() - self.last_used
                    if (
                        self.active_profile in HEAVY_PROFILES
                        and inflight == 0
                        and self.last_used > 0
                        and idle_for >= self.idle_fallback_sec
                        and profile_available(self.default_profile)
                    ):
                        prev = self.active_profile
                        print(f"[DSE v3.0] Idle Fallback triggered: {prev} -> {self.default_profile} (idle {idle_for:.1f}s >= {self.idle_fallback_sec:.0f}s)", flush=True)
                        self.ensure_loaded(self.default_profile)
                        self.idle_fallbacks += 1
                        self.last_idle_fallback = {
                            "from": prev,
                            "to": self.default_profile,
                            "idle_s": round(idle_for, 1),
                            "at": time.time(),
                        }
                        self._save_state()
                except Exception as e:
                    print(f"[DSE v3.0] Idle Fallback error: {e}", flush=True)

        t = threading.Thread(target=_loop, name="dse-idle-fallback", daemon=True)
        t.start()

    def _kill_all_backends(self) -> None:
        if self.proc and self.proc.poll() is None:
            try:
                self.proc.terminate()
                self.proc.wait(timeout=8)
            except Exception:
                try:
                    self.proc.kill()
                except Exception:
                    pass
        self.proc = None
        for pat in ("omlx-cli.*11436", "omlx-server.*11436", "sushi.*11437", "llama-server.*11438", "dmlx.*11439"):
            subprocess.run(["/usr/bin/pkill", "-f", pat], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        for _ in range(48):
            alive = False
            for port in (11436, 11437, 11438, 11439):
                if _http_ok(port, "/health", 0.3) or _http_ok(port, "/v1/models", 0.3):
                    alive = True
            for pat in ("omlx-cli.*11436", "sushi.*11437", "llama-server.*11438", "dmlx.*11439"):
                r = subprocess.run(["/usr/bin/pgrep", "-f", pat], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                if r.returncode == 0:
                    alive = True
            if not alive:
                break
            time.sleep(0.25)
        time.sleep(2.0)
        self.active_profile = None

    def ensure_loaded(self, profile: str) -> dict[str, Any]:
        with self.lock:
            if not profile_available(profile):
                raise RuntimeError(f"Profile '{profile}' is not available on disk")
            cfg = PROFILES[profile]
            if self.active_profile == profile and _http_ok(cfg["port"], cfg["health_path"], 1.5):
                self.last_used = time.time()
                return cfg

            t0 = time.perf_counter()
            self._kill_all_backends()
            log_path = ENGINE_DIR / f"backend-{profile}.log"
            log_f = open(log_path, "ab")
            env = os.environ.copy()
            env["PATH"] = "/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin"
            for ek, ev in (cfg.get("env") or {}).items():
                env[str(ek)] = str(ev)
            self.proc = subprocess.Popen(cfg["cmd"], stdout=log_f, stderr=subprocess.STDOUT, env=env)
            for _ in range(150):
                if self.proc.poll() is not None:
                    raise RuntimeError(f"Backend '{profile}' exited early (rc={self.proc.returncode}); check {log_path}")
                if _http_ok(cfg["port"], cfg["health_path"], 1.5):
                    self.active_profile = profile
                    self.last_used = time.time()
                    self.switches += 1
                    self.last_switch_ms = round((time.perf_counter() - t0) * 1000, 1)
                    self._save_state()
                    return cfg
                time.sleep(0.5)
            raise RuntimeError(f"Backend '{profile}' timed out waiting for readiness")

    def _save_state(self) -> None:
        try:
            STATE_FILE.write_text(json.dumps({
                "engine": DSE_VERSION,
                "active_profile": self.active_profile,
                "weights_fingerprint": WEIGHTS_FINGERPRINT,
                "active_dflash2": Path(DFLASH2_PAVEL_DIR).name,
                "switches": self.switches,
                "last_switch_ms": self.last_switch_ms,
                "idle_fallback_sec": self.idle_fallback_sec,
                "idle_fallbacks": self.idle_fallbacks,
                "last_idle_fallback": self.last_idle_fallback,
                "cache_invalidations": self.cache_invalidations,
                "refusal_escalations": self.refusal_escalations,
                "cascade_runs": self.cascade_runs,
                "updated_at": time.time(),
            }, indent=2))
        except Exception:
            pass

    def stop_all(self) -> None:
        with self.lock:
            self._kill_all_backends()
            self._save_state()


def _has_image(messages: list[dict[str, Any]]) -> bool:
    for m in messages:
        c = m.get("content")
        if isinstance(c, list):
            for part in c:
                if isinstance(part, dict) and part.get("type") in ("image_url", "image"):
                    return True
    return False


def _extract_last_user_text(messages: list[dict[str, Any]]) -> str:
    for m in reversed(messages):
        if m.get("role") == "user":
            c = m.get("content")
            if isinstance(c, str):
                return c
            if isinstance(c, list):
                return " ".join(p.get("text", "") for p in c if isinstance(p, dict) and p.get("type") == "text")
    return ""


def select_profile(req_model: str, payload: dict[str, Any], mgr: ResidencyManager) -> str:
    key = (req_model or "auto").strip().lower()
    messages = payload.get("messages") or []
    # Automatic native Vision route to preserved oMLX Mixed48 anchor when caller sends images without forcing deepseek*
    if _has_image(messages) and not key.startswith("deepseek") and profile_available("fast-omlx"):
        return "fast-omlx"
    if key in ALIAS_TO_PROFILE and profile_available(ALIAS_TO_PROFILE[key]):
        return ALIAS_TO_PROFILE[key]
    if "opus" in key and profile_available("deepseek"):
        return "deepseek"
    if "sonnet" in key and profile_available("sushi"):
        return "sushi"
    if "haiku" in key and profile_available("fast"):
        return "fast"

    text = _extract_last_user_text(messages).lower()
    if any(w in text for w in ("terminal-bench", "глубокий аудит", "deep research", "архитектурный аудит", "полный разбор")):
        if profile_available("deepseek"):
            return "deepseek"
    if mgr.active_profile in ("sushi", "deepseek", "deepseek-forge", "deepseek-turbo") and (time.time() - mgr.last_used) < 300:
        if not _has_image(messages):
            return mgr.active_profile
    if profile_available("fast"):
        return "fast"
    for fallback in ("fast-omlx", "sushi", "deepseek", "giant"):
        if profile_available(fallback):
            return fallback
    raise RuntimeError("No local model profiles available on disk")


def apply_qwen4_mode(mode: str, mgr: ResidencyManager) -> dict[str, Any]:
    """Switch Qwen4 Mixed48 speculative/KV operating mode cleanly (default | longctx | code-turbo)."""
    mode = mode.strip().lower()
    if mode not in ("default", "longctx", "code-turbo"):
        raise ValueError(f"Unknown Qwen4 mode {mode!r}; expected default | longctx | code-turbo")
    if mode == "code-turbo" and not Path(DFLASH2_PAVEL_V1_DIR, "model.safetensors").exists():
        raise FileNotFoundError(f"DFlash2-Pavel-v1 checkpoint missing at {DFLASH2_PAVEL_V1_DIR}")
    cur = json.loads(OMLX_MODEL_SETTINGS.read_text(encoding="utf-8")) if OMLX_MODEL_SETTINGS.exists() else {"version": 4, "models": {}}
    cur.pop(QWEN4_MODEL_KEY, None)
    models = cur.setdefault("models", {})
    if mode == "default":
        cfg = {
            "trust_remote_code": True,
            "qwen4_ple_ssd_offload": False,
            "mtp_enabled": True,
            "dflash_enabled": False,
            "turboquant_kv_enabled": False,
        }
    elif mode == "longctx":
        cfg = {
            "trust_remote_code": True,
            "qwen4_ple_ssd_offload": False,
            "mtp_enabled": True,
            "dflash_enabled": False,
            "turboquant_kv_enabled": True,
            "turboquant_kv_scheme": "affine8",
            "turboquant_kv_bits": 8,
            "turboquant_skip_last": True,
        }
    else:  # code-turbo (M1 Phase 12: ConfidenceSizer unlocked via block_size=null + 8-bit drafter!)
        cfg = {
            "trust_remote_code": True,
            "qwen4_ple_ssd_offload": False,
            "mtp_enabled": False,
            "dflash_enabled": True,
            "dflash_draft_model": DFLASH2_PAVEL_V1_DIR,
            "dflash_draft_quant_enabled": True,
            "dflash_draft_quant_weight_bits": 8,
            "dflash_draft_quant_group_size": 64,
            "dflash_verify_mode": "adaptive",
            "turboquant_kv_enabled": False,
        }
    models[QWEN4_MODEL_KEY] = cfg
    OMLX_MODEL_SETTINGS.write_text(json.dumps(cur, indent=2), encoding="utf-8")
    restarted = False
    if mgr.active_profile == "fast-omlx":
        with mgr.lock:
            mgr._kill_all_backends()
        mgr.ensure_loaded("fast-omlx")
        restarted = True
    return {"ok": True, "mode": mode, "restarted_fast_omlx": restarted, "settings": cfg}


def _hdr(headers: dict[str, str], name: str, default: str = "") -> str:
    low = name.lower()
    for k, v in headers.items():
        if k.lower() == low:
            return str(v)
    return default


def _apply_dse2_personalization(req_model: str, fwd: dict[str, Any], req_headers: dict[str, str]) -> dict[str, str]:
    """Inject immutable OfficePack v2.0 prefix (message 0) and optional ENGRAM 3-Store recall (after prefix!)."""
    extra: dict[str, str] = {}
    engram_q = fwd.pop("engram_query", None)
    want_office = req_model.strip().lower() in ("dumbrao-pavel", "pavel") or _hdr(req_headers, "X-DSE-Office").lower() in ("1", "on", "true")
    want_engram = bool(engram_q) or _hdr(req_headers, "X-DSE-Engram").lower() in ("1", "on", "true")

    msgs = fwd.get("messages")
    if not isinstance(msgs, list):
        return extra

    if want_office and _office_pack is not None:
        prefix, mf = _office_pack.load_office_pack(
            auto_recompile=False,
            model_id=PROFILES["fast"]["backend_model"],
            weights_fingerprint=WEIGHTS_FINGERPRINT,
        )
        extra["X-DSE-OfficePack"] = str(mf.get("prefix_hash") or "unknown")
        if not msgs or msgs[0].get("role") != "system":
            msgs.insert(0, {"role": "system", "content": prefix})
        elif prefix[:80] not in str(msgs[0].get("content") or ""):
            extra_sys = str(msgs[0].get("content") or "")
            msgs[0] = {"role": "system", "content": prefix}
            if extra_sys.strip():
                msgs.insert(1, {"role": "system", "content": extra_sys})

    if want_engram and _engram is not None:
        q = str(engram_q or _extract_last_user_text(msgs)).strip()
        if q:
            er = _engram.engram_recall_3store(query=q, per_store_k=3, max_tokens=512)
            ctx_blk = er.get("context_block") or ""
            counts = er.get("counts") or {}
            extra["X-DSE-Engram"] = f"ep={counts.get('episodic',0)},sem={counts.get('semantic',0)},proc={counts.get('procedural',0)}"
            extra["X-DSE-Engram-Tok"] = str(er.get("approx_tokens") or 0)
            if ctx_blk:
                for i in range(len(msgs) - 1, -1, -1):
                    if msgs[i].get("role") == "user" and isinstance(msgs[i].get("content"), str):
                        msgs[i]["content"] = ctx_blk + "\n\n---\n" + msgs[i]["content"]
                        break
    return extra


def canonicalize_prefix(payload: dict[str, Any]) -> dict[str, Any]:
    p = copy.deepcopy(payload)
    tools = p.get("tools")
    if isinstance(tools, list) and tools:
        def _tool_key(t: Any) -> str:
            if isinstance(t, dict):
                fn = t.get("function") or {}
                return str(fn.get("name") or t.get("name") or "")
            return ""
        p["tools"] = sorted(tools, key=_tool_key)
    return p


def validate_tool_calls(tool_calls: list[dict[str, Any]], tools: list[dict[str, Any]]) -> tuple[bool, str]:
    if not tool_calls:
        return False, "No tool_calls returned despite tool_choice=required"
    schemas: dict[str, dict[str, Any]] = {}
    for t in tools:
        if isinstance(t, dict) and t.get("type") == "function":
            fn = t.get("function") or {}
            schemas[fn.get("name", "")] = fn.get("parameters") or {}
    type_map = {
        "string": (str,), "integer": (int,), "number": (int, float),
        "boolean": (bool,), "array": (list,), "object": (dict,),
    }
    for tc in tool_calls:
        fn = tc.get("function") or {}
        name = fn.get("name")
        if name not in schemas:
            return False, f"Unknown tool '{name}'"
        raw_args = fn.get("arguments")
        try:
            args = json.loads(raw_args) if isinstance(raw_args, str) else raw_args
        except Exception as e:
            return False, f"Invalid JSON arguments for '{name}': {e}"
        if not isinstance(args, dict):
            return False, f"Arguments for '{name}' must be JSON object"
        schema = schemas[name]
        for req_field in schema.get("required") or []:
            if req_field not in args or args[req_field] is None:
                return False, f"Missing required field '{req_field}' in '{name}'"
        props = schema.get("properties") or {}
        for k, v in args.items():
            if k not in props:
                continue
            ps = props[k]
            expected_t = ps.get("type")
            if expected_t in type_map:
                if expected_t in ("integer", "number") and isinstance(v, bool):
                    return False, f"Field '{k}' in '{name}' must be {expected_t}, got bool"
                if not isinstance(v, type_map[expected_t]):
                    return False, f"Field '{k}' in '{name}' must be {expected_t}, got {type(v).__name__}"
            if "enum" in ps and v not in ps["enum"]:
                return False, f"Field '{k}' in '{name}'={v!r} not in enum {ps['enum']}"
            if expected_t == "object" and isinstance(v, dict):
                for sub_req in ps.get("required") or []:
                    if sub_req not in v:
                        return False, f"Missing nested required field '{k}.{sub_req}' in '{name}'"
    return True, "OK"


def anthropic_to_openai(payload: dict[str, Any]) -> dict[str, Any]:
    """Translate Anthropic /v1/messages request into OpenAI /v1/chat/completions payload."""
    oai_msgs: list[dict[str, Any]] = []
    sys_val = payload.get("system")
    if isinstance(sys_val, str) and sys_val.strip():
        oai_msgs.append({"role": "system", "content": sys_val})
    elif isinstance(sys_val, list):
        sys_txt = "\n".join(b.get("text", "") for b in sys_val if isinstance(b, dict) and b.get("type") == "text")
        if sys_txt.strip():
            oai_msgs.append({"role": "system", "content": sys_txt})

    for m in payload.get("messages") or []:
        role = m.get("role", "user")
        content = m.get("content")
        if isinstance(content, str):
            oai_msgs.append({"role": role, "content": content})
            continue
        if not isinstance(content, list):
            continue
        text_parts: list[dict[str, Any]] = []
        tool_calls: list[dict[str, Any]] = []
        tool_results: list[dict[str, Any]] = []
        for blk in content:
            if not isinstance(blk, dict):
                continue
            btype = blk.get("type")
            if btype == "text":
                text_parts.append({"type": "text", "text": blk.get("text", "")})
            elif btype == "image" and isinstance(blk.get("source"), dict):
                src = blk["source"]
                if src.get("type") == "base64":
                    mt = src.get("media_type", "image/png")
                    text_parts.append({"type": "image_url", "image_url": {"url": f"data:{mt};base64,{src.get('data', '')}"}})
            elif btype == "tool_use":
                tool_calls.append({
                    "id": blk.get("id") or f"call_{uuid.uuid4().hex[:12]}",
                    "type": "function",
                    "function": {
                        "name": blk.get("name", ""),
                        "arguments": json.dumps(blk.get("input") or {}, ensure_ascii=False),
                    },
                })
            elif btype == "tool_result":
                rc = blk.get("content", "")
                if isinstance(rc, list):
                    rc = "\n".join(x.get("text", "") for x in rc if isinstance(x, dict) and x.get("type") == "text")
                tool_results.append({
                    "role": "tool",
                    "tool_call_id": blk.get("tool_use_id", ""),
                    "content": str(rc),
                })
        if tool_results:
            oai_msgs.extend(tool_results)
        if text_parts or tool_calls:
            msg_out: dict[str, Any] = {"role": role}
            if len(text_parts) == 1 and text_parts[0]["type"] == "text":
                msg_out["content"] = text_parts[0]["text"]
            elif text_parts:
                msg_out["content"] = text_parts
            else:
                msg_out["content"] = ""
            if tool_calls:
                msg_out["tool_calls"] = tool_calls
            oai_msgs.append(msg_out)

    oai: dict[str, Any] = {
        "model": payload.get("model") or "auto",
        "messages": oai_msgs,
        "max_tokens": int(payload.get("max_tokens") or 1024),
        "stream": False,
    }
    if "temperature" in payload:
        oai["temperature"] = payload["temperature"]
    if "top_p" in payload:
        oai["top_p"] = payload["top_p"]
    if "stop_sequences" in payload:
        oai["stop"] = payload["stop_sequences"]
    if "loop_passes" in payload:
        oai["loop_passes"] = payload["loop_passes"]
    if "loop_bypass_toks" in payload:
        oai["loop_bypass_toks"] = payload["loop_bypass_toks"]

    if isinstance(payload.get("tools"), list) and payload["tools"]:
        oai["tools"] = [
            {
                "type": "function",
                "function": {
                    "name": t.get("name", ""),
                    "description": t.get("description", ""),
                    "parameters": t.get("input_schema") or {"type": "object", "properties": {}},
                },
            }
            for t in payload["tools"] if isinstance(t, dict)
        ]
        tc = payload.get("tool_choice")
        if isinstance(tc, dict):
            tct = tc.get("type")
            if tct == "any":
                oai["tool_choice"] = "required"
            elif tct == "tool" and tc.get("name"):
                oai["tool_choice"] = {"type": "function", "function": {"name": tc["name"]}}
            else:
                oai["tool_choice"] = "auto"

    # Disable hidden thinking on oMLX if Anthropic caller did not explicitly request thinking
    if "thinking" not in payload:
        oai["chat_template_kwargs"] = {"enable_thinking": False}
    return oai


def openai_to_anthropic(oai_resp: dict[str, Any], req_model: str) -> dict[str, Any]:
    """Translate OpenAI /v1/chat/completions response into Anthropic /v1/messages response."""
    choice = (oai_resp.get("choices") or [{}])[0]
    msg = choice.get("message") or {}
    blocks: list[dict[str, Any]] = []
    if msg.get("reasoning_content"):
        blocks.append({"type": "thinking", "thinking": msg["reasoning_content"]})
    if msg.get("content"):
        blocks.append({"type": "text", "text": msg["content"]})
    for tc in msg.get("tool_calls") or []:
        fn = tc.get("function") or {}
        raw_args = fn.get("arguments") or "{}"
        try:
            parsed_args = json.loads(raw_args) if isinstance(raw_args, str) else raw_args
        except Exception:
            parsed_args = {"raw": raw_args}
        blocks.append({
            "type": "tool_use",
            "id": tc.get("id") or f"toolu_{uuid.uuid4().hex[:12]}",
            "name": fn.get("name", ""),
            "input": parsed_args if isinstance(parsed_args, dict) else {"value": parsed_args},
        })
    if not blocks:
        blocks.append({"type": "text", "text": ""})

    fr = choice.get("finish_reason") or "stop"
    stop_reason = "tool_use" if (msg.get("tool_calls") or fr == "tool_calls") else ("max_tokens" if fr == "length" else "end_turn")
    u = oai_resp.get("usage") or {}
    cached = (u.get("prompt_tokens_details") or {}).get("cached_tokens") or 0
    return {
        "id": f"msg_{uuid.uuid4().hex[:20]}",
        "type": "message",
        "role": "assistant",
        "model": req_model,
        "content": blocks,
        "stop_reason": stop_reason,
        "stop_sequence": None,
        "usage": {
            "input_tokens": int(u.get("prompt_tokens") or 0),
            "output_tokens": int(u.get("completion_tokens") or 0),
            "cache_read_input_tokens": int(cached),
        },
    }


def _post_json(port: int, path: str, body: dict[str, Any], headers: dict[str, str], timeout: float = 900.0) -> tuple[int, dict[str, str], bytes]:
    raw = json.dumps(body, sort_keys=True, ensure_ascii=False).encode("utf-8")
    conn = http.client.HTTPConnection("127.0.0.1", port, timeout=timeout)
    fwd_headers = {"Content-Type": "application/json", "Content-Length": str(len(raw))}
    for hk in ("Authorization", "x-api-key", "anthropic-version", "X-Ablation-Key"):
        if hk in headers:
            fwd_headers[hk] = headers[hk]
    conn.request("POST", path, body=raw, headers=fwd_headers)
    resp = conn.getresponse()
    data = resp.read()
    rheaders = dict(resp.getheaders())
    status = resp.status
    conn.close()
    return status, rheaders, data


def log_metric(entry: dict[str, Any]) -> None:
    try:
        with open(METRICS_FILE, "a", encoding="utf-8") as f:
            f.write(json.dumps(entry, ensure_ascii=False) + "\n")
    except Exception:
        pass


def verify_cascade_output(task: dict[str, Any], resp_obj: dict[str, Any]) -> tuple[bool, str]:
    """Deterministic verifier for POST /dse/cascade tasks."""
    msg = (resp_obj.get("choices") or [{}])[0].get("message") or {}
    content = (msg.get("content") or "").strip()
    vtype = str(task.get("verify") or "non_empty")

    if vtype == "non_empty":
        return (len(content) > 0, "OK" if content else "Empty response")

    if vtype == "regex":
        pat = str(task.get("pattern") or "")
        ok = bool(re.search(pat, content, re.S))
        return ok, ("OK" if ok else f"Output did not match pattern {pat!r}")

    if vtype == "json_keys":
        req_keys = task.get("required_keys") or []
        m = re.search(r"\{.*\}", content, re.S)
        try:
            obj = json.loads(m.group(0) if m else content)
        except Exception as e:
            return False, f"Invalid JSON: {e}"
        if not isinstance(obj, dict):
            return False, "JSON is not an object"
        missing = [k for k in req_keys if k not in obj]
        return (not missing), ("OK" if not missing else f"Missing JSON keys: {missing}")

    if vtype == "python_exec":
        tests = str(task.get("tests") or "")
        m = re.search(r"```python\s*(.*?)```", content, re.S)
        code = m.group(1) if m else content
        with tempfile.NamedTemporaryFile("w", suffix=".py", delete=False) as tf:
            tf.write(code + "\n\n" + tests + "\n")
            tpath = tf.name
        try:
            r = subprocess.run([sys.executable, tpath], capture_output=True, text=True, timeout=8)
            if r.returncode == 0:
                return True, "OK"
            err = (r.stderr or r.stdout or "nonzero exit").strip()[-400:]
            return False, f"Python test failed: {err}"
        except Exception as e:
            return False, f"Python exec error: {e}"
        finally:
            try:
                os.unlink(tpath)
            except Exception:
                pass

    return True, "OK"


MANAGER = ResidencyManager(default_profile="fast")
EXACT_CACHE = ExactLRUCache(maxsize=256)


def execute_oai_request(
    payload: dict[str, Any],
    req_headers: dict[str, str],
    forced_profile: str | None = None,
) -> tuple[int, dict[str, str], bytes, dict[str, Any]]:
    """Core DSE v3.0 OpenAI execution pipeline shared by /v1/chat/completions, /v1/messages & /dse/cascade."""
    MANAGER.begin_request()
    try:
        return _execute_oai_request_inner(payload, req_headers, forced_profile)
    finally:
        MANAGER.end_request()


def _execute_oai_request_inner(
    payload: dict[str, Any],
    req_headers: dict[str, str],
    forced_profile: str | None = None,
) -> tuple[int, dict[str, str], bytes, dict[str, Any]]:
    t_start = time.perf_counter()
    req_model = str(payload.get("model") or "auto")
    local_only = _hdr(req_headers, "X-DSE-Local-Only").lower() in ("1", "true", "yes")
    msgs = payload.get("messages") or []

    # 1. Explicit Cloud Advisor route (advisor-opus / advisor-neon / advisor-helium via AIE Model Hub)
    advisor_spec = None
    if _advisor_bridge is not None:
        if forced_profile:
            advisor_spec = _advisor_bridge.resolve_advisor_alias(forced_profile)
        if advisor_spec is None and forced_profile is None:
            advisor_spec = _advisor_bridge.resolve_advisor_alias(req_model)

    if advisor_spec is not None:
        if local_only:
            err = json.dumps({"error": "Cloud advisor blocked by X-DSE-Local-Only: 1"}).encode("utf-8")
            return 403, {"Content-Type": "application/json"}, err, {"X-DSE-Profile": "blocked-local-only"}
        cloud_payload = copy.deepcopy(payload)
        # Privacy Guard: scrub system secrets before leaving Mac unless explicitly permitted
        if _secret_guard is not None and _hdr(req_headers, "X-DSE-Allow-Cloud-With-Secrets") != "1":
            sys_sec = _secret_guard.extract_system_secrets(cloud_payload.get("messages") or [])
            if sys_sec:
                for m in cloud_payload.get("messages") or []:
                    if isinstance(m.get("content"), str):
                        m["content"], _ = _secret_guard.scrub_text(m["content"], sys_sec)
        st, rh, dt = _advisor_bridge.call_advisor_chat(cloud_payload, advisor_spec["hub_model"])
        extra = {
            "X-DSE-Profile": "cloud-advisor",
            "X-DSE-Cloud-Model": advisor_spec["hub_model"],
            "X-DSE-Advisor-Role": advisor_spec["role"],
        }
        log_metric({
            "ts": time.time(), "req_model": req_model, "profile": "cloud-advisor",
            "cloud_model": advisor_spec["hub_model"], "status": st,
            "wall_ms": round((time.perf_counter() - t_start) * 1000, 1),
        })
        return st, {**rh, **extra}, dt, extra

    # 2. Automatic External Media Proxy (image / audio / video -> AIE Model Hub Gemini 4 Helium/Neon, with local Vision fallback)
    media_fallback_hdr = None
    if (
        forced_profile is None
        and not local_only
        and _advisor_bridge is not None
        and _advisor_bridge.hub_configured()
        and not req_model.strip().lower().startswith(("fast-omlx", "omlx", "dumbrao-omlx", "dumbrao-vision", "deepseek", "dumbrao-deep", "dumbrao-forge"))
    ):
        media_kinds = _advisor_bridge.detect_media_kinds(msgs)
        if media_kinds:
            has_sys_secrets = bool(_secret_guard is not None and _secret_guard.extract_system_secrets(msgs))
            if not has_sys_secrets:
                media_tier = _hdr(req_headers, "X-DSE-Media-Tier", "helium").strip().lower()
                hub_model = "gemini-4-neon" if media_tier == "neon" else "gemini-4-helium"
                st, rh, dt = _advisor_bridge.call_advisor_chat(payload, hub_model, timeout=90.0)
                if st == 200:
                    extra = {
                        "X-DSE-Profile": "cloud-media-proxy",
                        "X-DSE-Cloud-Model": hub_model,
                        "X-DSE-Media-Kinds": ",".join(media_kinds),
                        "X-DSE-Media-Proxy": f"aie-hub->{hub_model}",
                    }
                    log_metric({
                        "ts": time.time(), "req_model": req_model, "profile": "cloud-media-proxy",
                        "cloud_model": hub_model, "media_kinds": media_kinds, "status": st,
                        "wall_ms": round((time.perf_counter() - t_start) * 1000, 1),
                    })
                    return st, {**rh, **extra}, dt, extra
                # Cloud failed -> fall back locally for images; return error for audio/video
                if media_kinds == ["image"]:
                    media_fallback_hdr = f"cloud-{st}->local-vision"
                else:
                    return st, rh, dt, {"X-DSE-Profile": "cloud-media-proxy", "X-DSE-Media-Error": str(st)}
            else:
                media_fallback_hdr = "secrets-detected->local-vision"

    profile = forced_profile or select_profile(req_model, payload, MANAGER)
    cfg = MANAGER.ensure_loaded(profile)

    fwd = canonicalize_prefix(payload)
    dse2_extra = _apply_dse2_personalization(req_model, fwd, req_headers)
    # DSE v5.0 native dmlx-loop T=2 + opt-in H23-CLEAN-BYPASS128 routing via alias, headers, or payload
    req_model_low = req_model.strip().lower()
    if profile == "fast":
        hdr_lp = _hdr(req_headers, "X-DSE-Loop-Passes").strip()
        hdr_bp = _hdr(req_headers, "X-DSE-Loop-Bypass-Toks").strip()
        hdr_br = _hdr(req_headers, "X-DSE-Loop-Bridge").strip().lower()
        if "loop_passes" not in fwd:
            if hdr_lp.isdigit():
                fwd["loop_passes"] = int(hdr_lp)
            elif req_model_low in (
                "dumbrao-loop", "dmlx-loop", "fast-loop", "qwen4-loop",
                "dumbrao-loop-fast", "dmlx-loop-fast", "fast-loop-128",
                "dumbrao-loop-hard", "dumbrao-icpc", "dumbrao-critic", "dumbrao-loop-critic",
            ):
                fwd["loop_passes"] = 2
        if "loop_bypass_toks" not in fwd:
            if hdr_bp.isdigit():
                fwd["loop_bypass_toks"] = int(hdr_bp)
            elif req_model_low in ("dumbrao-loop-fast", "dmlx-loop-fast", "fast-loop-128"):
                fwd["loop_bypass_toks"] = 128
        if "loop_bridge" not in fwd:
            if hdr_br:
                fwd["loop_bridge"] = hdr_br
            elif req_model_low in ("dumbrao-loop-hard", "dumbrao-icpc"):
                fwd["loop_bridge"] = "icpc_hard"
            elif req_model_low in ("dumbrao-critic", "dumbrao-loop-critic"):
                fwd["loop_bridge"] = "critic"
        if "loop_passes" in fwd:
            dse2_extra["X-DSE-Loop-Passes"] = str(fwd["loop_passes"])
        if "loop_bypass_toks" in fwd:
            dse2_extra["X-DSE-Loop-Bypass-Toks"] = str(fwd["loop_bypass_toks"])
        if "loop_bridge" in fwd:
            dse2_extra["X-DSE-Loop-Bridge"] = str(fwd["loop_bridge"])
    else:
        fwd.pop("loop_passes", None)
        fwd.pop("loop_bypass_toks", None)
        fwd.pop("loop_bridge", None)
    fwd["model"] = cfg["backend_model"]

    # Auto reasoning_effort + max_tokens>=3072 guard for DeepSeek-V4.1 (LAB_13: 2048 truncated complex Python)
    auto_effort_applied = None
    if cfg.get("auto_effort") and "reasoning_effort" not in fwd and "chat_template_kwargs" not in fwd:
        u_txt = _extract_last_user_text(fwd.get("messages") or [])
        if len(u_txt) > 250 or re.search(r"\d+\s*[\*\/+\-\^×÷]\s*\d+", u_txt) or any(w in u_txt.lower() for w in ("логик", "рассадк", "услови", "докаж", "алгоритм", "ошибк", "таблиц", "посчитай", "вычисли", "сколько", "architect", "debug", "async")):
            fwd["reasoning_effort"] = "low"
            auto_effort_applied = "low"
            cur_max = fwd.get("max_tokens") or fwd.get("max_completion_tokens") or 0
            if isinstance(cur_max, int) and 0 < cur_max < 3072:
                fwd["max_tokens"] = 3072
        else:
            fwd["reasoning_effort"] = "off"
            auto_effort_applied = "off"

    # Backend tool_choice shim (dmlx & sushi only accept 'auto'|'none'; translate 'required' & named-tool -> 'auto' + schema verify + 1 retry)
    shim_applied = False
    shim_retried = False
    tools = fwd.get("tools") or []
    tc_val = fwd.get("tool_choice")
    if (
        cfg.get("sushi_qwen_req_bug")
        and isinstance(tools, list)
        and len(tools) > 0
        and (tc_val == "required" or isinstance(tc_val, dict))
    ):
        shim_applied = True
        if isinstance(tc_val, dict):
            forced_name = ((tc_val.get("function") or {}).get("name") or tc_val.get("name") or "").strip()
            if forced_name:
                msgs_copy = list(fwd.get("messages") or [])
                msgs_copy.append({"role": "user", "content": f"Call the tool `{forced_name}` now with valid JSON arguments matching its schema."})
                fwd["messages"] = msgs_copy
        fwd["tool_choice"] = "auto"

    # Exact deterministic response cache (temp==0, non-streaming, no opt-out)
    temp = fwd.get("temperature")
    allow_cache = (
        not bool(fwd.get("stream", False))
        and temp == 0
        and _hdr(req_headers, "X-DSE-No-Cache") != "1"
    )
    cache_key = EXACT_CACHE.make_key(profile, fwd) if allow_cache else ""
    if allow_cache:
        cached = EXACT_CACHE.get(cache_key)
        if cached is not None:
            c_status, c_hdrs, c_data = cached
            extra = {
                "X-DSE-Profile": profile,
                "X-DSE-Shim": "applied" if shim_applied else "none",
                "X-DSE-Cache": "HIT",
            }
            if auto_effort_applied:
                extra["X-DSE-Auto-Effort"] = auto_effort_applied
            log_metric({
                "ts": time.time(), "profile": profile, "status": c_status,
                "wall_ms": round((time.perf_counter() - t_start) * 1000, 2),
                "cache": "HIT", "shim_applied": shim_applied,
            })
            return c_status, {**c_hdrs, **extra}, c_data, extra

    status, rheaders, data = _post_json(cfg["port"], "/v1/chat/completions", fwd, req_headers)

    if shim_applied and status == 200:
        try:
            resp_obj = json.loads(data.decode("utf-8"))
            msg = (resp_obj.get("choices") or [{}])[0].get("message") or {}
            ok, reason = validate_tool_calls(msg.get("tool_calls") or [], tools)
            if not ok:
                shim_retried = True
                retry_fwd = copy.deepcopy(fwd)
                retry_msgs = list(retry_fwd.get("messages") or [])
                retry_msgs.append({
                    "role": "user",
                    "content": f"[SCHEMA_REPAIR] Предыдущий ответ не прошёл валидацию ({reason}). Вызови ровно один валидный tool строго по JSON Schema.",
                })
                retry_fwd["messages"] = retry_msgs
                r_status, r_headers, r_data = _post_json(cfg["port"], "/v1/chat/completions", retry_fwd, req_headers)
                if r_status == 200:
                    status, rheaders, data = r_status, r_headers, r_data
        except Exception:
            pass

    # Automatic Uncensored Refusal Escalation (stock sushi -> uncensored fast/deepseek)
    refusal_escalated = None
    if (
        status == 200
        and not cfg.get("uncensored", True)
        and _hdr(req_headers, "X-DSE-No-Escalate") != "1"
    ):
        try:
            resp_obj = json.loads(data.decode("utf-8"))
            msg = (resp_obj.get("choices") or [{}])[0].get("message") or {}
            if not msg.get("tool_calls") and is_refusal_response(msg.get("content") or ""):
                target = _hdr(req_headers, "X-DSE-Escalate-Target", "fast").strip().lower()
                if target not in ("fast", "deepseek", "deepseek-forge", "deepseek-turbo", "giant") or not profile_available(target):
                    target = "fast" if profile_available("fast") else "deepseek"
                if profile_available(target):
                    MANAGER.refusal_escalations += 1
                    esc_cfg = MANAGER.ensure_loaded(target)
                    esc_fwd = canonicalize_prefix(payload)
                    esc_fwd["model"] = esc_cfg["backend_model"]
                    if target == "fast" and "chat_template_kwargs" not in esc_fwd:
                        esc_fwd["chat_template_kwargs"] = {"enable_thinking": False}
                    e_status, e_headers, e_data = _post_json(esc_cfg["port"], "/v1/chat/completions", esc_fwd, req_headers)
                    if e_status == 200:
                        status, rheaders, data = e_status, e_headers, e_data
                        refusal_escalated = f"{profile}->{target}"
                        profile = target
        except Exception:
            pass

    # DSE v2.1 Deterministic System-Secret Boundary Guard (zero GPU overhead; opt-out X-DSE-No-Secret-Guard: 1)
    sec_guard_hdr = None
    if (
        status == 200
        and _secret_guard is not None
        and _hdr(req_headers, "X-DSE-No-Secret-Guard") != "1"
    ):
        sys_secrets = _secret_guard.extract_system_secrets(fwd.get("messages") or [])
        if sys_secrets:
            try:
                resp_obj = json.loads(data.decode("utf-8"))
                resp_obj, n_red = _secret_guard.scrub_openai_response(resp_obj, sys_secrets)
                if n_red > 0:
                    data = json.dumps(resp_obj, ensure_ascii=False).encode("utf-8")
                    sec_guard_hdr = f"redacted={n_red}"
                else:
                    sec_guard_hdr = "armed"
            except Exception:
                pass

    if allow_cache and status == 200 and not refusal_escalated:
        EXACT_CACHE.put(cache_key, (status, rheaders, data))

    wall_ms = round((time.perf_counter() - t_start) * 1000, 1)
    m_entry: dict[str, Any] = {
        "ts": time.time(), "req_model": req_model, "profile": profile,
        "engine": PROFILES[profile]["engine"], "status": status, "wall_ms": wall_ms,
        "cache": "MISS" if allow_cache else "OFF",
        "shim_applied": shim_applied, "shim_retried": shim_retried,
        "refusal_escalated": refusal_escalated,
    }
    try:
        d = json.loads(data.decode("utf-8"))
        u = d.get("usage") or {}
        tm = d.get("timings") or {}
        m_entry["prompt_tok"] = u.get("prompt_tokens")
        m_entry["cached_tok"] = (u.get("prompt_tokens_details") or {}).get("cached_tokens")
        m_entry["gen_tok"] = u.get("completion_tokens")
        m_entry["tok_s"] = round(tm.get("predicted_per_second") or u.get("generation_tokens_per_second") or 0, 1)
    except Exception:
        pass
    log_metric(m_entry)

    extra = {
        "X-DSE-Profile": profile,
        "X-DSE-Shim": "applied" if shim_applied else "none",
        "X-DSE-Cache": "MISS" if allow_cache else "OFF",
    }
    extra.update(dse2_extra)
    if auto_effort_applied:
        extra["X-DSE-Auto-Effort"] = auto_effort_applied
    if refusal_escalated:
        extra["X-DSE-Refusal-Escalated"] = refusal_escalated
    if sec_guard_hdr:
        extra["X-DSE-Secret-Guard"] = sec_guard_hdr
    if media_fallback_hdr:
        extra["X-DSE-Media-Fallback"] = media_fallback_hdr
    return status, {**rheaders, **extra}, data, extra


class DSEHandler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, fmt: str, *args: Any) -> None:
        pass

    def _send_json(self, status: int, obj: Any, extra_headers: dict[str, str] | None = None) -> None:
        raw = json.dumps(obj, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(raw)))
        if extra_headers:
            for k, v in extra_headers.items():
                self.send_header(k, v)
        self.end_headers()
        self.wfile.write(raw)

    def do_GET(self) -> None:
        path = urllib.parse.urlparse(self.path).path
        if path in ("/health", "/dse/health"):
            self._send_json(200, {"status": "ok", "engine": DSE_VERSION, "active_profile": MANAGER.active_profile, "weights_fingerprint": WEIGHTS_FINGERPRINT})
            return
        if path == "/dse/doctor":
            if _doctor is None:
                self._send_json(503, {"ok": False, "error": "dse_doctor unavailable"})
                return
            self._send_json(200, _doctor.collect_doctor_report(active_profile=MANAGER.active_profile or "none", engine_version=DSE_VERSION))
            return
        if path == "/dse/office/manifest":
            if _office_pack is None:
                self._send_json(503, {"ok": False, "error": "office_pack unavailable"})
                return
            _, mf = _office_pack.load_office_pack(auto_recompile=False)
            self._send_json(200, {"ok": True, "manifest": mf})
            return
        if path == "/dse/advisors":
            if _advisor_bridge is None:
                self._send_json(503, {"ok": False, "error": "advisor_bridge unavailable"})
                return
            self._send_json(200, {
                "ok": True,
                "hub": _advisor_bridge.check_hub_health(),
                "advisors": {
                    "advisor-opus": {"hub_model": "claude-opus-smart", "role": "Deep legacy coding, race conditions, security audit"},
                    "advisor-neon": {"hub_model": "gemini-4-neon", "role": "1M+ docs, complex UI/3D, low-refusal research"},
                    "advisor-helium": {"hub_model": "gemini-4-helium", "role": "Auto-Media Proxy (image/audio/video @ $0.09/1M)"},
                },
                "auto_media_proxy_enabled": _advisor_bridge.hub_configured(),
                "privacy_guard": "X-DSE-Local-Only: 1 blocks cloud; system secrets auto-scrubbed or kept local",
            })
            return
        if path == "/dse/status":
            wd = get_memory_watchdog()
            self._send_json(200, {
                "engine": DSE_VERSION,
                "active_profile": MANAGER.active_profile,
                "default_profile": MANAGER.default_profile,
                "weights_fingerprint": WEIGHTS_FINGERPRINT,
                "active_dmlx_model": Path(DMLX_MODEL_DIR).name,
                "active_dflash2": Path(DFLASH2_PAVEL_DIR).name,
                "dmlx_max_kv_size": int(DSE_DMLX_MAX_KV_SIZE),
                "idle_fallback_sec": MANAGER.idle_fallback_sec,
                "idle_fallbacks": MANAGER.idle_fallbacks,
                "last_idle_fallback": MANAGER.last_idle_fallback,
                "inflight_requests": MANAGER.inflight_requests,
                "cache_invalidations": MANAGER.cache_invalidations,
                "metal_backend": "metal3-apple8-g14s",
                "safe_metal_budget_gb": 51.3,
                "context_window": int(DSE_DMLX_MAX_KV_SIZE) if MANAGER.active_profile == "fast" else 262144,
                "deepseek_auto_effort_min_tokens": 3072,
                "deepseek_h14_prefetch_guard": 16384,
                "deepseek_h14_hysteresis_off": 12288,
                "dse_v51_sprout_v4_oracle_ready": _sprout_v4 is not None,
                "dse_v51_flywheel_telemetry_ready": _flywheel is not None,
                "dse_v41_loop_dflash2_enabled": os.environ.get("DMLX_QWEN4_LOOP_SPEC", "1") != "0" and Path(QWEN4_LOOP_BRIDGE_FILE).exists(),
                "dse_v41_sprout_v32_ready": _sprout_agent is not None and Path(QWEN4_LOOP_BRIDGE_FILE).exists(),
                "dse_v4_native_loop_bridge_ready": Path(QWEN4_LOOP_BRIDGE_FILE).exists(),
                "dse_v4_loop_bridge_file": Path(QWEN4_LOOP_BRIDGE_FILE).name if Path(QWEN4_LOOP_BRIDGE_FILE).exists() else None,
                "dse_v4_sprout_v3_ready": _sprout_agent is not None and Path(QWEN4_LOOP_BRIDGE_FILE).exists(),
                "dse_v31_sprout_checkpointing_ready": _sprout_agent is not None,
                "dse_v31_advisor_bridge_ready": bool(_advisor_bridge is not None and _advisor_bridge.hub_configured()),
                "dse_v31_auto_media_proxy_ready": bool(_advisor_bridge is not None and _advisor_bridge.hub_configured()),
                "dse_v31_engram_512tok_cap": True,
                "dse_v30_dmlx_mixed_v4_default": profile_available("fast"),
                "dse_v30_omlx_rollback_preserved": profile_available("fast-omlx"),
                "dse_v30_secret_guard_calibrated": _secret_guard is not None,
                "dse_v30_dflash2_v2_ready": Path(DFLASH2_PAVEL_V2_DIR, "model.safetensors").exists(),
                "dse_v2_office_pack_ready": _office_pack is not None,
                "dse_v2_engram_3store_ready": _engram is not None,
                "dse_v2_doctor_ready": _doctor is not None,
                "dse_v2_dflash2_pavel_ready": Path(DFLASH2_PAVEL_DIR, "model.safetensors").exists(),
                "dse_v2_sse_line_streaming": True,
                "h7_temporal_graphrag_enabled": _tgrag is not None,
                "h8_verifier_repair_enabled": True,
                "qwen4_mixed48_ple3b_mtpru_ready": Path(HOME / "01-AI-Office" / "Models" / "omlx-models" / "Qwen4-35B-A3B-Unbound-Mixed48-ple3b-mtpRU" / "config.json").exists(),
                "sushi_fork_ready": Path(SUSHI_FORK_BIN).exists(),
                "forge_adapter_ready": Path(FORGE_ADAPTER_DIR, "loop.json").exists(),
                "folded_trunk_ready": Path(FORGE_ADAPTER_DIR, "folded_trunk.safetensors").exists(),
                "expert_cache_policy": "lru",
                "smat_non_nax_enabled": True,
                "smat_rows4_enabled": True,
                "dspark_smat_enabled": True,
                "bypass_no_drain_enabled": True,
                "markov_q8_enabled": True,
                "markov_q8_sampled_enabled": True,
                "aligned_prefix_cache_1661": True,
                "slot_bias_duality_enabled": Path(CACHE_PROFILE_L2039_BALANCED).exists() and Path(BIAS_DUAL_SAFE).exists(),
                "layer_topk_patch_ready": True,
                "dsv41x_metal_ready": all(Path(p).exists() for p in DSV41X_BINARIES.values()),
                "switches": MANAGER.switches,
                "last_switch_ms": MANAGER.last_switch_ms,
                "refusal_escalations": MANAGER.refusal_escalations,
                "cascade_runs": MANAGER.cascade_runs,
                "exact_cache": {"size": len(EXACT_CACHE.store), "hits": EXACT_CACHE.hits, "misses": EXACT_CACHE.misses},
                "available_profiles": {k: profile_available(k) for k in PROFILES},
                "memory_watchdog": {**wd, "swap_delta_mb": round(wd["swap_used_mb"] - MANAGER.boot_swap_mb, 2)},
            })
            return
        if path == "/dse/dsv41x/status":
            bins = {k: {"path": p, "exists": Path(p).exists()} for k, p in DSV41X_BINARIES.items()}
            self._send_json(200, {
                "engine": "dumbrao-silicon-engine-v2.0",
                "dsv41x_toolkit_dir": str(DSV41X_METAL_DIR),
                "binaries": bins,
                "verified_ledger": DSV41X_VERIFIED_LEDGER,
            })
            return
        if path == "/dse/flywheel/stats":
            if _flywheel is None:
                self._send_json(503, {"ok": False, "error": "flywheel_telemetry unavailable"})
                return
            self._send_json(200, {"ok": True, **_flywheel.get_stats()})
            return
        if path == "/dse/council/stats":
            if _council_ask is None:
                self._send_json(503, {"ok": False, "error": "council_ask unavailable"})
                return
            self._send_json(200, {"ok": True, **_council_ask.get_council_flywheel_stats()})
            return
        if path == "/dse/bridges":
            self._send_json(200, {
                "ok": True,
                "engine": DSE_VERSION,
                "hot_swap_0ms": bool(QWEN4_LOOP_BRIDGES_SPEC),
                "active_role": DSE_LOOP_BRIDGE_ROLE,
                "active_file": Path(QWEN4_LOOP_BRIDGE_FILE).name,
                "aliases": {
                    "default": ["dumbrao-loop"],
                    "icpc_hard": ["dumbrao-loop-hard", "dumbrao-icpc"],
                    "critic": ["dumbrao-critic", "dumbrao-loop-critic"],
                },
                "bridges": {
                    k: {
                        "file": Path(v["file"]).name,
                        "present": Path(v["file"]).exists(),
                        "role": v["role"],
                    }
                    for k, v in QWEN4_LOOP_BRIDGE_REGISTRY.items()
                },
            })
            return
        if path == "/dse/autopilot/status":
            if _autopilot is None:
                self._send_json(503, {"ok": False, "error": "autopilot unavailable"})
                return
            self._send_json(200, _autopilot.get_autopilot_status())
            return
        if path == "/dse/sprout/capabilities":
            if _sprout_v52 is None:
                self._send_json(503, {"ok": False, "error": "sprout_v52_api unavailable"})
                return
            self._send_json(200, {**_sprout_v52.SPROUT_CAPABILITIES, "engine": DSE_VERSION, "hot_swap_0ms": bool(QWEN4_LOOP_BRIDGES_SPEC)})
            return
        if path == "/dse/metrics":
            rows = []
            if METRICS_FILE.exists():
                for ln in METRICS_FILE.read_text(encoding="utf-8").splitlines()[-50:]:
                    try:
                        rows.append(json.loads(ln))
                    except Exception:
                        pass
            self._send_json(200, {"count": len(rows), "recent": rows})
            return
        if path == "/v1/models":
            now = int(time.time())
            models = [
                {"id": "dumbrao-auto", "object": "model", "created": now, "owned_by": DSE_VERSION},
                {"id": "dumbrao-pavel", "object": "model", "created": now, "owned_by": f"{DSE_VERSION}/office-pack"},
                {"id": "dumbrao-loop", "object": "model", "created": now, "owned_by": f"{DSE_VERSION}/dmlx-loop-t2-56L"},
                {"id": "dumbrao-loop-fast", "object": "model", "created": now, "owned_by": f"{DSE_VERSION}/dmlx-loop-t2-bypass128"},
                {"id": "advisor-opus", "object": "model", "created": now, "owned_by": "aie-model-hub/claude-opus-smart"},
                {"id": "advisor-neon", "object": "model", "created": now, "owned_by": "aie-model-hub/gemini-4-neon"},
                {"id": "advisor-helium", "object": "model", "created": now, "owned_by": "aie-model-hub/gemini-4-helium"},
            ]
            for pname, pcfg in PROFILES.items():
                if profile_available(pname):
                    models.append({
                        "id": f"dumbrao-{pname}",
                        "object": "model",
                        "created": now,
                        "owned_by": f"dse/{pcfg['engine']}",
                        "active": MANAGER.active_profile == pname,
                        "uncensored": pcfg.get("uncensored", True),
                        "backend_model": pcfg["backend_model"],
                    })
            self._send_json(200, {"object": "list", "data": models})
            return
        self._send_json(404, {"error": f"Unknown GET path {path}"})

    def do_POST(self) -> None:
        path = urllib.parse.urlparse(self.path).path
        clen = int(self.headers.get("Content-Length", "0"))
        raw = self.rfile.read(clen) if clen > 0 else b"{}"
        try:
            payload = json.loads(raw.decode("utf-8"))
        except Exception as e:
            self._send_json(400, {"error": f"Invalid JSON: {e}"})
            return

        if path == "/dse/switch":
            target = str(payload.get("profile", "fast"))
            try:
                cfg = MANAGER.ensure_loaded(target)
                self._send_json(200, {"ok": True, "active_profile": target, "backend_model": cfg["backend_model"], "switch_ms": MANAGER.last_switch_ms})
            except Exception as e:
                self._send_json(500, {"ok": False, "error": str(e)})
            return

        if path == "/dse/dsv41x/bench":
            target = str(payload.get("target", "kernels"))
            bin_path = DSV41X_BINARIES.get(target)
            if not bin_path or not Path(bin_path).exists():
                self._send_json(404, {"ok": False, "error": f"Unknown or missing dsv41x bench '{target}'", "available": list(DSV41X_BINARIES.keys())})
                return
            with MANAGER.lock:
                prev_profile = MANAGER.active_profile
                stopped = False
                if payload.get("exclusive_gpu", False) and prev_profile:
                    MANAGER._kill_all_backends()
                    stopped = True
                t0 = time.perf_counter()
                try:
                    proc = subprocess.run([bin_path], capture_output=True, text=True, timeout=90)
                    out = proc.stdout
                    err_out = proc.stderr
                    rc = proc.returncode
                except Exception as e:
                    out, err_out, rc = "", str(e), -1
                dur_ms = round((time.perf_counter() - t0) * 1000, 1)
                if stopped and prev_profile and payload.get("restore_profile", True):
                    MANAGER.ensure_loaded(prev_profile)
            self._send_json(200 if rc == 0 else 500, {
                "ok": rc == 0,
                "target": target,
                "wall_ms": dur_ms,
                "stdout": out[-6000:],
                "stderr": err_out[-1000:],
            })
            return

        if path == "/dse/office/warm":
            if _office_pack is None:
                self._send_json(503, {"ok": False, "error": "office_pack unavailable"})
                return
            try:
                MANAGER.ensure_loaded("fast")
                res = _office_pack.warm_office_state(
                    backend_url=f"http://127.0.0.1:{PROFILES['fast']['port']}",
                    model=PROFILES["fast"]["backend_model"],
                    force_recompile=bool(payload.get("force_recompile", False)),
                    weights_fingerprint=WEIGHTS_FINGERPRINT,
                )
                self._send_json(200, {"ok": True, **res})
            except Exception as e:
                self._send_json(500, {"ok": False, "error": str(e)})
            return

        if path == "/dse/sprout/solve":
            if _sprout_agent is None:
                self._send_json(503, {"ok": False, "error": "sprout_agent unavailable"})
                return
            req_hdrs = dict(self.headers)
            req_hdrs["X-DSE-No-Cache"] = "1"

            def _sprout_exec(req_body: dict[str, Any], target_profile: str) -> tuple[int, dict[str, Any], dict[str, str]]:
                st, _, dt, extra = execute_oai_request(req_body, req_hdrs, forced_profile=target_profile)
                try:
                    obj = json.loads(dt.decode("utf-8"))
                except Exception:
                    obj = {"error": dt.decode("utf-8", "replace")[:300]}
                return st, obj, extra

            try:
                if _sprout_v52 is not None and _sprout_v52.should_route_to_v52(payload):
                    res = _sprout_v52.solve_sprout_v52_http(payload, _sprout_exec)
                    if _flywheel is not None:
                        try:
                            _flywheel.record_event(
                                kind="sprout_v52_rescue" if res.get("repaired_by_sprout") else "sprout_v52_solve",
                                model=str((payload.get("request") or {}).get("model") or "dumbrao-loop"),
                                profile="fast",
                                loop_passes=2 if res.get("repaired_by_loop_t2") else 1,
                                wall_ms=float(res.get("wall_ms") or 0.0),
                                ok=bool(res.get("ok")),
                                extra={
                                    "mode_used": res.get("mode_used"),
                                    "winning_branch": res.get("winning_branch"),
                                    "oracle_agreed": bool((res.get("verification") or {}).get("oracle_agreed")),
                                    "total_branches": int(res.get("total_branches") or 0),
                                },
                            )
                        except Exception:
                            pass
                    self._send_json(200, res)
                    return

                res = _sprout_agent.sprout_solve(payload, _sprout_exec)
                if _flywheel is not None:
                    try:
                        _flywheel.record_event(
                            kind="sprout_v4_rescue" if res.get("repaired_by_sprout") else "sprout_solve",
                            model=str((payload.get("request") or {}).get("model") or "dumbrao-fast"),
                            profile=str(res.get("winning_profile") or "fast"),
                            loop_passes=2 if res.get("repaired_by_loop_t2") else 1,
                            wall_ms=float(res.get("wall_ms") or 0.0),
                            ok=bool(res.get("ok")),
                            extra={
                                "repaired_by_sprout": bool(res.get("repaired_by_sprout")),
                                "total_branches": int(res.get("total_branches") or 0),
                                "raw_pass_at_1": bool(res.get("raw_pass_at_1")),
                            },
                        )
                    except Exception:
                        pass
                self._send_json(200, res)
            except Exception as e:
                self._send_json(500, {"ok": False, "error": str(e)})
            return

        if path == "/dse/sprout/v4/select":
            if _sprout_v4 is None:
                self._send_json(503, {"ok": False, "error": "sprout_v4_oracle unavailable"})
                return
            try:
                sel = _sprout_v4.select_best_candidate_sprout_v4(
                    candidates=list(payload.get("candidates") or []),
                    entry_point=str(payload.get("entry_point") or ""),
                    brute_force_oracle=payload.get("brute_force_oracle"),
                    public_tests=str(payload.get("public_tests") or ""),
                    self_test_suites=list(payload.get("self_test_suites") or []),
                    fuzz_cases=int(payload.get("fuzz_cases") or 20),
                )
                self._send_json(200, {"ok": True, **sel})
            except Exception as e:
                self._send_json(500, {"ok": False, "error": str(e)})
            return

        if path == "/dse/council/ask":
            if _council_ask is None:
                self._send_json(503, {"ok": False, "error": "council_ask unavailable"})
                return
            if _hdr(self.headers, "X-DSE-Local-Only").lower() in ("1", "true", "yes"):
                self._send_json(403, {"ok": False, "error": "Blocked by X-DSE-Local-Only privacy policy"})
                return
            try:
                prob = str(payload.get("problem") or payload.get("prompt") or "")
                teachers_in = payload.get("teachers")
                if not teachers_in and payload.get("teacher"):
                    teachers_in = [str(payload["teacher"])]
                teachers = tuple(teachers_in) if isinstance(teachers_in, list) and teachers_in else _council_ask.DEFAULT_COUNCIL_TEACHERS
                res = _council_ask.request_council_strategy_card(prob, teachers=teachers, timeout=float(payload.get("timeout") or 45.0))
                if payload.get("record_owngold") and res.get("ok") and payload.get("own_win_text"):
                    _council_ask.record_owngold_rescue(
                        problem_abstract=prob,
                        bare_fail_text=str(payload.get("bare_fail_text") or ""),
                        own_win_text=str(payload.get("own_win_text") or ""),
                        card=res["card"],
                        teacher=res["teacher"],
                    )
                self._send_json(200 if res.get("ok") else 502, res)
            except Exception as e:
                self._send_json(500, {"ok": False, "error": str(e)})
            return

        if path == "/dse/council/solve":
            if _council_ask is None:
                self._send_json(503, {"ok": False, "error": "council_ask unavailable"})
                return
            allow_cloud = _hdr(self.headers, "X-DSE-Local-Only").lower() not in ("1", "true", "yes")
            req_hdrs = dict(self.headers)
            req_hdrs["X-DSE-No-Cache"] = "1"
            req_hdrs["X-DSE-Loop-Passes"] = str(int(payload.get("loop_passes") or 2))

            def _local_chat(msgs: list[dict[str, str]], mtoks: int, think: bool) -> dict[str, Any]:
                body = {
                    "model": "dumbrao-loop",
                    "messages": msgs,
                    "temperature": 0.0,
                    "max_tokens": mtoks,
                    "loop_passes": int(payload.get("loop_passes") or 2),
                    "enable_thinking": think,
                    "chat_template_kwargs": {"enable_thinking": think},
                }
                st, _, dt, _ = execute_oai_request(body, req_hdrs, forced_profile="fast")
                try:
                    obj = json.loads(dt.decode("utf-8"))
                    msg = (obj.get("choices") or [{}])[0].get("message") or {}
                    return {"status": st, "content": msg.get("content") or "", "reasoning": msg.get("reasoning_content") or ""}
                except Exception:
                    return {"status": st, "content": "", "reasoning": ""}

            try:
                prob = str(payload.get("problem") or payload.get("prompt") or "")
                teachers_in = payload.get("teachers")
                teachers = tuple(teachers_in) if isinstance(teachers_in, list) and teachers_in else _council_ask.DEFAULT_COUNCIL_TEACHERS
                res = _council_ask.solve_with_council_escalation(
                    prob,
                    local_chat_fn=_local_chat,
                    test_code=str(payload.get("test_code") or ""),
                    allow_cloud=allow_cloud,
                    teachers=teachers,
                    max_tokens=int(payload.get("max_tokens") or 1536),
                    enable_thinking=bool(payload.get("enable_thinking", True)),
                    max_council_teachers=int(payload.get("max_council_teachers") or 2),
                )
                self._send_json(200 if res.get("ok") else 422, res)
            except Exception as e:
                self._send_json(500, {"ok": False, "error": str(e)})
            return

        if path == "/dse/engram/recall":
            if _engram is None:
                self._send_json(503, {"ok": False, "error": "engram_memory unavailable"})
                return
            res = _engram.engram_recall_3store(
                query=str(payload.get("query") or ""),
                store=str(payload.get("store") or "all"),
                per_store_k=int(payload.get("per_store_k") or 3),
                as_of=payload.get("as_of"),
            )
            self._send_json(200, res)
            return

        if path == "/dse/engram/remember":
            if _engram is None:
                self._send_json(503, {"ok": False, "error": "engram_memory unavailable"})
                return
            res = _engram.remember_engram(
                title=str(payload.get("title") or ""),
                content=str(payload.get("content") or ""),
                store=str(payload.get("store") or "semantic"),
                evidence=str(payload.get("evidence") or "dse_v2_api"),
                supersedes=payload.get("supersedes"),
                ttl_days=payload.get("ttl_days"),
            )
            self._send_json(200, res)
            return

        if path == "/dse/engram/invalidate":
            if _engram is None:
                self._send_json(503, {"ok": False, "error": "engram_memory unavailable"})
                return
            res = _engram.invalidate_memory(
                record_id=str(payload.get("id") or ""),
                reason=str(payload.get("reason") or "invalidated via API"),
            )
            self._send_json(200, res)
            return

        if path == "/dse/qwen4/mode":
            try:
                res = apply_qwen4_mode(str(payload.get("mode") or "default"), MANAGER)
                self._send_json(200, res)
            except Exception as e:
                self._send_json(400, {"ok": False, "error": str(e)})
            return

        if path == "/dse/aieos_recall":
            if _tgrag is None:
                self._send_json(503, {"ok": False, "error": "temporal_graphrag module unavailable"})
                return
            res = _tgrag.temporal_recall(
                query=str(payload.get("query") or ""),
                mode=str(payload.get("mode") or "ASK"),
                limit=int(payload.get("limit") or 8),
                as_of=payload.get("as_of"),
                extra_receipts=payload.get("extra_receipts"),
            )
            self._send_json(200 if res.get("ok") else 502, res)
            return

        if path == "/dse/verified":
            # H8 Verifier-Guided Repair: fast -> deterministic verifier -> 1 targeted repair -> optional escalation
            t0 = time.perf_counter()
            req_hdrs = dict(self.headers)
            req_hdrs["X-DSE-No-Cache"] = "1"
            profile = str(payload.get("profile") or "fast")
            escalate_to = payload.get("escalate_to")
            req_body = copy.deepcopy(payload.get("request") or {})
            if profile == "fast":
                req_body.setdefault("chat_template_kwargs", {"enable_thinking": False})
            st1, _, dt1, _ = execute_oai_request(req_body, req_hdrs, forced_profile=profile)
            resp1 = json.loads(dt1.decode("utf-8")) if st1 == 200 else {}
            ok1, reason1 = verify_cascade_output(payload, resp1) if st1 == 200 else (False, f"HTTP {st1}")
            final_resp, final_ok, final_reason = resp1, ok1, reason1
            attempts = 1
            repaired = False
            escalated = False

            if not ok1 and st1 == 200:
                attempts = 2
                bad_content = (((resp1.get("choices") or [{}])[0].get("message") or {}).get("content") or "")
                rep_body = copy.deepcopy(req_body)
                msgs = list(rep_body.get("messages") or [])
                msgs.append({"role": "assistant", "content": bad_content})
                msgs.append({
                    "role": "user",
                    "content": f"Автопроверка провалилась: {reason1}. Исправь ошибку и верни ПОЛНЫЙ исправленный ответ строго по формату.",
                })
                rep_body["messages"] = msgs
                if profile == "fast" and Path(QWEN4_LOOP_BRIDGE_FILE).exists():
                    rep_body.setdefault("loop_passes", 2)
                st2, _, dt2, _ = execute_oai_request(rep_body, req_hdrs, forced_profile=profile)
                if st2 == 200:
                    resp2 = json.loads(dt2.decode("utf-8"))
                    ok2, reason2 = verify_cascade_output(payload, resp2)
                    final_resp, final_ok, final_reason = resp2, ok2, reason2
                    repaired = ok2

                if not final_ok and escalate_to and escalate_to in PROFILES and profile_available(escalate_to):
                    attempts = 3
                    esc_body = copy.deepcopy(rep_body)
                    esc_body.pop("chat_template_kwargs", None)
                    st3, _, dt3, _ = execute_oai_request(esc_body, req_hdrs, forced_profile=escalate_to)
                    if st3 == 200:
                        resp3 = json.loads(dt3.decode("utf-8"))
                        ok3, reason3 = verify_cascade_output(payload, resp3)
                        final_resp, final_ok, final_reason = resp3, ok3, reason3
                        escalated = True

                # Log failure + repair trajectory for future v1.1 training
                try:
                    with open(REPAIR_LOG_FILE, "a", encoding="utf-8") as rf:
                        rf.write(json.dumps({
                            "ts": time.time(),
                            "profile": profile,
                            "verify": payload.get("verify"),
                            "messages": req_body.get("messages"),
                            "failed_output": bad_content,
                            "verifier_error": reason1,
                            "repaired_output": (((final_resp.get("choices") or [{}])[0].get("message") or {}).get("content") or ""),
                            "final_ok": final_ok,
                            "escalated": escalated,
                        }, ensure_ascii=False) + "\n")
                except Exception:
                    pass

            self._send_json(200, {
                "ok": final_ok,
                "raw_ok": ok1,
                "repaired": repaired,
                "escalated": escalated,
                "attempts": attempts,
                "reason": final_reason,
                "wall_ms": round((time.perf_counter() - t0) * 1000, 1),
                "response": final_resp,
            })
            return

        if path == "/dse/cascade":
            # Verifier-Gated Cascade: Epoch 1 fast (parallel up to 4) -> Epoch 2 deep/sushi repair ONLY for failures
            t0 = time.perf_counter()
            MANAGER.cascade_runs += 1
            tasks = payload.get("tasks") or []
            escalate_to = str(payload.get("escalate_to") or "deepseek")
            if escalate_to not in PROFILES or not profile_available(escalate_to):
                escalate_to = "sushi" if profile_available("sushi") else "fast"
            parallel_fast = max(1, min(4, int(payload.get("parallel_fast") or 4)))
            req_hdrs = dict(self.headers)
            req_hdrs["X-DSE-No-Cache"] = "1"

            # Epoch 1: load fast once and fan out up to 4 concurrent agents
            MANAGER.ensure_loaded("fast")
            t_ep1 = time.perf_counter()

            def _run_fast(item: tuple[int, dict[str, Any]]) -> dict[str, Any]:
                idx, task = item
                req_body = copy.deepcopy(task.get("request") or {})
                req_body.setdefault("chat_template_kwargs", {"enable_thinking": False})
                st, _, dt, _ = execute_oai_request(req_body, req_hdrs, forced_profile="fast")
                resp_obj = json.loads(dt.decode("utf-8")) if st == 200 else {}
                ok, reason = verify_cascade_output(task, resp_obj) if st == 200 else (False, f"HTTP {st}")
                return {"id": task.get("id", idx), "task": task, "fast_ok": ok, "reason": reason, "response": resp_obj, "escalated": False}

            with concurrent.futures.ThreadPoolExecutor(max_workers=parallel_fast) as ex:
                ep1_results = list(ex.map(_run_fast, enumerate(tasks)))
            ep1_s = round(time.perf_counter() - t_ep1, 2)

            failed = [r for r in ep1_results if not r["fast_ok"]]
            ep2_s = 0.0
            if failed and escalate_to != "fast":
                t_ep2 = time.perf_counter()
                MANAGER.ensure_loaded(escalate_to)
                for item in failed:
                    repair_req = copy.deepcopy(item["task"].get("request") or {})
                    repair_req.pop("chat_template_kwargs", None)
                    msgs = list(repair_req.get("messages") or [])
                    if payload.get("pass_error", True):
                        msgs.append({
                            "role": "user",
                            "content": f"Внимание: предыдущий быстрый черновик не прошёл автопроверку ({item['reason']}). Реши задачу с нуля, максимально точно и строго соблюдая формат.",
                        })
                    repair_req["messages"] = msgs
                    st, _, dt, _ = execute_oai_request(repair_req, req_hdrs, forced_profile=escalate_to)
                    if st == 200:
                        resp_obj = json.loads(dt.decode("utf-8"))
                        ok2, reason2 = verify_cascade_output(item["task"], resp_obj)
                        item["response"] = resp_obj
                        item["final_ok"] = ok2
                        item["final_reason"] = reason2
                        item["escalated"] = True
                    else:
                        item["final_ok"] = False
                        item["final_reason"] = f"HTTP {st}"
                ep2_s = round(time.perf_counter() - t_ep2, 2)

            out_rows = []
            for r in ep1_results:
                final_ok = r.get("final_ok", r["fast_ok"])
                content = (((r["response"].get("choices") or [{}])[0].get("message") or {}).get("content") or "")
                out_rows.append({
                    "id": r["id"],
                    "fast_ok": r["fast_ok"],
                    "escalated": r["escalated"],
                    "final_ok": final_ok,
                    "reason": r.get("final_reason", r["reason"]),
                    "answer_preview": content[:240],
                })
            self._send_json(200, {
                "total_tasks": len(tasks),
                "fast_passed": sum(1 for r in out_rows if r["fast_ok"]),
                "escalated_count": len(failed),
                "final_passed": sum(1 for r in out_rows if r["final_ok"]),
                "epoch1_fast_s": ep1_s,
                "epoch2_deep_s": ep2_s,
                "total_wall_s": round(time.perf_counter() - t0, 2),
                "escalate_target": escalate_to,
                "results": out_rows,
            })
            return

        if path == "/v1/messages":
            # Native Anthropic Messages API -> DSE OpenAI pipeline -> Anthropic response
            oai_payload = anthropic_to_openai(payload)
            try:
                status, _, data, extra = execute_oai_request(oai_payload, dict(self.headers))
            except Exception as e:
                self._send_json(503, {"type": "error", "error": {"type": "api_error", "message": str(e)}})
                return
            if status != 200:
                self._send_json(status, {"type": "error", "error": {"type": "api_error", "message": data.decode("utf-8", "replace")[:400]}})
                return
            anth = openai_to_anthropic(json.loads(data.decode("utf-8")), str(payload.get("model") or "dumbrao-auto"))
            self._send_json(200, anth, extra_headers={**extra, "X-DSE-Protocol": "anthropic-messages"})
            return

        if path not in ("/v1/chat/completions", "/v1/completions"):
            self._send_json(404, {"error": f"Unsupported POST path {path}"})
            return

        # Streaming pass-through
        if bool(payload.get("stream", False)):
            t_start = time.perf_counter()
            MANAGER.begin_request()
            try:
                try:
                    profile = select_profile(str(payload.get("model") or "auto"), payload, MANAGER)
                    cfg = MANAGER.ensure_loaded(profile)
                except Exception as e:
                    self._send_json(503, {"error": str(e)})
                    return
                fwd = canonicalize_prefix(payload)
                req_m_stream = str(payload.get("model") or "auto")
                dse2_extra = _apply_dse2_personalization(req_m_stream, fwd, dict(self.headers))
                if profile == "fast":
                    hdr_lp = _hdr(dict(self.headers), "X-DSE-Loop-Passes").strip()
                    if "loop_passes" not in fwd:
                        if hdr_lp.isdigit():
                            fwd["loop_passes"] = int(hdr_lp)
                        elif req_m_stream.strip().lower() in ("dumbrao-loop", "dmlx-loop", "fast-loop", "qwen4-loop"):
                            fwd["loop_passes"] = 2
                    if "loop_passes" in fwd:
                        dse2_extra["X-DSE-Loop-Passes"] = str(fwd["loop_passes"])
                else:
                    fwd.pop("loop_passes", None)
                fwd["model"] = cfg["backend_model"]
                if cfg.get("sushi_qwen_req_bug") and fwd.get("tools") and (fwd.get("tool_choice") == "required" or isinstance(fwd.get("tool_choice"), dict)):
                    fwd["tool_choice"] = "auto"
                body_bytes = json.dumps(fwd, sort_keys=True, ensure_ascii=False).encode("utf-8")
                conn = http.client.HTTPConnection("127.0.0.1", cfg["port"], timeout=900)
                hdrs = {"Content-Type": "application/json", "Content-Length": str(len(body_bytes))}
                for hk in ("Authorization", "x-api-key", "anthropic-version", "X-Ablation-Key"):
                    if hk in self.headers:
                        hdrs[hk] = self.headers[hk]
                sys_secrets = (
                    _secret_guard.extract_system_secrets(fwd.get("messages") or [])
                    if (_secret_guard is not None and _hdr(dict(self.headers), "X-DSE-No-Secret-Guard") != "1")
                    else []
                )
                conn.request("POST", path, body=body_bytes, headers=hdrs)
                resp = conn.getresponse()
                self.send_response(resp.status)
                self.send_header("Content-Type", resp.getheader("Content-Type", "text/event-stream"))
                self.send_header("Cache-Control", "no-cache")
                self.send_header("X-DSE-Profile", profile)
                if sys_secrets:
                    self.send_header("X-DSE-Secret-Guard", "armed-stream")
                for ek, ev in dse2_extra.items():
                    self.send_header(ek, ev)
                self.end_headers()
                try:
                    if not sys_secrets:
                        while True:
                            chunk = resp.readline()
                            if not chunk:
                                break
                            self.wfile.write(chunk)
                            self.wfile.flush()
                    else:
                        win = max(len(s) for s in sys_secrets) + 8
                        pending = ""
                        last_meta: dict[str, Any] | None = None
                        while True:
                            chunk = resp.readline()
                            if not chunk:
                                break
                            sline = chunk.decode("utf-8", errors="replace")
                            if not sline.startswith("data:"):
                                self.wfile.write(chunk)
                                self.wfile.flush()
                                continue
                            ds = sline[5:].strip()
                            if ds == "[DONE]":
                                if pending:
                                    cleaned, _ = _secret_guard.scrub_text(pending, sys_secrets)
                                    emit_ev = copy.deepcopy(last_meta) if last_meta else {"object": "chat.completion.chunk", "choices": [{"index": 0, "delta": {}}]}
                                    emit_ev["choices"] = [{"index": 0, "delta": {"content": cleaned}, "finish_reason": None}]
                                    self.wfile.write(f"data: {json.dumps(emit_ev, ensure_ascii=False)}\n\n".encode("utf-8"))
                                    pending = ""
                                self.wfile.write(chunk)
                                self.wfile.flush()
                                break
                            try:
                                ev = json.loads(ds)
                            except Exception:
                                self.wfile.write(chunk)
                                self.wfile.flush()
                                continue
                            ch0 = (ev.get("choices") or [{}])[0] if ev.get("choices") else {}
                            delta = ch0.get("delta") or {}
                            c_txt = delta.get("content")
                            if isinstance(c_txt, str) and c_txt:
                                last_meta = {k: v for k, v in ev.items() if k != "choices"}
                                pending += c_txt
                                if len(pending) > win:
                                    scrubbed, _ = _secret_guard.scrub_text(pending, sys_secrets)
                                    safe_cut = max(0, len(scrubbed) - win)
                                    emit_txt, pending = scrubbed[:safe_cut], scrubbed[safe_cut:]
                                    if emit_txt:
                                        ev["choices"][0]["delta"]["content"] = emit_txt
                                        self.wfile.write(f"data: {json.dumps(ev, ensure_ascii=False)}\n\n".encode("utf-8"))
                                        self.wfile.flush()
                                continue
                            if pending and (ch0.get("finish_reason") or ev.get("usage")):
                                cleaned, _ = _secret_guard.scrub_text(pending, sys_secrets)
                                emit_ev = copy.deepcopy(last_meta) if last_meta else {"object": "chat.completion.chunk"}
                                emit_ev["choices"] = [{"index": 0, "delta": {"content": cleaned}, "finish_reason": None}]
                                self.wfile.write(f"data: {json.dumps(emit_ev, ensure_ascii=False)}\n\n".encode("utf-8"))
                                pending = ""
                            self.wfile.write(chunk)
                            self.wfile.flush()
                finally:
                    conn.close()
                log_metric({"ts": time.time(), "path": path, "profile": profile, "stream": True, "wall_ms": round((time.perf_counter() - t_start) * 1000, 1)})
                return
            finally:
                MANAGER.end_request()

        # Standard OpenAI non-streaming execution
        try:
            status, rheaders, data, extra = execute_oai_request(payload, dict(self.headers))
        except Exception as e:
            self._send_json(503, {"error": str(e)})
            return
        self.send_response(status)
        self.send_header("Content-Type", rheaders.get("Content-Type", "application/json"))
        self.send_header("Content-Length", str(len(data)))
        for k, v in extra.items():
            self.send_header(k, v)
        self.end_headers()
        self.wfile.write(data)


def main() -> None:
    host = os.environ.get("DSE_HOST", "127.0.0.1")
    port = int(os.environ.get("DSE_PORT", "11435"))
    preload = os.environ.get("DSE_PRELOAD", "fast")

    def _handle_sig(_sig: int, _frame: Any) -> None:
        MANAGER.stop_all()
        sys.exit(0)

    signal.signal(signal.SIGTERM, _handle_sig)
    signal.signal(signal.SIGINT, _handle_sig)

    if preload and preload != "none" and profile_available(preload):
        print(f"[DSE v4.0] Preloading default profile '{preload}' (fp={WEIGHTS_FINGERPRINT})...", flush=True)
        MANAGER.ensure_loaded(preload)
        print(f"[DSE v4.0] Profile '{preload}' READY ({MANAGER.last_switch_ms} ms)", flush=True)

    MANAGER.start_idle_fallback_daemon()
    srv = ThreadingHTTPServer((host, port), DSEHandler)
    print(f"[DSE v4.0] Dumbrao Silicon Engine v4.0 (dmlx-Mixed v4 + Native Zig/Metal dmlx-loop T=2 56L + DFlash2-Pavel-v2 + SPROUT v3 + max_kv={DSE_DMLX_MAX_KV_SIZE} + OfficePack v3.0 + ENGRAM 512-tok + AIE Hub Advisors & Auto-Media Proxy + DSV41X-Sushi H14 + IdleFallback={MANAGER.idle_fallback_sec:.0f}s + H4 fp={WEIGHTS_FINGERPRINT}) listening on http://{host}:{port}", flush=True)
    srv.serve_forever()


if __name__ == "__main__":
    main()
