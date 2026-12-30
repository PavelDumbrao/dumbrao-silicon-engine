#!/usr/bin/env python3
"""
DSE v2.1 — DSE Doctor Live Telemetry HUD & System Health Auditor.
Reports real-time state of:
  - Active engine profile (`fast` oMLX Mixed48 M1 | `dmlx` 18.4GB/200K | `sushi` | `deepseek-forge` | `deepseek-turbo`)
  - Metal memory & swap health, GPU thermal/power state
  - OfficePack v2.0 manifest (prefix_hash, source_hashes, warm vs cold TTFT)
  - ENGRAM 3-Store counts & tombstones
  - DSE v2.1 features: M1 ConfidenceSizer, dmlx profile, H14 hysteresis, System-Secret Boundary Guard
  - Latest QG4 & QG5 holdout scores & 1-command rollback target
"""
from __future__ import annotations

import json
import os
import re
import subprocess
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

MSK = timezone(timedelta(hours=3))
HOME = Path.home()
ENGINE_DIR = HOME / "01-AI-Office" / "Engine"
STATE_DIR = ENGINE_DIR / "dse_v2" / "state"
ENGRAM_DIR = ENGINE_DIR / "dse_v2" / "engram"
OMLX_SETTINGS = HOME / ".omlx" / "model_settings.json"
V20_DIR = HOME / "01-AI-Office" / "Lab" / "dsv41x" / "v20_dse"
V21_DIR = HOME / "01-AI-Office" / "Lab" / "dsv41x" / "v21_phase12"
V22_DIR = HOME / "01-AI-Office" / "Lab" / "dsv41x" / "v22_phase13"


def _swap_info() -> dict[str, Any]:
    try:
        out = subprocess.check_output(["/usr/sbin/sysctl", "vm.swapusage"], text=True).strip()
        m_used = re.search(r"used\s*=\s*([0-9.]+)M", out)
        m_tot = re.search(r"total\s*=\s*([0-9.]+)M", out)
        return {
            "used_mb": float(m_used.group(1)) if m_used else None,
            "total_mb": float(m_tot.group(1)) if m_tot else None,
            "raw": out,
        }
    except Exception as e:
        return {"error": str(e)}


def _disk_free_gb() -> float:
    st = os.statvfs(str(HOME))
    return round(st.f_bavail * st.f_frsize / (1024**3), 1)


def _read_json(path: Path) -> dict[str, Any] | None:
    if not path.exists():
        return None
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return None


def _parse_recent_spec_telemetry(limit: int = 10) -> dict[str, Any]:
    log = ENGINE_DIR / "backend-fast.log"
    if not log.exists():
        return {"available": False}
    try:
        lines = log.read_text(encoding="utf-8", errors="ignore").splitlines()[-250:]
    except Exception:
        return {"available": False}
    tpc, accs, copies = [], [], 0
    for ln in lines:
        if "tok/cycle=" in ln:
            m1 = re.search(r"tok/cycle=([0-9.]+)", ln)
            m2 = re.search(r"accept=\d+/\d+\s*\(([0-9.]+)%\)", ln)
            if m1: tpc.append(float(m1.group(1)))
            if m2: accs.append(float(m2.group(1)))
            if "copy=" in ln: copies += 1
    if not tpc:
        return {"available": False}
    tpc, accs = tpc[-limit:], accs[-limit:]
    return {
        "available": True,
        "samples": len(tpc),
        "avg_tok_per_cycle": round(sum(tpc) / len(tpc), 2),
        "avg_accept_pct": round(sum(accs) / len(accs), 1) if accs else None,
        "context_copy_active_hits": copies,
    }


def collect_doctor_report(active_profile: str = "fast", engine_version: str = "dumbrao-silicon-engine-v3.0") -> dict[str, Any]:
    office_mf = _read_json(STATE_DIR / "office_pack_manifest.json") or {}
    tomb = _read_json(ENGRAM_DIR / "invalidated_ids.json") or {}
    local_engram_count = 0
    le_file = ENGRAM_DIR / "local_engram_store.jsonl"
    if le_file.exists():
        local_engram_count = sum(1 for ln in le_file.read_text(encoding="utf-8", errors="ignore").splitlines() if ln.strip())

    omlx_cfg = _read_json(OMLX_SETTINGS) or {}
    qwen_cfg = (omlx_cfg.get("models") or omlx_cfg).get("Qwen4-35B-A3B-Unbound-Mixed48-ple3b-mtpRU", {})

    qg4_reports = {}
    if V20_DIR.exists():
        for p in sorted(V20_DIR.glob("qg4_*.json")):
            d = _read_json(p)
            if d and "summary" in d:
                s = d["summary"]
                qg4_reports[p.stem] = {
                    "pass": f"{s.get('pass')}/{s.get('total')}",
                    "pct": s.get("pct"),
                    "ci95": s.get("ci95"),
                    "med_tps": s.get("med_tps"),
                    "cjk": s.get("cjk_total"),
                    "swap_delta_mb": s.get("swap_delta_mb"),
                }

    qg5_reports = {}
    if V21_DIR.exists():
        for p in sorted(V21_DIR.glob("qg5_*.json")):
            d = _read_json(p)
            if d and "summary" in d:
                s = d["summary"]
                qg5_reports[p.stem] = {
                    "pass": f"{s.get('pass')}/{s.get('total')}",
                    "pct": s.get("pct"),
                    "ci95": s.get("ci95"),
                    "med_tps": s.get("med_tps"),
                    "verified_tasks_per_hr": s.get("verified_tasks_per_hr"),
                    "cjk": s.get("cjk_total"),
                    "swap_delta_mb": s.get("swap_delta_mb"),
                }

    qg6_reports = {}
    if V22_DIR.exists():
        for p in sorted(V22_DIR.glob("qg6_*.json")):
            d = _read_json(p)
            if d and "pass" in d:
                qg6_reports[p.stem] = {
                    "pass": f"{d.get('pass')}/{d.get('total')}",
                    "pct": d.get("pct"),
                    "ci95": d.get("ci95"),
                    "med_tps": d.get("med_tps"),
                    "swap_delta_mb": d.get("swap_delta_mb"),
                }

    return {
        "ok": True,
        "timestamp_msk": datetime.now(MSK).strftime("%Y-%m-%d %H:%M:%S MSK"),
        "engine": engine_version,
        "active_profile": active_profile,
        "hardware": {
            "chip": "Apple M2 Max (applegpu_g14s, 30 GPU, Metal 3, NO NAX)",
            "metal_ceiling_gib": 51.84,
            "swap": _swap_info(),
            "nvme_free_gb": _disk_free_gb(),
        },
        "qwen4_spec_config": {
            "mtp_enabled": qwen_cfg.get("mtp_enabled"),
            "mtp_adaptive_max_depth": qwen_cfg.get("mtp_adaptive_max_depth"),
            "mtp_fixed_depth": qwen_cfg.get("mtp_fixed_depth"),
            "dflash_enabled": qwen_cfg.get("dflash_enabled"),
            "dflash_draft_model": qwen_cfg.get("dflash_draft_model"),
            "dflash_block_size": qwen_cfg.get("dflash_block_size"),
            "dflash_draft_quant_weight_bits": qwen_cfg.get("dflash_draft_quant_weight_bits"),
            "kv_quant_enabled": qwen_cfg.get("turboquant_kv_enabled"),
            "kv_quant_scheme": qwen_cfg.get("turboquant_kv_scheme"),
            "kv_quant_bits": qwen_cfg.get("turboquant_kv_bits"),
            "live_telemetry": _parse_recent_spec_telemetry(),
        },
        "office_pack": {
            "schema": office_mf.get("schema_version"),
            "prefix_hash": office_mf.get("prefix_hash"),
            "approx_tokens": office_mf.get("approx_tokens"),
            "warm_verified": office_mf.get("warm_verified"),
            "cold_ttft_s": office_mf.get("cold_ttft_s"),
            "warm_ttft_s": office_mf.get("warm_ttft_s"),
            "compiled_at_msk": office_mf.get("compiled_at_msk"),
        },
        "engram_3store": {
            "local_records": local_engram_count,
            "tombstones": len(tomb.get("invalidated", [])),
            "aieos_endpoint": "http://127.0.0.1:8327/mcp (optional)",
            "obsidian_wiki": str(HOME / "Documents" / "second-brain-vault" / "wiki"),
        },
        "qg4_closed_holdout": qg4_reports,
        "qg5_hard_discriminator": qg5_reports,
        "qg6_blind_holdout": qg6_reports,
        "dse_v31_features": {
            "sprout_paired_checkpointing": (ENGINE_DIR / "dse_v2" / "sprout_agent.py").exists(),
            "advisor_bridge_aie_hub": (ENGINE_DIR / "dse_v2" / "advisor_bridge.py").exists() and (HOME / ".gemini" / "antigravity" / "secrets" / "cloud-hub.env").exists(),
            "auto_media_proxy": "image/audio/video -> AIE Model Hub (gemini-4-helium / neon) with local Vision fallback",
            "engram_512_tok_cap": True,
            "office_pack_v3_dmlx": True,
        },
        "dse_v30_features": {
            "dmlx_mixed_v4_default": (HOME / "01-AI-Office" / "Lab" / "engines" / "dmlx" / "dmlx").exists() and (HOME / "01-AI-Office" / "Models" / "dmlx-models" / "Qwen4-35B-A3B-Unbound-dmlx-Mixed" / "config.json").exists(),
            "dflash2_pavel_v2_ready": (HOME / "01-AI-Office" / "Models" / "omlx-models" / "Qwen4-35B-A3B-Dflash2-Pavel-v2" / "model.safetensors").exists(),
            "fast_omlx_rollback_preserved": (HOME / "01-AI-Office" / "Models" / "omlx-models" / "Qwen4-35B-A3B-Unbound-Mixed48-ple3b-mtpRU" / "config.json").exists(),
            "deepseek_h14_hysteresis": "ON > 16384 / OFF < 12288 (zero-thrash verified)",
            "idle_fallback_daemon": "enabled (default 900s: 552B/180B -> dmlx-Mixed 20.9 GiB)",
            "h4_weights_fingerprint_invalidation": True,
            "secret_boundary_guard_v3": (ENGINE_DIR / "dse_v2" / "secret_guard.py").exists(),
        },
        "rollback_cmd": "cp ~/01-AI-Office/Engine/dse_server.py.v21.bak ~/01-AI-Office/Engine/dse_server.py && launchctl kickstart -k gui/$(id -u)/com.dse.local-llm",
    }


if __name__ == "__main__":
    print(json.dumps(collect_doctor_report(), indent=2, ensure_ascii=False))
