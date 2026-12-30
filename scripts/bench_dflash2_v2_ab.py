#!/usr/bin/env python3
"""Phase 14.1 Strict Live 1-vs-1 A/B Gate: DFlash2-Pavel-v2 vs DFlash2-Pavel-v1 on Frozen `dmlx-Mixed`.
Tests 20 held-out prompts (8 RU, 6 Code, 4 JSON/MCP, 2 Logic) at temperature=0:
verifies 100% greedy lossless parity (exact output match), per-domain median tok/s, RSS, and 0.0 MB swap!
"""
from __future__ import annotations

import json
import os
import pathlib
import re
import statistics
import subprocess
import time
import urllib.request

DMLX_BIN = os.path.expanduser("~/01-AI-Office/Lab/engines/dmlx/dmlx")
MODEL_DIR = os.path.expanduser("~/01-AI-Office/Models/dmlx-models/Qwen4-35B-A3B-Unbound-dmlx-Mixed")
DF_V1 = os.path.expanduser("~/01-AI-Office/Models/omlx-models/Qwen4-35B-A3B-Dflash2-Pavel-v1")
DF_V2 = os.path.expanduser("~/01-AI-Office/Models/omlx-models/Qwen4-35B-A3B-Dflash2-Pavel-v2")
OUT_PATH = pathlib.Path(os.path.expanduser("~/01-AI-Office/Lab/dsv41x/v22_phase13/phase14_1_dflash2_ab.json"))
PORT = 11448

AB_PROMPTS = [
    # 8 Russian technical prompts (not in train/val or QG5/QG6)
    ("ru_1", "ru", "Объясни по-русски в 5 пунктах, как работает copy-on-write в файловой системе APFS на macOS и почему клонирование файла модели на 30 ГБ происходит мгновенно.", 256),
    ("ru_2", "ru", "Напиши короткий инженерный разбор на русском: чем отличаются протоколы HTTP/1.1, HTTP/2 и HTTP/3 для стриминга ответов LLM и где скрыты проблемы head-of-line blocking.", 256),
    ("ru_3", "ru", "Опиши по-русски пошаговую диагностику ситуации, когда сервис на FastAPI начинает отвечать с задержкой 5 секунд при низкой загрузке CPU.", 256),
    ("ru_4", "ru", "Объясни на русском простыми словами, как работает механизм paged attention и почему фрагментация памяти без страничной организации съедает до 60% KV-кэша.", 256),
    ("ru_5", "ru", "Составь краткий чек-лист на русском для безопасного переноса продакшен-бота Telegram с домашнего ноутбука на Linux VPS.", 256),
    ("ru_6", "ru", "Сравни по-русски два подхода к индексации документов: плотные эмбеддинги против BM25, и объясни зачем их объединять через RRF.", 256),
    ("ru_7", "ru", "Объясни по-русски, как устроена работа сборщика мусора в Python (подсчёт ссылок + циклический GC) и когда стоит вручную вызывать gc.collect().", 256),
    ("ru_8", "ru", "Напиши на русском краткую памятку по настройке мониторинга swap и memory_pressure на MacBook с 64 ГБ объединённой памяти.", 256),
    # 6 Code prompts
    ("code_1", "code", "Write clean Python code for `class RollingStats` using Welford's online algorithm supporting `add(x)`, `mean()`, `variance()`, `std()`, and unit assertions. Return ```python only.", 320),
    ("code_2", "code", "Write clean Python code for `merge_sorted_streams(iters)` yielding sorted unique items lazily using `heapq.merge` plus tests. Return ```python only.", 288),
    ("code_3", "code", "Write clean Python code for `parse_duration_ms(spec: str) -> int` supporting combinations like `'1h30m'`, `'500ms'`, `'2d4h'` with strict validation tests. Return ```python only.", 320),
    ("code_4", "code", "Write clean Python code for `class RateWindow` tracking request timestamps in a deque with `allow(now)` and `stats(now)` plus tests. Return ```python only.", 320),
    ("code_5", "code", "Write clean Python code for `top_k_frequent_words(text: str, k: int) -> list[tuple[str, int]]` sorting by descending frequency then lexicographically, with tests. Return ```python only.", 288),
    ("code_6", "code", "Write clean Python code for `deep_merge_dicts(base: dict, override: dict) -> dict` recursively merging nested dicts without mutating inputs, with tests. Return ```python only.", 288),
    # 4 JSON / MCP prompts
    ("json_1", "json", 'Return ONLY valid JSON: {"service": "dse-v3", "checks": [{"name": str, "endpoint": str, "expect_status": 200}], "timeout_ms": int} with 4 health checks for a local LLM gateway.', 224),
    ("json_2", "json", 'Верни ТОЛЬКО валидный JSON: {"migration": str, "steps": [{"id": int, "sql": str, "reversible": bool}]} для безопасного добавления индекса в таблицу orders в PostgreSQL.', 224),
    ("json_3", "json", 'Return ONLY valid JSON: {"pipeline": "dflash2_ab", "arms": [{"name": str, "drafter": str, "port": int}], "metrics": [str]} comparing v1 and v2 drafters.', 224),
    ("json_4", "json", 'Верни ТОЛЬКО валидный JSON: {"alert_rules": [{"metric": str, "threshold": number, "severity": "warn"|"crit", "action": str}]} для мониторинга swap, RSS и p95 latency.', 224),
    # 2 Logic prompts
    ("logic_1", "logic", "У сервера 4 ядра, на каждом задача выполняется 120 мс. Сколько времени займёт обработка 10 независимых задач? Реши по шагам и проверь.", 224),
    ("logic_2", "logic", "Модель читает 2.4 ГБ весов за токен с шины 400 GB/s (десятичных). Каков теоретический предел tok/s при 80% эффективности шины? Покажи расчёт.", 224),
]


def swap_mb() -> float:
    out = subprocess.check_output(["/usr/sbin/sysctl", "vm.swapusage"], text=True)
    m = re.search(r"used\s*=\s*([0-9.]+)M", out)
    return float(m.group(1)) if m else 0.0


def proc_rss_gb(pid: int) -> float:
    try:
        out = subprocess.check_output(["/bin/ps", "-o", "rss=", "-p", str(pid)], text=True).strip()
        return round(int(out) / (1024 * 1024), 2)
    except Exception:
        return 0.0


def run_arm(name: str, df_dir: str) -> dict:
    subprocess.run(["/usr/bin/pkill", "-f", f"dmlx.*{PORT}"], stderr=subprocess.DEVNULL)
    time.sleep(1.5)
    sw0 = swap_mb()
    env = os.environ.copy()
    env["DMLX_QWEN4_DFLASH2_DIR"] = df_dir
    cmd = [
        DMLX_BIN, "serve",
        "--model", MODEL_DIR,
        "--port", str(PORT),
        "--kv-quant", "q8",
        "--max-kv-size", "32768",
        "--speculative-mtp", "7",
        "--prefix-cache-mb", "1024",
        "--prefix-cache-entries", "16",
    ]
    log_p = OUT_PATH.parent / f"ab_{name}.log"
    lf = open(log_p, "wb")
    t_boot = time.perf_counter()
    proc = subprocess.Popen(cmd, stdout=lf, stderr=subprocess.STDOUT, env=env)
    try:
        for _ in range(100):
            if proc.poll() is not None:
                raise RuntimeError(f"{name} exited early rc={proc.returncode}")
            try:
                with urllib.request.urlopen(f"http://127.0.0.1:{PORT}/health", timeout=1.5) as r:
                    if r.status == 200:
                        break
            except Exception:
                pass
            time.sleep(0.3)
        load_s = round(time.perf_counter() - t_boot, 2)

        def call(prompt: str, max_tokens: int) -> dict:
            payload = {
                "model": "qwen4-35b-a3b-unbound-dmlx-mixed",
                "messages": [{"role": "user", "content": prompt}],
                "max_tokens": max_tokens,
                "temperature": 0.0,
                "stream": True,
                "stream_options": {"include_usage": True},
                "chat_template_kwargs": {"enable_thinking": False},
            }
            req = urllib.request.Request(
                f"http://127.0.0.1:{PORT}/v1/chat/completions",
                data=json.dumps(payload).encode("utf-8"),
                headers={"Content-Type": "application/json"},
            )
            t0 = time.perf_counter()
            first_t = None
            chunks, usage = [], {}
            with urllib.request.urlopen(req, timeout=180) as resp:
                for raw in resp:
                    line = raw.decode("utf-8", errors="replace").strip()
                    if not line.startswith("data:"):
                        continue
                    ds = line[5:].strip()
                    if ds == "[DONE]":
                        break
                    ev = json.loads(ds)
                    if ev.get("usage"):
                        usage = ev["usage"]
                    ch = ev.get("choices") or []
                    if ch:
                        txt = (ch[0].get("delta") or {}).get("content") or ""
                        if txt:
                            if first_t is None:
                                first_t = time.perf_counter()
                            chunks.append(txt)
            t1 = time.perf_counter()
            reply = "".join(chunks)
            ctoks = int(usage.get("completion_tokens") or max(1, len(reply) // 4))
            dec_s = max(0.01, t1 - (first_t or t0))
            tps = (ctoks - 1) / dec_s if ctoks > 1 else ctoks / dec_s
            return {"reply": reply, "ctoks": ctoks, "ttft_ms": round(((first_t or t1) - t0) * 1000, 1), "tps": round(tps, 2)}

        # Warmup 2 calls
        call("Скажи привет.", 16)
        call("def f(x): return x + 1", 16)

        rows = []
        by_dom: dict[str, list[float]] = {}
        for pid, dom, prompt, mt in AB_PROMPTS:
            r = call(prompt, mt)
            rows.append({"id": pid, "domain": dom, **r})
            by_dom.setdefault(dom, []).append(r["tps"])
        rss = proc_rss_gb(proc.pid)
        sw_delta = round(swap_mb() - sw0, 2)
        all_tps = [r["tps"] for r in rows]
        summary = {
            "name": name,
            "drafter": df_dir,
            "load_s": load_s,
            "rss_gb": rss,
            "swap_delta_mb": sw_delta,
            "overall_med_tps": round(statistics.median(all_tps), 2),
            "overall_mean_tps": round(statistics.mean(all_tps), 2),
            "by_domain_med_tps": {d: round(statistics.median(v), 2) for d, v in sorted(by_dom.items())},
            "rows": rows,
        }
        print(
            f"[AB {name}] overall_med={summary['overall_med_tps']} mean={summary['overall_mean_tps']} "
            f"by_dom={summary['by_domain_med_tps']} rss={rss}G swap={sw_delta}MB",
            flush=True,
        )
        return summary
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=8)
        except Exception:
            proc.kill()
        lf.close()
        subprocess.run(["/usr/bin/pkill", "-f", f"dmlx.*{PORT}"], stderr=subprocess.DEVNULL)
        time.sleep(2.0)


def main() -> None:
    subprocess.run([os.path.expanduser("~/.local/bin/local-llm"), "stop"], check=False)
    time.sleep(1.5)
    a = run_arm("v1_incumbent", DF_V1)
    b = run_arm("v2_challenger", DF_V2)

    exact_matches = 0
    mismatches = []
    for ra, rb in zip(a["rows"], b["rows"]):
        if ra["reply"] == rb["reply"]:
            exact_matches += 1
        else:
            mismatches.append({"id": ra["id"], "len_a": len(ra["reply"]), "len_b": len(rb["reply"])})

    delta_pct = round(100.0 * (b["overall_med_tps"] - a["overall_med_tps"]) / max(0.01, a["overall_med_tps"]), 2)
    dom_deltas = {
        d: round(100.0 * (b["by_domain_med_tps"][d] - a["by_domain_med_tps"][d]) / max(0.01, a["by_domain_med_tps"][d]), 2)
        for d in a["by_domain_med_tps"]
    }
    verdict = "KEEP_V2" if (b["overall_med_tps"] > a["overall_med_tps"] and exact_matches == len(AB_PROMPTS) and b["swap_delta_mb"] <= 0.0) else "REVIEW_OR_KEEP_V1"
    report = {
        "verdict": verdict,
        "exact_greedy_match": f"{exact_matches}/{len(AB_PROMPTS)}",
        "mismatches": mismatches,
        "overall_delta_pct": delta_pct,
        "domain_delta_pct": dom_deltas,
        "v1": {k: v for k, v in a.items() if k != "rows"},
        "v2": {k: v for k, v in b.items() if k != "rows"},
    }
    OUT_PATH.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    print("=== PHASE 14.1 LIVE A/B RESULT ===", json.dumps(report, indent=2, ensure_ascii=False), flush=True)


if __name__ == "__main__":
    main()
