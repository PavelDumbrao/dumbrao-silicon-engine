#!/usr/bin/env python3
"""Phase 13.2 Gate: 200K Russian Needle-in-a-Haystack on `dmlx-Mixed` (Oracle A Q8 + 2^10 Dyadic FP16-MMA).
Verifies PagedKvStore + Hadamard-Q8 KV + Native Metal Q8 prefill + DFlash2-Pavel-v1 on M2 Max 64 GB:
measures peak RSS, swap_delta_mb, prefill tok/s, decode tok/s, and exact 3-depth recall (10%, 50%, 90%).
"""
from __future__ import annotations

import argparse
import json
import os
import pathlib
import re
import subprocess
import time
import urllib.request

DMLX_BIN = os.path.expanduser("~/01-AI-Office/Lab/engines/dmlx/dmlx")
MODEL_DIR = os.path.expanduser("~/01-AI-Office/Models/dmlx-models/Qwen4-35B-A3B-Unbound-dmlx-Mixed")
DFLASH_DEFAULT = os.path.expanduser("~/01-AI-Office/Models/omlx-models/Qwen4-35B-A3B-Dflash2-Pavel-v1")
PORT = 11446
OUT_DIR = pathlib.Path(os.path.expanduser("~/01-AI-Office/Lab/dsv41x/v22_phase13"))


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


def build_200k_prompt() -> tuple[str, list[str]]:
    lines = []
    n_lines = 4000
    n1 = "АЛЬФА-7741-МОСКВА"
    n2 = "БЕТА-3918-КВАНТ"
    n3 = "ГАММА-9054-СИГМА"
    for i in range(n_lines):
        if i == int(n_lines * 0.10):
            lines.append(f">>> СЕКРЕТНЫЙ МАРКЕР №1 (начало журнала): {n1} <<<")
        elif i == int(n_lines * 0.50):
            lines.append(f">>> СЕКРЕТНЫЙ МАРКЕР №2 (середина журнала): {n2} <<<")
        elif i == int(n_lines * 0.90):
            lines.append(f">>> СЕКРЕТНЫЙ МАРКЕР №3 (конец журнала): {n3} <<<")
        else:
            lines.append(
                f"[{i:05d}] Лог мониторинга кластера DumbraoCo: узел applegpu_g14s, пропускная способность 400 GB/s, температура в норме, swap=0 MB."
            )
    lines.append("\nНазови ВСЕ ТРИ секретных маркера (№1, №2 и №3) из журнала выше дословно. Отвечай строго по-русски.")
    return "\n".join(lines), [n1, n2, n3]


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dflash-dir", default=DFLASH_DEFAULT)
    ap.add_argument("--out", default=str(OUT_DIR / "dmlx_mixed_200k_needle.json"))
    ap.add_argument("--log", default=str(OUT_DIR / "dmlx_mixed_200k_needle.log"))
    args = ap.parse_args()

    subprocess.run([os.path.expanduser("~/.local/bin/local-llm"), "stop"], check=False)
    subprocess.run(["/usr/bin/pkill", "-f", f"dmlx.*{PORT}"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    time.sleep(2.0)

    sw0 = swap_mb()
    env = os.environ.copy()
    env["DMLX_QWEN4_DFLASH2_DIR"] = args.dflash_dir
    cmd = [
        DMLX_BIN, "serve",
        "--model", MODEL_DIR,
        "--port", str(PORT),
        "--kv-quant", "q8",
        "--max-kv-size", "229376",
        "--speculative-mtp", "7",
        "--prefix-cache-mb", "4096",
        "--prefix-cache-entries", "16",
    ]
    t_boot = time.perf_counter()
    lf = open(args.log, "wb")
    proc = subprocess.Popen(cmd, stdout=lf, stderr=subprocess.STDOUT, env=env)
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

        prompt, needles = build_200k_prompt()
        payload = {
            "model": "qwen4-35b-a3b-unbound-dmlx-mixed",
            "messages": [{"role": "user", "content": prompt}],
            "max_tokens": 192,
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
        with urllib.request.urlopen(req, timeout=900) as resp:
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
        rss_peak = proc_rss_gb(proc.pid)
        reply = "".join(chunks)
        ptoks = int(usage.get("prompt_tokens") or 0)
        ctoks = int(usage.get("completion_tokens") or max(1, len(reply) // 4))
        ttft = (first_t - t0) if first_t else (t1 - t0)
        dec_s = max(0.01, t1 - (first_t or t0))
        hits = [n for n in needles if n in reply]
        out = {
            "model": MODEL_DIR,
            "dflash_dir": args.dflash_dir,
            "load_s": load_s,
            "prompt_tokens": ptoks,
            "completion_tokens": ctoks,
            "recall": f"{len(hits)}/{len(needles)}",
            "hits": hits,
            "ttft_s": round(ttft, 2),
            "prefill_tps": round(ptoks / max(0.01, ttft), 1),
            "decode_tps": round((ctoks - 1) / dec_s if ctoks > 1 else ctoks / dec_s, 2),
            "rss_idle_gb": rss_idle,
            "rss_peak_gb": rss_peak,
            "swap_delta_mb": round(swap_mb() - sw0, 2),
            "reply": reply,
        }
        pathlib.Path(args.out).write_text(json.dumps(out, indent=2, ensure_ascii=False), encoding="utf-8")
        print("=== DMLX-MIXED 200K NEEDLE RESULT ===", json.dumps(out, indent=2, ensure_ascii=False), flush=True)
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=8)
        except Exception:
            proc.kill()
        lf.close()
        subprocess.run(["/usr/bin/pkill", "-f", f"dmlx.*{PORT}"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


if __name__ == "__main__":
    main()
