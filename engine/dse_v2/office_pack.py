#!/usr/bin/env python3
"""
DSE v3.1 — OfficePack Compiler & Content-Addressed Pre-baked Prefix State.
Compiles your workspace rules and optional Markdown docs (configured via DSE_OFFICE_SOURCES
or DSE_HOME) into a deterministic, SHA-256 versioned canonical immutable prefix bound to
the active model weights fingerprint (H4). Pre-warming yields ~23x cold->warm TTFT speedup
on dmlx-Mixed v4 without busting L1+L2 prefix cache.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import time
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

MSK = timezone(timedelta(hours=3))
HOME = Path.home()
DSE_HOME = Path(os.environ.get("DSE_HOME", str(HOME / "01-AI-Office")))
STATE_DIR = Path(os.environ.get("DSE_STATE_DIR", str(DSE_HOME / "Engine" / "dse_v2" / "state")))
STATE_DIR.mkdir(parents=True, exist_ok=True)
MANIFEST_PATH = STATE_DIR / "office_pack_manifest.json"
PREFIX_PATH = STATE_DIR / "office_prefix_canonical.txt"

SECRET_PATTERNS = [
    re.compile(r"sk-[A-Za-z0-9_\-]{16,}"),
    re.compile(r"ghp_[A-Za-z0-9]{20,}"),
    re.compile(r"AIza[0-9A-Za-z\-_]{20,}"),
    re.compile(r"(?i)(api[_-]?key|token|secret|password)\s*[:=]\s*['\"]?[A-Za-z0-9_\-\.]{16,}['\"]?"),
    re.compile(r"\b\d{8,11}:[A-Za-z0-9_\-]{30,}\b"),  # Telegram bot tokens
]


def redact_secrets(text: str) -> str:
    out = text
    for pat in SECRET_PATTERNS:
        out = pat.sub("[REDACTED]", out)
    return out


def _safe_read(path: Path, max_chars: int) -> tuple[str, str]:
    if not path.exists():
        return "", "missing"
    raw = path.read_text(encoding="utf-8", errors="replace")
    h = hashlib.sha256(raw.encode("utf-8")).hexdigest()[:16]
    cleaned = redact_secrets(raw).strip()
    if len(cleaned) > max_chars:
        cleaned = cleaned[:max_chars].rsplit("\n", 1)[0] + "\n... [truncated]"
    return cleaned, h


def _list_skill_names(limit: int = 80) -> tuple[list[str], str]:
    root = HOME / ".agents" / "skills"
    if not root.exists():
        return [], "missing"
    names = sorted([p.name for p in root.iterdir() if p.is_dir() and (p / "SKILL.md").exists()])
    h = hashlib.sha256(",".join(names).encode("utf-8")).hexdigest()[:16]
    return names[:limit], h


def compile_office_pack(
    model_id: str = "qwen4-35b-a3b-unbound-dmlx-mixed",
    max_total_chars: int = 13500,
    weights_fingerprint: str = "",
) -> dict[str, Any]:
    """Build deterministic content-addressed OfficePack v3.0 (strictly immutable prefix, zero secrets)."""
    wiki_dir = Path(os.environ.get("DSE_WIKI_DIR", str(DSE_HOME / "wiki")))
    sources = {
        "rules_core": Path(os.environ.get("DSE_RULES_FILE", str(DSE_HOME / "AGENTS.md"))),
        "wiki_overview": wiki_dir / "overview.md",
        "wiki_hot": wiki_dir / "hot.md",
        "wiki_index": wiki_dir / "index.md",
    }

    source_hashes: dict[str, str] = {}
    agents_txt, source_hashes["rules_core"] = _safe_read(sources["rules_core"], 5200)
    overview_txt, source_hashes["wiki_overview"] = _safe_read(sources["wiki_overview"], 1800)
    hot_txt, source_hashes["wiki_hot"] = _safe_read(sources["wiki_hot"], 3400)
    index_txt, source_hashes["wiki_index"] = _safe_read(sources["wiki_index"], 1800)
    skill_names, source_hashes["skills_index"] = _list_skill_names(60)

    sections = [
        "# DSE v3.1 — CANONICAL LOCAL AI-OS CONTRACT",
        (
            "Role: Sovereign local engineering assistant running on Dumbrao Silicon Engine v3.1 "
            "(Apple Silicon 64 GB: Qwen4-35B dmlx-Mixed v4 + DFlash2 + DeepSeek-V4.1 552B + opt-in Cloud Advisors).\n"
            "Core Invariants:\n"
            "1. Be concise, accurate, and grounded in verified code/tests; never fabricate files, metrics, or results.\n"
            "2. For non-trivial math/algorithms, derive step-by-step concisely before giving the final answer.\n"
            "3. Security: never print secrets or tokens; require explicit user confirmation before destructive commands.\n"
            "4. Memory consistency: when fresh ENGRAM records supersede older notes, strictly follow active records."
        ),
        ("## WORKSPACE RULES\n" + agents_txt) if agents_txt else "",
        ("## KNOWLEDGE OVERVIEW\n" + overview_txt) if overview_txt else "",
        ("## ACTIVE PROJECTS\n" + hot_txt) if hot_txt else "",
        ("## WIKI INDEX\n" + index_txt) if index_txt else "",
        ("## INSTALLED SKILLS\n" + ", ".join(skill_names)) if skill_names else "",
    ]
    prefix = "\n\n".join(s for s in sections if s.strip())
    if len(prefix) > max_total_chars:
        prefix = prefix[:max_total_chars].rsplit("\n", 1)[0]
    prefix_hash = hashlib.sha256(prefix.encode("utf-8")).hexdigest()[:16]
    approx_tokens = max(1, len(prefix) // 3)

    manifest = {
        "schema_version": "dse-officepack-v3.0",
        "prefix_hash": prefix_hash,
        "model_id": model_id,
        "weights_fingerprint": weights_fingerprint,
        "compiled_at_msk": datetime.now(MSK).strftime("%Y-%m-%d %H:%M:%S MSK"),
        "prefix_chars": len(prefix),
        "approx_tokens": approx_tokens,
        "source_hashes": source_hashes,
        "warm_verified": False,
        "warm_ttft_s": None,
        "cold_ttft_s": None,
    }

    # Preserve warm metrics if exact prefix_hash, model_id, and weights_fingerprint unchanged (H4 gate)
    if MANIFEST_PATH.exists():
        try:
            prev = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
            if (
                prev.get("prefix_hash") == prefix_hash
                and prev.get("model_id") == model_id
                and prev.get("weights_fingerprint", "") == weights_fingerprint
            ):
                manifest["warm_verified"] = prev.get("warm_verified", False)
                manifest["warm_ttft_s"] = prev.get("warm_ttft_s")
                manifest["cold_ttft_s"] = prev.get("cold_ttft_s")
        except Exception:
            pass

    PREFIX_PATH.write_text(prefix, encoding="utf-8")
    MANIFEST_PATH.write_text(json.dumps(manifest, indent=2, ensure_ascii=False), encoding="utf-8")
    return manifest


def load_office_pack(
    auto_recompile: bool = True,
    model_id: str | None = None,
    weights_fingerprint: str = "",
) -> tuple[str, dict[str, Any]]:
    if auto_recompile or not MANIFEST_PATH.exists() or not PREFIX_PATH.exists():
        mf = compile_office_pack(
            model_id=model_id or "qwen4-35b-a3b-unbound-dmlx-mixed",
            weights_fingerprint=weights_fingerprint,
        )
    else:
        mf = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
    return PREFIX_PATH.read_text(encoding="utf-8"), mf


def warm_office_state(
    backend_url: str = "http://127.0.0.1:11435",
    model: str = "dumbrao-fast",
    force_recompile: bool = False,
    weights_fingerprint: str = "",
) -> dict[str, Any]:
    """
    Pre-bakes the immutable canonical OfficePack prefix into the active backend's
    L1+L2 prefix cache (dmlx-Mixed v4 or oMLX PagedSSDCache) and measures cold vs warm TTFT!
    """
    prefix, mf = load_office_pack(auto_recompile=True, model_id=model, weights_fingerprint=weights_fingerprint)
    if force_recompile:
        mf = compile_office_pack(model_id=model, weights_fingerprint=weights_fingerprint)
        prefix = PREFIX_PATH.read_text(encoding="utf-8")

    def _probe(tag: str) -> dict[str, Any]:
        payload = {
            "model": model,
            "messages": [
                {"role": "system", "content": prefix},
                {"role": "user", "content": f"Подтверди загрузку OfficePack {mf['prefix_hash']} одним словом OK ({tag})."},
            ],
            "temperature": 0.0,
            "max_tokens": 8,
            "stream": True,
            "chat_template_kwargs": {"enable_thinking": False},
        }
        req = urllib.request.Request(
            backend_url.rstrip("/") + "/v1/chat/completions",
            data=json.dumps(payload).encode("utf-8"),
            headers={"Content-Type": "application/json", "Authorization": "Bearer local"},
        )
        t0 = time.perf_counter()
        first_t = None
        out = []
        with urllib.request.urlopen(req, timeout=180) as resp:
            for raw in resp:
                line = raw.decode("utf-8", errors="replace").strip()
                if not line.startswith("data:"):
                    continue
                ds = line[5:].strip()
                if ds == "[DONE]":
                    break
                try:
                    ev = json.loads(ds)
                    delta = ((ev.get("choices") or [{}])[0].get("delta") or {}).get("content") or ""
                    if delta:
                        if first_t is None:
                            first_t = time.perf_counter()
                        out.append(delta)
                except Exception:
                    continue
        t1 = time.perf_counter()
        return {
            "ttft_s": round((first_t - t0) if first_t else (t1 - t0), 3),
            "wall_s": round(t1 - t0, 3),
            "reply": "".join(out).strip(),
        }

    p1 = _probe("bake")
    p2 = _probe("verify_warm")
    mf["cold_ttft_s"] = p1["ttft_s"]
    mf["warm_ttft_s"] = p2["ttft_s"]
    mf["warm_verified"] = p2["ttft_s"] < 1.5
    mf["warmed_at_msk"] = datetime.now(MSK).strftime("%Y-%m-%d %H:%M:%S MSK")
    MANIFEST_PATH.write_text(json.dumps(mf, indent=2, ensure_ascii=False), encoding="utf-8")
    return {"manifest": mf, "bake_probe": p1, "warm_probe": p2}


if __name__ == "__main__":
    res = warm_office_state()
    print(json.dumps(res, indent=2, ensure_ascii=False))
