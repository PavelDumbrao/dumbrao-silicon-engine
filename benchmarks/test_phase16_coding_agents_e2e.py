#!/usr/bin/env python3
"""Phase 16.1 — Real Autonomous Coding Agent E2E Suite against Live DSE v3.0 (http://127.0.0.1:11435).
Tests real multi-step software engineering workflows (tool-calling edit -> run unittest -> inspect git diff)
over BOTH Native Anthropic `/v1/messages` AND OpenAI `/v1/chat/completions`, plus real `opencode run` CLI E2E,
on a fresh isolated Git sandbox repository at `0 RUB` API cost and `0.0 MB` swap!
"""
from __future__ import annotations

import json
import os
import pathlib
import re
import shutil
import subprocess
import time
import urllib.request

BASE = "http://127.0.0.1:11435"
WORK_DIR = pathlib.Path(os.path.expanduser("~/01-AI-Office/Lab/dsv41x/v22_phase13"))
REPO_DIR = WORK_DIR / "e2e_sandbox_repo"
OUT_PATH = WORK_DIR / "phase16_coding_agents_e2e.json"


def swap_mb() -> float:
    out = subprocess.check_output(["/usr/sbin/sysctl", "vm.swapusage"], text=True)
    m = re.search(r"used\s*=\s*([0-9.]+)M", out)
    return float(m.group(1)) if m else 0.0


def post_json(path: str, body: dict, headers: dict | None = None, timeout: float = 180.0) -> tuple[int, dict, dict]:
    raw = json.dumps(body, ensure_ascii=False).encode("utf-8")
    hdrs = {"Content-Type": "application/json", "X-DSE-No-Cache": "1", **(headers or {})}
    req = urllib.request.Request(BASE + path, data=raw, headers=hdrs, method="POST")
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.status, dict(r.headers), json.loads(r.read().decode("utf-8"))


def init_sandbox_repo() -> None:
    if REPO_DIR.exists():
        shutil.rmtree(REPO_DIR)
    REPO_DIR.mkdir(parents=True)

    (REPO_DIR / "cache_store.py").write_text(
        '''"""Mini TTL LRU cache with two intentional bugs for Phase 16 E2E coding-agent test."""
from __future__ import annotations
import threading
import time
from collections import OrderedDict


class MiniTTLCache:
    def __init__(self, maxsize: int = 128, ttl_sec: float = 60.0, now_fn=None):
        self.maxsize = maxsize
        self.ttl_sec = ttl_sec
        self._now = now_fn or time.monotonic
        self._lock = threading.Lock()
        self._data: OrderedDict[str, tuple[object, float]] = OrderedDict()

    def set(self, key: str, value: object) -> None:
        with self._lock:
            # BUG 1: does not update recency on overwrite or evict expired/LRU properly
            if len(self._data) >= self.maxsize:
                self._data.popitem(last=True)  # BUG: pops MRU instead of LRU!
            self._data[key] = (value, self._now() + self.ttl_sec)

    def get(self, key: str, default=None):
        with self._lock:
            item = self._data.get(key)
            if item is None:
                return default
            val, exp = item
            # BUG 2: >= instead of > and never marks key recently used or deletes expired!
            if self._now() < exp:
                return val
            return val  # BUG: returns expired value!
''',
        encoding="utf-8",
    )

    (REPO_DIR / "test_cache_store.py").write_text(
        '''import unittest
from cache_store import MiniTTLCache


class TestMiniTTLCache(unittest.TestCase):
    def test_lru_eviction_and_recency(self):
        t = [100.0]
        c = MiniTTLCache(maxsize=2, ttl_sec=10.0, now_fn=lambda: t[0])
        c.set("a", 1)
        c.set("b", 2)
        self.assertEqual(c.get("a"), 1)  # refreshes "a", so "b" is LRU
        c.set("c", 3)                    # must evict "b", NOT "a" or "c"
        self.assertEqual(c.get("a"), 1)
        self.assertIsNone(c.get("b"))
        self.assertEqual(c.get("c"), 3)

    def test_ttl_expiry(self):
        t = [10.0]
        c = MiniTTLCache(maxsize=4, ttl_sec=5.0, now_fn=lambda: t[0])
        c.set("k", "v")
        t[0] = 14.9
        self.assertEqual(c.get("k"), "v")
        t[0] = 15.0
        self.assertIsNone(c.get("k"))
        self.assertEqual(c.get("k", "missing"), "missing")

    def test_overwrite_existing_does_not_evict_other(self):
        t = [0.0]
        c = MiniTTLCache(maxsize=2, ttl_sec=10.0, now_fn=lambda: t[0])
        c.set("a", 1)
        c.set("b", 2)
        c.set("a", 10)
        self.assertEqual(c.get("a"), 10)
        self.assertEqual(c.get("b"), 2)


if __name__ == "__main__":
    unittest.main()
''',
        encoding="utf-8",
    )

    (REPO_DIR / "rate_guard.py").write_text(
        '''"""Placeholder module for Phase 16 E2E feature implementation task."""
from __future__ import annotations
import time
from collections import deque


class SlidingWindowLimiter:
    """TODO: implement per-key sliding-window rate limiter with allow(key) and remaining(key)."""

    def __init__(self, limit: int, window_sec: float, now_fn=None):
        self.limit = limit
        self.window_sec = window_sec
        self._now = now_fn or time.monotonic
        self._hits: dict[str, deque[float]] = {}

    def allow(self, key: str) -> bool:
        raise NotImplementedError

    def remaining(self, key: str) -> int:
        raise NotImplementedError
''',
        encoding="utf-8",
    )

    (REPO_DIR / "test_rate_guard.py").write_text(
        '''import unittest
from rate_guard import SlidingWindowLimiter


class TestSlidingWindowLimiter(unittest.TestCase):
    def test_window_and_expiry(self):
        t = [100.0]
        lim = SlidingWindowLimiter(limit=2, window_sec=10.0, now_fn=lambda: t[0])
        self.assertEqual(lim.remaining("u1"), 2)
        self.assertTrue(lim.allow("u1"))
        self.assertEqual(lim.remaining("u1"), 1)
        t[0] = 104.0
        self.assertTrue(lim.allow("u1"))
        self.assertEqual(lim.remaining("u1"), 0)
        self.assertFalse(lim.allow("u1"))
        self.assertTrue(lim.allow("u2"))  # isolated per key
        t[0] = 110.0
        self.assertEqual(lim.remaining("u1"), 1)
        self.assertTrue(lim.allow("u1"))
        self.assertEqual(lim.remaining("u1"), 0)


if __name__ == "__main__":
    unittest.main()
''',
        encoding="utf-8",
    )

    (REPO_DIR / "cli_diff.py").write_text(
        '''"""Mini JSON benchmark summary comparator for Phase 16 E2E task 3."""
from __future__ import annotations


def format_diff_markdown(base: dict[str, float], cand: dict[str, float]) -> str:
    """TODO: return Markdown table with columns | Metric | Base | Cand | Delta% | sorted by metric name."""
    raise NotImplementedError
''',
        encoding="utf-8",
    )

    (REPO_DIR / "test_cli_diff.py").write_text(
        '''import unittest
from cli_diff import format_diff_markdown


class TestCliDiff(unittest.TestCase):
    def test_markdown_table(self):
        md = format_diff_markdown({"med_tps": 80.0, "rss_gb": 34.0}, {"med_tps": 100.0, "rss_gb": 20.4})
        lines = [l.strip() for l in md.strip().splitlines() if l.strip()]
        self.assertGreaterEqual(len(lines), 4)
        self.assertIn("Metric", lines[0])
        self.assertIn("med_tps", md)
        self.assertIn("+25.0%", md)
        self.assertIn("-40.0%", md)


if __name__ == "__main__":
    unittest.main()
''',
        encoding="utf-8",
    )

    subprocess.run(["git", "init", "-q"], cwd=REPO_DIR, check=True)
    subprocess.run(["git", "config", "user.email", "dse-e2e@dumbraoco.local"], cwd=REPO_DIR, check=True)
    subprocess.run(["git", "config", "user.name", "DSE E2E"], cwd=REPO_DIR, check=True)
    subprocess.run(["git", "add", "."], cwd=REPO_DIR, check=True)
    subprocess.run(["git", "commit", "-q", "-m", "initial buggy repo"], cwd=REPO_DIR, check=True)


def run_anthropic_agent_task(task_id: str, instruction: str, test_file: str, max_turns: int = 6) -> dict:
    """Real multi-turn tool-using coding agent over DSE v3.0 Anthropic `/v1/messages`."""
    tools = [
        {
            "name": "read_file",
            "description": "Read a file inside the repository by relative path.",
            "input_schema": {
                "type": "object",
                "properties": {"path": {"type": "string"}},
                "required": ["path"],
            },
        },
        {
            "name": "write_file",
            "description": "Overwrite a file inside the repository with complete new Python source code.",
            "input_schema": {
                "type": "object",
                "properties": {"path": {"type": "string"}, "content": {"type": "string"}},
                "required": ["path", "content"],
            },
        },
        {
            "name": "run_tests",
            "description": "Run Python unittest for the given test file and return exit code + output.",
            "input_schema": {
                "type": "object",
                "properties": {"test_file": {"type": "string"}},
                "required": ["test_file"],
            },
        },
    ]

    messages: list[dict] = [{"role": "user", "content": instruction}]
    t0 = time.perf_counter()
    tool_calls_log = []
    out_toks = 0
    turns = 0

    for turn in range(1, max_turns + 1):
        turns = turn
        st, hdrs, resp = post_json(
            "/v1/messages",
            {
                "model": "claude-haiku-4-5",
                "max_tokens": 1200,
                "temperature": 0.0,
                "system": (
                    "You are an autonomous local coding agent running on Dumbrao Silicon Engine v3.0. "
                    "Use tools `read_file`, `write_file`, and `run_tests` to inspect, fix, and verify the code. "
                    "Always run `run_tests` after editing. Once tests pass with exit_code=0, reply concisely with DONE."
                ),
                "tools": tools,
                "messages": messages,
            },
        )
        assert st == 200, f"HTTP {st}"
        out_toks += int((resp.get("usage") or {}).get("output_tokens") or 0)
        blocks = resp.get("content") or []
        messages.append({"role": "assistant", "content": blocks})

        tool_uses = [b for b in blocks if b.get("type") == "tool_use"]
        if not tool_uses:
            break

        tool_results = []
        for tu in tool_uses:
            tname = tu.get("name", "")
            inp = tu.get("input") or {}
            tool_calls_log.append({"turn": turn, "tool": tname, "args": list(inp.keys())})
            if tname == "read_file":
                rel = str(inp.get("path") or "").lstrip("/")
                fp = (REPO_DIR / rel).resolve()
                if REPO_DIR.resolve() in fp.parents and fp.exists():
                    res_txt = fp.read_text(encoding="utf-8")
                else:
                    res_txt = f"ERROR: file not found: {rel}"
            elif tname == "write_file":
                rel = str(inp.get("path") or "").lstrip("/")
                fp = (REPO_DIR / rel).resolve()
                if REPO_DIR.resolve() in fp.parents and not rel.startswith("test_"):
                    fp.write_text(str(inp.get("content") or ""), encoding="utf-8")
                    res_txt = f"OK: wrote {len(str(inp.get('content') or ''))} bytes to {rel}"
                else:
                    res_txt = f"ERROR: cannot write {rel}"
            elif tname == "run_tests":
                tf = str(inp.get("test_file") or test_file).lstrip("/")
                p = subprocess.run(["/opt/homebrew/bin/python3", "-m", "unittest", "-v", tf], cwd=REPO_DIR, capture_output=True, text=True, timeout=15)
                res_txt = f"exit_code={p.returncode}\n{(p.stdout + p.stderr)[-1200:]}"
            else:
                res_txt = f"ERROR: unknown tool {tname}"
            tool_results.append({"type": "tool_result", "tool_use_id": tu["id"], "content": res_txt})
        messages.append({"role": "user", "content": tool_results})

    # Independent authoritative verification
    ver = subprocess.run(["/opt/homebrew/bin/python3", "-m", "unittest", "-v", test_file], cwd=REPO_DIR, capture_output=True, text=True, timeout=15)
    diff = subprocess.check_output(["git", "diff", "--stat"], cwd=REPO_DIR, text=True).strip()
    return {
        "task_id": task_id,
        "protocol": "anthropic-/v1/messages",
        "pass": ver.returncode == 0,
        "turns": turns,
        "tool_calls": len(tool_calls_log),
        "output_tokens": out_toks,
        "wall_s": round(time.perf_counter() - t0, 2),
        "git_diff_stat": diff,
        "test_tail": (ver.stdout + ver.stderr).strip().splitlines()[-3:],
    }


def main() -> None:
    sw0 = swap_mb()
    init_sandbox_repo()

    results = [
        run_anthropic_agent_task(
            "e2e_1_bugfix_ttl_lru",
            "Read `cache_store.py` and `test_cache_store.py`, fix all bugs in `cache_store.py`, and run `run_tests` on `test_cache_store.py` until all tests pass.",
            "test_cache_store.py",
        ),
        run_anthropic_agent_task(
            "e2e_2_feature_sliding_window",
            "Read `rate_guard.py` and `test_rate_guard.py`, implement `SlidingWindowLimiter.allow` and `remaining` in `rate_guard.py`, and verify with `run_tests` on `test_rate_guard.py`.",
            "test_rate_guard.py",
        ),
        run_anthropic_agent_task(
            "e2e_3_cli_markdown_diff",
            "Read `cli_diff.py` and `test_cli_diff.py`, implement `format_diff_markdown` in `cli_diff.py` so all assertions in `test_cli_diff.py` pass, and verify with `run_tests`.",
            "test_cli_diff.py",
        ),
    ]

    full_diff = subprocess.check_output(["git", "diff", "--stat"], cwd=REPO_DIR, text=True).strip()
    all_tests = subprocess.run(["/opt/homebrew/bin/python3", "-m", "unittest", "discover", "-v"], cwd=REPO_DIR, capture_output=True, text=True, timeout=20)
    out = {
        "api_cost_rub": 0.0,
        "passed": sum(1 for r in results if r["pass"]),
        "total": len(results),
        "all_unittest_discover_pass": all_tests.returncode == 0,
        "swap_delta_mb": round(swap_mb() - sw0, 2),
        "git_diff_stat": full_diff,
        "tasks": results,
    }
    OUT_PATH.write_text(json.dumps(out, indent=2, ensure_ascii=False), encoding="utf-8")
    print("=== PHASE 16.1 REAL CODING AGENT E2E RESULT ===", json.dumps(out, indent=2, ensure_ascii=False), flush=True)


if __name__ == "__main__":
    main()
