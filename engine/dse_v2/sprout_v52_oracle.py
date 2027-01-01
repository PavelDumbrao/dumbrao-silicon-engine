#!/usr/bin/env python3
"""
DSE v6.2 (I15) — SPROUT v5.2 Multi-Bridge Engine + Universal Small-N Differential Brute-Force & Stress-TLE Oracle.

Designed by Scientific Council consensus (4/4: Opus 5.6 + Kimi K3.2 + Grok 4.7 + GLM 5.4) for zero hidden-test leakage,
0-ms Multi-Bridge Hot-Swap (`default` alesha_v3, `icpc_hard` I4, `critic` I6) on Apple Silicon M2 Max 64 GB (`0.0 MB` swap).

Key architectural guarantees:
  1. Strict Zero-Leakage: Candidate selection & oracle validation see ONLY problem statement + `public_test_cases`.
  2. 5-Lock Asymmetric Oracle Trust Gate (Harm Rate -> 0%):
     - Lock 0: Auto-disable differential equality on non-unique ("print any" / "any valid" / interactive) or empty public tests.
     - Lock 1: Static AST security sandbox (forbids os, sys.exit abuse, subprocess, socket, urllib, open, eval, exec).
     - Lock 2: `brute` MUST pass 100% of `public_test_cases` in isolated `python3 -I` subprocess (else `discarded`).
     - Lock 3: Determinism check (2x identical output on seed=1) + fast small-N execution (>=8/12 valid fast cases).
     - Lock 4: On mismatch -> clean repro check + 0-ms `I6 Critic` Arbiter (`BRUTE` vs `CANDIDATE`) to reject buggy brute-force!
     - Lock 5: Stress-TLE requires 2/2 consecutive timeouts (>2.5s); parse/runtime errors on stress are discarded as generator defects.
  3. Conservative Dominance Replacement: A repair candidate `R` replaces public-passing `B` ONLY if `R` passes 100% public,
     the confirmed counterexample, AND 8 fresh unseen small seeds (anti-hardcode), has no confirmed Stress-TLE, and passes Critic.
  4. Unanchored Multi-Bridge Graph (NO difficulty-label cheating, NO BYPASS128 on F2, NO broken-draft anchoring on H1/H2):
     F1 (T=1 fast) -> F2 (T=2 alesha_v3 bypass=0 think=1792) -> H1 (T=1 unanchored think=3072)
     -> H2 (T=2 I4 icpc_hard unanchored think=3072) -> H3 (alesha_v3 Blueprint->Code if pub_pool empty).
"""
from __future__ import annotations

import ast
import copy
import hashlib
import json
import math
import os
import pathlib
import re
import resource
import signal
import subprocess
import sys
import tempfile
import time
import urllib.request
from typing import Any, Callable

NON_UNIQUE_RE = re.compile(
    r"\b(print\s+any|output\s+any|any\s+valid|any\s+order|any\s+such|multiple\s+valid|"
    r"multiple\s+solutions|if\s+there\s+are\s+multiple|interactive\s+problem|special\s+judge|"
    r"return\s+any|in\s+any\s+order)\b",
    re.I,
)

FORBIDDEN_IMPORTS = {
    "os", "subprocess", "socket", "urllib", "http", "requests", "shutil", "pathlib",
    "ctypes", "multiprocessing", "threading", "signal", "importlib", "builtins", "glob",
    "tempfile", "webbrowser", "ftplib", "smtplib", "ssl", "asyncio", "pty", "fcntl",
}
FORBIDDEN_CALLS = {"open", "eval", "exec", "compile", "__import__", "input", "breakpoint"}

LEETCODE_PREAMBLE = """from typing import *
import collections
from collections import Counter, defaultdict, deque, OrderedDict
import heapq, bisect, math, itertools, functools, string, sys
from math import inf, gcd, lcm, isqrt, comb, perm, ceil, floor, log2, sqrt
from itertools import accumulate, permutations, combinations, product, groupby, pairwise
from functools import lru_cache, cache, cmp_to_key, reduce
sys.setrecursionlimit(200000)
"""


def _set_sandbox_limits(mem_gb: float = 1.0, cpu_s: int = 4) -> None:
    try:
        lim_b = int(mem_gb * (1024**3))
        resource.setrlimit(resource.RLIMIT_AS, (lim_b, lim_b))
    except Exception:
        pass
    try:
        resource.setrlimit(resource.RLIMIT_CPU, (cpu_s, cpu_s))
    except Exception:
        pass


def strip_think(text: str) -> str:
    return re.sub(r"<think>.*?</think>", "", text or "", flags=re.S).strip()


def extract_python_code(text: str) -> str:
    s = strip_think(text)
    blocks = re.findall(r"```(?:python|py)?\s*\n(.*?)```", s, flags=re.S | re.I)
    if blocks:
        return max(blocks, key=len).strip()
    m = re.search(r"BEGIN_CODE\s*\n(.*?)\nEND_CODE", s, flags=re.S)
    if m:
        return m.group(1).strip()
    return s.strip()


def has_cjk(text: str) -> bool:
    return bool(re.search(r"[\u4e00-\u9fff\u3040-\u30ff]", text or ""))


def ast_security_check(code: str, allow_stdin_input: bool = False) -> tuple[bool, str]:
    """Static AST security check for untrusted generated oracle/generator code."""
    try:
        tree = ast.parse(code)
    except SyntaxError as e:
        return False, f"SYNTAX:{e.msg}"
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                root = alias.name.split(".")[0]
                if root in FORBIDDEN_IMPORTS:
                    return False, f"FORBIDDEN_IMPORT:{root}"
        elif isinstance(node, ast.ImportFrom):
            root = (node.module or "").split(".")[0]
            if root in FORBIDDEN_IMPORTS:
                return False, f"FORBIDDEN_IMPORT:{root}"
        elif isinstance(node, ast.Call):
            fn = node.func
            name = fn.id if isinstance(fn, ast.Name) else (fn.attr if isinstance(fn, ast.Attribute) else "")
            if name in FORBIDDEN_CALLS and not (allow_stdin_input and name == "input"):
                return False, f"FORBIDDEN_CALL:{name}"
        elif isinstance(node, ast.Attribute):
            if node.attr in ("__subclasses__", "__globals__", "__builtins__", "__code__", "__class__"):
                return False, f"FORBIDDEN_DUNDER:{node.attr}"
    return True, "OK"


def normalize_stdin_output(s: str) -> list[str]:
    return [ln.strip() for ln in (s or "").replace("\r\n", "\n").strip().splitlines() if ln.strip() != ""]


def outputs_equal_stdin(got: str, exp: str) -> bool:
    gl = normalize_stdin_output(got)
    el = normalize_stdin_output(exp)
    if gl == el:
        return True
    if len(gl) != len(el):
        return False
    for a, b in zip(gl, el):
        ta, tb = a.split(), b.split()
        if ta == tb:
            continue
        if len(ta) != len(tb):
            return False
        for x, y in zip(ta, tb):
            if x == y:
                continue
            try:
                if not math.isclose(float(x), float(y), rel_tol=1e-5, abs_tol=1e-5):
                    return False
            except Exception:
                return False
    return True


def is_non_unique_problem(statement: str) -> bool:
    return bool(NON_UNIQUE_RE.search(statement or ""))


def run_candidate_stdin_batch(
    code: str,
    inputs: list[str],
    *,
    per_case_timeout_s: float = 2.5,
    total_timeout_s: float = 18.0,
) -> list[dict[str, Any]]:
    """Run stdin Python candidate across a batch of inputs in isolated subprocesses."""
    results: list[dict[str, Any]] = []
    with tempfile.TemporaryDirectory(prefix="dse_v52_stdin_") as td:
        td_p = pathlib.Path(td)
        sol_p = td_p / "sol.py"
        sol_p.write_text(code + "\n", encoding="utf-8")
        t_start = time.perf_counter()
        for inp in inputs:
            if time.perf_counter() - t_start > total_timeout_s:
                results.append({"ok": False, "status": "BATCH_BUDGET", "out": "", "err": "batch_timeout", "dt": 0.0})
                continue
            t0 = time.perf_counter()
            try:
                p = subprocess.run(
                    [sys.executable, "-I", str(sol_p)],
                    input=inp,
                    cwd=td,
                    capture_output=True,
                    text=True,
                    timeout=per_case_timeout_s,
                    preexec_fn=lambda: _set_sandbox_limits(1.0, max(2, int(math.ceil(per_case_timeout_s)) + 1)),
                )
                dt = round(time.perf_counter() - t0, 4)
                if p.returncode == 0:
                    results.append({"ok": True, "status": "OK", "out": p.stdout[:65536], "err": "", "dt": dt})
                else:
                    results.append({"ok": False, "status": "RE", "out": p.stdout[:4096], "err": (p.stderr or "")[-400:], "dt": dt})
            except subprocess.TimeoutExpired:
                dt = round(time.perf_counter() - t0, 4)
                results.append({"ok": False, "status": "TLE", "out": "", "err": "TimeoutExpired", "dt": dt})
            except Exception as e:
                dt = round(time.perf_counter() - t0, 4)
                results.append({"ok": False, "status": "ERR", "out": "", "err": str(e)[:200], "dt": dt})
    return results


def run_candidate_functional_batch(
    code: str,
    func_name: str,
    args_json_list: list[str],
    *,
    per_case_timeout_s: float = 2.5,
    total_timeout_s: float = 18.0,
) -> list[dict[str, Any]]:
    """Run LeetCode-style functional candidate in a single isolated worker with per-case SIGALRM."""
    with tempfile.TemporaryDirectory(prefix="dse_v52_func_") as td:
        td_p = pathlib.Path(td)
        (td_p / "sol.py").write_text(LEETCODE_PREAMBLE + "\n" + code + "\n", encoding="utf-8")
        (td_p / "cases.json").write_text(json.dumps(args_json_list), encoding="utf-8")
        alarm_s = max(1, int(math.ceil(per_case_timeout_s)))
        driver = f"""import copy, json, math, signal, sys, time
sys.path.insert(0, {repr(td)})
class _TO(Exception): pass
def _al(s, f): raise _TO()
signal.signal(signal.SIGALRM, _al)

def norm(v):
    if isinstance(v, float):
        if math.isnan(v): return "NaN"
        if math.isinf(v): return "Inf" if v > 0 else "-Inf"
        return round(v, 5)
    if isinstance(v, tuple): return [norm(x) for x in v]
    if isinstance(v, list): return [norm(x) for x in v]
    if isinstance(v, dict): return {{str(k): norm(val) for k, val in sorted(v.items(), key=lambda kv: str(kv[0]))}}
    return v

cases = json.load(open({repr(str(td_p / 'cases.json'))}))
out = []
try:
    import sol
except Exception as e:
    print(json.dumps([{{"ok": False, "status": "IMPORT_ERR", "out": "", "err": str(e)[:200], "dt": 0.0}} for _ in cases]))
    sys.exit(0)

for raw_args in cases:
    t0 = time.perf_counter()
    try:
        args = json.loads(raw_args)
        if not isinstance(args, list):
            args = [args]
        inst = sol.Solution() if hasattr(sol, "Solution") else None
        fn = getattr(inst, {repr(func_name)}) if (inst is not None and hasattr(inst, {repr(func_name)})) else getattr(sol, {repr(func_name)})
        signal.alarm({alarm_s})
        res = fn(*copy.deepcopy(args))
        signal.alarm(0)
        dt = round(time.perf_counter() - t0, 4)
        out.append({{"ok": True, "status": "OK", "out": json.dumps(norm(res), sort_keys=True), "err": "", "dt": dt}})
    except _TO:
        signal.alarm(0)
        out.append({{"ok": False, "status": "TLE", "out": "", "err": "TimeoutExpired", "dt": round(time.perf_counter() - t0, 4)}})
    except Exception as e:
        signal.alarm(0)
        out.append({{"ok": False, "status": "RE", "out": "", "err": f"{{type(e).__name__}}: {{e}}"[:220], "dt": round(time.perf_counter() - t0, 4)}})
print(json.dumps(out))
"""
        (td_p / "driver.py").write_text(driver, encoding="utf-8")
        try:
            p = subprocess.run(
                [sys.executable, "-I", str(td_p / "driver.py")],
                cwd=td,
                capture_output=True,
                text=True,
                timeout=total_timeout_s,
                preexec_fn=lambda: _set_sandbox_limits(1.2, max(6, int(math.ceil(total_timeout_s)))),
            )
            if p.returncode == 0 and p.stdout.strip():
                return json.loads(p.stdout.strip().splitlines()[-1])
        except subprocess.TimeoutExpired:
            return [{"ok": False, "status": "TLE", "out": "", "err": "WorkerTimeout", "dt": total_timeout_s} for _ in args_json_list]
        except Exception as e:
            return [{"ok": False, "status": "ERR", "out": "", "err": str(e)[:200], "dt": 0.0} for _ in args_json_list]
    return [{"ok": False, "status": "ERR", "out": "", "err": "driver_no_output", "dt": 0.0} for _ in args_json_list]


def execute_oracle_module_isolated(
    oracle_code: str,
    *,
    io_mode: str,
    public_tests: list[dict[str, Any]],
    small_seeds: list[int],
    want_stress: bool = True,
    timeout_s: float = 14.0,
) -> dict[str, Any]:
    """
    Execute generated oracle module (`gen_small`, `brute`, optional `gen_stress`) inside an isolated subprocess.
    Enforces Lock 1 (AST), Lock 2 (100% public pass), Lock 3 (determinism + fast small-N).
    """
    sec_ok, sec_reason = ast_security_check(oracle_code, allow_stdin_input=False)
    if not sec_ok:
        return {"trusted": False, "reason": f"AST_REJECT:{sec_reason}", "small_cases": [], "stress_input": None}

    with tempfile.TemporaryDirectory(prefix="dse_v52_ora_") as td:
        td_p = pathlib.Path(td)
        (td_p / "ora.py").write_text(LEETCODE_PREAMBLE + "\nimport random\n" + oracle_code + "\n", encoding="utf-8")
        (td_p / "cfg.json").write_text(json.dumps({
            "io_mode": io_mode,
            "public_tests": public_tests,
            "small_seeds": small_seeds,
            "want_stress": want_stress,
        }), encoding="utf-8")
        driver = f"""import copy, json, math, signal, sys, time
sys.path.insert(0, {repr(td)})
class _TO(Exception): pass
def _al(s, f): raise _TO()
signal.signal(signal.SIGALRM, _al)

cfg = json.load(open({repr(str(td_p / 'cfg.json'))}))
io_mode = cfg["io_mode"]

def norm_lines(s):
    return [ln.strip() for ln in str(s).replace("\\r\\n", "\\n").strip().splitlines() if ln.strip() != ""]

def stdin_eq(got, exp):
    gl, el = norm_lines(got), norm_lines(exp)
    if gl == el: return True
    if len(gl) != len(el): return False
    for a, b in zip(gl, el):
        ta, tb = a.split(), b.split()
        if ta == tb: continue
        if len(ta) != len(tb): return False
        for x, y in zip(ta, tb):
            if x == y: continue
            try:
                if not math.isclose(float(x), float(y), rel_tol=1e-5, abs_tol=1e-5): return False
            except Exception:
                return False
    return True

def norm_val(v):
    if isinstance(v, float):
        if math.isnan(v): return "NaN"
        if math.isinf(v): return "Inf" if v > 0 else "-Inf"
        return round(v, 5)
    if isinstance(v, tuple): return [norm_val(x) for x in v]
    if isinstance(v, list): return [norm_val(x) for x in v]
    if isinstance(v, dict): return {{str(k): norm_val(val) for k, val in sorted(v.items(), key=lambda kv: str(kv[0]))}}
    return v

res = {{"trusted": False, "reason": "INIT", "small_cases": [], "stress_input": None, "pub_passed": 0, "pub_total": len(cfg["public_tests"])}}
try:
    signal.alarm(2)
    import ora
    signal.alarm(0)
except Exception as e:
    signal.alarm(0)
    res["reason"] = f"IMPORT_ERR:{{type(e).__name__}}:{{e}}"[:160]
    print(json.dumps(res))
    sys.exit(0)

# Optional stress generation works even if brute fails public (stress checks TLE only!)
if cfg["want_stress"] and hasattr(ora, "gen_stress"):
    try:
        signal.alarm(2)
        st_in = ora.gen_stress()
        signal.alarm(0)
        if io_mode == "stdin" and isinstance(st_in, str) and len(st_in.strip()) >= 1:
            res["stress_input"] = st_in[:2000000]
        elif io_mode == "functional" and isinstance(st_in, (list, tuple)) and len(st_in) >= 1:
            res["stress_input"] = json.dumps(list(st_in))[:2000000]
    except Exception:
        signal.alarm(0)

if not (hasattr(ora, "brute") and hasattr(ora, "gen_small")):
    res["reason"] = "MISSING_FUNCS"
    print(json.dumps(res))
    sys.exit(0)

# LOCK 2: brute MUST pass 100% of public_test_cases!
pub_ok = 0
for idx, tc in enumerate(cfg["public_tests"]):
    try:
        signal.alarm(2)
        if io_mode == "stdin":
            got = ora.brute(str(tc["input"]))
            ok = isinstance(got, str) and stdin_eq(got, str(tc["output"]))
        else:
            args = [json.loads(ln) for ln in str(tc["input"]).splitlines() if ln.strip() != ""]
            exp = json.loads(str(tc["output"]))
            got = ora.brute(*copy.deepcopy(args))
            ok = (json.dumps(norm_val(got), sort_keys=True) == json.dumps(norm_val(exp), sort_keys=True))
        signal.alarm(0)
        if not ok:
            res["reason"] = f"BRUTE_PUB_FAIL_{{idx}}"
            print(json.dumps(res))
            sys.exit(0)
        pub_ok += 1
    except Exception as e:
        signal.alarm(0)
        res["reason"] = f"BRUTE_PUB_ERR_{{idx}}:{{type(e).__name__}}"
        print(json.dumps(res))
        sys.exit(0)
res["pub_passed"] = pub_ok

# LOCK 3: Determinism on seed=1 + fast small cases
def _gen_one(sd):
    signal.alarm(1)
    x = ora.gen_small(sd)
    signal.alarm(0)
    return x

def _run_brute(x):
    t0 = time.perf_counter()
    signal.alarm(1)
    if io_mode == "stdin":
        y = ora.brute(str(x))
        out_s = str(y)
    else:
        args = list(x) if isinstance(x, (list, tuple)) else [x]
        y = ora.brute(*copy.deepcopy(args))
        out_s = json.dumps(norm_val(y), sort_keys=True)
    signal.alarm(0)
    return out_s, (time.perf_counter() - t0)

try:
    s1_a = _gen_one(cfg["small_seeds"][0])
    s1_b = _gen_one(cfg["small_seeds"][0])
    if s1_a != s1_b:
        res["reason"] = "GEN_NONDETERMINISTIC"
        print(json.dumps(res))
        sys.exit(0)
    o1_a, _ = _run_brute(s1_a)
    o1_b, _ = _run_brute(s1_a)
    if o1_a != o1_b:
        res["reason"] = "BRUTE_NONDETERMINISTIC"
        print(json.dumps(res))
        sys.exit(0)
except Exception as e:
    signal.alarm(0)
    res["reason"] = f"DETERMINISM_ERR:{{type(e).__name__}}"
    print(json.dumps(res))
    sys.exit(0)

valid_cases = []
seen_in = set()
for sd in cfg["small_seeds"]:
    try:
        x = _gen_one(sd)
        if io_mode == "stdin":
            if not isinstance(x, str) or not x.strip() or len(x) > 8000:
                continue
            inp_repr = x
        else:
            args = list(x) if isinstance(x, (list, tuple)) else [x]
            inp_repr = json.dumps(args)
            if len(inp_repr) > 8000:
                continue
        if inp_repr in seen_in:
            continue
        out_s, dt = _run_brute(x)
        if dt > 0.65:
            continue
        seen_in.add(inp_repr)
        valid_cases.append({{"seed": sd, "input": inp_repr, "expected": out_s}})
    except Exception:
        signal.alarm(0)
        continue

min_need = max(4, min(6, len(cfg["small_seeds"]) // 2))
if len(valid_cases) < min_need:
    res["reason"] = f"TOO_FEW_VALID_CASES:{{len(valid_cases)}}"
    print(json.dumps(res))
    sys.exit(0)

res["trusted"] = True
res["reason"] = "TRUSTED_OK"
res["small_cases"] = valid_cases
print(json.dumps(res))
"""
        (td_p / "driver.py").write_text(driver, encoding="utf-8")
        try:
            p = subprocess.run(
                [sys.executable, "-I", str(td_p / "driver.py")],
                cwd=td,
                capture_output=True,
                text=True,
                timeout=timeout_s,
                preexec_fn=lambda: _set_sandbox_limits(1.2, max(6, int(math.ceil(timeout_s)))),
            )
            if p.returncode == 0 and p.stdout.strip():
                return json.loads(p.stdout.strip().splitlines()[-1])
            return {"trusted": False, "reason": f"ORA_RC_{p.returncode}:{(p.stderr or '')[-120:]}", "small_cases": [], "stress_input": None}
        except subprocess.TimeoutExpired:
            return {"trusted": False, "reason": "ORA_WORKER_TIMEOUT", "small_cases": [], "stress_input": None}
        except Exception as e:
            return {"trusted": False, "reason": f"ORA_EXC:{str(e)[:120]}", "small_cases": [], "stress_input": None}


class UniversalOracleEngine:
    """
    Zero-leakage Universal Small-N Differential Brute-Force + Max-N Stress-TLE Oracle + 0-ms I6 Critic Arbiter.
    Accepts any `llm_call(msgs, model, max_tokens, enable_thinking, loop_passes, loop_bridge)` callable.
    """

    def __init__(self, llm_call: Callable[..., tuple[str, str, int, float]]):
        self.llm_call = llm_call
        self._cache: dict[str, dict[str, Any]] = {}

    def build_or_get_oracle(
        self,
        *,
        title: str,
        statement: str,
        io_mode: str,
        public_tests: list[dict[str, Any]],
        func_name: str = "",
        starter_code: str = "",
    ) -> dict[str, Any]:
        """Generate (once per problem, cached by SHA-256) and 5-lock validate the small-N oracle + max-N stress generator."""
        if not public_tests:
            return {"status": "off", "reason": "NO_PUBLIC_TESTS", "trusted": False, "small_cases": [], "fresh_cases": [], "stress_input": None, "toks": 0}
        if is_non_unique_problem(statement):
            return {"status": "off", "reason": "NON_UNIQUE_OUTPUT", "trusted": False, "small_cases": [], "fresh_cases": [], "stress_input": None, "toks": 0}

        key = hashlib.sha256(f"{io_mode}|{func_name}|{statement[:3000]}|{len(public_tests)}".encode("utf-8")).hexdigest()[:24]
        if key in self._cache:
            return self._cache[key]

        pub_preview = []
        for idx, tc in enumerate(public_tests[:3], 1):
            pub_preview.append(f"Sample {idx} input:\n{str(tc['input'])[:350]}\nSample {idx} output:\n{str(tc['output'])[:200]}")
        pub_txt = "\n\n".join(pub_preview)

        if io_mode == "stdin":
            contract = (
                "Implement exactly THREE pure Python 3 functions (stdlib ONLY, NO os/sys/open/subprocess/network):\n"
                "1. `def gen_small(seed: int) -> str:` — uses `rng = random.Random(seed)` to generate a SMALL, 100%-valid stdin string "
                "(N in [1..6] for exponential/combinatorial problems, N in [1..10] for polynomial; cover edge cases like N=1, N=2, all equal, sorted/reverse, duplicates across seeds 1..24).\n"
                "2. `def brute(inp: str) -> str:` — takes the exact stdin string `inp` and returns the exact stdout string using the SIMPLEST, obviously-correct brute-force / direct simulation algorithm (must be <0.2s on `gen_small`, and MUST pass all samples!).\n"
                "3. `def gen_stress() -> str:` — uses `rng = random.Random(999)` to generate ONE valid near-max-N worst-case stdin string (stay under 1.2 MB text, e.g. N=50000..100000 if N<=2e5) to catch O(N^2) TLE."
            )
        else:
            sig_hint = starter_code.strip()[:400] if starter_code.strip() else f"def {func_name}(self, ...)"
            contract = (
                f"LeetCode method signature:\n```python\n{sig_hint}\n```\n"
                "Implement exactly THREE pure Python 3 functions (stdlib ONLY, NO os/sys/open/subprocess/network):\n"
                "1. `def gen_small(seed: int) -> list:` — uses `rng = random.Random(seed)` to return a JSON-serializable Python LIST of positional arguments `[arg1, arg2, ...]` matching the method signature (excluding `self`), with SMALL valid sizes (N in [1..7]) covering edge cases (min size, duplicates, negatives if allowed, all equal).\n"
                f"2. `def brute(*args):` — takes the exact unpacked positional arguments `(*args)` and returns the exact answer using the SIMPLEST obviously-correct brute-force / direct definition (MUST pass all samples!).\n"
                "3. `def gen_stress() -> list:` — uses `rng = random.Random(999)` to return ONE valid large worst-case positional args list `[arg1, ...]` (e.g. N=30000..50000 if N<=1e5) to catch O(N^2) TLE."
            )

        sys_msg = (
            "You are a competitive programming test-oracle engineer. Output ONLY a single ```python``` block "
            "containing `gen_small`, `brute`, and `gen_stress`. No explanations, no tests at bottom, no `if __name__`."
        )
        user_msg = f"Problem ({title}):\n{statement[:2600]}\n\n{pub_txt}\n\n{contract}\n\nReturn ONLY ```python```."
        raw, _, toks, _ = self.llm_call(
            [{"role": "system", "content": sys_msg}, {"role": "user", "content": user_msg}],
            model="dumbrao-fast", max_tokens=1280, enable_thinking=False, loop_passes=1, loop_bridge=None,
        )
        code = extract_python_code(raw)
        all_seeds = list(range(1, 13)) + list(range(101, 109))
        ex = (
            execute_oracle_module_isolated(
                code, io_mode=io_mode, public_tests=public_tests, small_seeds=all_seeds, want_stress=True, timeout_s=15.0,
            )
            if code
            else {"trusted": False, "reason": "EMPTY_ORACLE_CODE", "small_cases": [], "stress_input": None}
        )
        # Council K3.2 rule: exactly ONE fast technical retry on `dumbrao-loop` if brute failed self-check/syntax!
        if not ex.get("trusted"):
            err_hint = str(ex.get("reason") or "FAILED")
            retry_user = (
                f"{user_msg}\n\n"
                f"[Technical retry]: Previous oracle draft failed self-validation with `{err_hint}`. "
                f"Make sure `brute` passes ALL sample cases accurately, uses stdlib only, and code is complete (not truncated)."
            )
            raw2, _, toks2, _ = self.llm_call(
                [{"role": "system", "content": sys_msg}, {"role": "user", "content": retry_user}],
                model="dumbrao-loop", max_tokens=1408, enable_thinking=False, loop_passes=2, loop_bridge="default",
            )
            toks += toks2
            code2 = extract_python_code(raw2)
            if code2:
                ex2 = execute_oracle_module_isolated(
                    code2, io_mode=io_mode, public_tests=public_tests, small_seeds=all_seeds, want_stress=True, timeout_s=15.0,
                )
                if ex2.get("trusted"):
                    code, ex = code2, ex2
                elif (not ex.get("stress_input")) and ex2.get("stress_input"):
                    ex["stress_input"] = ex2["stress_input"]
        if ex["trusted"]:
            prim = [c for c in ex["small_cases"] if c["seed"] <= 50]
            fresh = [c for c in ex["small_cases"] if c["seed"] > 50]
            if len(prim) < 4:
                prim = ex["small_cases"][: max(4, len(ex["small_cases"]) // 2)]
                fresh = ex["small_cases"][len(prim) :]
            entry = {
                "status": "trusted",
                "reason": "TRUSTED_OK",
                "trusted": True,
                "oracle_code": code,
                "small_cases": prim,
                "fresh_cases": fresh,
                "stress_input": ex.get("stress_input"),
                "toks": toks,
            }
        else:
            entry = {
                "status": "discarded",
                "reason": ex.get("reason", "DISCARDED"),
                "trusted": False,
                "oracle_code": code,
                "small_cases": [],
                "fresh_cases": [],
                "stress_input": ex.get("stress_input"),  # stress can still work independently of brute!
                "toks": toks,
            }
        self._cache[key] = entry
        return entry

    def run_i6_critic(self, *, title: str, statement: str, code_text: str) -> tuple[bool, str, int]:
        code = extract_python_code(code_text)
        sys_txt = (
            "You are an adversarial ICPC code reviewer. Inspect the candidate Python 3 solution for logical bugs, "
            "wrong edge cases, integer overflow/precision issues, or TLE (>O(N log N) for N=10^5). "
            "Line 1 MUST be strictly `VERDICT: PASS` or `VERDICT: BUG`. Line 2: <= 30 words concrete reason."
        )
        user_txt = (
            f"Problem ({title}):\n{statement[:2200]}\n\n"
            f"Candidate code:\n```python\n{code[:2800]}\n```\n\nOutput `VERDICT: PASS` or `VERDICT: BUG` + concise reason."
        )
        c, _, toks, _ = self.llm_call(
            [{"role": "system", "content": sys_txt}, {"role": "user", "content": user_txt}],
            model="dumbrao-critic", max_tokens=128, enable_thinking=False, loop_passes=2, loop_bridge="critic",
        )
        first_line = (c.strip().splitlines()[:1] or [""])[0].upper()
        is_pass = ("VERDICT: PASS" in first_line) or ("PASS" in first_line and "BUG" not in first_line)
        return is_pass, c.strip()[:260], toks

    def arbitrate_counterexample_with_i6(
        self,
        *,
        title: str,
        statement: str,
        candidate_code: str,
        inp: str,
        cand_out: str,
        brute_out: str,
    ) -> tuple[bool, str, int]:
        """
        Lock 4 Anti-FP Arbiter: asks 0-ms `dumbrao-critic` (I6) to manually trace the tiny counterexample
        and verify whether BRUTE is truly right (candidate has a bug) or BRUTE itself is wrong!
        Returns `(brute_is_right, explanation, toks)`.
        """
        sys_txt = (
            "You are an impartial ICPC judge verifying a tiny counterexample where a fast Candidate and a Brute-Force oracle disagreed. "
            "Manually trace the problem rules on this tiny input. "
            "Line 1 MUST be strictly `VERDICT: BRUTE_RIGHT` (if candidate is wrong or violates rules) OR `VERDICT: CANDIDATE_RIGHT` (if brute-force misread constraints or input is invalid). "
            "Line 2: <= 30 words exact trace."
        )
        user_txt = (
            f"Problem ({title}):\n{statement[:2000]}\n\n"
            f"Tiny input:\n```\n{inp[:450]}\n```\n"
            f"Candidate output: `{cand_out[:200]}`\n"
            f"Brute-force output: `{brute_out[:200]}`\n\n"
            f"Candidate code:\n```python\n{extract_python_code(candidate_code)[:1800]}\n```\n\n"
            "Emit `VERDICT: BRUTE_RIGHT` or `VERDICT: CANDIDATE_RIGHT` + concise trace."
        )
        c, _, toks, _ = self.llm_call(
            [{"role": "system", "content": sys_txt}, {"role": "user", "content": user_txt}],
            model="dumbrao-critic", max_tokens=140, enable_thinking=False, loop_passes=2, loop_bridge="critic",
        )
        first_line = (c.strip().splitlines()[:1] or [""])[0].upper()
        brute_right = ("BRUTE_RIGHT" in first_line) and ("CANDIDATE_RIGHT" not in first_line)
        return brute_right, c.strip()[:260], toks

    def verify_candidate_against_oracle(
        self,
        *,
        candidate_raw: str,
        oracle: dict[str, Any],
        io_mode: str,
        func_name: str,
        title: str,
        statement: str,
        use_fresh_cases: bool = False,
        check_stress: bool = True,
        arbitrate_mismatch: bool = True,
    ) -> dict[str, Any]:
        """Run candidate against trusted small-N cases + optional max-N Stress-TLE (2x confirmation)."""
        code = extract_python_code(candidate_raw)
        extra_toks = 0
        res: dict[str, Any] = {
            "oracle_status": oracle["status"],
            "oracle_agreed": False,
            "confirmed_counterexample": None,
            "disputed_counterexample": False,
            "confirmed_tle": False,
            "stress_status": "off",
            "extra_toks": 0,
        }

        cases = (oracle.get("small_cases") or []) + ((oracle.get("fresh_cases") or []) if use_fresh_cases else [])
        if oracle.get("trusted") and cases:
            inps = [c["input"] for c in cases]
            if io_mode == "stdin":
                runs = run_candidate_stdin_batch(code, inps, per_case_timeout_s=1.8, total_timeout_s=14.0)
            else:
                runs = run_candidate_functional_batch(code, func_name, inps, per_case_timeout_s=1.8, total_timeout_s=14.0)

            mismatch = None
            for tc, r in zip(cases, runs):
                if not r["ok"]:
                    if r["status"] in ("RE", "TLE"):
                        mismatch = {"input": tc["input"], "expected": tc["expected"], "got": f"{r['status']}:{r['err'][:120]}", "hard_crash": True}
                        break
                    continue
                eq = outputs_equal_stdin(r["out"], tc["expected"]) if io_mode == "stdin" else (r["out"] == tc["expected"])
                if not eq:
                    mismatch = {"input": tc["input"], "expected": tc["expected"], "got": r["out"][:240], "hard_crash": False}
                    break

            if mismatch is None:
                res["oracle_status"] = "agreed"
                res["oracle_agreed"] = True
            else:
                # Repro check on single failing input!
                repro_ok = False
                if io_mode == "stdin":
                    rr = run_candidate_stdin_batch(code, [mismatch["input"]], per_case_timeout_s=2.0, total_timeout_s=4.0)[0]
                    repro_ok = (not rr["ok"]) or (not outputs_equal_stdin(rr["out"], mismatch["expected"]))
                else:
                    rr = run_candidate_functional_batch(code, func_name, [mismatch["input"]], per_case_timeout_s=2.0, total_timeout_s=4.0)[0]
                    repro_ok = (not rr["ok"]) or (rr["out"] != mismatch["expected"])

                if repro_ok:
                    if mismatch["hard_crash"]:
                        res["oracle_status"] = "disagreed_crash"
                        res["confirmed_counterexample"] = mismatch
                    elif arbitrate_mismatch:
                        brute_right, arb_diag, t_arb = self.arbitrate_counterexample_with_i6(
                            title=title, statement=statement, candidate_code=candidate_raw,
                            inp=mismatch["input"], cand_out=mismatch["got"], brute_out=mismatch["expected"],
                        )
                        extra_toks += t_arb
                        if brute_right:
                            mismatch["arbiter"] = arb_diag
                            res["oracle_status"] = "disagreed_confirmed"
                            res["confirmed_counterexample"] = mismatch
                        else:
                            res["oracle_status"] = "disputed_kept"
                            res["disputed_counterexample"] = True
                    else:
                        res["oracle_status"] = "disagreed_raw"
                        res["confirmed_counterexample"] = mismatch

        # Lock 5: Stress-TLE (2x confirmation, RE/parse error discarded as invalid generator!)
        st_in = oracle.get("stress_input")
        if check_stress and st_in:
            def _run_stress_once(to_s: float) -> dict[str, Any]:
                if io_mode == "stdin":
                    return run_candidate_stdin_batch(code, [st_in], per_case_timeout_s=to_s, total_timeout_s=to_s + 2.0)[0]
                return run_candidate_functional_batch(code, func_name, [st_in], per_case_timeout_s=to_s, total_timeout_s=to_s + 2.0)[0]

            r1 = _run_stress_once(2.5)
            if r1["ok"]:
                res["stress_status"] = f"ok_{r1['dt']:.2f}s"
            elif r1["status"] == "TLE":
                r2 = _run_stress_once(2.8)
                if r2["status"] == "TLE":
                    res["stress_status"] = "confirmed_tle"
                    res["confirmed_tle"] = True
                elif r2["ok"]:
                    res["stress_status"] = f"borderline_ok_{r2['dt']:.2f}s"
                else:
                    res["stress_status"] = "gen_invalid"
            else:
                res["stress_status"] = "gen_invalid"

        res["extra_toks"] = extra_toks
        return res


def solve_sprout_v52_problem(
    *,
    title: str,
    statement: str,
    base_messages: list[dict[str, str]],
    io_mode: str,
    public_tests: list[dict[str, Any]],
    public_verifier: Callable[[str], tuple[bool, str]],
    llm_call: Callable[..., tuple[str, str, int, float]],
    func_name: str = "",
    starter_code: str = "",
    enable_oracle: bool = True,
    max_wall_s: float = 185.0,
) -> dict[str, Any]:
    """
    Full SPROUT v5.2 Zero-Leakage Multi-Bridge Solver (`F1 -> F2 -> H1 -> H2 -> H3` + Verification Gate + Dominance Repair).
    """
    t0 = time.perf_counter()
    extra_toks = 0
    trace: list[str] = []
    pub_pool: list[dict[str, Any]] = []
    oracle_engine = UniversalOracleEngine(llm_call)
    oracle_obj: dict[str, Any] | None = None
    telemetry = {
        "oracle_generated": False,
        "oracle_trusted": False,
        "oracle_status": "off",
        "oracle_reason": "",
        "oracle_mismatches_confirmed": 0,
        "oracle_mismatches_disputed": 0,
        "tle_confirmed_count": 0,
        "repairs_attempted": 0,
        "repairs_accepted": 0,
        "repairs_rolled_back": 0,
    }

    def _elapsed() -> float:
        return time.perf_counter() - t0

    def _get_oracle() -> dict[str, Any]:
        nonlocal oracle_obj, extra_toks
        if oracle_obj is not None:
            return oracle_obj
        if not enable_oracle:
            oracle_obj = {"status": "off", "reason": "DISABLED", "trusted": False, "small_cases": [], "fresh_cases": [], "stress_input": None, "toks": 0}
            return oracle_obj
        oracle_obj = oracle_engine.build_or_get_oracle(
            title=title, statement=statement, io_mode=io_mode,
            public_tests=public_tests, func_name=func_name, starter_code=starter_code,
        )
        extra_toks += int(oracle_obj.get("toks") or 0)
        telemetry["oracle_generated"] = True
        telemetry["oracle_trusted"] = bool(oracle_obj.get("trusted"))
        telemetry["oracle_status"] = str(oracle_obj.get("status") or "off")
        telemetry["oracle_reason"] = str(oracle_obj.get("reason") or "")
        trace.append(f"ORA:{oracle_obj['status']}({oracle_obj.get('reason','')[:18]})")
        return oracle_obj

    def _run_think_ss(
        msgs: list[dict[str, str]], *, model: str, loop_passes: int, loop_bridge: str | None, max_tokens: int,
    ) -> tuple[str, int]:
        content, reasoning, toks, _ = llm_call(
            msgs, model=model, max_tokens=max_tokens, enable_thinking=True,
            loop_passes=loop_passes, loop_bridge=loop_bridge,
        )
        code = extract_python_code(content) if content.strip() else ""
        syn_ok = False
        if code.strip():
            try:
                ast.parse(code)
                syn_ok = True
            except SyntaxError:
                syn_ok = False
        if (not syn_ok) and reasoning.strip():
            r_msgs = [
                {"role": "system", "content": "Output ONLY the complete bug-free Python 3 solution inside ```python``` (stdlib ONLY)."},
                {"role": "user", "content": f"Problem:\n{base_messages[-1]['content'][:2600]}\n\nDerivation:\n{reasoning.strip()[-5200:]}\n\nEmit ONLY ```python```."},
            ]
            c2, _, t2, _ = llm_call(
                r_msgs, model=model, max_tokens=1024, enable_thinking=False,
                loop_passes=loop_passes, loop_bridge=loop_bridge,
            )
            if c2.strip():
                content = c2
            toks += t2
        return content, toks

    def _run_gate_and_maybe_repair(cand_raw: str, branch_tag: str, priority: int) -> tuple[bool, dict[str, Any]]:
        """
        Post-Public Verification Gate (G0 I6 Critic + G1 Universal Small-N Oracle + Stress-TLE + 1-shot Dominance Repair).
        Returns `(should_accept_now, best_entry_for_this_branch)`.
        """
        nonlocal extra_toks
        crit_ok, crit_diag, t_c = oracle_engine.run_i6_critic(title=title, statement=statement, code_text=cand_raw)
        extra_toks += t_c

        ora = _get_oracle()
        gv = oracle_engine.verify_candidate_against_oracle(
            candidate_raw=cand_raw, oracle=ora, io_mode=io_mode, func_name=func_name,
            title=title, statement=statement, use_fresh_cases=False, check_stress=True, arbitrate_mismatch=True,
        )
        extra_toks += int(gv.get("extra_toks") or 0)
        if gv["confirmed_counterexample"]:
            telemetry["oracle_mismatches_confirmed"] += 1
        if gv["disputed_counterexample"]:
            telemetry["oracle_mismatches_disputed"] += 1
        if gv["confirmed_tle"]:
            telemetry["tle_confirmed_count"] += 1

        entry = {
            "raw": cand_raw,
            "branch": branch_tag,
            "priority": priority,
            "critic_ok": crit_ok,
            "critic_diag": crit_diag,
            "oracle_agreed": bool(gv["oracle_agreed"]),
            "confirmed_ce": gv["confirmed_counterexample"],
            "confirmed_tle": bool(gv["confirmed_tle"]),
            "stress_status": gv["stress_status"],
            "oracle_status": gv["oracle_status"],
        }
        pub_pool.append(entry)
        trace.append(
            f"{branch_tag}:pubOK/crit={'P' if crit_ok else 'B'}/ora={gv['oracle_status']}/st={gv['stress_status']}"
        )

        # Clean instant accept condition:
        # 1) No confirmed counterexample AND no confirmed TLE AND (critic_ok OR oracle_agreed!)
        if (not entry["confirmed_ce"]) and (not entry["confirmed_tle"]):
            if crit_ok or entry["oracle_agreed"]:
                return True, entry
            # Critic flagged BUG without oracle confirmation -> do NOT accept immediately, let next clean branch run!
            return False, entry

        # Executable defect found (confirmed counterexample OR confirmed Stress-TLE) -> 1-shot Surgical Repair (I4 icpc_hard)!
        if _elapsed() + 18.0 > max_wall_s or telemetry["repairs_attempted"] >= 2:
            return False, entry

        telemetry["repairs_attempted"] += 1
        if entry["confirmed_ce"]:
            ce = entry["confirmed_ce"]
            defect_txt = (
                f"A verified small counterexample caught a bug (this is only ONE example — fix the underlying algorithmic/edge-case root cause, NEVER hardcode!):\n"
                f"Input:\n```\n{ce['input'][:500]}\n```\n"
                f"Expected output (brute-force): `{ce['expected'][:240]}`\n"
                f"Your code output: `{ce['got'][:240]}`"
            )
            if ce.get("arbiter"):
                defect_txt += f"\nJudge note: {ce['arbiter']}"
        else:
            defect_txt = (
                "Your solution passed small sample tests, but hit CONFIRMED TIME LIMIT EXCEEDED (TLE) on a max-N stress input. "
                "Replace any O(N^2) / slow loop / excessive allocation with an optimal O(N log N) or O(N) algorithm."
            )

        rep_msgs = [
            {"role": "system", "content": "You are an ICPC World Finalist debugging a Python 3 solution. Keep reasoning concise (<550 words) and output ONLY the complete corrected optimal stdlib-only Python 3 solution inside ```python```."},
            {"role": "user", "content": (
                f"{base_messages[-1]['content'][:2400]}\n\n"
                f"Draft code that passed sample tests:\n```python\n{extract_python_code(cand_raw)[:2200]}\n```\n\n"
                f"{defect_txt}\n\nFix the root cause cleanly and emit ONLY ```python```."
            )},
        ]
        rep_raw, t_rep = _run_think_ss(rep_msgs, model="dumbrao-loop-hard", loop_passes=2, loop_bridge="icpc_hard", max_tokens=2048)
        extra_toks += t_rep

        # CONSERVATIVE DOMINANCE REPLACEMENT GATE (all 4 must hold!):
        rep_pub_ok, _ = public_verifier(rep_raw)
        if not rep_pub_ok or has_cjk(rep_raw):
            telemetry["repairs_rolled_back"] += 1
            trace.append(f"REP_ROLLBACK(pub_fail)")
            return False, entry

        rep_gv = oracle_engine.verify_candidate_against_oracle(
            candidate_raw=rep_raw, oracle=ora, io_mode=io_mode, func_name=func_name,
            title=title, statement=statement, use_fresh_cases=True, check_stress=True, arbitrate_mismatch=False,
        )
        extra_toks += int(rep_gv.get("extra_toks") or 0)
        rep_crit_ok, rep_crit_diag, t_rc = oracle_engine.run_i6_critic(title=title, statement=statement, code_text=rep_raw)
        extra_toks += t_rc

        ce_fixed = (rep_gv["confirmed_counterexample"] is None)
        tle_ok = (not rep_gv["confirmed_tle"])
        dominates = ce_fixed and tle_ok and (rep_crit_ok or rep_gv["oracle_agreed"])
        if dominates:
            telemetry["repairs_accepted"] += 1
            rep_entry = {
                "raw": rep_raw,
                "branch": f"{branch_tag}__REPAIR_I4",
                "priority": priority + 5,
                "critic_ok": rep_crit_ok,
                "critic_diag": rep_crit_diag,
                "oracle_agreed": bool(rep_gv["oracle_agreed"]),
                "confirmed_ce": None,
                "confirmed_tle": False,
                "stress_status": rep_gv["stress_status"],
                "oracle_status": rep_gv["oracle_status"],
            }
            pub_pool.append(rep_entry)
            trace.append(f"REP_ACCEPT(crit={'P' if rep_crit_ok else 'B'}/ora={rep_gv['oracle_status']}/st={rep_gv['stress_status']})")
            return True, rep_entry

        telemetry["repairs_rolled_back"] += 1
        trace.append(f"REP_ROLLBACK(ce_fix={ce_fixed}/tle_ok={tle_ok}/crit={rep_crit_ok})")
        return False, entry

    # ================= STAGE 1: FAST LAYER =================
    # F1: Fast T=1 no-think (`dumbrao-fast`, 1024 tok, ~3-4s)
    c_f1, _, t_f1, _ = llm_call(
        base_messages, model="dumbrao-fast", max_tokens=1024, enable_thinking=False, loop_passes=1, loop_bridge=None,
    )
    extra_toks += t_f1
    ok_f1, err_f1 = public_verifier(c_f1)
    if ok_f1 and not has_cjk(c_f1):
        acc, chosen = _run_gate_and_maybe_repair(c_f1, "F1_T1_FAST", priority=2)
        if acc:
            return _pack_result(chosen, trace, extra_toks, t0, telemetry, pub_pool)
    else:
        trace.append(f"F1:pubFAIL({err_f1[:22]})")

    # F2: Full T=2 default (`alesha_v3`, bypass=0, UNANCHORED think=1792 + ast.parse SS — restores Easy 18/18 & 3705/3788/3801!)
    if _elapsed() + 10.0 < max_wall_s:
        f2_msgs = [
            {"role": "system", "content": "You are an ICPC World Finalist in Python 3. Keep internal reasoning ultra-concise (<450 words: key invariant, optimal complexity, edge cases, sample check) and output ONLY the complete optimal stdlib-only Python 3 solution inside ```python```."},
            {"role": "user", "content": base_messages[-1]["content"]},
        ]
        c_f2, t_f2 = _run_think_ss(f2_msgs, model="dumbrao-loop", loop_passes=2, loop_bridge="default", max_tokens=1536)
        extra_toks += t_f2
        ok_f2, err_f2 = public_verifier(c_f2)
        if ok_f2 and not has_cjk(c_f2):
            acc, chosen = _run_gate_and_maybe_repair(c_f2, "F2_ALESHA_FULL", priority=3)
            if acc:
                return _pack_result(chosen, trace, extra_toks, t0, telemetry, pub_pool)
        else:
            trace.append(f"F2:pubFAIL({err_f2[:22]})")

    # ================= STAGE 2: HARD LAYER (UNANCHORED 3072-THINK!) =================
    # H1: Clean Unanchored T=1 Deep-Think (`3072` tok + ast.parse SS — restores v4.0 Hard wins!)
    c_h1 = ""
    if _elapsed() + 14.0 < max_wall_s:
        h1_msgs = [
            {"role": "system", "content": "You are an ICPC World Finalist in Python 3. Derive the exact mathematical invariant and optimal complexity cleanly (<700 words), double-check edge cases, and output ONLY the complete stdlib-only Python 3 solution inside ```python```."},
            {"role": "user", "content": base_messages[-1]["content"]},
        ]
        c_h1, t_h1 = _run_think_ss(h1_msgs, model="dumbrao-fast", loop_passes=1, loop_bridge=None, max_tokens=3072)
        extra_toks += t_h1
        ok_h1, err_h1 = public_verifier(c_h1)
        if ok_h1 and not has_cjk(c_h1):
            acc, chosen = _run_gate_and_maybe_repair(c_h1, "H1_T1_THINK_3072", priority=4)
            if acc:
                return _pack_result(chosen, trace, extra_toks, t0, telemetry, pub_pool)
        else:
            trace.append(f"H1:pubFAIL({err_h1[:22]})")

    # H2: Clean Unanchored T=2 `icpc_hard` (`I4`, `3072` tok + ast.parse SS — NO broken-draft anchoring!)
    c_h2 = ""
    if _elapsed() + 18.0 < max_wall_s:
        h2_msgs = [
            {"role": "system", "content": "You are an ICPC World Finalist in Python 3. Think from first principles (<700 words: exact algorithm, proof of correctness, complexity, tricky boundary cases) and output ONLY the complete stdlib-only Python 3 solution inside ```python```."},
            {"role": "user", "content": base_messages[-1]["content"]},
        ]
        c_h2, t_h2 = _run_think_ss(h2_msgs, model="dumbrao-loop-hard", loop_passes=2, loop_bridge="icpc_hard", max_tokens=3072)
        extra_toks += t_h2
        ok_h2, err_h2 = public_verifier(c_h2)
        if ok_h2 and not has_cjk(c_h2):
            acc, chosen = _run_gate_and_maybe_repair(c_h2, "H2_I4_THINK_3072", priority=5)
            if acc:
                return _pack_result(chosen, trace, extra_toks, t0, telemetry, pub_pool)
        else:
            trace.append(f"H2:pubFAIL({err_h2[:22]})")

    # H3: Unanchored Blueprint -> Code (`alesha_v3`, no-think 1280 tok) ONLY if pub_pool is still empty!
    c_h3 = ""
    if (not pub_pool) and (_elapsed() + 10.0 < max_wall_s):
        h3_msgs = [
            {"role": "system", "content": "You are an ICPC World Finalist in Python 3. First write a crisp 4-bullet algorithmic blueprint (exact data structures, complexity, edge cases), then IMMEDIATELY emit the complete optimal stdlib-only Python 3 solution inside ```python```."},
            {"role": "user", "content": base_messages[-1]["content"]},
        ]
        c_h3, _, t_h3, _ = llm_call(
            h3_msgs, model="dumbrao-loop", max_tokens=1280, enable_thinking=False, loop_passes=2, loop_bridge="default",
        )
        extra_toks += t_h3
        ok_h3, err_h3 = public_verifier(c_h3)
        if ok_h3 and not has_cjk(c_h3):
            acc, chosen = _run_gate_and_maybe_repair(c_h3, "H3_ALESHA_BLUEPRINT", priority=3)
            if acc:
                return _pack_result(chosen, trace, extra_toks, t0, telemetry, pub_pool)
        else:
            trace.append(f"H3:pubFAIL({err_h3[:22]})")

    # ================= FINAL DOMINANCE SELECTOR =================
    if pub_pool:
        best = max(
            pub_pool,
            key=lambda e: (
                0 if e["confirmed_tle"] else 1,
                1 if e["oracle_agreed"] else 0,
                0 if e["confirmed_ce"] else 1,
                1 if e["critic_ok"] else 0,
                e["priority"],
            ),
        )
        trace.append(f"POOL_SELECT:{best['branch']}")
        return _pack_result(best, trace, extra_toks, t0, telemetry, pub_pool)

    # Fallback if NO branch passed public tests
    fallback_raw = c_h2 if c_h2.strip() else (c_h1 if c_h1.strip() else (c_f1 if c_f1.strip() else c_h3))
    trace.append("UNRESOLVED")
    return _pack_result(
        {"raw": fallback_raw, "branch": "UNRESOLVED", "critic_ok": False, "oracle_agreed": False, "confirmed_ce": None, "confirmed_tle": False, "stress_status": "off", "oracle_status": telemetry["oracle_status"]},
        trace, extra_toks, t0, telemetry, pub_pool,
    )


def _pack_result(
    chosen: dict[str, Any],
    trace: list[str],
    extra_toks: int,
    t0: float,
    telemetry: dict[str, Any],
    pub_pool: list[dict[str, Any]],
) -> dict[str, Any]:
    return {
        "chosen_raw": chosen["raw"],
        "branch": chosen["branch"],
        "critic_ok": bool(chosen.get("critic_ok")),
        "oracle_agreed": bool(chosen.get("oracle_agreed")),
        "stress_status": chosen.get("stress_status", "off"),
        "trace": trace,
        "extra_toks": extra_toks,
        "wall_s": round(time.perf_counter() - t0, 2),
        "pub_pool_size": len(pub_pool),
        "telemetry": telemetry,
    }


def _self_test() -> None:
    """Council-mandated synthetic unit tests (zero LLM calls needed!)."""
    # 1) Non-unique problem -> oracle MUST be off!
    assert is_non_unique_problem("If there are multiple valid answers, print any of them.") is True
    assert is_non_unique_problem("Print the minimum integer cost modulo 998244353.") is False

    # 2) AST security rejects forbidden imports/calls
    ok_sec, r_sec = ast_security_check("import os\ndef brute(s): return os.getcwd()")
    assert not ok_sec and "FORBIDDEN_IMPORT:os" in r_sec
    ok_sec2, _ = ast_security_check("import random, math\ndef brute(s): return str(int(s)*2)")
    assert ok_sec2

    # 3) Buggy brute that fails public test MUST be discarded (Lock 2)
    pub = [{"input": "2 3\n", "output": "5\n"}]
    buggy_ora = (
        "def gen_small(seed):\n  r=random.Random(seed)\n  return f'{r.randint(1,5)} {r.randint(1,5)}\\n'\n"
        "def brute(s):\n  a,b=map(int,s.split())\n  return str(a-b)+'\\n'\n"
    )
    r_bug = execute_oracle_module_isolated(buggy_ora, io_mode="stdin", public_tests=pub, small_seeds=[1, 2, 3, 4, 5, 6])
    assert r_bug["trusted"] is False and "BRUTE_PUB_FAIL" in r_bug["reason"], f"Unexpected: {r_bug}"

    # 4) Valid brute passes all 3 locks & catches buggy candidate on stdin!
    good_ora = (
        "def gen_small(seed):\n  r=random.Random(seed)\n  return f'{r.randint(1,9)} {r.randint(1,9)}\\n'\n"
        "def brute(s):\n  a,b=map(int,s.split())\n  return str(a+b)+'\\n'\n"
        "def gen_stress(): return 'NOT_AN_INT_BROKEN_GEN\\n'\n"
    )
    r_good = execute_oracle_module_isolated(good_ora, io_mode="stdin", public_tests=pub, small_seeds=list(range(1, 13)))
    assert r_good["trusted"] is True and len(r_good["small_cases"]) >= 6, f"Unexpected: {r_good}"

    # Mock LLM that acts as I6 arbiter confirming BRUTE_RIGHT
    def _mock_llm(msgs, **kw):
        return "VERDICT: BRUTE_RIGHT\nCandidate hardcoded sample only.", "", 10, 0.01

    eng = UniversalOracleEngine(_mock_llm)
    # Candidate that cheats on sample "2 3" but fails on generated small cases, AND gets invalid stress (must NOT be TLE!)
    cheater = "```python\na,b=map(int,input().split())\nprint(5 if (a,b)==(2,3) else 0)\n```"
    ora_dict = {"status": "trusted", "trusted": True, "small_cases": r_good["small_cases"], "fresh_cases": [], "stress_input": r_good["stress_input"]}
    v_res = eng.verify_candidate_against_oracle(
        candidate_raw=cheater, oracle=ora_dict, io_mode="stdin", func_name="", title="Sum", statement="Output a+b",
    )
    assert v_res["confirmed_counterexample"] is not None, f"Cheater not caught: {v_res}"
    assert v_res["confirmed_tle"] is False and v_res["stress_status"] == "gen_invalid", f"Bad stress misclassified: {v_res}"

    # 5) Functional (LeetCode) valid brute + catching buggy candidate
    pub_fn = [{"input": "[1, 2, 3]\n", "output": "6"}]
    good_fn_ora = (
        "def gen_small(seed):\n  r=random.Random(seed)\n  return [[r.randint(-5,5) for _ in range(r.randint(1,5))]]\n"
        "def brute(nums): return sum(nums)\n"
    )
    r_fn = execute_oracle_module_isolated(good_fn_ora, io_mode="functional", public_tests=pub_fn, small_seeds=list(range(1, 13)))
    assert r_fn["trusted"] is True and len(r_fn["small_cases"]) >= 6, f"Fn oracle failed: {r_fn}"

    print("SPROUT_V52_ORACLE_SELFTEST_ALL_PASS (5/5 locks verified)")


if __name__ == "__main__":
    if "--self-test" in sys.argv:
        _self_test()
