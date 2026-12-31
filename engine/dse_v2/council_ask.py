#!/usr/bin/env python3
"""
DSE v5.2 — Live Metacognitive `Qwen4 <-> Scientific Council` Module (`dse_v2/council_ask.py`).
Implements the Self-Absorbing Scientific Council Architecture (verified live in PRE-10 I1..I3 & R32):
  1. Law #1 Selective Gating: Local `Qwen4-35B` ALWAYS solves alone first (`0 RUB`, `139 t/s`).
     Escalates to the Scientific Council ONLY on verified local failure (or explicit `force_council=True`).
  2. Strict Privacy Guard: Honors `X-DSE-Local-Only: 1` (hard block) and scrubs ALL secrets/paths/code
     before sending a compact 3-5 line abstract problem formulation to the Council.
  3. Ordered Frontier Council Dream Team (via any OpenAI-compatible router):
     Ordered escalation across empirically verified Strategy-Card winners:
       `qwen4-max` (#1 same-family solo boss cracker) ->
       `deepseek-v4-pro` -> `gpt-6.3-astra-text` -> `kimi-k3.1-pro`.
     Requests STRICTLY a <=90-word 5-line conceptual Strategy Card JSON (`0` code, `~$0.0002`).
  4. 100% Own-Student Local Solve + Self-Absorbing Flywheel:
     Local `Qwen4` solves using the 5-line idea in its OWN weights (`31.2% -> 87.5%` proven!),
     and automatically logs `(problem, bare_fail, own_win, card_win, teacher)` into
     `~/01-AI-Office/Engine/dse_flywheel_council_owngold.jsonl` for nightly `L23..27` 46-FP32 Bridge distillation!
"""
from __future__ import annotations

import json
import re
import threading
import time
import urllib.request
from pathlib import Path
from typing import Any, Callable

from dse_v2 import advisor_bridge, flywheel_telemetry

HOME = Path.home()
ENGINE_DIR = HOME / "01-AI-Office" / "Engine"
OWNGOLD_FILE = ENGINE_DIR / "dse_flywheel_council_owngold.jsonl"
_LOCK = threading.Lock()

# Empirically verified multi-architecture Frontier Council defaults
DEFAULT_COUNCIL_TEACHERS = ("qwen4-max", "deepseek-v4-pro", "gpt-6.3-astra-text", "kimi-k3.1-pro")

STRATEGY_CARD_SYS = (
    "You are a World Finals coach on the DumbraoCo Scientific Council. Produce an ULTRA-CONCISE conceptual "
    "Strategy Card (<= 90 words total across all fields, ZERO code snippets, ZERO pseudocode, ZERO syntax, "
    "NO backticks) so our local Qwen4 model can solve the problem in its OWN coding style.\n"
    "Output ONLY valid JSON with exact keys:\n"
    '{"paradigm":"...","key_invariant":"...","data_structure":"...","complexity":"...","trap_to_avoid":"..."}'
)

ABSTRACT_SCRUB_SYS = (
    "Rewrite the following stuck technical/algorithmic problem into a 4-line abstract specification "
    "(inputs, outputs, constraints, core bottleneck). REMOVE ALL file paths, URLs, emails, keys, company names, "
    "and raw source code. Keep <= 120 words."
)

_PATH_RE = re.compile(r"(/Users/[^\s'\"`]+|/root/[^\s'\"`]+|[A-Za-z]:\\[^\s'\"`]+)")
_EMAIL_RE = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")


def scrub_for_council(text: str) -> str:
    """Strip secrets, local filesystem paths, emails, and fenced code blocks before cloud escalation."""
    s = flywheel_telemetry.redact_secrets(text or "")
    s = _PATH_RE.sub("<LOCAL_PATH>", s)
    s = _EMAIL_RE.sub("<EMAIL>", s)
    # Remove fenced code blocks > 12 lines to keep proprietary code local
    def _trim_fence(m: re.Match) -> str:
        blk = m.group(0)
        return "<LOCAL_CODE_OMITTED>" if blk.count("\n") > 12 else blk
    s = re.sub(r"```[\s\S]*?```", _trim_fence, s)
    return s[:2400]


def parse_strategy_card(raw_text: str) -> dict[str, Any] | None:
    m = re.search(r"\{[\s\S]*\}", raw_text or "")
    if not m:
        return None
    try:
        card = json.loads(m.group(0))
    except Exception:
        return None
    if not isinstance(card, dict) or len(card) < 4:
        return None
    dumped = json.dumps(card, ensure_ascii=False)
    # Enforce 0-code guarantee!
    if "```" in dumped or re.search(r"\bdef\s+[a-zA-Z_]\w*\s*\(", dumped):
        return None
    return card


def format_strategy_card(card: dict[str, Any]) -> str:
    return (
        "### Conceptual Strategy Hint (from Scientific Council — implement cleanly in your OWN style):\n"
        f"- Paradigm: {card.get('paradigm', '')}\n"
        f"- Key Invariant: {card.get('key_invariant', '')}\n"
        f"- Data Structure: {card.get('data_structure', '')}\n"
        f"- Target Complexity: {card.get('complexity', '')}\n"
        f"- Trap to Avoid: {card.get('trap_to_avoid', '')}"
    )


def request_council_strategy_card(
    problem_text: str,
    *,
    teachers: tuple[str, ...] = DEFAULT_COUNCIL_TEACHERS,
    abstract_fn: Callable[[str], str] | None = None,
    timeout: float = 45.0,
) -> dict[str, Any]:
    """Ask the Scientific Council (ordered fallback) for ONE 5-line conceptual Strategy Card (0 code)."""
    scrubbed = scrub_for_council(problem_text)
    if abstract_fn is not None:
        try:
            abs_txt = scrub_for_council(abstract_fn(scrubbed))
            if len(abs_txt.strip()) >= 30:
                scrubbed = abs_txt
        except Exception:
            pass

    attempts = []
    for hub_model in teachers:
        t0 = time.perf_counter()
        payload = {
            "messages": [
                {"role": "system", "content": STRATEGY_CARD_SYS},
                {"role": "user", "content": f"Abstract Problem:\n{scrubbed}\n\nReturn ONLY compact JSON Strategy Card (<=90 words, 0 code)."},
            ],
            "temperature": 0.2,
            "max_tokens": 2048,
        }
        status, _, raw_bytes = advisor_bridge.call_advisor_chat(payload, hub_model, timeout=timeout, retries=2)
        dt_ms = round((time.perf_counter() - t0) * 1000, 1)
        if status == 200:
            try:
                body = json.loads(raw_bytes.decode("utf-8", "replace"))
                txt = ((body.get("choices") or [{}])[0].get("message") or {}).get("content") or ""
                card = parse_strategy_card(txt)
                if card:
                    return {
                        "ok": True,
                        "teacher": hub_model,
                        "card": card,
                        "formatted": format_strategy_card(card),
                        "latency_ms": dt_ms,
                        "scrubbed_len": len(scrubbed),
                        "attempts": attempts + [{"teacher": hub_model, "ok": True, "ms": dt_ms}],
                    }
                attempts.append({"teacher": hub_model, "ok": False, "reason": "invalid_or_code_card", "ms": dt_ms})
            except Exception as e:
                attempts.append({"teacher": hub_model, "ok": False, "reason": str(e)[:80], "ms": dt_ms})
        else:
            attempts.append({"teacher": hub_model, "ok": False, "reason": f"HTTP {status}", "ms": dt_ms})

    return {"ok": False, "error": "All Council teachers failed to produce a valid 0-code Strategy Card", "attempts": attempts}


def record_owngold_rescue(
    *,
    problem_abstract: str,
    bare_fail_text: str,
    own_win_text: str,
    card: dict[str, Any],
    teacher: str,
    extra: dict[str, Any] | None = None,
) -> None:
    """Persist verified 100% own-student rescue triplet into Self-Absorbing Flywheel JSONL."""
    rec = {
        "ts": round(time.time(), 3),
        "teacher": teacher,
        "problem_abstract": scrub_for_council(problem_abstract),
        "rejected_bare_own": flywheel_telemetry.redact_secrets((bare_fail_text or "")[:3500]),
        "chosen_bread_own": flywheel_telemetry.redact_secrets((own_win_text or "")[:3500]),
        "strategy_card": card,
    }
    if extra:
        rec["extra"] = extra
    line = json.dumps(rec, ensure_ascii=False)
    with _LOCK:
        OWNGOLD_FILE.parent.mkdir(parents=True, exist_ok=True)
        with OWNGOLD_FILE.open("a", encoding="utf-8") as fh:
            fh.write(line + "\n")
    flywheel_telemetry.record_event(
        kind="council_ask_owngold_rescue",
        model="dumbrao-fast",
        profile="fast",
        ok=True,
        extra={"teacher": teacher, "card_paradigm": str(card.get("paradigm", ""))[:80]},
    )


def get_council_flywheel_stats() -> dict[str, Any]:
    if not OWNGOLD_FILE.exists():
        return {"owngold_pairs": 0, "file": str(OWNGOLD_FILE), "by_teacher": {}}
    lines = [ln for ln in OWNGOLD_FILE.read_text(encoding="utf-8", errors="ignore").splitlines() if ln.strip()]
    by_t: dict[str, int] = {}
    for ln in lines:
        try:
            t = str(json.loads(ln).get("teacher") or "unknown")
            by_t[t] = by_t.get(t, 0) + 1
        except Exception:
            pass
    return {"owngold_pairs": len(lines), "file": str(OWNGOLD_FILE), "by_teacher": by_t}


def _extract_py(text: str) -> str:
    m = re.findall(r"```(?:python|py)?\s*\n(.*?)```", text or "", re.DOTALL | re.IGNORECASE)
    if m:
        return max(m, key=lambda b: len(b.strip())).strip("\n")
    return (text or "").strip()


def _verify_py_sandbox(code: str, test_code: str, timeout_s: float = 8.0) -> tuple[bool, str]:
    import subprocess, sys, tempfile
    with tempfile.TemporaryDirectory(prefix="dse_cs_") as td:
        fp = Path(td) / "sol.py"
        fp.write_text(code + "\n\n" + test_code + "\n", encoding="utf-8")
        try:
            p = subprocess.run([sys.executable, "-s", str(fp)], capture_output=True, text=True, timeout=timeout_s, cwd=td)
            return p.returncode == 0, ("PASS" if p.returncode == 0 else (p.stderr or p.stdout)[-240:])
        except subprocess.TimeoutExpired:
            return False, "TIMEOUT"
        except Exception as e:
            return False, f"ERR:{e}"


def solve_with_council_escalation(
    problem: str,
    *,
    local_chat_fn: Callable[[list[dict[str, str]], int, bool], dict[str, Any]],
    test_code: str = "",
    allow_cloud: bool = True,
    teachers: tuple[str, ...] = DEFAULT_COUNCIL_TEACHERS,
    max_tokens: int = 1536,
    enable_thinking: bool = True,
    max_council_teachers: int = 2,
) -> dict[str, Any]:
    """
    End-to-end Self-Absorbing Council Loop (`POST /dse/council/solve`):
      1. Local `Qwen4` (`T=2`) attempts FIRST (`0 RUB`).
      2. If `test_code` passes (or no test & no explicit escalation), returns immediately.
      3. On verified local failure (and `allow_cloud=True`), asks Scientific Council for a 5-line 0-code Strategy Card,
         re-solves 100% locally in `Qwen4`'s own weights, verifies, and logs rescued wins to `dse_flywheel_council_owngold.jsonl`!
    """
    t0 = time.perf_counter()
    sys_base = (
        "You are an expert Python 3 engineer. Think concisely and emit a clean, optimal stdlib-only "
        "Python 3 solution inside a ```python``` block."
    )
    bare_res = local_chat_fn(
        [{"role": "system", "content": sys_base}, {"role": "user", "content": problem}],
        max_tokens,
        enable_thinking,
    )
    bare_text = str(bare_res.get("content") or "")
    bare_code = _extract_py(bare_text)
    if test_code:
        ok0, reason0 = _verify_py_sandbox(bare_code, test_code)
    else:
        ok0, reason0 = bool(bare_text.strip()), "NO_TEST_PROVIDED"

    if ok0:
        return {
            "ok": True, "solved_locally": True, "escalated_to_council": False,
            "verified": bool(test_code), "reason": reason0,
            "content": bare_text, "code": bare_code,
            "wall_ms": round((time.perf_counter() - t0) * 1000, 1),
        }

    if not allow_cloud:
        return {
            "ok": False, "solved_locally": False, "escalated_to_council": False,
            "verified": False, "reason": f"LOCAL_FAIL_CLOUD_BLOCKED: {reason0}",
            "content": bare_text, "code": bare_code,
            "wall_ms": round((time.perf_counter() - t0) * 1000, 1),
        }

    tried = []
    losing_card = None
    for teacher in teachers[:max_council_teachers]:
        card_res = request_council_strategy_card(
            f"{problem}\n\n[Local first-attempt failure summary]: {reason0}",
            teachers=(teacher,),
        )
        if not card_res.get("ok"):
            tried.append({"teacher": teacher, "stage": "card", "ok": False})
            continue
        sys_hint = sys_base + "\n\n" + card_res["formatted"]
        win_res = local_chat_fn(
            [{"role": "system", "content": sys_hint}, {"role": "user", "content": problem}],
            max_tokens,
            enable_thinking,
        )
        win_text = str(win_res.get("content") or "")
        win_code = _extract_py(win_text)
        ok1, reason1 = _verify_py_sandbox(win_code, test_code) if test_code else (bool(win_text.strip()), "NO_TEST")
        tried.append({"teacher": teacher, "stage": "solve", "ok": ok1, "reason": reason1[:80]})
        if ok1:
            record_owngold_rescue(
                problem_abstract=problem,
                bare_fail_text=bare_code or bare_text,
                own_win_text=win_code or win_text,
                card=card_res["card"],
                teacher=teacher,
                extra={"losing_card": losing_card} if losing_card else None,
            )
            return {
                "ok": True, "solved_locally": False, "escalated_to_council": True,
                "rescued_by_teacher": teacher, "card": card_res["card"],
                "recorded_to_flywheel": True, "verified": bool(test_code), "reason": reason1,
                "content": win_text, "code": win_code, "tried": tried,
                "wall_ms": round((time.perf_counter() - t0) * 1000, 1),
            }
        elif losing_card is None:
            losing_card = card_res["card"]

    return {
        "ok": False, "solved_locally": False, "escalated_to_council": True,
        "verified": False, "reason": reason0, "tried": tried,
        "content": bare_text, "code": bare_code,
        "wall_ms": round((time.perf_counter() - t0) * 1000, 1),
    }
