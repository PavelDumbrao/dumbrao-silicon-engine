#!/usr/bin/env python3
"""
DSE v4.0 — SPROUT v3 Paired Context + Workspace/Git Checkpointing & H8 Verifier-Repair Engine.

Implements SPROUT-inspired test-time scaling for local Apple Silicon coding models:
  1. Snapshots BOTH the clean conversation prefix (preserving 100% KV-cache prefix hit in dmlx)
     and workspace/git files before each coding attempt.
  2. Runs deterministic verification (pytest / unittest / inline python_exec / custom verify_cmd).
  3. On failure: ROLLS BACK workspace to the clean checkpoint and DISCARDS the bloated failed
     generation from history, injecting ONLY a compact structured diagnosis card so Branch k+1
     explores a genuinely fresh solution path without context poisoning!
  4. Supports 3-Tier Sovereign Cascade:
       Tier 1: Qwen4-35B (dmlx-Mixed v4, 21 GiB, 110-132 t/s) — K checkpointed branches
       Tier 2: DeepSeek-V4.1 552B (DSV41X-Sushi v2.0, Idle Fallback) — if all Tier 1 branches fail
       Tier 3: Cloud Advisor (advisor-opus or advisor-neon via AIE Model Hub) — optional, privacy-gated
  5. Logs every fail -> rollback -> pass trajectory into sprout_trajectories.jsonl for future OPD/RLVR!
"""
from __future__ import annotations

import ast
import concurrent.futures
import copy
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from typing import Any, Callable

HOME = Path.home()
DSE_HOME = Path(os.environ.get("DSE_HOME", str(HOME / "01-AI-Office")))
ENGINE_DIR = Path(os.environ.get("DSE_STATE_DIR", str(DSE_HOME / "Engine")))
SPROUT_LOG_FILE = ENGINE_DIR / "sprout_trajectories.jsonl"
SPROUT_FLYWHEEL_FILE = ENGINE_DIR / "sprout_flywheel.jsonl"

_SECRET_REDACT_RE = re.compile(
    r"(?i)(sk-[A-Za-z0-9_\-]{12,}|ghp_[A-Za-z0-9]{20,}|hf_[A-Za-z0-9]{20,}|"
    r"(?:api[_-]?key|token|secret|password|authorization)\s*[:=]\s*['\"]?[^\s'\",;]{8,})"
)


def _redact_secrets(text: str) -> str:
    return _SECRET_REDACT_RE.sub("<REDACTED>", text)


def _apply_hunk_fuzzy(txt: str, old_s: str, new_s: str) -> tuple[str, bool]:
    """Exact match first; fallback to trailing-whitespace normalized line match for long files."""
    if old_s in txt:
        return txt.replace(old_s, new_s, 1), True
    txt_lines = txt.splitlines(keepends=True)
    old_lines = [ln.rstrip() for ln in old_s.splitlines()]
    if not old_lines:
        return txt, False
    n = len(old_lines)
    for i in range(0, len(txt_lines) - n + 1):
        window = [ln.rstrip() for ln in txt_lines[i : i + n]]
        if window == old_lines:
            nl = "\n" if (not txt_lines[i].endswith("\r\n")) else "\r\n"
            repl = new_s if new_s.endswith(("\n", "\r\n")) else (new_s + nl)
            return "".join(txt_lines[:i]) + repl + "".join(txt_lines[i + n :]), True
    return txt, False


def _early_syntax_gate(workspace_dir: Path, written_files: list[str], early_check_cmd: str = "") -> tuple[bool, str]:
    """Fast-fail syntax/type gate (<50ms for Python AST, optional tsc/ruff) BEFORE running slow test suites."""
    root = workspace_dir.resolve()
    for rel in written_files:
        p = (root / rel).resolve()
        if not p.is_file():
            continue
        if p.suffix == ".py":
            try:
                ast.parse(p.read_text(encoding="utf-8"), filename=rel)
            except SyntaxError as e:
                return False, f"EarlySyntaxError({rel}:{e.lineno}): {e.msg}"
    if early_check_cmd.strip():
        ok, msg = _run_workspace_cmd(workspace_dir, early_check_cmd, timeout=15.0)
        if not ok:
            return False, f"EarlyCheckFail: {msg}"
    return True, "OK"


def _parse_test_progress(output: str) -> tuple[int, int]:
    """Extract (passed, failed) test counts from pytest/vitest/unittest output for partial progress ranking."""
    passed, failed = 0, 0
    m_p = re.search(r"(\d+)\s+passed", output, re.I)
    m_f = re.search(r"(\d+)\s+failed", output, re.I)
    if m_p:
        passed = int(m_p.group(1))
    if m_f:
        failed = int(m_f.group(1))
    return passed, failed


def _extract_python_code(content: str) -> str:
    m = re.search(r"```(?:python|py)?\s*\n(.*?)```", content, re.S)
    if m:
        return m.group(1).strip()
    return content.strip()


def run_python_verifier(content: str, tests: str, timeout: float = 10.0) -> tuple[bool, str, str]:
    """Execute generated Python code + test assertions in an isolated temp file."""
    code = _extract_python_code(content)
    if not code:
        return False, "Empty code output", ""
    with tempfile.NamedTemporaryFile("w", suffix=".py", delete=False, encoding="utf-8") as tf:
        tf.write(code + "\n\n" + tests + "\n")
        tpath = tf.name
    try:
        proc = subprocess.run([sys.executable, tpath], capture_output=True, text=True, timeout=timeout)
        if proc.returncode == 0:
            return True, "OK", code
        err = (proc.stderr or proc.stdout or f"exit {proc.returncode}").strip()
        # Compact traceback focusing on the failing line & assertion
        lines = [ln for ln in err.splitlines() if ln.strip()]
        compact = "\n".join(lines[-8:])[-480:]
        return False, compact, code
    except subprocess.TimeoutExpired:
        return False, f"TimeoutError: execution exceeded {timeout}s (possible infinite loop)", code
    except Exception as e:
        return False, f"VerifierError: {e}", code
    finally:
        try:
            os.unlink(tpath)
        except Exception:
            pass


def _snapshot_workspace(workspace_dir: Path) -> Path:
    """Create a fast clean snapshot of a workspace directory (excluding .git/caches)."""
    snap_dir = Path(tempfile.mkdtemp(prefix="dse_sprout_snap_"))
    for item in workspace_dir.iterdir():
        if item.name in (".git", "__pycache__", ".pytest_cache", "node_modules", ".venv"):
            continue
        dst = snap_dir / item.name
        if item.is_dir():
            shutil.copytree(item, dst, ignore=shutil.ignore_patterns("__pycache__", ".pytest_cache", "*.pyc"))
        else:
            shutil.copy2(item, dst)
    return snap_dir


def _restore_workspace(workspace_dir: Path, snap_dir: Path) -> None:
    """Roll workspace back to the exact clean checkpoint state."""
    for item in list(workspace_dir.iterdir()):
        if item.name in (".git", "__pycache__", ".pytest_cache", "node_modules", ".venv"):
            continue
        if item.is_dir():
            shutil.rmtree(item, ignore_errors=True)
        else:
            try:
                item.unlink()
            except Exception:
                pass
    for item in snap_dir.iterdir():
        dst = workspace_dir / item.name
        if item.is_dir():
            shutil.copytree(item, dst)
        else:
            shutil.copy2(item, dst)


def _apply_file_blocks(workspace_dir: Path, content: str) -> list[str]:
    """
    Apply file edits formatted as EITHER:
      1) Full-file block:
         ### FILE: path/to/file.py
         ```python
         ...
         ```
      2) Surgical SEARCH/REPLACE patch block (scales cleanly to 500-2000+ line production files):
         ### PATCH: path/to/file.ts
         <<<<<<< SEARCH
         exact old lines
         =======
         new lines
         >>>>>>> REPLACE
    Restricted strictly inside workspace_dir (no path traversal).
    """
    written: list[str] = []
    root = workspace_dir.resolve()

    # 1) Full-file writes
    pat_file = re.compile(r"###\s*FILE:\s*([^\n]+)\n```[a-zA-Z0-9_\-]*\n(.*?)```", re.S)
    for m in pat_file.finditer(content):
        rel = m.group(1).strip().strip("`").strip()
        body = m.group(2)
        target = (root / rel).resolve()
        if not str(target).startswith(str(root) + os.sep) and target != root:
            continue
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(body, encoding="utf-8")
        if rel not in written:
            written.append(rel)

    # 2) Surgical SEARCH/REPLACE patches (one or multiple hunks per ### PATCH: header)
    pat_patch_hdr = re.compile(r"###\s*PATCH:\s*([^\n]+)\n(.*?)(?=###\s*(?:PATCH|FILE):|\Z)", re.S)
    pat_hunk = re.compile(r"<<<<<<<\s*SEARCH\s*\n(.*?)\n=======\s*\n(.*?)\n>>>>>>>\s*REPLACE", re.S)
    for pm in pat_patch_hdr.finditer(content):
        rel = pm.group(1).strip().strip("`").strip()
        section = pm.group(2)
        target = (root / rel).resolve()
        if not str(target).startswith(str(root) + os.sep) and target != root:
            continue
        if not target.is_file():
            continue
        txt = target.read_text(encoding="utf-8")
        changed = False
        for hm in pat_hunk.finditer(section):
            old_s, new_s = hm.group(1), hm.group(2)
            txt, hit = _apply_hunk_fuzzy(txt, old_s, new_s)
            if hit:
                changed = True
        if changed:
            target.write_text(txt, encoding="utf-8")
            if rel not in written:
                written.append(rel)

    return written


def _run_workspace_cmd(workspace_dir: Path, verify_cmd: str, timeout: float = 20.0) -> tuple[bool, str]:
    try:
        proc = subprocess.run(
            verify_cmd,
            shell=True,
            cwd=str(workspace_dir),
            capture_output=True,
            text=True,
            timeout=timeout,
        )
        if proc.returncode == 0:
            return True, "OK"
        err = (proc.stderr or proc.stdout or f"exit {proc.returncode}").strip()
        lines = [ln for ln in err.splitlines() if ln.strip()]
        return False, "\n".join(lines[-10:])[-600:]
    except subprocess.TimeoutExpired:
        return False, f"TimeoutError: verify_cmd exceeded {timeout}s"
    except Exception as e:
        return False, f"VerifyCmdError: {e}"


def _compact_code_fingerprint(code: str) -> str:
    """Short 1-2 line structural fingerprint of failed attempt to prevent repeating identical bug."""
    lines = [ln.rstrip() for ln in code.splitlines() if ln.strip()]
    if len(lines) <= 6:
        return "\n".join(lines)[:240]
    return "\n".join(lines[:3] + ["..."] + lines[-2:])[:240]


def sprout_solve(
    payload: dict[str, Any],
    executor: Callable[[dict[str, Any], str], tuple[int, dict[str, Any], dict[str, str]]],
) -> dict[str, Any]:
    """
    Execute SPROUT paired-checkpoint solve over inline Python tests OR a live workspace directory.

    Parameters in payload:
      - request: OpenAI chat completion request (messages, max_tokens, ...)
      - tests: inline Python assertions string (for python_exec mode)
      - workspace_dir + verify_cmd: optional workspace directory + shell test command (for repo mode)
      - max_branches: number of local checkpointed branches on Tier 1 (default 3, max 6)
      - escalate_chain: ordered list of profiles/advisors, e.g. ["fast", "deepseek-turbo", "advisor-opus"]
      - enable_thinking_on_retry: bool (default True — unlocks reasoning on final local branch!)
      - log_trajectory: bool (default True)
    """
    t0 = time.perf_counter()
    base_req = copy.deepcopy(payload.get("request") or {})
    base_msgs = copy.deepcopy(base_req.get("messages") or [])
    tests = str(payload.get("tests") or "")
    ws_str = str(payload.get("workspace_dir") or "").strip()
    verify_cmd = str(payload.get("verify_cmd") or "").strip()
    early_check_cmd = str(payload.get("early_check_cmd") or "").strip()
    max_branches = max(1, min(8, int(payload.get("max_branches") or 5)))
    enable_synthesis = bool(payload.get("enable_cross_branch_synthesis", False))
    parallel_explore = bool(payload.get("parallel_explore", False))
    chain = list(payload.get("escalate_chain") or ["fast"])
    think_on_retry = bool(payload.get("enable_thinking_on_retry", True))
    enable_loop_on_retry = bool(payload.get("enable_loop_on_retry", True))
    # SPROUT v3.2 (certified 64/70 = 91.4%, McNemar p=0.0039, 10/10 Blind QG6, p50=2.85s):
    # B1 T=1 -> B2 Clean T=2 -> B3 Error-Only T=2 -> B4 Surgical Debug-Patch T=2 -> B5 Bounded Plan->Code T=2!
    loop_clean_first = bool(payload.get("loop_clean_first", max_branches >= 3))
    bounded_plan_code = bool(payload.get("bounded_plan_code", True))
    log_traj = bool(payload.get("log_trajectory", True))

    workspace_dir = Path(ws_str).resolve() if ws_str else None
    snap_dir: Path | None = None
    if workspace_dir and workspace_dir.is_dir():
        snap_dir = _snapshot_workspace(workspace_dir)

    branch_logs: list[dict[str, Any]] = []
    compact_failures: list[str] = []
    error_only_cards: list[str] = []
    last_failed_code: str = ""
    last_failed_err: str = ""
    partial_candidates: list[dict[str, Any]] = []  # for Cross-Branch Synthesis!
    final_ok = False
    final_resp: dict[str, Any] = {}
    final_profile = chain[0]
    final_reason = "No attempts executed"
    rollbacks = 0

    def _extract_content(resp_obj: dict[str, Any]) -> str:
        msg0 = ((resp_obj.get("choices") or [{}])[0].get("message") or {})
        c = (msg0.get("content") or "").strip()
        if not c and msg0.get("reasoning_content"):
            rc = str(msg0.get("reasoning_content") or "")
            if "```" in rc or "### PATCH:" in rc or "### FILE:" in rc:
                c = rc
        return c

    def _verify_candidate(content: str, st: int, resp_obj: dict[str, Any], target_ws: Path | None) -> tuple[bool, str, str, list[str], bool]:
        files_written: list[str] = []
        early_pruned = False
        if st != 200:
            return False, f"HTTP {st}: {str(resp_obj.get('error') or '')[:200]}", "", files_written, False
        if target_ws and verify_cmd:
            files_written = _apply_file_blocks(target_ws, content)
            if not files_written:
                if re.search(r"###\s*FILE:", content) and content.count("```") % 2 == 1:
                    reason = (
                        "Truncated ### FILE: block (exceeded max_tokens before closing ```). "
                        "MUST use surgical ### PATCH: <path> with <<<<<<< SEARCH / ======= / >>>>>>> REPLACE instead of rewriting the full file!"
                    )
                else:
                    reason = (
                        "No ### PATCH: or ### FILE: blocks matched workspace files. "
                        "Use exact ### PATCH: <relative_path> with <<<<<<< SEARCH / ======= / >>>>>>> REPLACE hunks."
                    )
                return False, reason, content[:600], files_written, True
            syn_ok, syn_msg = _early_syntax_gate(target_ws, files_written, early_check_cmd)
            if not syn_ok:
                return False, syn_msg, content[:600], files_written, True
            ok, reason = _run_workspace_cmd(target_ws, verify_cmd)
            return ok, reason, content[:600], files_written, False
        if tests:
            py_code = _extract_python_code(content)
            try:
                ast.parse(py_code)
                ok, reason, code_used = run_python_verifier(content, tests)
                return ok, reason, code_used, files_written, False
            except SyntaxError as se:
                return False, f"EarlySyntaxError(line {se.lineno}): {se.msg}", py_code, files_written, True
        return bool(content.strip()), ("OK" if content.strip() else "Empty output"), content, files_written, False

    try:
        for tier_idx, target_profile in enumerate(chain):
            tier_branches = max_branches if tier_idx == 0 else 1
            is_local_qwen = target_profile in ("fast", "fast-omlx")

            # Build execution schedule: either serial branches or [Branch 0] -> [Parallel Wave 1..k-2] -> [Final Thinking/Synthesis]
            schedule: list[list[int]] = []
            if parallel_explore and tier_idx == 0 and target_profile == "fast" and tier_branches >= 3:
                mid = list(range(1, tier_branches - 1)) if think_on_retry else list(range(1, tier_branches))
                schedule.append([0])
                if mid:
                    schedule.append(mid)
                if think_on_retry:
                    schedule.append([tier_branches - 1])
            else:
                schedule = [[i] for i in range(tier_branches)]

            for wave_indices in schedule:
                if len(wave_indices) > 1:
                    # PARALLEL SPECULATIVE-BATCHED EXPLORATION WAVE (leverages dmlx --spec-max-batch at 215+ agg tok/s!)
                    wave_t0 = time.perf_counter()
                    diag_lines = [
                        "[SPROUT CHECKPOINT ROLLBACK]",
                        "Предыдущие ветки откатились к чистому состоянию после провала автотестов. НЕ повторяй эти ошибки:",
                    ]
                    for fi, fdesc in enumerate(compact_failures[-3:], 1):
                        diag_lines.append(f"- Ветка #{fi}: {fdesc}")
                    diag_lines.append(
                        "Построй свежее, корректное решение с нуля, учитывая все граничные случаи и строго соблюдая формат."
                    )
                    diag_text = "\n".join(diag_lines)

                    wave_reqs: list[tuple[int, dict[str, Any]]] = []
                    for wi, b_idx in enumerate(wave_indices):
                        req_k = copy.deepcopy(base_req)
                        msgs_k = copy.deepcopy(base_msgs)
                        if compact_failures:
                            msgs_k.append({"role": "user", "content": diag_text})
                        req_k["messages"] = msgs_k
                        req_k["temperature"] = min(0.75, 0.25 + 0.20 * wi)
                        req_k["chat_template_kwargs"] = {"enable_thinking": False}
                        wave_reqs.append((b_idx, req_k))

                    with concurrent.futures.ThreadPoolExecutor(max_workers=len(wave_reqs)) as ex:
                        raw_outs = list(ex.map(lambda item: (item[0], item[1], executor(item[1], target_profile)), wave_reqs))

                    wave_ms = round((time.perf_counter() - wave_t0) * 1000, 1)
                    for b_idx, req_k, (st, resp_obj, extra_hdrs) in raw_outs:
                        content = _extract_content(resp_obj)
                        target_ws = workspace_dir
                        if snap_dir is not None and workspace_dir is not None:
                            _restore_workspace(workspace_dir, snap_dir)
                            rollbacks += 1
                        ok, reason, code_used, files_written, early_pruned = _verify_candidate(content, st, resp_obj, target_ws)
                        passed_cnt, failed_cnt = _parse_test_progress(reason)
                        branch_logs.append({
                            "tier": tier_idx + 1,
                            "profile": target_profile,
                            "branch": b_idx + 1,
                            "parallel_wave": True,
                            "synthesis": False,
                            "early_pruned": early_pruned,
                            "passed_tests": passed_cnt,
                            "failed_tests": failed_cnt,
                            "thinking": False,
                            "temperature": req_k.get("temperature"),
                            "http_status": st,
                            "ok": ok,
                            "reason": reason,
                            "files_written": files_written,
                            "wall_ms": wave_ms,
                            "cloud_model": extra_hdrs.get("X-DSE-Cloud-Model"),
                        })
                        final_resp = resp_obj
                        final_profile = target_profile
                        final_reason = reason
                        if ok:
                            final_ok = True
                            break
                        fp = _compact_code_fingerprint(code_used) if code_used else ""
                        err_one_line = " | ".join(reason.splitlines()[-3:])[:260]
                        compact_failures.append(f"ошибка `{err_one_line}`" + (f" (подход: {fp[:100]})" if fp else ""))
                        if not early_pruned and code_used:
                            partial_candidates.append({
                                "passed": passed_cnt,
                                "failed": failed_cnt,
                                "err": err_one_line[:180],
                                "snippet": content[:900],
                            })
                    if final_ok:
                        break
                    continue

                b_idx = wave_indices[0]
                b_t0 = time.perf_counter()
                if snap_dir is not None and workspace_dir is not None and (tier_idx > 0 or b_idx > 0):
                    _restore_workspace(workspace_dir, snap_dir)
                    rollbacks += 1

                # SPROUT v2 paired context checkpoint: always start from CLEAN base_msgs (100% L2 KV prefix hit!)
                req_k = copy.deepcopy(base_req)
                msgs_k = copy.deepcopy(base_msgs)
                is_synth_branch = (
                    enable_synthesis
                    and tier_idx == 0
                    and b_idx == tier_branches - 1
                    and len(partial_candidates) >= 2
                )
                is_loop_t2_branch = (
                    enable_loop_on_retry
                    and target_profile == "fast"
                    and b_idx >= 1
                )
                is_surgical_patch_branch = (
                    is_loop_t2_branch
                    and loop_clean_first
                    and b_idx == 3
                    and bool(last_failed_code)
                )
                is_bounded_plan_branch = (
                    is_loop_t2_branch
                    and bounded_plan_code
                    and b_idx == tier_branches - 1
                    and tier_branches >= 4
                    and think_on_retry
                    and not is_surgical_patch_branch
                )
                if is_synth_branch:
                    top2 = sorted(partial_candidates, key=lambda x: (-x["passed"], x["failed"]))[:2]
                    synth_lines = [
                        "[SPROUT v3 CROSS-BRANCH SYNTHESIS]",
                        "Две предыдущие ветки прошли разные подмножества проверок, но остановились на разных ошибках. Объедини сильные части и закрой все оставшиеся падения:",
                    ]
                    for si, cand in enumerate(top2, 1):
                        synth_lines.append(
                            f"--- Кандидат #{si} (passed={cand['passed']}, failed={cand['failed']}, err=`{cand['err']}`) ---\n{cand['snippet']}"
                        )
                    synth_lines.append("Рассуждай максимально кратко и обязательно выдай итоговое чистое решение/патч, проходящее ВСЕ проверки.")
                    msgs_k.append({"role": "user", "content": "\n".join(synth_lines)})
                elif is_surgical_patch_branch:
                    # SPROUT v3.2 Branch 4: Targeted Surgical Debug-Patch on last failed code + exact traceback
                    patch_prompt = (
                        "[SPROUT SURGICAL DEBUG-PATCH]\n"
                        "Ниже код предыдущей попытки, который почти работает, но упал на тесте:\n"
                        f"```python\n{last_failed_code[:3200]}\n```\n"
                        f"Точная ошибка:\n`{last_failed_err}`\n\n"
                        "Найди конкретную причину этой ошибки (логика, граничный случай, индексация, scope/nonlocal, escape-символы, порядок операций) "
                        "и верни ПОЛНЫЙ исправленный рабочий код/патч строго в нужном формате."
                    )
                    msgs_k.append({"role": "user", "content": patch_prompt})
                elif is_bounded_plan_branch:
                    # SPROUT v3.2 Branch 5 (Step 5a -> 5b): Bounded 2-Step Blueprint -> Code on T=2 (zero 2048-tok <think> cutoffs!)
                    plan_req = copy.deepcopy(base_req)
                    plan_msgs = copy.deepcopy(base_msgs)
                    plan_msgs.append({
                        "role": "user",
                        "content": (
                            "[SPROUT BOUNDED BLUEPRINT]\n"
                            f"Предыдущие попытки падали с ошибками: {'; '.join((error_only_cards or compact_failures)[-3:])}\n"
                            "НЕ пиши код сейчас. За 5-8 коротких пунктов распиши:\n"
                            "1) Точный алгоритм, структуры данных и инварианты (0-based vs 1-based, сложность).\n"
                            "2) Все коварные граничные случаи из условия и ошибок выше.\n"
                            "3) Как именно избежать зафиксированных ошибок."
                        ),
                    })
                    plan_req["messages"] = plan_msgs
                    plan_req["loop_passes"] = 2
                    plan_req["temperature"] = 0.0
                    plan_req["max_tokens"] = 450
                    plan_req["chat_template_kwargs"] = {"enable_thinking": False}
                    plan_req["enable_thinking"] = False
                    _, plan_resp, _ = executor(plan_req, target_profile)
                    plan_txt = _extract_content(plan_resp)
                    if plan_txt:
                        msgs_k.append({"role": "assistant", "content": plan_txt})
                        msgs_k.append({
                            "role": "user",
                            "content": "Отлично. Теперь строго по этому плану напиши полный, чистый, рабочий код/патч без лишнего текста.",
                        })
                    elif error_only_cards:
                        msgs_k.append({"role": "user", "content": "\n".join(["[SPROUT CHECKPOINT ROLLBACK — ERROR-ONLY]"] + [f"- Попытка #{fi}: `{c}`" for fi, c in enumerate(error_only_cards[-2:], 1)])})
                elif (error_only_cards or compact_failures) and not (is_loop_t2_branch and b_idx == 1 and loop_clean_first):
                    # SPROUT v3.2 Branch 3: Error-Only Rollback (NO raw code fingerprint -> zero Branch-0 anchoring!)
                    cards = (error_only_cards or compact_failures)[:2]
                    diag_lines = [
                        "[SPROUT CHECKPOINT ROLLBACK — ERROR-ONLY]",
                        "Предыдущие попытки не прошли автотесты. Ниже зафиксированные ошибки (без старого кода, чтобы избежать неверного шаблона):",
                    ]
                    for fi, fdesc in enumerate(cards, 1):
                        diag_lines.append(f"- Попытка #{fi}: `{fdesc}`")
                    diag_lines.append(
                        "Построй свежее, корректное решение с нуля, учитывая все граничные случаи и строго соблюдая формат."
                    )
                    msgs_k.append({"role": "user", "content": "\n".join(diag_lines)})

                req_k["messages"] = msgs_k
                if is_local_qwen:
                    if b_idx == 0:
                        req_k.setdefault("temperature", 0.0)
                        req_k["chat_template_kwargs"] = {"enable_thinking": False}
                        if target_profile == "fast":
                            req_k.setdefault("loop_passes", 1)
                    elif is_loop_t2_branch and (b_idx in (1, 2) or is_surgical_patch_branch or is_bounded_plan_branch):
                        # SPROUT v3.2 Tier-1B..E: Greedy Native 56-layer Loop-DFlash2 T=2 on SAME resident model (0 ms reload!)
                        req_k["loop_passes"] = 2
                        req_k["temperature"] = 0.0
                        req_k["chat_template_kwargs"] = {"enable_thinking": False}
                        req_k["enable_thinking"] = False
                    elif b_idx < tier_branches - 1 or not think_on_retry:
                        if is_loop_t2_branch:
                            req_k["loop_passes"] = 2
                        req_k["temperature"] = min(0.55, 0.20 + 0.10 * b_idx)
                        req_k["chat_template_kwargs"] = {"enable_thinking": False}
                    else:
                        if is_loop_t2_branch:
                            req_k["loop_passes"] = 2
                        req_k["temperature"] = 0.2
                        req_k["chat_template_kwargs"] = {"enable_thinking": True}
                        req_k["max_tokens"] = max(int(req_k.get("max_tokens") or 1024), 4096)
                else:
                    req_k.pop("chat_template_kwargs", None)
                    req_k.pop("loop_passes", None)
                    req_k.setdefault("temperature", 0.0)
                    req_k["max_tokens"] = max(int(req_k.get("max_tokens") or 1024), 3072)

                st, resp_obj, extra_hdrs = executor(req_k, target_profile)
                content = _extract_content(resp_obj)
                ok, reason, code_used, files_written, early_pruned = _verify_candidate(content, st, resp_obj, workspace_dir)

                passed_cnt, failed_cnt = _parse_test_progress(reason)
                b_ms = round((time.perf_counter() - b_t0) * 1000, 1)
                branch_logs.append({
                    "tier": tier_idx + 1,
                    "profile": target_profile,
                    "branch": b_idx + 1,
                    "loop_passes": int(req_k.get("loop_passes") or 1),
                    "parallel_wave": False,
                    "synthesis": is_synth_branch,
                    "early_pruned": early_pruned,
                    "passed_tests": passed_cnt,
                    "failed_tests": failed_cnt,
                    "thinking": bool((req_k.get("chat_template_kwargs") or {}).get("enable_thinking", False)),
                    "temperature": req_k.get("temperature"),
                    "http_status": st,
                    "ok": ok,
                    "reason": reason,
                    "files_written": files_written,
                    "wall_ms": b_ms,
                    "cloud_model": extra_hdrs.get("X-DSE-Cloud-Model"),
                })

                final_resp = resp_obj
                final_profile = target_profile
                final_reason = reason

                if ok:
                    final_ok = True
                    break

                fp = _compact_code_fingerprint(code_used) if code_used else ""
                err_one_line = " | ".join(reason.splitlines()[-4:])[:280]
                if "TIMEOUT" in err_one_line.upper():
                    err_one_line += " (check infinite loop, 0-based bit/index step, or algorithmic complexity)"
                if err_one_line not in error_only_cards:
                    error_only_cards.append(err_one_line)
                if code_used:
                    last_failed_code = code_used
                    last_failed_err = err_one_line
                compact_failures.append(f"ошибка `{err_one_line}`" + (f" (подход: {fp[:100]})" if fp else ""))
                if not early_pruned and code_used:
                    partial_candidates.append({
                        "passed": passed_cnt,
                        "failed": failed_cnt,
                        "err": err_one_line[:180],
                        "snippet": content[:900],
                    })

            if final_ok:
                break

        # If workspace mode failed on all branches, leave workspace clean at checkpoint 0
        if not final_ok and snap_dir is not None and workspace_dir is not None:
            _restore_workspace(workspace_dir, snap_dir)
            rollbacks += 1
    finally:
        if snap_dir is not None:
            shutil.rmtree(snap_dir, ignore_errors=True)

    raw_first_ok = bool(branch_logs and branch_logs[0]["ok"])
    repaired_by_sprout = final_ok and not raw_first_ok and final_profile == chain[0]
    repaired_by_loop_t2 = bool(repaired_by_sprout and branch_logs and branch_logs[-1].get("loop_passes") == 2)
    escalated = final_ok and final_profile != chain[0]

    result = {
        "ok": final_ok,
        "raw_pass_at_1": raw_first_ok,
        "repaired_by_sprout": repaired_by_sprout,
        "repaired_by_loop_t2": repaired_by_loop_t2,
        "escalated": escalated,
        "winning_profile": final_profile if final_ok else None,
        "total_branches": len(branch_logs),
        "workspace_rollbacks": rollbacks,
        "reason": final_reason,
        "wall_ms": round((time.perf_counter() - t0) * 1000, 1),
        "branches": branch_logs,
        "response": final_resp,
    }

    if log_traj and (repaired_by_sprout or escalated or not final_ok):
        try:
            win_txt = _redact_secrets(
                (((final_resp.get("choices") or [{}])[0].get("message") or {}).get("content") or "")
            )
            safe_msgs = [
                {"role": m.get("role", "user"), "content": _redact_secrets(str(m.get("content") or ""))}
                for m in base_msgs
            ]
            rec = {
                "ts": time.time(),
                "ok": final_ok,
                "raw_pass_at_1": raw_first_ok,
                "repaired_by_sprout": repaired_by_sprout,
                "escalated": escalated,
                "winning_profile": result["winning_profile"],
                "branches": branch_logs,
                "messages": safe_msgs,
                "winning_content": win_txt,
            }
            with SPROUT_LOG_FILE.open("a", encoding="utf-8") as sf:
                sf.write(json.dumps(rec, ensure_ascii=False) + "\n")
            if repaired_by_sprout and final_ok:
                # High-signal verified fail->repair trajectory for future Same-Origin OPSD / Multi-Turn RL flywheel!
                with SPROUT_FLYWHEEL_FILE.open("a", encoding="utf-8") as ff:
                    ff.write(json.dumps(rec, ensure_ascii=False) + "\n")
        except Exception:
            pass

    return result
