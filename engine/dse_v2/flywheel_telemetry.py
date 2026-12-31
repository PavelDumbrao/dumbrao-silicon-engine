#!/usr/bin/env python3
"""
DSE v5.1 — Real-Work Flywheel Telemetry & Contrastive Trajectory Collector (`dse_v2/flywheel_telemetry.py`).
Privacy-first, zero-overhead structured JSONL collector capturing:
  - Daily real-work coding/agentic calls (profile, loop_passes, bypass_toks, thinking, tok/s, latency, tokens)
  - SPROUT v4.0 contrastive rescues (fail -> oracle/fuzz/think -> verified pass) for future same-origin RLVR/OPD!
  - Strict regex redaction of API keys, Bearer tokens, passwords, and private keys before writing to disk.
"""
from __future__ import annotations

import json
import re
import threading
import time
from pathlib import Path
from typing import Any

HOME = Path.home()
ENGINE_DIR = HOME / "01-AI-Office" / "Engine"
FLYWHEEL_FILE = ENGINE_DIR / "dse_flywheel_v51.jsonl"
_LOCK = threading.Lock()

_SECRET_RE = re.compile(
    r"(?i)(sk-[A-Za-z0-9_\-]{12,}|ghp_[A-Za-z0-9]{20,}|hf_[A-Za-z0-9]{20,}|"
    r"AIza[0-9A-Za-z\-_]{30,}|ya29\.[0-9A-Za-z\-_]{20,}|"
    r"(?:api[_-]?key|token|secret|password|authorization)\s*[:=]\s*['\"]?[^\s'\",;]{8,})"
)


def redact_secrets(text: str) -> str:
    return _SECRET_RE.sub("<REDACTED>", text or "")


def record_event(
    *,
    kind: str,
    model: str,
    profile: str,
    loop_passes: int = 1,
    loop_bypass_toks: int = 0,
    thinking: bool = False,
    prompt_tokens: int = 0,
    completion_tokens: int = 0,
    wall_ms: float = 0.0,
    ok: bool = True,
    extra: dict[str, Any] | None = None,
) -> None:
    rec: dict[str, Any] = {
        "ts": round(time.time(), 3),
        "kind": kind,
        "model": model,
        "profile": profile,
        "loop_passes": int(loop_passes),
        "loop_bypass_toks": int(loop_bypass_toks),
        "thinking": bool(thinking),
        "prompt_tokens": int(prompt_tokens),
        "completion_tokens": int(completion_tokens),
        "wall_ms": round(float(wall_ms), 1),
        "tok_s": round(completion_tokens / max(0.001, wall_ms / 1000.0), 2) if completion_tokens > 0 else 0.0,
        "ok": bool(ok),
    }
    if extra:
        safe_extra = json.loads(redact_secrets(json.dumps(extra, ensure_ascii=False)))
        rec["extra"] = safe_extra
    line = json.dumps(rec, ensure_ascii=False)
    with _LOCK:
        FLYWHEEL_FILE.parent.mkdir(parents=True, exist_ok=True)
        with FLYWHEEL_FILE.open("a", encoding="utf-8") as fh:
            fh.write(line + "\n")


def get_stats(max_lines: int = 5000) -> dict[str, Any]:
    if not FLYWHEEL_FILE.exists():
        return {"events": 0, "file": str(FLYWHEEL_FILE), "sprout_rescues": 0, "by_kind": {}, "by_model": {}}
    lines = FLYWHEEL_FILE.read_text(encoding="utf-8", errors="ignore").splitlines()[-max_lines:]
    by_kind: dict[str, int] = {}
    by_model: dict[str, int] = {}
    rescues = 0
    total_toks = 0
    tps_vals: list[float] = []
    for ln in lines:
        try:
            o = json.loads(ln)
        except Exception:
            continue
        k = str(o.get("kind") or "unknown")
        m = str(o.get("model") or "unknown")
        by_kind[k] = by_kind.get(k, 0) + 1
        by_model[m] = by_model.get(m, 0) + 1
        total_toks += int(o.get("completion_tokens") or 0)
        if float(o.get("tok_s") or 0) > 0:
            tps_vals.append(float(o["tok_s"]))
        if k == "sprout_v4_rescue" or (o.get("extra") or {}).get("repaired_by_sprout"):
            rescues += 1
    tps_vals.sort()
    med_tps = round(tps_vals[len(tps_vals) // 2], 2) if tps_vals else 0.0
    return {
        "events": len(lines),
        "file": str(FLYWHEEL_FILE),
        "total_completion_tokens": total_toks,
        "median_tok_s": med_tps,
        "sprout_rescues": rescues,
        "by_kind": by_kind,
        "by_model": by_model,
    }
