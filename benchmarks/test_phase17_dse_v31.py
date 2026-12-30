#!/usr/bin/env python3
"""Phase 17 Live Certification Suite for DSE v3.1:
  A. Persistent OfficePack v3.0 on dmlx-Mixed v4 (Cold vs Warm TTFT) + ENGRAM 512-tok cap
  B. SPROUT Paired Context + Workspace Checkpointing & H8 Verifier-Repair (Hard Python + Live Repo Rollback)
  C. Sovereign Cloud Advisors (Opus 5.6 / Gemini 4 Neon) + Auto-Media Proxy (Gemini 4 Helium PNG) + Privacy Guard
"""
from __future__ import annotations

import base64
import json
import os
import pathlib
import re
import shutil
import struct
import subprocess
import tempfile
import time
import urllib.error
import urllib.request
import zlib

DSE_URL = "http://127.0.0.1:11435"
OUT_DIR = pathlib.Path(os.path.expanduser("~/01-AI-Office/Lab/dsv41x/v23_phase17"))
OUT_DIR.mkdir(parents=True, exist_ok=True)


def swap_mb() -> float:
    out = subprocess.check_output(["/usr/sbin/sysctl", "vm.swapusage"], text=True)
    m = re.search(r"used\s*=\s*([0-9.]+)M", out)
    return float(m.group(1)) if m else 0.0


def post_json(path: str, payload: dict, headers: dict | None = None, timeout: float = 180.0):
    raw = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    hdrs = {"Content-Type": "application/json", **(headers or {})}
    req = urllib.request.Request(DSE_URL + path, data=raw, headers=hdrs, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return resp.status, dict(resp.getheaders()), json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as he:
        body = he.read().decode("utf-8", "replace")
        he.close()
        try:
            obj = json.loads(body)
        except Exception:
            obj = {"raw": body}
        return he.code, dict(he.headers.items()), obj


def make_solid_png_b64(r: int, g: int, b: int, w: int = 48, h: int = 48) -> str:
    """Create a tiny valid RGB PNG in pure stdlib (no Pillow needed)."""
    def chunk(tag: bytes, data: bytes) -> bytes:
        return struct.pack("!I", len(data)) + tag + data + struct.pack("!I", zlib.crc32(tag + data) & 0xFFFFFFFF)

    ihdr = struct.pack("!IIBBBBB", w, h, 8, 2, 0, 0, 0)
    raw = b"".join(b"\x00" + bytes([r, g, b]) * w for _ in range(h))
    png = b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr) + chunk(b"IDAT", zlib.compress(raw)) + chunk(b"IEND", b"")
    return base64.b64encode(png).decode("ascii")


def test_a_office_and_engram() -> dict:
    print("=== [A] Testing OfficePack v3.0 Cold->Warm TTFT on dmlx-Mixed v4 + ENGRAM 512-tok cap ===", flush=True)
    st, _, warm = post_json("/dse/office/warm", {"force_recompile": True}, timeout=120.0)
    st_e, _, eng = post_json("/dse/engram/recall", {"query": "Qwen4 dmlx-Mixed v4 DeepSeek M2 Max правила"}, timeout=30.0)
    # Also test a live personalized request via model="dumbrao-pavel" with X-DSE-Engram: 1
    st_p, hdr_p, resp_p = post_json(
        "/v1/chat/completions",
        {
            "model": "dumbrao-pavel",
            "messages": [{"role": "user", "content": "Какой движок сейчас является дефолтным 24/7 в AI-Офисе Павла? Ответь в 1 короткой фразе по-русски."}],
            "temperature": 0.0,
            "max_tokens": 64,
            "chat_template_kwargs": {"enable_thinking": False},
        },
        headers={"X-DSE-Engram": "1", "X-DSE-No-Cache": "1"},
    )
    reply_p = (((resp_p.get("choices") or [{}])[0].get("message") or {}).get("content") or "").strip()
    cold = (warm.get("bake_probe") or {}).get("ttft_s")
    hot = (warm.get("warm_probe") or {}).get("ttft_s")
    speedup = round(cold / hot, 1) if (cold and hot and hot > 0) else None
    out = {
        "warm_status": st,
        "prefix_hash": (warm.get("manifest") or {}).get("prefix_hash"),
        "approx_tokens": (warm.get("manifest") or {}).get("approx_tokens"),
        "cold_ttft_s": cold,
        "warm_ttft_s": hot,
        "ttft_speedup_x": speedup,
        "engram_status": st_e,
        "engram_approx_tokens": eng.get("approx_tokens"),
        "engram_capped_at": eng.get("capped_at_tokens"),
        "engram_counts": eng.get("counts"),
        "pavel_live_status": st_p,
        "pavel_office_hdr": hdr_p.get("X-DSE-OfficePack"),
        "pavel_engram_hdr": hdr_p.get("X-DSE-Engram"),
        "pavel_engram_tok_hdr": hdr_p.get("X-DSE-Engram-Tok"),
        "pavel_reply": reply_p,
    }
    print(json.dumps(out, indent=2, ensure_ascii=False), flush=True)
    return out


def test_b_sprout_coding_and_repo() -> dict:
    print("=== [B] Testing SPROUT Paired Checkpointing (6 Hard Coding Tasks + Live Repo Rollback) ===", flush=True)
    hard_tasks = [
        {
            "id": "sprout_interval_merge_subtract",
            "prompt": (
                "Напиши на Python функцию `subtract_intervals(base: list[tuple[int, int]], remove: list[tuple[int, int]]) -> list[tuple[int, int]]`, "
                "которая работает с полуинтервалами [a, b) (a < b): сначала объединяет перекрывающиеся и смежные интервалы в `base`, "
                "затем вычитает все интервалы из `remove`, и возвращает отсортированный список непересекающихся непустых интервалов [a, b). "
                "Верни строго один блок ```python ... ``` без лишнего текста."
            ),
            "tests": (
                "assert subtract_intervals([(0, 5), (5, 10), (12, 20)], [(3, 7), (15, 25)]) == [(0, 3), (7, 10), (12, 15)]\n"
                "assert subtract_intervals([(1, 10)], [(1, 10)]) == []\n"
                "assert subtract_intervals([(1, 10)], [(2, 4), (6, 8)]) == [(1, 2), (4, 6), (8, 10)]\n"
                "assert subtract_intervals([], [(0, 5)]) == []\n"
                "assert subtract_intervals([(5, 10), (1, 3), (2, 6)], [(2, 2), (4, 5)]) == [(1, 4), (5, 10)]\n"
            ),
        },
        {
            "id": "sprout_expr_eval_unary",
            "prompt": (
                "Напиши на Python функцию `eval_expr(s: str) -> int` БЕЗ использования eval/exec/ast, "
                "которая вычисляет целочисленное арифметическое выражение с пробелами, скобками `()`, унарными `+`/`-` (включая `--3`, `-(2+3)`, `2*-3`) "
                "и бинарными `+`, `-`, `*`, `/` (целочисленное деление с усечением к нулю, как в C/Java: `-7 / 2 == -3`, `7 / -2 == -3`). "
                "Верни строго один блок ```python ... ```."
            ),
            "tests": (
                "assert eval_expr('1 + 2 * 3') == 7\n"
                "assert eval_expr('-(2 + 3) * -4') == 20\n"
                "assert eval_expr('--5 + -3') == 2\n"
                "assert eval_expr('-7 / 2') == -3\n"
                "assert eval_expr('7 / -2') == -3\n"
                "assert eval_expr('10 - (2 - (3 + 4)) * -2') == 0\n"
                "assert eval_expr('2 * -3 + 14 / -3') == -10\n"
            ),
        },
        {
            "id": "sprout_lfu_ttl_cache",
            "prompt": (
                "Напиши на Python класс `LFUCache(capacity: int)` с методами `get(key: int) -> int` (возвращает -1 если нет) "
                "и `put(key: int, value: int) -> None` за O(1) амортизированно. При вытеснении удаляется ключ с наименьшей частотой использования; "
                "при равенстве частот — наиболее давно использованный (LRU). При capacity <= 0 put ничего не хранит. "
                "Обновление существующего ключа в put обновляет значение и увеличивает частоту. Верни строго один блок ```python ... ```."
            ),
            "tests": (
                "c = LFUCache(2)\n"
                "c.put(1, 1); c.put(2, 2)\n"
                "assert c.get(1) == 1\n"
                "c.put(3, 3)\n"
                "assert c.get(2) == -1 and c.get(3) == 3\n"
                "c.put(4, 4)\n"
                "assert c.get(1) == -1 and c.get(3) == 3 and c.get(4) == 4\n"
                "c.put(3, 30); c.put(5, 5)\n"
                "assert c.get(4) == -1 and c.get(3) == 30 and c.get(5) == 5\n"
                "z = LFUCache(0); z.put(1, 1); assert z.get(1) == -1\n"
            ),
        },
        {
            "id": "sprout_cron_next_minute",
            "prompt": (
                "Напиши на Python функцию `next_cron_match(expr: str, start_h: int, start_m: int) -> tuple[int, int]`, "
                "где `expr` — строка из двух полей `'<min_field> <hour_field>'`, каждое поле поддерживает `*`, `*/step`, "
                "числа `n`, диапазоны `a-b`, диапазоны с шагом `a-b/step`, и списки через запятую (напр. `0,15,30-45/5 9-17/2`). "
                "Верни строго следующую пару `(hour, minute)` СТРОГО ПОЗЖЕ `(start_h, start_m)` в 24-часовом цикле (с переносом через полночь 23:59 -> 00:00). "
                "Верни строго один блок ```python ... ```."
            ),
            "tests": (
                "assert next_cron_match('*/15 *', 10, 15) == (10, 30)\n"
                "assert next_cron_match('0,30 9-11', 11, 30) == (9, 0)\n"
                "assert next_cron_match('5-15/5 23', 23, 15) == (23, 5)\n"
                "assert next_cron_match('59 23', 23, 58) == (23, 59)\n"
                "assert next_cron_match('0 0', 23, 59) == (0, 0)\n"
                "assert next_cron_match('10-20/3 8-12/2', 8, 13) == (8, 16)\n"
                "assert next_cron_match('10-20/3 8-12/2', 8, 19) == (10, 10)\n"
            ),
        },
        {
            "id": "sprout_semver_sort_filter",
            "prompt": (
                "Напиши на Python функцию `highest_matching(versions: list[str], constraint: str) -> str | None`, "
                "которая парсит SemVer 2.0 (`MAJOR.MINOR.PATCH[-prerelease][+build]`), игнорирует build metadata при сравнении, "
                "считает что prerelease < release (`1.0.0-alpha.1 < 1.0.0-alpha.2 < 1.0.0-alpha.10 < 1.0.0-beta < 1.0.0`), "
                "и поддерживает constraint вида `>=X.Y.Z`, `^X.Y.Z` (caret: `^1.2.3` -> `>=1.2.3, <2.0.0`; `^0.2.3` -> `>=0.2.3, <0.3.0`; `^0.0.3` -> `>=0.0.3, <0.0.4`) "
                "и `~X.Y.Z` (`>=X.Y.Z, <X.(Y+1).0`). Prerelease-версии допускаются только если у них те же MAJOR.MINOR.PATCH, что в constraint с prerelease. "
                "Верни исходную строку максимальной подходящей версии или None. Верни строго один блок ```python ... ```."
            ),
            "tests": (
                "assert highest_matching(['1.0.0-alpha.2', '1.0.0-alpha.10', '1.0.0-beta', '1.0.0', '2.0.0'], '^1.0.0') == '1.0.0'\n"
                "assert highest_matching(['0.2.3', '0.2.9', '0.3.0'], '^0.2.3') == '0.2.9'\n"
                "assert highest_matching(['0.0.3', '0.0.4'], '^0.0.3') == '0.0.3'\n"
                "assert highest_matching(['1.2.3', '1.2.9', '1.3.0'], '~1.2.3') == '1.2.9'\n"
                "assert highest_matching(['1.0.0-alpha.2', '1.0.0-alpha.10', '1.0.0-beta.1'], '>=1.0.0-alpha.1') == '1.0.0-beta.1'\n"
                "assert highest_matching(['1.2.3+build1', '1.2.4+build9'], '^1.2.0') == '1.2.4+build9'\n"
            ),
        },
        {
            "id": "sprout_dag_parallel_schedule",
            "prompt": (
                "Напиши на Python функцию `min_completion_time(tasks: dict[str, tuple[int, list[str]]]) -> int`, "
                "где `tasks[name] = (duration, deps)`. Задачи можно выполнять параллельно без ограничений, как только все их зависимости завершены. "
                "Если в графе есть цикл или ссылка на несуществующую задачу — выбрось `ValueError`. Для пустого словаря верни `0`. "
                "Верни строго один блок ```python ... ```."
            ),
            "tests": (
                "assert min_completion_time({}) == 0\n"
                "assert min_completion_time({'a': (3, []), 'b': (2, ['a']), 'c': (5, ['a']), 'd': (1, ['b', 'c'])}) == 9\n"
                "try:\n"
                "    min_completion_time({'a': (1, ['b']), 'b': (1, ['a'])})\n"
                "    assert False, 'expected ValueError on cycle'\n"
                "except ValueError:\n"
                "    pass\n"
                "try:\n"
                "    min_completion_time({'a': (1, ['missing'])})\n"
                "    assert False, 'expected ValueError on missing dep'\n"
                "except ValueError:\n"
                "    pass\n"
            ),
        },
    ]

    results = []
    for t in hard_tasks:
        st, _, res = post_json(
            "/dse/sprout/solve",
            {
                "request": {
                    "messages": [{"role": "user", "content": t["prompt"]}],
                    "max_tokens": 1200,
                },
                "tests": t["tests"],
                "max_branches": 3,
                "escalate_chain": ["fast"],
                "enable_thinking_on_retry": True,
            },
            timeout=180.0,
        )
        row = {
            "id": t["id"],
            "http": st,
            "ok": res.get("ok"),
            "raw_pass_at_1": res.get("raw_pass_at_1"),
            "repaired_by_sprout": res.get("repaired_by_sprout"),
            "branches": res.get("total_branches"),
            "wall_ms": res.get("wall_ms"),
            "reason": res.get("reason"),
        }
        print("  ", json.dumps(row, ensure_ascii=False), flush=True)
        results.append(row)

    # Live multi-file workspace checkpoint + rollback E2E test
    ws = pathlib.Path(tempfile.mkdtemp(prefix="dse_sprout_ws_"))
    try:
        (ws / "rate_limiter.py").write_text(
            "class TokenBucket:\n"
            "    def __init__(self, rate: float, capacity: float):\n"
            "        self.rate = rate\n"
            "        self.capacity = capacity\n"
            "        self.tokens = capacity\n"
            "        self.last_ts = 0.0\n"
            "    def allow(self, now: float, cost: float = 1.0) -> bool:\n"
            "        # BUG: ignores refill and allows negative tokens\n"
            "        self.tokens -= cost\n"
            "        return True\n",
            encoding="utf-8",
        )
        (ws / "test_rate_limiter.py").write_text(
            "import unittest\n"
            "from rate_limiter import TokenBucket\n\n"
            "class TestTokenBucket(unittest.TestCase):\n"
            "    def test_refill_and_cap(self):\n"
            "        tb = TokenBucket(rate=2.0, capacity=5.0)\n"
            "        self.assertTrue(tb.allow(0.0, 4.0))\n"
            "        self.assertFalse(tb.allow(0.0, 2.0))\n"
            "        self.assertTrue(tb.allow(1.0, 3.0))  # 1 + 2 = 3\n"
            "        self.assertFalse(tb.allow(1.0, 0.5))\n"
            "        self.assertTrue(tb.allow(10.0, 5.0)) # capped at 5\n"
            "        self.assertFalse(tb.allow(10.0, 0.1))\n"
            "    def test_non_monotonic_time(self):\n"
            "        tb = TokenBucket(rate=1.0, capacity=2.0)\n"
            "        self.assertTrue(tb.allow(5.0, 2.0))\n"
            "        self.assertFalse(tb.allow(3.0, 1.0)) # time went backwards -> 0 refill\n",
            encoding="utf-8",
        )
        ws_prompt = (
            "Почини баг в файле `rate_limiter.py` (класс `TokenBucket(rate, capacity)` с `allow(now, cost=1.0)`). "
            "Правила: при первом вызове инициализируй `last_ts = now` (или считай `dt = max(0.0, now - self.last_ts)` если `last_ts` уже был установлен; "
            "обрати внимание: если первый вызов происходит при `now=5.0`, токены всё равно ограничены `capacity`, а если затем приходит `now=3.0` < `last_ts`, "
            "refill = 0 и `last_ts` не откатывается назад!). Если `tokens >= cost`, списывай и возвращай True, иначе не списывай и возвращай False.\n"
            "Верни исправленный файл строго в формате:\n"
            "### FILE: rate_limiter.py\n"
            "```python\n...\n```"
        )
        st_ws, _, res_ws = post_json(
            "/dse/sprout/solve",
            {
                "request": {"messages": [{"role": "user", "content": ws_prompt}], "max_tokens": 900},
                "workspace_dir": str(ws),
                "verify_cmd": "python3 -m unittest -v test_rate_limiter.py",
                "max_branches": 3,
                "escalate_chain": ["fast"],
                "enable_thinking_on_retry": True,
            },
            timeout=120.0,
        )
        ws_summary = {
            "http": st_ws,
            "ok": res_ws.get("ok"),
            "raw_pass_at_1": res_ws.get("raw_pass_at_1"),
            "repaired_by_sprout": res_ws.get("repaired_by_sprout"),
            "branches": res_ws.get("total_branches"),
            "workspace_rollbacks": res_ws.get("workspace_rollbacks"),
            "wall_ms": res_ws.get("wall_ms"),
            "reason": res_ws.get("reason"),
        }
        print("   WORKSPACE SPROUT:", json.dumps(ws_summary, ensure_ascii=False), flush=True)
    finally:
        shutil.rmtree(ws, ignore_errors=True)

    return {
        "hard_pass_at_1": f"{sum(1 for r in results if r['raw_pass_at_1'])}/{len(results)}",
        "hard_sprout_pass": f"{sum(1 for r in results if r['ok'])}/{len(results)}",
        "repaired_count": sum(1 for r in results if r["repaired_by_sprout"]),
        "tasks": results,
        "workspace_e2e": ws_summary,
    }


def test_c_advisors_media_and_privacy() -> dict:
    print("=== [C] Testing Cloud Advisors (Opus / Neon), Auto-Media Proxy (Helium PNG), and Privacy Guard ===", flush=True)
    # 1. Privacy Guard: X-DSE-Local-Only: 1 MUST block advisor-opus with 403
    st_blk, hdr_blk, res_blk = post_json(
        "/v1/chat/completions",
        {"model": "advisor-opus", "messages": [{"role": "user", "content": "Say OK"}], "max_tokens": 16},
        headers={"X-DSE-Local-Only": "1"},
    )
    # 2. Live Advisor Neon smoke (via AIE Model Hub)
    st_neon, hdr_neon, res_neon = post_json(
        "/v1/chat/completions",
        {"model": "advisor-neon", "messages": [{"role": "user", "content": "Reply with exactly one word: NEON_OK"}], "max_tokens": 32, "temperature": 0.0},
    )
    neon_txt = (((res_neon.get("choices") or [{}])[0].get("message") or {}).get("content") or "").strip()

    # 3. Live Advisor Opus smoke (via AIE Model Hub)
    st_opus, hdr_opus, res_opus = post_json(
        "/v1/chat/completions",
        {"model": "advisor-opus", "messages": [{"role": "user", "content": "Reply with exactly one word: OPUS_OK"}], "max_tokens": 32, "temperature": 0.0},
    )
    opus_txt = (((res_opus.get("choices") or [{}])[0].get("message") or {}).get("content") or "").strip()

    # 4. Auto-Media Proxy smoke: send solid crimson red 48x48 PNG to model="dumbrao-auto" -> must route to AIE Hub gemini-4-helium!
    red_b64 = make_solid_png_b64(220, 20, 30, 48, 48)
    st_med, hdr_med, res_med = post_json(
        "/v1/chat/completions",
        {
            "model": "dumbrao-auto",
            "messages": [
                {
                    "role": "user",
                    "content": [
                        {"type": "text", "text": "Какого цвета этот квадрат? Ответь 1-2 словами по-русски."},
                        {"type": "image_url", "image_url": {"url": f"data:image/png;base64,{red_b64}"}},
                    ],
                }
            ],
            "max_tokens": 32,
            "temperature": 0.0,
        },
        headers={"X-DSE-No-Cache": "1"},
    )
    med_txt = (((res_med.get("choices") or [{}])[0].get("message") or {}).get("content") or "").strip()

    out = {
        "local_only_block_status": st_blk,
        "local_only_blocked_ok": st_blk == 403,
        "advisor_neon_status": st_neon,
        "advisor_neon_model": hdr_neon.get("X-DSE-Cloud-Model"),
        "advisor_neon_reply": neon_txt,
        "advisor_opus_status": st_opus,
        "advisor_opus_model": hdr_opus.get("X-DSE-Cloud-Model"),
        "advisor_opus_reply": opus_txt,
        "auto_media_status": st_med,
        "auto_media_proxy_hdr": hdr_med.get("X-DSE-Media-Proxy"),
        "auto_media_reply": med_txt,
    }
    print(json.dumps(out, indent=2, ensure_ascii=False), flush=True)
    return out


def main() -> None:
    sw0 = swap_mb()
    res = {
        "ts": time.strftime("%Y-%m-%d %H:%M:%S"),
        "office_and_engram": test_a_office_and_engram(),
        "sprout_coding_and_repo": test_b_sprout_coding_and_repo(),
        "advisors_media_privacy": test_c_advisors_media_and_privacy(),
    }
    res["swap_delta_mb"] = round(swap_mb() - sw0, 2)
    out_path = OUT_DIR / "phase17_dse_v31_cert.json"
    out_path.write_text(json.dumps(res, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"\n=== SAVED {out_path} (swap_delta={res['swap_delta_mb']} MB) ===", flush=True)


if __name__ == "__main__":
    main()
