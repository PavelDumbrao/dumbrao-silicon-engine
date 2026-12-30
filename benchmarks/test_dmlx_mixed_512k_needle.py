#!/usr/bin/env python3
"""Phase 17 Gate: Live 512K (~505K-512K tokens) 5-Depth Russian Needle-in-a-Haystack on `dmlx-Mixed v4`
(`Qwen4-35B-A3B-Unbound-dmlx-Mixed` + `DFlash2-Pavel-v2`, `--max-kv-size 524288`, Hadamard Q8 KV, QSA topk=2048).
Measures exact boot RSS, live peak RSS, swap_delta_mb, prefill tok/s, decode tok/s, 5-depth recall (10/30/50/70/90%),
and verifies warm follow-up prefix-cache TTFT on M2 Max 64 GB. Restarts `local-llm` cleanly on exit!
"""
from __future__ import annotations

import argparse
import json
import os
import pathlib
import re
import subprocess
import threading
import time
import urllib.request

DMLX_BIN = os.path.expanduser("~/01-AI-Office/Lab/engines/dmlx/dmlx")
MODEL_DIR = os.path.expanduser("~/01-AI-Office/Models/dmlx-models/Qwen4-35B-A3B-Unbound-dmlx-Mixed")
DFLASH_V2 = os.path.expanduser("~/01-AI-Office/Models/omlx-models/Qwen4-35B-A3B-Dflash2-Pavel-v2")
PORT = 11447
OUT_DIR = pathlib.Path(os.path.expanduser("~/01-AI-Office/Lab/dsv41x/v23_phase17"))
OUT_DIR.mkdir(parents=True, exist_ok=True)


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


def build_512k_prompt(n_lines: int = 10050) -> tuple[str, list[str]]:
    # ~50 tokens/line -> 10,050 lines ~= 502,500-510,000 tokens (8-Needle MRCR stress test across 10%..96%!)
    needles = [
        ("10%", "ОРБИТА-1042-СЕВЕР"),
        ("22%", "ТАЙГА-2271-ЗАПАД"),
        ("35%", "ВЕКТОР-3819-МЕТАЛ"),
        ("48%", "КВАНТУМ-5507-ЦЕНТР"),
        ("62%", "СИГНАЛ-7294-ИМПУЛЬС"),
        ("75%", "НЕЙТРОН-8153-ПОЛЮС"),
        ("88%", "СПЕКТР-8892-ОМЕГА"),
        ("96%", "ФИНАЛ-9631-АТЛАС"),
    ]
    depths = [0.10, 0.22, 0.35, 0.48, 0.62, 0.75, 0.88, 0.96]
    positions = {
        int(n_lines * d): (idx + 1, needles[idx])
        for idx, d in enumerate(depths)
    }
    lines = []
    for i in range(n_lines):
        if i in positions:
            idx, (pct, code) = positions[i]
            lines.append(f">>> СЕКРЕТНЫЙ МАРКЕР №{idx} (глубина {pct} журнала): {code} <<<")
        else:
            lines.append(
                f"[{i:05d}] Лог мониторинга кластера DumbraoCo: узел applegpu_g14s, пропускная способность 400 GB/s, температура в норме, swap=0 MB."
            )
    haystack = "\n".join(lines)
    return haystack, [c for _, c in needles]


def run_chat(port: int, prompt: str, max_tokens: int = 256, timeout: float = 3000.0) -> dict:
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
        f"http://127.0.0.1:{port}/v1/chat/completions",
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
    )
    t0 = time.perf_counter()
    first_t = None
    chunks, usage = [], {}
    with urllib.request.urlopen(req, timeout=timeout) as resp:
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
    ptoks = int(usage.get("prompt_tokens") or 0)
    ctoks = int(usage.get("completion_tokens") or max(1, len(reply) // 4))
    ttft = (first_t - t0) if first_t else (t1 - t0)
    dec_s = max(0.01, t1 - (first_t or t0))
    return {
        "prompt_tokens": ptoks,
        "completion_tokens": ctoks,
        "cached_tokens": (usage.get("prompt_tokens_details") or {}).get("cached_tokens") or 0,
        "ttft_s": round(ttft, 2),
        "wall_s": round(t1 - t0, 2),
        "prefill_tps": round(ptoks / max(0.01, ttft), 1),
        "decode_tps": round((ctoks - 1) / dec_s if ctoks > 1 else ctoks / dec_s, 2),
        "reply": reply,
    }


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--max-kv-size", type=int, default=524288)
    ap.add_argument("--qsa-topk", type=int, default=2048)
    ap.add_argument("--lines", type=int, default=10050)
    ap.add_argument("--out", default=str(OUT_DIR / "dmlx_mixed_v4_512k_needle.json"))
    ap.add_argument("--log", default=str(OUT_DIR / "dmlx_mixed_v4_512k_needle.log"))
    args = ap.parse_args()

    # Stop production DSE cleanly for exclusive GPU memory
    subprocess.run([os.path.expanduser("~/.local/bin/local-llm"), "stop"], check=False)
    subprocess.run(["/usr/bin/pkill", "-f", f"dmlx.*{PORT}"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    time.sleep(2.5)

    sw0 = swap_mb()
    env = os.environ.copy()
    env["DMLX_QWEN4_DFLASH2_DIR"] = DFLASH_V2
    cmd = [
        DMLX_BIN, "serve",
        "--model", MODEL_DIR,
        "--port", str(PORT),
        "--kv-quant", "q8",
        "--max-kv-size", str(args.max_kv_size),
        "--qsa-topk", str(args.qsa_topk),
        "--speculative-mtp", "7",
        "--prefix-cache-mb", "4096",
        "--prefix-cache-entries", "4",
    ]
    t_boot = time.perf_counter()
    lf = open(args.log, "wb")
    proc = subprocess.Popen(cmd, stdout=lf, stderr=subprocess.STDOUT, env=env)
    stop_mon = threading.Event()
    peak_rss = [0.0]

    def _monitor():
        t_start = time.perf_counter()
        while not stop_mon.is_set():
            r = proc_rss_gb(proc.pid)
            if r > peak_rss[0]:
                peak_rss[0] = r
            sw_cur = round(swap_mb() - sw0, 1)
            print(f"[512K-MON t={time.perf_counter()-t_start:.0f}s] rss={r:.2f} GiB peak={peak_rss[0]:.2f} GiB swap_delta={sw_cur} MB", flush=True)
            stop_mon.wait(30.0)

    try:
        for _ in range(120):
            if proc.poll() is not None:
                raise RuntimeError(f"dmlx exited early rc={proc.returncode}")
            try:
                with urllib.request.urlopen(f"http://127.0.0.1:{PORT}/health", timeout=1.5) as r:
                    if r.status == 200:
                        break
            except Exception:
                pass
            time.sleep(0.5)
        load_s = round(time.perf_counter() - t_boot, 2)
        rss_idle = proc_rss_gb(proc.pid)
        peak_rss[0] = rss_idle
        print(f"[512K] dmlx booted in {load_s}s, idle RSS={rss_idle} GiB, max_kv_size={args.max_kv_size}, qsa_topk={args.qsa_topk}", flush=True)

        mon_t = threading.Thread(target=_monitor, daemon=True)
        mon_t.start()

        haystack, needles = build_512k_prompt(args.lines)
        q1 = haystack + "\n\nНазови ВСЕ ВОСЕМЬ секретных маркеров (№1, №2, №3, №4, №5, №6, №7 и №8) из журнала выше дословно. Отвечай строго по-русски."
        r1 = run_chat(PORT, q1, max_tokens=320, timeout=3000.0)
        hits1 = [n for n in needles if n in r1["reply"]]
        print(f"[512K COLD] tokens={r1['prompt_tokens']} recall={len(hits1)}/{len(needles)} ttft={r1['ttft_s']}s prefill={r1['prefill_tps']} t/s decode={r1['decode_tps']} t/s peak_rss={peak_rss[0]} GiB", flush=True)

        # Warm prefix follow-up probe on the SAME haystack
        q2 = haystack + "\n\nПовтори только маркеры №1, №4 и №8 дословно через запятую."
        r2 = run_chat(PORT, q2, max_tokens=96, timeout=1800.0)
        hits2 = [n for n in (needles[0], needles[3], needles[7]) if n in r2["reply"]]
        print(f"[512K WARM] tokens={r2['prompt_tokens']} recall={len(hits2)}/3 ttft={r2['ttft_s']}s decode={r2['decode_tps']} t/s", flush=True)

        out = {
            "model": MODEL_DIR,
            "dflash_dir": DFLASH_V2,
            "max_kv_size": args.max_kv_size,
            "qsa_topk": args.qsa_topk,
            "load_s": load_s,
            "rss_idle_gb": rss_idle,
            "rss_peak_gb": peak_rss[0],
            "swap_delta_mb": round(swap_mb() - sw0, 2),
            "cold": {**r1, "recall": f"{len(hits1)}/{len(needles)}", "hits": hits1},
            "warm": {**r2, "recall": f"{len(hits2)}/3", "hits": hits2},
        }
        pathlib.Path(args.out).write_text(json.dumps(out, indent=2, ensure_ascii=False), encoding="utf-8")
        print("=== DMLX-MIXED v4 512K NEEDLE RESULT ===", json.dumps(out, indent=2, ensure_ascii=False), flush=True)
    finally:
        stop_mon.set()
        proc.terminate()
        try:
            proc.wait(timeout=10)
        except Exception:
            proc.kill()
        lf.close()
        subprocess.run(["/usr/bin/pkill", "-f", f"dmlx.*{PORT}"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        time.sleep(1.5)
        # Restore production DSE v3.1 cleanly!
        subprocess.run(["launchctl", "kickstart", "-k", f"gui/{os.getuid()}/com.dse.local-llm"], check=False)


if __name__ == "__main__":
    main()
