#!/usr/bin/env python3
"""
SPROUT v4.0 — Differential Brute-Force Oracle + Type-Guided Boundary Fuzzer + AST Mutation-Kill Gate (`S*`)
Designed for Dumbrao Silicon Engine (`DSE v5.1`) — zero external deps (pure Python 3 stdlib).
"""
from __future__ import annotations

import ast
import copy
import json
import math
import pathlib
import random
import subprocess
import sys
import tempfile
from typing import Any

CMP_SWAPS = {
    ast.Lt: ast.LtE,
    ast.LtE: ast.Lt,
    ast.Gt: ast.GtE,
    ast.GtE: ast.Gt,
    ast.Eq: ast.NotEq,
    ast.NotEq: ast.Eq,
}

BINOP_SWAPS = {
    ast.Add: ast.Sub,
    ast.Sub: ast.Add,
    ast.Mult: ast.FloorDiv,
    ast.FloorDiv: ast.Mult,
    ast.Mod: ast.FloorDiv,
}

BOOLOP_SWAPS = {
    ast.And: ast.Or,
    ast.Or: ast.And,
}


def generate_ast_mutants(code: str, max_mutants: int = 12, seed: int = 42) -> list[tuple[str, str]]:
    """Return up to `max_mutants` distinct single-site AST mutants `(mutation_kind, mutated_source)`."""
    try:
        tree = ast.parse(code)
    except SyntaxError:
        return []

    sites: list[tuple[str, int, str]] = []
    nodes = list(ast.walk(tree))
    for idx, node in enumerate(nodes):
        if isinstance(node, ast.Compare) and len(node.ops) == 1 and type(node.ops[0]) in CMP_SWAPS:
            sites.append(("cmp_swap", idx, type(node.ops[0]).__name__))
        elif isinstance(node, ast.BinOp) and type(node.op) in BINOP_SWAPS:
            sites.append(("binop_swap", idx, type(node.op).__name__))
        elif isinstance(node, ast.BoolOp) and type(node.op) in BOOLOP_SWAPS:
            sites.append(("boolop_swap", idx, type(node.op).__name__))
        elif isinstance(node, ast.Constant) and isinstance(node.value, bool):
            sites.append(("bool_flip", idx, str(node.value)))
        elif isinstance(node, ast.Constant) and isinstance(node.value, int) and not isinstance(node.value, bool) and -10 <= node.value <= 10:
            sites.append(("const_off1", idx, str(node.value)))

    rng = random.Random(seed)
    rng.shuffle(sites)
    mutants: list[tuple[str, str]] = []
    seen_src = {code.strip()}

    for kind, idx, desc in sites:
        if len(mutants) >= max_mutants:
            break
        tcopy = copy.deepcopy(tree)
        target = list(ast.walk(tcopy))[idx]
        if kind == "cmp_swap":
            target.ops[0] = CMP_SWAPS[type(target.ops[0])]()
        elif kind == "binop_swap":
            target.op = BINOP_SWAPS[type(target.op)]()
        elif kind == "boolop_swap":
            target.op = BOOLOP_SWAPS[type(target.op)]()
        elif kind == "bool_flip":
            target.value = not target.value
        elif kind == "const_off1":
            target.value = target.value + (1 if target.value <= 0 else -1)
        try:
            src = ast.unparse(tcopy)
        except Exception:
            continue
        if src.strip() not in seen_src:
            seen_src.add(src.strip())
            mutants.append((f"{kind}:{desc}", src))
    return mutants


def _gen_values_for_type(ann: str, rng: random.Random, small: bool = True) -> list[Any]:
    a = (ann or "").replace(" ", "").lower()
    if "list[list[int]]" in a:
        return [[], [[]], [[0]], [[1, 2], [3, 4]], [[-1, 0], [0, 1]], [[1, 1], [1, 1]]]
    if "list[int]" in a or "sequence[int]" in a:
        base = [[], [0], [1], [-1], [1, 1], [2, 1], [-3, 0, 3], [1, 2, 3, 4], [4, 3, 2, 1], [0, 0, 0]]
        if not small:
            base.append([rng.randint(-20, 20) for _ in range(12)])
        return base
    if "list[float]" in a:
        return [[], [0.0], [1.0, 1.0], [1.0, 2.0, 3.0], [-1.5, 0.0, 1.5], [0.1, 0.2, 0.25, 1.0], [1.0, 3.9, 4.0, 5.0]]
    if "list[str]" in a:
        return [[], [""], ["a"], ["a", "a"], ["ab", "ba", "abc"], ["", " ", "a", "Z"]]
    if "dict" in a:
        return [{}, {"a": 1}, {"a": 1, "b": 2}, {"x": 0, "y": -1}]
    if "tuple" in a:
        return [(0, 0), (1, 2), (-1, 1), (3, 3)]
    if "float" in a:
        return [0.0, 0.1, 0.3, 0.5, 1.0, -1.0, 2.5]
    if "bool" in a:
        return [True, False]
    if "int" in a:
        return [0, 1, 2, 3, 5, -1, -2, 10] if small else [0, 1, 2, 5, 10, 25, -1, -10]
    if "str" in a:
        return ["", " ", "a", "aa", "ab", "aba", "abcba", "Hello World!", "a b  c", "0123", "(()())", "([)]"]
    return [0, 1, -1, [], [1, 2, 1], "", "aba"]


def synthesize_boundary_inputs(code: str, entry_point: str, max_cases: int = 24, seed: int = 2026) -> list[tuple[Any, ...]]:
    try:
        tree = ast.parse(code)
    except SyntaxError:
        return []
    fn_node = None
    for node in tree.body:
        if isinstance(node, ast.FunctionDef) and node.name == entry_point:
            fn_node = node
            break
    if fn_node is None:
        return []
    args = [a for a in fn_node.args.args if a.arg != "self"]
    if not args:
        return [()]

    rng = random.Random(seed)
    pools = []
    for a in args:
        ann = ast.unparse(a.annotation) if a.annotation is not None else ""
        pools.append(_gen_values_for_type(ann, rng, small=True))

    cases: list[tuple[Any, ...]] = []
    seen = set()
    max_len = max(len(p) for p in pools)
    for i in range(max_len):
        tup = tuple(p[i % len(p)] for p in pools)
        key = repr(tup)
        if key not in seen:
            seen.add(key)
            cases.append(tup)
        if len(cases) >= max_cases:
            break
    for _ in range(max_cases * 4):
        if len(cases) >= max_cases:
            break
        tup = tuple(rng.choice(p) for p in pools)
        key = repr(tup)
        if key not in seen:
            seen.add(key)
            cases.append(tup)
    return cases


def run_differential_matrix(
    candidates: list[str],
    entry_point: str,
    inputs: list[tuple[Any, ...]],
    timeout_s: float = 8.0,
) -> list[list[tuple[bool, Any]]]:
    with tempfile.TemporaryDirectory(prefix="sprout4_diff_") as td:
        td_p = pathlib.Path(td)
        payload = {"candidates": candidates, "entry_point": entry_point, "inputs": [repr(x) for x in inputs]}
        (td_p / "payload.json").write_text(json.dumps(payload), encoding="utf-8")
        driver = """import json, math, signal, sys
sys.setrecursionlimit(100000)
d = json.load(open("payload.json"))
entry = d["entry_point"]
inputs = [eval(s, {"__builtins__": {}}, {}) for s in d["inputs"]]

class _Timeout(Exception): pass
def _alarm(signum, frame): raise _Timeout()
signal.signal(signal.SIGALRM, _alarm)

def norm_val(v):
    if isinstance(v, float):
        if math.isnan(v): return "NaN"
        if math.isinf(v): return "Inf" if v > 0 else "-Inf"
        return round(v, 6)
    if isinstance(v, tuple): return ["__tuple__", [norm_val(x) for x in v]]
    if isinstance(v, set): return ["__set__", sorted([repr(norm_val(x)) for x in v])]
    if isinstance(v, list): return [norm_val(x) for x in v]
    if isinstance(v, dict): return {str(k): norm_val(val) for k, val in sorted(v.items(), key=lambda kv: str(kv[0]))}
    return repr(v)

out = []
for code in d["candidates"]:
    ns = {}
    row = []
    try:
        signal.alarm(1)
        exec(code, ns)
        fn = ns.get(entry)
        signal.alarm(0)
        if not callable(fn):
            out.append([[False, "NO_FN"]] * len(inputs))
            continue
    except Exception as e:
        signal.alarm(0)
        out.append([[False, f"LOAD:{type(e).__name__}"]] * len(inputs))
        continue
    for inp in inputs:
        try:
            args_c = eval(repr(inp), {"__builtins__": {}}, {})
            signal.alarm(1)
            res = fn(*args_c)
            signal.alarm(0)
            row.append([True, json.dumps(norm_val(res), sort_keys=True)])
        except Exception as e:
            signal.alarm(0)
            row.append([False, f"ERR:{type(e).__name__}"])
    out.append(row)
print(json.dumps(out))
"""
        (td_p / "driver.py").write_text(driver, encoding="utf-8")
        try:
            p = subprocess.run([sys.executable, "-s", str(td_p / "driver.py")], capture_output=True, text=True, timeout=timeout_s, cwd=td)
            if p.returncode == 0 and p.stdout.strip():
                return json.loads(p.stdout.strip())
        except Exception:
            pass
    return [[(False, "DRIVER_FAIL")] * len(inputs) for _ in candidates]


def score_test_suite_mutation_kill(
    base_code: str,
    test_code: str,
    max_mutants: int = 10,
    timeout_s: float = 8.0,
) -> dict[str, Any]:
    mutants = generate_ast_mutants(base_code, max_mutants=max_mutants)
    if not mutants:
        return {"passes_base": False, "killed": 0, "total_mutants": 0, "kill_rate": 0.0}
    with tempfile.TemporaryDirectory(prefix="sprout4_mut_") as td:
        td_p = pathlib.Path(td)
        (td_p / "data.json").write_text(json.dumps({
            "base": base_code, "test": test_code, "mutants": [m[1] for m in mutants]
        }), encoding="utf-8")
        driver = """import json, signal, sys
sys.setrecursionlimit(100000)
d = json.load(open("data.json"))
class _TO(Exception): pass
def _al(s, f): raise _TO()
signal.signal(signal.SIGALRM, _al)

def run_one(src, tst):
    ns = {}
    try:
        signal.alarm(1)
        exec(src + "\\n" + tst, ns)
        signal.alarm(0)
        return True
    except Exception:
        signal.alarm(0)
        return False

base_ok = run_one(d["base"], d["test"])
if not base_ok:
    print(json.dumps({"passes_base": False, "killed": 0, "total_mutants": len(d["mutants"]), "kill_rate": 0.0}))
    sys.exit(0)
killed = sum(1 for m in d["mutants"] if not run_one(m, d["test"]))
tot = len(d["mutants"])
print(json.dumps({"passes_base": True, "killed": killed, "total_mutants": tot, "kill_rate": round(killed / max(1, tot), 4)}))
"""
        (td_p / "driver.py").write_text(driver, encoding="utf-8")
        try:
            p = subprocess.run([sys.executable, "-s", str(td_p / "driver.py")], capture_output=True, text=True, timeout=timeout_s, cwd=td)
            if p.returncode == 0 and p.stdout.strip():
                return json.loads(p.stdout.strip())
        except Exception:
            pass
    return {"passes_base": False, "killed": 0, "total_mutants": len(mutants), "kill_rate": 0.0}


def select_best_candidate_sprout_v4(
    candidates: list[str],
    entry_point: str,
    *,
    brute_force_oracle: str | None = None,
    public_tests: str = "",
    self_test_suites: list[str] | None = None,
    fuzz_cases: int = 20,
) -> dict[str, Any]:
    if not candidates:
        return {"best_idx": -1, "scores": []}
    inputs = synthesize_boundary_inputs(candidates[0], entry_point, max_cases=fuzz_cases)
    all_codes = list(candidates) + ([brute_force_oracle] if brute_force_oracle else [])
    mat = run_differential_matrix(all_codes, entry_point, inputs) if inputs else [[] for _ in all_codes]
    cand_mat = mat[: len(candidates)]
    oracle_row = mat[-1] if (brute_force_oracle and inputs) else None

    sigs = [tuple(x[1] if x[0] else "__ERR__" for x in row) for row in cand_mat]
    sig_counts: dict[tuple, int] = {}
    for s in sigs:
        sig_counts[s] = sig_counts.get(s, 0) + 1

    suites = self_test_suites or []
    suite_weights = []
    for ts in suites:
        kr = 0.0
        for c in candidates:
            mk = score_test_suite_mutation_kill(c, ts, max_mutants=8)
            if mk["passes_base"]:
                kr = mk["kill_rate"]
                break
        suite_weights.append(0.2 + 0.8 * kr if kr > 0.0 else 0.1)

    scores = []
    for i, c in enumerate(candidates):
        pub_ok = 1.0
        if public_tests.strip():
            mk_pub = score_test_suite_mutation_kill(c, public_tests, max_mutants=1)
            pub_ok = 1.0 if mk_pub["passes_base"] else 0.0

        oracle_agree = 0.0
        if oracle_row:
            valid_o = [(a, b) for a, b in zip(cand_mat[i], oracle_row) if b[0]]
            if valid_o:
                oracle_agree = sum(1 for a, b in valid_o if a[0] and a[1] == b[1]) / len(valid_o)

        st_score = 0.0
        if suites:
            tot_w = sum(suite_weights)
            w_pass = 0.0
            for ts, w in zip(suites, suite_weights):
                mk_s = score_test_suite_mutation_kill(c, ts, max_mutants=1)
                if mk_s["passes_base"]:
                    w_pass += w
            st_score = w_pass / max(1e-6, tot_w)

        valid_frac = sum(1 for ok, _ in cand_mat[i] if ok) / max(1, len(cand_mat[i])) if cand_mat[i] else 1.0
        cluster_frac = sig_counts[sigs[i]] / len(candidates) if sigs[i] else 0.0

        total = 10.0 * pub_ok + 5.0 * oracle_agree + 3.0 * st_score + 1.0 * cluster_frac + 0.5 * valid_frac
        scores.append({
            "idx": i, "total": round(total, 4), "pub_ok": pub_ok,
            "oracle_agree": round(oracle_agree, 3), "st_score": round(st_score, 3),
            "cluster_frac": round(cluster_frac, 3), "valid_frac": round(valid_frac, 3),
        })

    best = max(scores, key=lambda d: d["total"])
    return {"best_idx": best["idx"], "n_fuzz_inputs": len(inputs), "suite_weights": suite_weights, "scores": scores}
