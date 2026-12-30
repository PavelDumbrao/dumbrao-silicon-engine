#!/usr/bin/env python3
"""
DSE v3.1 — ENGRAM 3-Store Personal Memory Router (Episodic / Semantic / Procedural).
Standalone-safe: works out of the box with local JSONL + optional Markdown wiki directory
(DSE_WIKI_DIR), and seamlessly integrates with an external temporal GraphRAG daemon if present.
Design guarantees:
  - Splits retrieval into 3 orthogonal stores BEFORE merging so episodic logs never crowd out procedural rules.
  - Strict temporal supersedes + tombstone invalidation (user can mark any fact stale/wrong immediately).
  - Secret redaction before injection or write-back.
  - Compact output (strictly <= 512 tokens) injected AFTER the immutable OfficePack prefix so KV cache NEVER busts!
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

try:
    import temporal_graphrag as tgrag
except ImportError:
    tgrag = None

from dse_v2.office_pack import redact_secrets

MSK = timezone(timedelta(hours=3))
HOME = Path.home()
DSE_HOME = Path(os.environ.get("DSE_HOME", str(HOME / "01-AI-Office")))
ENGRAM_DIR = Path(os.environ.get("DSE_ENGRAM_DIR", str(DSE_HOME / "Engine" / "dse_v2" / "engram")))
ENGRAM_DIR.mkdir(parents=True, exist_ok=True)
TOMBSTONE_FILE = ENGRAM_DIR / "invalidated_ids.json"
LOCAL_STORE_FILE = ENGRAM_DIR / "local_engram_store.jsonl"
OBSIDIAN_WIKI = Path(os.environ.get("DSE_WIKI_DIR", str(DSE_HOME / "wiki")))


def _fallback_resolve_active(records: list[dict[str, Any]], as_of: str | None = None) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Pure-stdlib temporal validity & supersedes resolver when external GraphRAG is absent."""
    superseded: set[str] = set()
    for r in records:
        for sid in r.get("supersedes") or []:
            superseded.add(str(sid))
    active, excluded = [], []
    for r in records:
        rid = str(r.get("id") or "")
        if rid in superseded or r.get("status") in ("superseded", "archived", "invalidated"):
            excluded.append(r)
            continue
        if as_of:
            vf = r.get("valid_from")
            vt = r.get("valid_to")
            if vf and str(vf) > as_of:
                excluded.append(r)
                continue
            if vt and str(vt) < as_of:
                excluded.append(r)
                continue
        active.append(r)
    active.sort(key=lambda x: (-float(x.get("score") or 0.0), -float(x.get("freshness") or 0.0)))
    return active, excluded

STORE_TYPE_MAP = {
    "episodic": {"receipt", "event", "incident", "experiment", "log", "episode", "session"},
    "semantic": {"fact", "entity", "service", "project", "document", "concept", "decision"},
    "procedural": {"lesson", "policy", "skill", "rule", "runbook", "workflow", "procedural"},
}


def _load_tombstones() -> set[str]:
    if not TOMBSTONE_FILE.exists():
        return set()
    try:
        return set(json.loads(TOMBSTONE_FILE.read_text(encoding="utf-8")).get("invalidated", []))
    except Exception:
        return set()


def invalidate_memory(record_id: str, reason: str = "marked stale by user") -> dict[str, Any]:
    data = {"invalidated": [], "log": []}
    if TOMBSTONE_FILE.exists():
        try:
            data = json.loads(TOMBSTONE_FILE.read_text(encoding="utf-8"))
        except Exception:
            pass
    inv = set(data.get("invalidated", []))
    inv.add(record_id)
    data["invalidated"] = sorted(inv)
    data.setdefault("log", []).append({
        "id": record_id,
        "reason": reason,
        "at_msk": datetime.now(MSK).strftime("%Y-%m-%d %H:%M:%S MSK"),
    })
    TOMBSTONE_FILE.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
    return {"ok": True, "invalidated_id": record_id, "total_tombstones": len(inv)}


def remember_engram(
    title: str,
    content: str,
    store: str = "semantic",
    evidence: str = "dse_v2_session",
    supersedes: list[str] | None = None,
    ttl_days: int | None = None,
) -> dict[str, Any]:
    store = store.lower()
    if store not in ("episodic", "semantic", "procedural"):
        store = "semantic"
    clean_title = redact_secrets(title).strip()
    clean_content = redact_secrets(content).strip()
    now = datetime.now(MSK)
    rid = f"ENG-{store[:3].upper()}-{hashlib.sha256((clean_title + clean_content).encode()).hexdigest()[:8]}"
    rec = {
        "id": rid,
        "store": store,
        "type": store,
        "title": clean_title,
        "summary": clean_content,
        "evidence": redact_secrets(evidence),
        "status": "active",
        "valid_from": now.strftime("%Y-%m-%d"),
        "valid_to": (now + timedelta(days=ttl_days)).strftime("%Y-%m-%d") if ttl_days else None,
        "supersedes": supersedes or [],
        "created_at_msk": now.strftime("%Y-%m-%d %H:%M:%S MSK"),
        "score": 1.0,
        "freshness": 1.0,
    }
    with LOCAL_STORE_FILE.open("a", encoding="utf-8") as f:
        f.write(json.dumps(rec, ensure_ascii=False) + "\n")
    return {"ok": True, "record": rec}


def _classify_store(rec: dict[str, Any]) -> str:
    explicit = str(rec.get("store") or "").lower()
    if explicit in ("episodic", "semantic", "procedural"):
        return explicit
    rtype = str(rec.get("type") or rec.get("node_type") or "").lower()
    for st, types in STORE_TYPE_MAP.items():
        if rtype in types:
            return st
    blob = (str(rec.get("title") or "") + " " + str(rec.get("summary") or "")).lower()
    if any(k in blob for k in ("шаг", "команда", "регламент", "правило", "грабл", "деплой", "how-to", "skill")):
        return "procedural"
    if any(k in blob for k in ("вчера", "прогон", "lab_", "council", "эксперимент", "инцидент", "2026-12")):
        return "episodic"
    return "semantic"


def _search_obsidian_wiki(query: str, limit: int = 3) -> list[dict[str, Any]]:
    if not OBSIDIAN_WIKI.exists():
        return []
    terms = [w.lower() for w in re.findall(r"[A-Za-zА-Яа-яЁё0-9_\-]{3,}", query)][:8]
    if not terms:
        return []
    hits: list[tuple[int, Path, str]] = []
    for md in OBSIDIAN_WIKI.rglob("*.md"):
        try:
            txt = md.read_text(encoding="utf-8", errors="ignore")
        except Exception:
            continue
        low = txt.lower()
        score = sum(low.count(t) for t in terms)
        if score > 0:
            # Grab first matching snippet
            pos = min((low.find(t) for t in terms if t in low), default=0)
            s0 = max(0, pos - 80)
            snip = redact_secrets(txt[s0 : s0 + 320]).replace("\n", " ").strip()
            hits.append((score, md, snip))
    hits.sort(key=lambda x: -x[0])
    out = []
    for sc, p, snip in hits[:limit]:
        rel = str(p.relative_to(OBSIDIAN_WIKI))
        out.append({
            "id": f"WIKI-{hashlib.md5(rel.encode()).hexdigest()[:6]}",
            "store": "procedural" if "concepts" in rel else "semantic",
            "type": "wiki",
            "title": f"Obsidian:{rel}",
            "summary": snip,
            "status": "active",
            "score": float(sc),
            "freshness": 0.9,
        })
    return out


def _load_local_engram(query: str) -> list[dict[str, Any]]:
    if not LOCAL_STORE_FILE.exists():
        return []
    terms = [w.lower() for w in re.findall(r"[A-Za-zА-Яа-яЁё0-9_\-]{3,}", query)]
    out = []
    for ln in LOCAL_STORE_FILE.read_text(encoding="utf-8", errors="ignore").splitlines():
        if not ln.strip():
            continue
        try:
            rec = json.loads(ln)
        except Exception:
            continue
        blob = (rec.get("title", "") + " " + rec.get("summary", "")).lower()
        overlap = sum(1 for t in terms if t in blob)
        if overlap > 0 or not terms:
            rec["score"] = float(overlap + 1.0)
            out.append(rec)
    return out


def engram_recall_3store(
    query: str,
    store: str = "all",
    per_store_k: int = 3,
    as_of: str | None = None,
    max_tokens: int = 512,
) -> dict[str, Any]:
    """
    3-Store Orthogonal Retrieval:
      1. Queries aie-os (:8327) + Obsidian wiki/ + local ENGRAM store
      2. Applies deterministic temporal validity, supersedes, and tombstone invalidation
      3. Allocates independent top-k slots to Episodic / Semantic / Procedural
      4. Enforces strict <= max_tokens (default 512 tok) cap so injected context NEVER pollutes KV cache
    """
    t0 = time.perf_counter()
    tombstones = _load_tombstones()
    raw_records: list[dict[str, Any]] = []

    # Optional external temporal GraphRAG recall (standalone-safe if absent)
    aieos_err = None
    if tgrag is not None:
        try:
            res = tgrag.temporal_recall(query=query, mode="ASK", limit=max(8, per_store_k * 3), as_of=as_of)
            for rec in res.get("active_records") or []:
                raw_records.append(dict(rec))
        except Exception as e:
            aieos_err = str(e)

    # Local ENGRAM & optional Markdown wiki
    raw_records.extend(_load_local_engram(query))
    raw_records.extend(_search_obsidian_wiki(query, limit=per_store_k))

    # Filter tombstones & apply unified temporal supersedes
    non_tomb = [r for r in raw_records if str(r.get("id") or "") not in tombstones]
    if tgrag is not None:
        active, excluded = tgrag.resolve_active_receipts(non_tomb, as_of=as_of)
    else:
        active, excluded = _fallback_resolve_active(non_tomb, as_of=as_of)

    buckets: dict[str, list[dict[str, Any]]] = {"episodic": [], "semantic": [], "procedural": []}
    seen_keys: set[str] = set()
    for rec in active:
        key = (str(rec.get("id") or "") + "|" + str(rec.get("title") or "")[:40]).lower()
        if key in seen_keys:
            continue
        seen_keys.add(key)
        st = _classify_store(rec)
        if store != "all" and st != store:
            continue
        if len(buckets[st]) < per_store_k:
            buckets[st].append({
                "id": rec.get("id"),
                "title": redact_secrets(str(rec.get("title") or "")),
                "summary": redact_secrets(str(rec.get("summary") or "")).replace("\n", " ").strip()[:280],
                "store": st,
                "score": rec.get("score", 0.0),
            })

    lines = [f"### ENGRAM 3-STORE MEMORY (дата={as_of or datetime.now(MSK).strftime('%Y-%m-%d')})"]
    for st_name, label in [
        ("procedural", "PROCEDURAL (правила, команды, грабли)"),
        ("semantic", "SEMANTIC (актуальные факты и архитектура)"),
        ("episodic", "EPISODIC (недавние опыты и события)"),
    ]:
        items = buckets[st_name]
        if not items:
            continue
        lines.append(f"[{label}]")
        for it in items:
            lines.append(f"- ({it['id']}) {it['title']}: {it['summary']}")

    ctx_block = "\n".join(lines)
    max_chars = max(256, int(max_tokens) * 3)
    truncated = False
    if len(ctx_block) > max_chars:
        ctx_block = ctx_block[:max_chars].rsplit("\n", 1)[0] + "\n... [ENGRAM capped at 512 tok]"
        truncated = True
    return {
        "ok": True,
        "latency_ms": round((time.perf_counter() - t0) * 1000, 1),
        "stores": buckets,
        "counts": {k: len(v) for k, v in buckets.items()},
        "excluded_count": len(excluded),
        "tombstone_count": len(tombstones),
        "aieos_error": aieos_err,
        "approx_tokens": max(1, len(ctx_block) // 3),
        "capped_at_tokens": max_tokens,
        "truncated": truncated,
        "context_block": ctx_block,
    }


if __name__ == "__main__":
    print(json.dumps(engram_recall_3store("Qwen4 Mixed48 DeepSeek H14 M2 Max"), indent=2, ensure_ascii=False))
