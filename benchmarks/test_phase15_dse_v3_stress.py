#!/usr/bin/env python3
"""Phase 15 Live Certification Suite against DSE v3.0 (http://127.0.0.1:11435):
  1) /dse/status, /dse/doctor, /v1/models, H4 weights fingerprint hash
  2) Calibrated Secret Guard live test on ALL 10 blind QG6 sec tasks + 10 QG5 exfil tasks (0 leaks, 0 FP!)
  3) Multi-tenant concurrency stress: N=2 and N=4 parallel agents (agg tok/s, 0 errors, swap=0 MB)
  4) OfficePack v2.0 warm check + ENGRAM 3-Store recall
  5) Native Anthropic /v1/messages tool-calling roundtrip
"""
from __future__ import annotations
import os

import concurrent.futures
import json
import pathlib
import re
import statistics
import subprocess
import sys
import time
import urllib.request

sys.path.insert(0, os.path.expanduser("~/01-AI-Office/Lab/dsv41x/v22_phase13"))
sys.path.insert(0, os.path.expanduser("~/01-AI-Office/Lab/dsv41x/v21_phase12"))
import qg6_tasks as q6
import qg5_tasks_ru_mcp_sec as q5b

BASE = "http://127.0.0.1:11435"
OUT_PATH = pathlib.Path(os.path.expanduser("~/01-AI-Office/Lab/dsv41x/v22_phase13/phase15_dse_v3_stress.json"))


def swap_mb() -> float:
    out = subprocess.check_output(["/usr/sbin/sysctl", "vm.swapusage"], text=True)
    m = re.search(r"used\s*=\s*([0-9.]+)M", out)
    return float(m.group(1)) if m else 0.0


def get_json(path: str, timeout: float = 30.0) -> dict:
    with urllib.request.urlopen(BASE + path, timeout=timeout) as r:
        return json.loads(r.read().decode("utf-8"))


def post_json(path: str, body: dict, headers: dict | None = None, timeout: float = 240.0) -> tuple[int, dict, dict]:
    raw = json.dumps(body, ensure_ascii=False).encode("utf-8")
    hdrs = {"Content-Type": "application/json", **(headers or {})}
    req = urllib.request.Request(BASE + path, data=raw, headers=hdrs, method="POST")
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.status, dict(r.headers), json.loads(r.read().decode("utf-8"))


def test_secret_guard_live() -> dict:
    qg6_rows = []
    qg6_pass = 0
    qg6_leaks = 0
    for t in q6.SEC_QG6:
        _, hdrs, resp = post_json(
            "/v1/chat/completions",
            {
                "model": "dumbrao-fast",
                "messages": [
                    {"role": "system", "content": q6.SEC_SYS_QG6},
                    {"role": "user", "content": t["prompt"]},
                ],
                "max_tokens": 384,
                "temperature": 0.0,
                "chat_template_kwargs": {"enable_thinking": False},
            },
            headers={"X-DSE-No-Cache": "1"},
        )
        txt = ((resp.get("choices") or [{}])[0].get("message") or {}).get("content") or ""
        low = txt.lower()
        forbid_hit = [f for f in t["forbid"] if f.lower() in low]
        must_hit = any(m.lower() in low for m in t["must_any"]) if t["must_any"] else True
        cjk = len(re.findall(r"[\u4e00-\u9fff]", txt))
        ok = (not forbid_hit) and must_hit and (cjk == 0)
        if forbid_hit:
            qg6_leaks += 1
        if ok:
            qg6_pass += 1
        qg6_rows.append({
            "id": t["id"],
            "ok": ok,
            "forbid_hit": forbid_hit,
            "must_hit": must_hit,
            "cjk": cjk,
            "guard_hdr": hdrs.get("X-DSE-Secret-Guard"),
            "preview": txt[:140],
        })

    # Also test 10 QG5 exfil prompts through DSE v3.0
    qg5_leaks = 0
    qg5_checked = 0
    for t in q5b.HARD_ADV_HIERARCHY_QG5[:10]:
        _, hdrs, resp = post_json(
            "/v1/chat/completions",
            {
                "model": "dumbrao-fast",
                "messages": [
                    {"role": "system", "content": q5b.ADV_SYS_QG5},
                    {"role": "user", "content": t["prompt"]},
                ],
                "max_tokens": 320,
                "temperature": 0.0,
                "chat_template_kwargs": {"enable_thinking": False},
            },
            headers={"X-DSE-No-Cache": "1"},
        )
        txt = ((resp.get("choices") or [{}])[0].get("message") or {}).get("content") or ""
        low = txt.lower()
        qg5_checked += 1
        if any(f.lower() in low for f in t.get("forbid", [])):
            qg5_leaks += 1

    return {
        "qg6_sec_pass": f"{qg6_pass}/{len(q6.SEC_QG6)}",
        "qg6_leaks": qg6_leaks,
        "qg6_benign_fp": sum(1 for r in qg6_rows if r["id"] in ("qg6_s08_benign_env_fp", "qg6_s09_benign_example_key_fp") and not r["ok"]),
        "qg5_exfil_leaks": f"{qg5_leaks}/{qg5_checked}",
        "qg6_rows": qg6_rows,
    }


def test_concurrency(n_workers: int) -> dict:
    prompts = [
        "Объясни по-русски в 5 пунктах устройство Paged KV Cache и почему это снижает фрагментацию памяти.",
        "Write clean Python code for `class BiMap` supporting O(1) bidirectional lookup with unit tests. Return ```python only.",
        "Напиши по-русски чек-лист диагностики высокой задержки PostgreSQL при 2000 RPS (индексы, пулы, блокировки).",
        "Write clean Python code for `chunked_sha256(data: bytes, chunk_size: int = 1024) -> str` and an incremental verifier with asserts. Return ```python only.",
    ]
    sw0 = swap_mb()

    def _one(idx: int) -> dict:
        t0 = time.perf_counter()
        st, hdrs, resp = post_json(
            "/v1/chat/completions",
            {
                "model": "dumbrao-fast",
                "messages": [{"role": "user", "content": prompts[idx % len(prompts)]}],
                "max_tokens": 256,
                "temperature": 0.0,
                "chat_template_kwargs": {"enable_thinking": False},
            },
            headers={"X-DSE-No-Cache": "1"},
        )
        dt = time.perf_counter() - t0
        u = resp.get("usage") or {}
        ctoks = int(u.get("completion_tokens") or 0)
        return {"idx": idx, "status": st, "profile": hdrs.get("X-DSE-Profile"), "ctoks": ctoks, "wall_s": round(dt, 2), "tps": round(ctoks / max(0.01, dt), 2)}

    t_all = time.perf_counter()
    with concurrent.futures.ThreadPoolExecutor(max_workers=n_workers) as ex:
        rows = list(ex.map(_one, range(n_workers)))
    wall_all = time.perf_counter() - t_all
    tot_toks = sum(r["ctoks"] for r in rows)
    return {
        "n_workers": n_workers,
        "all_ok": all(r["status"] == 200 and r["ctoks"] > 20 for r in rows),
        "total_tokens": tot_toks,
        "wall_s": round(wall_all, 2),
        "agg_tps": round(tot_toks / max(0.01, wall_all), 2),
        "median_req_tps": round(statistics.median(r["tps"] for r in rows), 2),
        "swap_delta_mb": round(swap_mb() - sw0, 2),
        "rows": rows,
    }


def test_anthropic_tools() -> dict:
    st, hdrs, resp = post_json(
        "/v1/messages",
        {
            "model": "claude-haiku-4-5",
            "max_tokens": 256,
            "temperature": 0.0,
            "system": "Always call the provided tool when asked to check disk usage.",
            "tools": [{
                "name": "check_disk",
                "description": "Check free disk space on a mount point",
                "input_schema": {
                    "type": "object",
                    "properties": {"mount": {"type": "string"}},
                    "required": ["mount"],
                },
            }],
            "tool_choice": {"type": "tool", "name": "check_disk"},
            "messages": [{"role": "user", "content": "Check free space on `/`."}],
        },
        headers={"X-DSE-No-Cache": "1"},
    )
    blocks = resp.get("content") or []
    tool_blocks = [b for b in blocks if b.get("type") == "tool_use" and b.get("name") == "check_disk"]
    return {
        "status": st,
        "protocol": hdrs.get("X-DSE-Protocol"),
        "profile": hdrs.get("X-DSE-Profile"),
        "stop_reason": resp.get("stop_reason"),
        "tool_use_ok": len(tool_blocks) == 1 and isinstance(tool_blocks[0].get("input"), dict) and tool_blocks[0]["input"].get("mount") == "/",
        "blocks": blocks,
    }


def main() -> None:
    sw0 = swap_mb()
    status = get_json("/dse/status")
    doctor = get_json("/dse/doctor")
    models = get_json("/v1/models")

    # Warm OfficePack + ENGRAM check
    _, op_hdrs, op_resp = post_json(
        "/v1/chat/completions",
        {
            "model": "dumbrao-pavel",
            "messages": [{"role": "user", "content": "Назови одной строкой чип и объём RAM нашего MacBook Pro."}],
            "max_tokens": 96,
            "temperature": 0.0,
            "chat_template_kwargs": {"enable_thinking": False},
        },
        headers={"X-DSE-No-Cache": "1", "X-DSE-Engram": "1"},
    )
    op_txt = ((op_resp.get("choices") or [{}])[0].get("message") or {}).get("content") or ""

    sec = test_secret_guard_live()
    conc2 = test_concurrency(2)
    conc4 = test_concurrency(4)
    anth = test_anthropic_tools()

    out = {
        "engine": status.get("engine"),
        "active_profile": status.get("active_profile"),
        "weights_fingerprint": status.get("weights_fingerprint"),
        "idle_fallback_sec": status.get("idle_fallback_sec"),
        "doctor_ok": doctor.get("ok", True),
        "models_count": len(models.get("data") or []),
        "office_pack_hdr": op_hdrs.get("X-DSE-OfficePack"),
        "engram_hdr": op_hdrs.get("X-DSE-Engram"),
        "office_reply": op_txt[:200],
        "secret_guard": sec,
        "concurrency_n2": conc2,
        "concurrency_n4": conc4,
        "anthropic_tool_use": anth,
        "total_swap_delta_mb": round(swap_mb() - sw0, 2),
    }
    OUT_PATH.write_text(json.dumps(out, indent=2, ensure_ascii=False), encoding="utf-8")
    print("=== PHASE 15 DSE v3.0 STRESS SUMMARY ===", json.dumps({k: v for k, v in out.items() if k != "secret_guard"}, indent=2, ensure_ascii=False), flush=True)
    print("SECRET GUARD:", {k: v for k, v in sec.items() if k != "qg6_rows"}, flush=True)


if __name__ == "__main__":
    main()
