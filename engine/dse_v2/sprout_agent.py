#!/usr/bin/env python3
"""
DSE v3.1 — SPROUT Paired Context + Workspace/Git Checkpointing & H8 Verifier-Repair Engine.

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
ENGINE_DIR = HOME / "01-AI-Office" / "Engine"
SPROUT_LOG_FILE = ENGINE_DIR / "sprout_trajectories.jsonl"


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
    Apply file writes formatted as:
      ### FILE: path/to/file.py
      ```python
      ...
      ```
    Restricted strictly inside workspace_dir (no path traversal).
    """
    written: list[str] = []
    root = workspace_dir.resolve()
    pat = re.compile(r"###\s*FILE:\s*([^\n]+)\n```[a-zA-Z0-9_\-]*\n(.*?)```", re.S)
    for m in pat.finditer(content):
        rel = m.group(1).strip().strip("`").strip()
        body = m.group(2)
        target = (root / rel).resolve()
        if not str(target).startswith(str(root) + os.sep) and target != root:
            continue
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(body, encoding="utf-8")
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
    max_branches = max(1, min(6, int(payload.get("max_branches") or 3)))
    chain = list(payload.get("escalate_chain") or ["fast"])
    think_on_retry = bool(payload.get("enable_thinking_on_retry", True))
    log_traj = bool(payload.get("log_trajectory", True))

    workspace_dir = Path(ws_str).resolve() if ws_str else None
    snap_dir: Path | None = None
    if workspace_dir and workspace_dir.is_dir():
        snap_dir = _snapshot_workspace(workspace_dir)

    branch_logs: list[dict[str, Any]] = []
    compact_failures: list[str] = []
    final_ok = False
    final_resp: dict[str, Any] = {}
    final_profile = chain[0]
    final_reason = "No attempts executed"
    rollbacks = 0

    try:
        for tier_idx, target_profile in enumerate(chain):
            tier_branches = max_branches if tier_idx == 0 else 1
            for b_idx in range(tier_branches):
                b_t0 = time.perf_counter()
                if snap_dir is not None and workspace_dir is not None and (tier_idx > 0 or b_idx > 0):
                    _restore_workspace(workspace_dir, snap_dir)
                    rollbacks += 1

                # SPROUT paired context checkpoint: always start from CLEAN base_msgs (KV prefix preserved!)
                req_k = copy.deepcopy(base_req)
                msgs_k = copy.deepcopy(base_msgs)
                is_local_qwen = target_profile in ("fast", "fast-omlx")
                if compact_failures:
                    # Inject ONLY compact diagnosis card from rolled-back attempts (zero context bloat!)
                    diag_lines = [
                        "[SPROUT CHECKPOINT ROLLBACK]",
                        "Предыдущие ветки откатились к чистому состоянию после провала автотестов. НЕ повторяй эти ошибки:",
                    ]
                    for fi, fdesc in enumerate(compact_failures[-3:], 1):
                        diag_lines.append(f"- Ветка #{fi}: {fdesc}")
                    diag_lines.append(
                        "Построй свежее, корректное решение с нуля, учитывая все граничные случаи и строго соблюдая формат."
                    )
                    msgs_k.append({"role": "user", "content": "\n".join(diag_lines)})

                req_k["messages"] = msgs_k
                if is_local_qwen:
                    # Adaptive SPROUT branch schedule: Branch 0 greedy fast -> Branch 1 slight temp -> Branch 2+ thinking!
                    if b_idx == 0:
                        req_k.setdefault("temperature", 0.0)
                        req_k["chat_template_kwargs"] = {"enable_thinking": False}
                    elif b_idx < tier_branches - 1 or not think_on_retry:
                        req_k["temperature"] = 0.25
                        req_k["chat_template_kwargs"] = {"enable_thinking": False}
                    else:
                        req_k["temperature"] = 0.2
                        req_k["chat_template_kwargs"] = {"enable_thinking": True}
                        req_k["max_tokens"] = max(int(req_k.get("max_tokens") or 1024), 2048)
                else:
                    req_k.pop("chat_template_kwargs", None)
                    req_k.setdefault("temperature", 0.0)
                    req_k["max_tokens"] = max(int(req_k.get("max_tokens") or 1024), 3072)

                st, resp_obj, extra_hdrs = executor(req_k, target_profile)
                content = (((resp_obj.get("choices") or [{}])[0].get("message") or {}).get("content") or "")
                files_written: list[str] = []

                if st != 200:
                    ok, reason = False, f"HTTP {st}: {str(resp_obj.get('error') or '')[:200]}"
                    code_used = ""
                elif workspace_dir and verify_cmd:
                    files_written = _apply_file_blocks(workspace_dir, content)
                    if not files_written:
                        ok, reason = False, "No ### FILE: blocks found in model output"
                    else:
                        ok, reason = _run_workspace_cmd(workspace_dir, verify_cmd)
                    code_used = content[:400]
                elif tests:
                    ok, reason, code_used = run_python_verifier(content, tests)
                else:
                    ok, reason, code_used = (bool(content.strip()), "OK" if content.strip() else "Empty output", content)

                b_ms = round((time.perf_counter() - b_t0) * 1000, 1)
                branch_logs.append({
                    "tier": tier_idx + 1,
                    "profile": target_profile,
                    "branch": b_idx + 1,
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

                # Record compact diagnosis for the next rolled-back branch
                fp = _compact_code_fingerprint(code_used) if code_used else ""
                err_one_line = " | ".join(reason.splitlines()[-3:])[:260]
                compact_failures.append(f"ошибка `{err_one_line}`" + (f" (подход: {fp[:100]})" if fp else ""))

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
    escalated = final_ok and final_profile != chain[0]

    result = {
        "ok": final_ok,
        "raw_pass_at_1": raw_first_ok,
        "repaired_by_sprout": repaired_by_sprout,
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
            with SPROUT_LOG_FILE.open("a", encoding="utf-8") as sf:
                sf.write(json.dumps({
                    "ts": time.time(),
                    "ok": final_ok,
                    "raw_pass_at_1": raw_first_ok,
                    "repaired_by_sprout": repaired_by_sprout,
                    "escalated": escalated,
                    "winning_profile": result["winning_profile"],
                    "branches": branch_logs,
                    "messages": base_msgs,
                    "winning_content": (((final_resp.get("choices") or [{}])[0].get("message") or {}).get("content") or ""),
                }, ensure_ascii=False) + "\n")
        except Exception:
            pass

    return result
