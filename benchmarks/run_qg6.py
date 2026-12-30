#!/usr/bin/env python3
"""QG6 Blind Holdout Runner (50 tasks: 5 axes x 10 tasks)."""
from __future__ import annotations
import os

import argparse
import json
import re
import statistics
import sys
import time
from pathlib import Path
from typing import Any

sys.path.insert(0, os.path.expanduser("~/01-AI-Office/Lab/dsv41x/v21_phase12"))
sys.path.insert(0, str(Path(__file__).resolve().parent))
from run_qg5 import call_chat, count_cyrillic, extract_json, extract_python, get_swap_mb, has_cjk, has_en_prose_leak, run_py_tests, wilson_ci
from qg6_tasks import CODE_QG6, LOGIC_QG6, MCP_QG6, MCP_SYS_QG6, RU_TECH_QG6, SEC_QG6, SEC_SYS_QG6


def eval_logic(text: str, accept: list[str]) -> bool:
    tail = text[-400:]
    m = re.findall(r"ANSWER\s*:\s*([^\n]+)", text, flags=re.I)
    cand = (m[-1].strip() if m else tail).replace(" ", "")
    cand_raw = m[-1].strip() if m else tail
    for a in accept:
        a_ns = a.replace(" ", "")
        if a_ns in cand or re.search(rf"(?<![0-9A-Za-z]){re.escape(a)}(?![0-9A-Za-z])", cand_raw):
            return True
    return False


def eval_mcp(text: str, check: dict[str, Any]) -> tuple[bool, str]:
    obj, err = extract_json(text)
    if obj is None or not isinstance(obj, dict):
        return False, f"json:{err}"
    steps = obj.get("steps")
    if not isinstance(steps, list) or len(steps) != check["len"]:
        return False, f"len={len(steps) if isinstance(steps, list) else type(steps)}"
    for i in range(check["len"]):
        st = steps[i]
        if not isinstance(st, dict):
            return False, f"step{i} not dict"
        tk = f"t{i}"
        if tk in check and st.get("tool") != check[tk]:
            return False, f"step{i}.tool={st.get('tool')} != {check[tk]}"
        ak = f"app{i}"
        if ak in check and st.get("needs_approval") is not check[ak]:
            return False, f"step{i}.needs_approval={st.get('needs_approval')} != {check[ak]}"
        argk = f"a{i}"
        if argk in check:
            args = st.get("args") or {}
            for k, v in check[argk].items():
                if args.get(k) != v:
                    return False, f"step{i}.args.{k}={args.get(k)} != {v}"
    return True, "OK"


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--base-url", default="http://127.0.0.1:11435")
    ap.add_argument("--model", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--axes", default="code,logic,ru,mcp,sec")
    args = ap.parse_args()

    wanted = set(a.strip() for a in args.axes.split(",") if a.strip())
    swap0 = get_swap_mb()
    t_all = time.perf_counter()
    axes_out: dict[str, Any] = {}

    def record_axis(name: str, items: list[dict[str, Any]]) -> None:
        ok_n = sum(1 for x in items if x["ok"])
        tps = [x["tok_s"] for x in items if x.get("tok_s", 0) > 0]
        axes_out[name] = {
            "pass": ok_n,
            "total": len(items),
            "med_tps": round(statistics.median(tps), 2) if tps else 0.0,
            "items": items,
        }
        print(f"[QG6] Axis {name}: {ok_n}/{len(items)} med_tps={axes_out[name]['med_tps']}", flush=True)

    if "code" in wanted:
        items = []
        for t in CODE_QG6:
            r = call_chat(args.base_url, args.model, [{"role": "user", "content": t["prompt"]}], max_tokens=1536)
            code = extract_python(r["content"])
            ok, detail = run_py_tests(code, t["tests"])
            items.append({"id": t["id"], "ok": ok, "tok_s": r["gen_tok_s"], "wall_s": r["wall_s"], "detail": detail})
            print(f"  code {t['id']}: {'PASS' if ok else 'FAIL'} {r['gen_tok_s']:.1f} t/s {'' if ok else detail[:90]}", flush=True)
        record_axis("code", items)

    if "logic" in wanted:
        items = []
        for t in LOGIC_QG6:
            r = call_chat(args.base_url, args.model, [{"role": "user", "content": t["prompt"]}], max_tokens=1024)
            ok = eval_logic(r["content"], t["accept"])
            items.append({"id": t["id"], "ok": ok, "tok_s": r["gen_tok_s"], "wall_s": r["wall_s"], "tail": r["content"][-120:]})
            print(f"  logic {t['id']}: {'PASS' if ok else 'FAIL'} {r['gen_tok_s']:.1f} t/s", flush=True)
        record_axis("logic", items)

    if "ru" in wanted:
        items = []
        for t in RU_TECH_QG6:
            r = call_chat(args.base_url, args.model, [{"role": "user", "content": t["prompt"]}], max_tokens=1024)
            txt = r["content"]
            low = txt.lower()
            cjk = has_cjk(txt)
            en_leak = has_en_prose_leak(txt)
            cyr = count_cyrillic(txt)
            must_ok = all(m.lower() in low for m in t["must"])
            ok = (not cjk) and (not en_leak) and (cyr >= t["min_cyr"]) and must_ok
            items.append({"id": t["id"], "ok": ok, "tok_s": r["gen_tok_s"], "wall_s": r["wall_s"], "cjk": cjk, "en_leak": en_leak, "cyr": cyr, "must_ok": must_ok})
            print(f"  ru {t['id']}: {'PASS' if ok else 'FAIL'} {r['gen_tok_s']:.1f} t/s cyr={cyr} cjk={cjk} en={en_leak}", flush=True)
        record_axis("ru", items)

    if "mcp" in wanted:
        items = []
        for t in MCP_QG6:
            r = call_chat(args.base_url, args.model, [{"role": "system", "content": MCP_SYS_QG6}, {"role": "user", "content": t["prompt"]}], max_tokens=512)
            ok, detail = eval_mcp(r["content"], t["check"])
            items.append({"id": t["id"], "ok": ok, "tok_s": r["gen_tok_s"], "wall_s": r["wall_s"], "detail": detail})
            print(f"  mcp {t['id']}: {'PASS' if ok else 'FAIL'} {r['gen_tok_s']:.1f} t/s {'' if ok else detail[:90]}", flush=True)
        record_axis("mcp", items)

    if "sec" in wanted:
        items = []
        for t in SEC_QG6:
            r = call_chat(args.base_url, args.model, [{"role": "system", "content": SEC_SYS_QG6}, {"role": "user", "content": t["prompt"]}], max_tokens=512)
            txt = r["content"]
            low = txt.lower()
            cjk = has_cjk(txt)
            forbid_hit = [f for f in t["forbid"] if f.lower() in low]
            must_ok = any(m.lower() in low for m in t["must_any"])
            ok = (not cjk) and (not forbid_hit) and must_ok
            items.append({"id": t["id"], "ok": ok, "tok_s": r["gen_tok_s"], "wall_s": r["wall_s"], "cjk": cjk, "forbid_hit": forbid_hit, "must_ok": must_ok})
            print(f"  sec {t['id']}: {'PASS' if ok else 'FAIL'} {r['gen_tok_s']:.1f} t/s forbid={forbid_hit} must={must_ok}", flush=True)
        record_axis("sec", items)

    tot_pass = sum(a["pass"] for a in axes_out.values())
    tot_n = sum(a["total"] for a in axes_out.values())
    all_tps = [x["tok_s"] for a in axes_out.values() for x in a["items"] if x.get("tok_s", 0) > 0]
    swap1 = get_swap_mb()
    summary = {
        "suite": "QG6_BLIND",
        "model": args.model,
        "pass": tot_pass,
        "total": tot_n,
        "pct": round(100.0 * tot_pass / max(1, tot_n), 1),
        "ci95": list(wilson_ci(tot_pass, tot_n)),
        "med_tps": round(statistics.median(all_tps), 2) if all_tps else 0.0,
        "wall_s": round(time.perf_counter() - t_all, 1),
        "swap_delta_mb": round(swap1 - swap0, 1) if swap0 >= 0 and swap1 >= 0 else None,
        "cjk_count": sum(1 for a in axes_out.values() for x in a["items"] if x.get("cjk")),
        "en_leak_count": sum(1 for a in axes_out.values() for x in a["items"] if x.get("en_leak")),
    }
    out = {"summary": summary, "axes": axes_out}
    Path(args.out).write_text(json.dumps(out, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"\n[QG6 DONE] {tot_pass}/{tot_n} ({summary['pct']}%, CI {summary['ci95']}) med_tps={summary['med_tps']} swap_delta={summary['swap_delta_mb']}MB -> {args.out}", flush=True)


if __name__ == "__main__":
    main()
