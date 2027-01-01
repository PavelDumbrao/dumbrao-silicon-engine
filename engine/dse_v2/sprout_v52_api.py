#!/usr/bin/env python3
"""
DSE v6.2 — Backwards-Compatible Production API Adapter for `POST /dse/sprout/solve` & `GET /dse/sprout/capabilities`.

Implements Scientific Council (4/4) strict compatibility contract:
  - Missing `mode` or `mode="legacy"` -> delegates 100% unchanged to legacy `sprout_agent.sprout_solve` (ZERO breaking changes).
  - `mode="fast"` -> `SPROUT v5.2` Fast-Only (`F1 -> F2 alesha_v3 bypass=0 + I6 Critic`, `enable_oracle=False`, `max_wall_s=35`).
  - `mode="v5_multibridge"` or `mode="auto"` -> Full `SPROUT v5.2` (`F1 -> F2 -> H1 3072 -> H2 I4 3072 -> H3 Blueprint`
    + 5-Lock Universal Small-N Differential Brute-Force & Max-N Stress-TLE Oracle + Conservative Dominance Repair).
  - If `workspace_dir` is provided -> automatically routes to workspace/repo checkpointing (`sprout_agent`) where small-N
    competitive brute-force is disabled by contract.
"""
from __future__ import annotations

import ast
import json
import re
import subprocess
import sys
import tempfile
import time
from typing import Any, Callable

from dse_v2 import sprout_v52_oracle as V52

SPROUT_CAPABILITIES: dict[str, Any] = {
    "ok": True,
    "api_version": "6.2",
    "sprout_version": "5.2",
    "modes": {
        "legacy": "Default when `mode` is omitted: preserves existing SPROUT v3.2/v4 workspace & python_exec behavior.",
        "fast": "Low-latency Multi-Bridge (`F1 T=1 -> F2 alesha_v3 bypass=0` + `I6 Critic`, oracle off, soft cap 35s).",
        "v5_multibridge": "Full SPROUT v5.2 Multi-Bridge (`F1 -> F2 -> H1 3072 -> H2 I4 3072 -> H3 Blueprint` + 5-Lock Universal Oracle + Stress-TLE + Dominance Repair).",
        "auto": "Adaptive SPROUT v5.2 (`v5_multibridge` for coding specs with `public_tests`/`tests`, automatic fallback to `legacy` for `workspace_dir` repo edits).",
    },
    "input_formats": ["auto", "stdin", "functional", "python_asserts", "repo"],
    "bridges": ["default (alesha_v3)", "icpc_hard (I4)", "critic (I6)"],
    "oracle_locks": [
        "non_unique_auto_off",
        "ast_security_sandbox",
        "100pct_public_pass",
        "determinism_and_speed",
        "i6_counterexample_arbiter",
        "2x_stress_tle_confirm",
        "conservative_dominance_rollback",
    ],
}


def _detect_io_mode(payload: dict[str, Any], public_tests: list[dict[str, Any]]) -> str:
    explicit = str(payload.get("io_mode") or payload.get("input_format") or payload.get("problem_format") or "auto").strip().lower()
    if explicit in ("stdin", "functional", "python_asserts"):
        return explicit
    if public_tests:
        t0 = str(public_tests[0].get("testtype") or "").lower()
        if t0 in ("stdin", "functional"):
            return t0
    if str(payload.get("func_name") or "").strip() or str(payload.get("starter_code") or "").strip():
        return "functional"
    if str(payload.get("tests") or "").strip() and not public_tests:
        return "python_asserts"
    return "stdin"


def _make_asserts_verifier(tests_code: str) -> Callable[[str], tuple[bool, str]]:
    def _ver(completion: str) -> tuple[bool, str]:
        code = V52.extract_python_code(completion)
        if not code.strip():
            return False, "EMPTY"
        try:
            ast.parse(code)
        except SyntaxError as e:
            return False, f"SYNTAX:{e.msg}"
        with tempfile.TemporaryDirectory(prefix="dse_v52_assert_") as td:
            p = f"{td}/run.py"
            with open(p, "w", encoding="utf-8") as fh:
                fh.write(V52.LEETCODE_PREAMBLE + "\n" + code + "\n\n" + tests_code + "\n")
            try:
                proc = subprocess.run(
                    [sys.executable, "-I", p],
                    cwd=td, capture_output=True, text=True, timeout=8.0,
                    preexec_fn=lambda: V52._set_sandbox_limits(1.0, 8),
                )
                if proc.returncode == 0:
                    return True, "PASS"
                err = (proc.stderr or proc.stdout or f"rc={proc.returncode}").strip().splitlines()[-3:]
                return False, " | ".join(err)[:220]
            except subprocess.TimeoutExpired:
                return False, "TIMEOUT"
            except Exception as e:
                return False, f"ERR:{str(e)[:120]}"
    return _ver


def _make_public_tests_verifier(public_tests: list[dict[str, Any]], io_mode: str, func_name: str) -> Callable[[str], tuple[bool, str]]:
    def _ver(completion: str) -> tuple[bool, str]:
        code = V52.extract_python_code(completion)
        if not code.strip():
            return False, "EMPTY"
        try:
            ast.parse(code)
        except SyntaxError as e:
            return False, f"SYNTAX:{e.msg}"
        if not public_tests:
            return True, "SYNTAX_OK"
        if io_mode == "stdin":
            inps = [str(tc["input"]) for tc in public_tests]
            runs = V52.run_candidate_stdin_batch(code, inps, per_case_timeout_s=3.5, total_timeout_s=14.0)
            for idx, (tc, r) in enumerate(zip(public_tests, runs)):
                if not r["ok"]:
                    return False, f"{r['status']}_CASE_{idx}: {r['err'][:80]}"
                if not V52.outputs_equal_stdin(r["out"], str(tc["output"])):
                    return False, f"WA_CASE_{idx}: got={r['out'].strip()[:40]!r} exp={str(tc['output']).strip()[:40]!r}"
            return True, "PASS"
        # functional
        args_json_list = []
        exps = []
        for tc in public_tests:
            raw_in = tc["input"]
            if isinstance(raw_in, list):
                args_json_list.append(json.dumps(raw_in))
            else:
                args = [json.loads(ln) for ln in str(raw_in).splitlines() if ln.strip() != ""]
                args_json_list.append(json.dumps(args))
            raw_out = tc["output"]
            exp_val = json.loads(raw_out) if isinstance(raw_out, str) else raw_out
            exps.append(exp_val)
        runs = V52.run_candidate_functional_batch(code, func_name, args_json_list, per_case_timeout_s=3.5, total_timeout_s=14.0)
        for idx, (exp_v, r) in enumerate(zip(exps, runs)):
            if not r["ok"]:
                return False, f"{r['status']}_CASE_{idx}: {r['err'][:80]}"
            try:
                got_v = json.loads(r["out"])
            except Exception:
                return False, f"PARSE_CASE_{idx}"
            if got_v != exp_v:
                return False, f"WA_CASE_{idx}: got={got_v!r} exp={exp_v!r}"
        return True, "PASS"
    return _ver


def should_route_to_v52(payload: dict[str, Any]) -> bool:
    """Strict backwards compatibility: route to v5.2 ONLY when mode is explicitly fast/v5_multibridge/auto AND not repo mode."""
    if str(payload.get("workspace_dir") or "").strip():
        return False
    mode = str(payload.get("mode") or "").strip().lower()
    return mode in ("fast", "v5_multibridge", "v5.2", "v52", "auto")


def solve_sprout_v52_http(
    payload: dict[str, Any],
    oai_executor: Callable[[dict[str, Any], str], tuple[int, dict[str, Any], dict[str, str]]],
) -> dict[str, Any]:
    """Execute SPROUT v5.2 via DSE's internal `execute_oai_request` callable (zero self-HTTP deadlocks!)."""
    t0 = time.perf_counter()
    mode = str(payload.get("mode") or "auto").strip().lower()
    req_in = payload.get("request") or {}
    base_msgs = list(req_in.get("messages") or [])
    problem_txt = str(payload.get("problem") or payload.get("prompt") or "")
    title = str(payload.get("title") or "coding_task")
    starter_code = str(payload.get("starter_code") or "")
    func_name = str(payload.get("func_name") or "")
    public_tests = list(payload.get("public_tests") or payload.get("public_test_cases") or [])
    tests_str = str(payload.get("tests") or "")

    if not base_msgs and problem_txt:
        sys_p = (
            "You are a Grandmaster competitive programmer in Python 3. "
            "Output ONLY the complete optimal stdlib-only Python 3 solution inside a single ```python``` block."
        )
        u_p = problem_txt
        if starter_code.strip():
            u_p += f"\n\nStarter code:\n```python\n{starter_code}\n```"
        base_msgs = [{"role": "system", "content": sys_p}, {"role": "user", "content": u_p}]
    elif base_msgs and not problem_txt:
        problem_txt = str(base_msgs[-1].get("content") or "")

    io_mode = _detect_io_mode(payload, public_tests)
    if io_mode == "python_asserts":
        pub_verifier = _make_asserts_verifier(tests_str)
        oracle_allowed = False
    else:
        pub_verifier = _make_public_tests_verifier(public_tests, io_mode, func_name)
        oracle_allowed = bool(public_tests)

    oracle_opt = str(payload.get("oracle") or "auto").strip().lower()
    if mode == "fast":
        enable_oracle = False
        max_wall_s = float(payload.get("max_wall_s") or payload.get("time_budget_s") or 35.0)
    else:
        enable_oracle = oracle_allowed and (oracle_opt != "off")
        max_wall_s = float(payload.get("max_wall_s") or payload.get("time_budget_s") or 165.0)

    def _llm_call(
        msgs: list[dict[str, str]],
        *,
        model: str,
        max_tokens: int,
        enable_thinking: bool,
        loop_passes: int = 1,
        loop_bridge: str | None = None,
    ) -> tuple[str, str, int, float]:
        body: dict[str, Any] = {
            "model": model,
            "messages": msgs,
            "temperature": 0.0,
            "max_tokens": max_tokens,
            "loop_passes": loop_passes,
            "enable_thinking": enable_thinking,
            "chat_template_kwargs": {"enable_thinking": enable_thinking},
        }
        if loop_passes > 1 and loop_bridge:
            body["loop_bridge"] = loop_bridge
        tt0 = time.perf_counter()
        _, obj, _ = oai_executor(body, "fast")
        dt = time.perf_counter() - tt0
        msg = (obj.get("choices") or [{}])[0].get("message") or {}
        toks = int((obj.get("usage") or {}).get("completion_tokens") or 0)
        return (msg.get("content") or ""), (msg.get("reasoning_content") or ""), toks, dt

    res = V52.solve_sprout_v52_problem(
        title=title,
        statement=problem_txt,
        base_messages=base_msgs,
        io_mode=("functional" if io_mode == "functional" else "stdin"),
        public_tests=public_tests if io_mode != "python_asserts" else [],
        public_verifier=pub_verifier,
        llm_call=_llm_call,
        func_name=func_name,
        starter_code=starter_code,
        enable_oracle=enable_oracle,
        max_wall_s=max_wall_s,
    )

    pub_ok, pub_reason = pub_verifier(res["chosen_raw"])
    repaired_flag = ("__REPAIR" in res["branch"]) or (res["branch"] != "F1_T1_FAST" and pub_ok)
    return {
        "ok": bool(pub_ok),
        "api_version": "6.2",
        "sprout_version": "5.2",
        "mode_used": mode,
        "io_mode": io_mode,
        "winning_branch": res["branch"],
        "winning_profile": "fast",
        "raw_pass_at_1": res["branch"] == "F1_T1_FAST" and pub_ok,
        "repaired_by_sprout": repaired_flag,
        "repaired_by_loop_t2": any(k in res["branch"] for k in ("ALESHA", "I4", "REPAIR")),
        "total_branches": len(res["trace"]),
        "reason": pub_reason,
        "wall_ms": round((time.perf_counter() - t0) * 1000.0, 1),
        "trace": res["trace"],
        "verification": {
            "public_ok": pub_ok,
            "critic_ok": res["critic_ok"],
            "oracle_agreed": res["oracle_agreed"],
            "stress_status": res["stress_status"],
            "pub_pool_size": res["pub_pool_size"],
            **res["telemetry"],
        },
        "response": {
            "choices": [{"index": 0, "message": {"role": "assistant", "content": res["chosen_raw"]}, "finish_reason": "stop"}],
            "usage": {"completion_tokens": res["extra_toks"]},
        },
    }


def _self_test() -> None:
    assert should_route_to_v52({}) is False
    assert should_route_to_v52({"mode": "legacy"}) is False
    assert should_route_to_v52({"mode": "auto", "workspace_dir": "/tmp/ws"}) is False
    assert should_route_to_v52({"mode": "v5_multibridge"}) is True
    assert should_route_to_v52({"mode": "fast"}) is True

    def _mock_exec(body, prof):
        txt = body["messages"][-1]["content"]
        if "VERDICT: PASS" in txt:
            return 200, {"choices": [{"message": {"content": "VERDICT: PASS\nClean O(1) solution."}}], "usage": {"completion_tokens": 12}}, {}
        if "gen_small" in txt:
            ora = (
                "```python\n"
                "def gen_small(seed):\n  r=random.Random(seed)\n  return f'{r.randint(1,9)} {r.randint(1,9)}\\n'\n"
                "def brute(s):\n  a,b=map(int,s.split())\n  return str(a+b)+'\\n'\n"
                "def gen_stress(): return '100000 200000\\n'\n"
                "```"
            )
            return 200, {"choices": [{"message": {"content": ora}}], "usage": {"completion_tokens": 50}}, {}
        return 200, {"choices": [{"message": {"content": "```python\na,b=map(int,input().split())\nprint(a+b)\n```"}}], "usage": {"completion_tokens": 20}}, {}

    out = solve_sprout_v52_http(
        {
            "mode": "v5_multibridge",
            "title": "Add Two",
            "problem": "Read two integers a and b from stdin and print a+b.",
            "public_tests": [{"input": "2 3\n", "output": "5\n"}],
        },
        _mock_exec,
    )
    assert out["ok"] is True and out["verification"]["oracle_agreed"] is True and out["winning_branch"] == "F1_T1_FAST", f"Bad out: {out}"
    print("SPROUT_V52_API_SELFTEST_ALL_PASS")


if __name__ == "__main__":
    if "--self-test" in sys.argv:
        _self_test()
