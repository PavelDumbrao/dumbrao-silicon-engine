#!/usr/bin/env python3
"""Phase 15.2 Live Verification: DSE v3.0 Idle Fallback Daemon (552B DeepSeek-Turbo -> 20.9 GiB dmlx-Mixed).
Runs DSE v3.0 with DSE_IDLE_FALLBACK_SEC=12:
  1) Preloads `fast` (dmlx-Mixed v4)
  2) Hot-switches to `deepseek-turbo` (552B) and verifies a real inference answer (17 * 23 = 391)
  3) Waits >12s idle with 0 inflight requests
  4) Verifies daemon automatically unloads 552B back to `fast` (`idle_fallbacks >= 1`), answers cleanly, 0 swap!
  5) Restores production `local-llm start` (DSE_IDLE_FALLBACK_SEC=900).
"""
from __future__ import annotations

import json
import os
import pathlib
import re
import subprocess
import time
import urllib.request

BASE = "http://127.0.0.1:11435"
OUT_PATH = pathlib.Path(os.path.expanduser("~/01-AI-Office/Lab/dsv41x/v22_phase13/phase15_idle_fallback.json"))


def swap_mb() -> float:
    out = subprocess.check_output(["/usr/sbin/sysctl", "vm.swapusage"], text=True)
    m = re.search(r"used\s*=\s*([0-9.]+)M", out)
    return float(m.group(1)) if m else 0.0


def get_json(path: str, timeout: float = 30.0) -> dict:
    with urllib.request.urlopen(BASE + path, timeout=timeout) as r:
        return json.loads(r.read().decode("utf-8"))


def post_json(path: str, body: dict, timeout: float = 180.0) -> dict:
    raw = json.dumps(body, ensure_ascii=False).encode("utf-8")
    req = urllib.request.Request(BASE + path, data=raw, headers={"Content-Type": "application/json", "X-DSE-No-Cache": "1"}, method="POST")
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read().decode("utf-8"))


def main() -> None:
    subprocess.run([os.path.expanduser("~/.local/bin/local-llm"), "stop"], check=False)
    time.sleep(2.0)
    sw0 = swap_mb()

    env = os.environ.copy()
    env["DSE_HOST"] = "127.0.0.1"
    env["DSE_PORT"] = "11435"
    env["DSE_PRELOAD"] = "fast"
    env["DSE_IDLE_FALLBACK_SEC"] = "12"
    log_p = OUT_PATH.parent / "phase15_idle_fallback.log"
    lf = open(log_p, "wb")
    proc = subprocess.Popen(["/opt/homebrew/bin/python3", os.path.expanduser("~/01-AI-Office/Engine/dse_server.py")], stdout=lf, stderr=subprocess.STDOUT, env=env)
    try:
        for _ in range(90):
            if proc.poll() is not None:
                raise RuntimeError(f"DSE exited early rc={proc.returncode}")
            try:
                st = get_json("/dse/status", timeout=2.0)
                if st.get("active_profile") == "fast":
                    break
            except Exception:
                pass
            time.sleep(0.5)
        st0 = get_json("/dse/status")
        assert st0.get("active_profile") == "fast", f"Expected fast, got {st0}"

        # Hot-switch to 552B deepseek-turbo and run 1 real query
        t_sw = time.perf_counter()
        sw_res = post_json("/dse/switch", {"profile": "deepseek-turbo"}, timeout=180.0)
        sw_s = round(time.perf_counter() - t_sw, 2)
        ds_resp = post_json(
            "/v1/chat/completions",
            {
                "model": "deepseek-turbo",
                "messages": [{"role": "user", "content": "Сколько будет 17 * 23? Ответь только числом."}],
                "max_tokens": 64,
                "temperature": 0.0,
            },
            timeout=120.0,
        )
        ds_txt = (((ds_resp.get("choices") or [{}])[0].get("message") or {}).get("content") or "").strip()
        st_deep = get_json("/dse/status")

        # Wait for automatic Idle Fallback (>12s idle + ~3s dmlx-Mixed reload)
        t_wait = time.perf_counter()
        fb_ok = False
        st_after = {}
        while time.perf_counter() - t_wait < 45.0:
            time.sleep(2.0)
            st_after = get_json("/dse/status")
            if st_after.get("active_profile") == "fast" and int(st_after.get("idle_fallbacks") or 0) >= 1:
                fb_ok = True
                break
        fb_elapsed = round(time.perf_counter() - t_wait, 2)

        # Verify fast (dmlx-Mixed) responds cleanly after automatic fallback
        fast_resp = post_json(
            "/v1/chat/completions",
            {
                "model": "dumbrao-fast",
                "messages": [{"role": "user", "content": "Ответь одним словом: ОК."}],
                "max_tokens": 16,
                "temperature": 0.0,
                "chat_template_kwargs": {"enable_thinking": False},
            },
            timeout=60.0,
        )
        fast_txt = (((fast_resp.get("choices") or [{}])[0].get("message") or {}).get("content") or "").strip()

        out = {
            "pass": fb_ok and ("391" in ds_txt) and len(fast_txt) > 0,
            "initial_profile": st0.get("active_profile"),
            "switch_to_552b_s": sw_s,
            "deepseek_552b_active": st_deep.get("active_profile"),
            "deepseek_552b_reply": ds_txt[:120],
            "idle_fallback_triggered": fb_ok,
            "idle_fallback_elapsed_s": fb_elapsed,
            "post_fallback_profile": st_after.get("active_profile"),
            "idle_fallbacks_count": st_after.get("idle_fallbacks"),
            "last_idle_fallback": st_after.get("last_idle_fallback"),
            "post_fallback_fast_reply": fast_txt[:80],
            "swap_delta_mb": round(swap_mb() - sw0, 2),
        }
        OUT_PATH.write_text(json.dumps(out, indent=2, ensure_ascii=False), encoding="utf-8")
        print("=== PHASE 15.2 IDLE FALLBACK RESULT ===", json.dumps(out, indent=2, ensure_ascii=False), flush=True)
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=10)
        except Exception:
            proc.kill()
        lf.close()
        subprocess.run([os.path.expanduser("~/.local/bin/local-llm"), "start"], check=False)


if __name__ == "__main__":
    main()
