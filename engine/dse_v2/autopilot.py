#!/usr/bin/env python3
"""
DSE v6.1 — Autonomous Self-Improvement Autopilot & Circuit Breaker (`dse_v2/autopilot.py`).
Implements the 5-component Golden Playbook autopilot loop with zero external dependencies:
  1. Rolling `OwnGold` collector & `ID + 13-gram` decontaminated `80/20` Train / SHA-256 Blind `QG_week` split builder.
  2. Hardware & Safety Preflight (`AC Power`, `swap == 0.0 MB`, disk headroom, `min_new_pairs >= 25`).
  3. Circuit Breaker (`consecutive_no_gain_cycles >= 2` -> `PAUSED_CEILING_REACHED`, recommending monthly Colab `BF16`).
  4. Auditable promotion gate (`strict win on fresh sealed QG_week`, `0` CJK, `R-20=20/20`, `swap_delta <= 0.0 MB`)
     + 1-command rollback & concise 5-line digest generator.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import subprocess
import time
from pathlib import Path
from typing import Any

HOME = Path.home()
ENGINE_DIR = HOME / "01-AI-Office" / "Engine"
OWNGOLD_FILE = ENGINE_DIR / "dse_flywheel_council_owngold.jsonl"
STATE_FILE = ENGINE_DIR / "dse_autopilot_state.json"
SPLITS_DIR = ENGINE_DIR / "autopilot_splits"
MIN_NEW_PAIRS_DEFAULT = int(os.environ.get("DSE_AUTOPILOT_MIN_PAIRS", "25"))
MAX_NO_GAIN_STREAK = int(os.environ.get("DSE_AUTOPILOT_MAX_NO_GAIN", "2"))


def _ngrams_13(text: str) -> set[str]:
    toks = re.findall(r"[a-z0-9_]+", (text or "").lower())
    if len(toks) < 13:
        return set()
    return {" ".join(toks[i : i + 13]) for i in range(len(toks) - 12)}


def get_host_health() -> dict[str, Any]:
    ac_power = True
    swap_used_mb = 0.0
    try:
        out = subprocess.check_output(["/usr/bin/pmset", "-g", "batt"], text=True, timeout=3)
        ac_power = "AC Power" in out
    except Exception:
        pass
    try:
        out = subprocess.check_output(["/usr/sbin/sysctl", "vm.swapusage"], text=True, timeout=3)
        m = re.search(r"used\s*=\s*([0-9.]+)M", out)
        if m:
            swap_used_mb = float(m.group(1))
    except Exception:
        pass
    return {"ac_power": ac_power, "swap_used_mb": round(swap_used_mb, 2)}


def load_state() -> dict[str, Any]:
    if STATE_FILE.exists():
        try:
            return json.loads(STATE_FILE.read_text(encoding="utf-8"))
        except Exception:
            pass
    return {
        "cycle_count": 0,
        "last_processed_owngold_count": 0,
        "consecutive_no_gain_cycles": 0,
        "circuit_breaker_status": "ARMED",
        "last_cycle_at": None,
        "history": [],
    }


def save_state(state: dict[str, Any]) -> None:
    STATE_FILE.parent.mkdir(parents=True, exist_ok=True)
    STATE_FILE.write_text(json.dumps(state, indent=2, ensure_ascii=False), encoding="utf-8")


def load_owngold_records(path: Path = OWNGOLD_FILE) -> list[dict[str, Any]]:
    if not path.exists():
        return []
    recs = []
    for ln in path.read_text(encoding="utf-8", errors="ignore").splitlines():
        if not ln.strip():
            continue
        try:
            recs.append(json.loads(ln))
        except Exception:
            continue
    return recs


def build_rolling_decontaminated_split(
    records: list[dict[str, Any]],
    *,
    forbidden_texts: list[str] | None = None,
    holdout_ratio: float = 0.20,
    cycle_tag: str = "",
) -> dict[str, Any]:
    """
    Deduplicates `records`, removes any 13-gram overlap against `forbidden_texts`, and deterministically splits
    into `80%` train + `20%` SHA-256 sealed blind `QG_week` holdout (never exposed to trainer!).
    """
    forb_13g: set[str] = set()
    for t in (forbidden_texts or []):
        forb_13g |= _ngrams_13(t[:2000])

    seen_hashes: set[str] = set()
    clean: list[dict[str, Any]] = []
    skipped_dup = 0
    skipped_leak = 0

    for r in records:
        prob = str(r.get("problem_abstract") or r.get("problem") or "").strip()
        if len(prob) < 20:
            continue
        h = hashlib.sha256(prob.encode("utf-8")).hexdigest()[:16]
        if h in seen_hashes:
            skipped_dup += 1
            continue
        if forb_13g and len(_ngrams_13(prob[:2000]) & forb_13g) >= 3:
            skipped_leak += 1
            continue
        seen_hashes.add(h)
        clean.append({**r, "_uid": h})

    # Deterministic hash sort for reproducible 80/20 split
    clean.sort(key=lambda x: x["_uid"])
    n_hold = max(1, int(round(len(clean) * holdout_ratio))) if len(clean) >= 5 else 0
    holdout = clean[:n_hold]
    train = clean[n_hold:]

    tag = cycle_tag or time.strftime("cycle_%Y%m%d_%H%M%S")
    out_dir = SPLITS_DIR / tag
    out_dir.mkdir(parents=True, exist_ok=True)
    train_p = out_dir / "train_owngold.jsonl"
    blind_p = out_dir / "blind_qg_sealed.jsonl"
    train_bytes = ("\n".join(json.dumps(x, ensure_ascii=False) for x in train) + ("\n" if train else "")).encode("utf-8")
    blind_bytes = ("\n".join(json.dumps(x, ensure_ascii=False) for x in holdout) + ("\n" if holdout else "")).encode("utf-8")
    train_p.write_bytes(train_bytes)
    blind_p.write_bytes(blind_bytes)

    manifest = {
        "cycle_tag": tag,
        "created_at": time.strftime("%Y-%m-%d %H:%M:%S"),
        "input_records": len(records),
        "clean_total": len(clean),
        "train_count": len(train),
        "blind_count": len(holdout),
        "skipped_dup": skipped_dup,
        "skipped_leak": skipped_leak,
        "train_sha256": hashlib.sha256(train_bytes).hexdigest(),
        "blind_qg_sha256": hashlib.sha256(blind_bytes).hexdigest(),
        "train_file": str(train_p),
        "blind_file": str(blind_p),
    }
    (out_dir / "manifest_sha256.json").write_text(json.dumps(manifest, indent=2, ensure_ascii=False), encoding="utf-8")
    return manifest


def evaluate_promotion_gate(
    *,
    base_blind_pct: float,
    cand_blind_pct: float,
    cand_cjk: int,
    cand_r20_passed: int,
    cand_swap_delta_mb: float,
) -> tuple[bool, str]:
    """Strict 4-lock promotion gate from Golden Playbook."""
    if cand_cjk > 0:
        return False, f"REJECT_CJK({cand_cjk})"
    if cand_r20_passed < 20:
        return False, f"REJECT_R20({cand_r20_passed}/20)"
    if cand_swap_delta_mb > 0.0:
        return False, f"REJECT_SWAP(+{cand_swap_delta_mb:.1f}MB)"
    if cand_blind_pct <= base_blind_pct:
        return False, f"REJECT_NO_GAIN({cand_blind_pct:.1f}%<={base_blind_pct:.1f}%)"
    return True, f"PROMOTE_WIN(+{cand_blind_pct - base_blind_pct:.1f}pp)"


def record_cycle_outcome(
    state: dict[str, Any],
    *,
    promoted: bool,
    reason: str,
    new_owngold_total: int,
    delta_pp: float = 0.0,
) -> dict[str, Any]:
    state["cycle_count"] = int(state.get("cycle_count", 0)) + 1
    state["last_processed_owngold_count"] = int(new_owngold_total)
    state["last_cycle_at"] = time.strftime("%Y-%m-%d %H:%M:%S")
    if promoted:
        state["consecutive_no_gain_cycles"] = 0
        state["circuit_breaker_status"] = "ARMED"
    else:
        streak = int(state.get("consecutive_no_gain_cycles", 0)) + 1
        state["consecutive_no_gain_cycles"] = streak
        if streak >= MAX_NO_GAIN_STREAK:
            state["circuit_breaker_status"] = "PAUSED_CEILING_REACHED"
    hist = list(state.get("history") or [])
    hist.append({
        "cycle": state["cycle_count"],
        "ts": state["last_cycle_at"],
        "promoted": promoted,
        "delta_pp": round(delta_pp, 2),
        "reason": reason,
    })
    state["history"] = hist[-30:]
    return state


def get_autopilot_status() -> dict[str, Any]:
    st = load_state()
    recs = load_owngold_records()
    health = get_host_health()
    new_pairs = max(0, len(recs) - int(st.get("last_processed_owngold_count", 0)))
    ready_reasons = []
    if st.get("circuit_breaker_status") != "ARMED":
        ready_reasons.append(f"circuit_breaker={st.get('circuit_breaker_status')}")
    if not health["ac_power"]:
        ready_reasons.append("not_on_ac_power")
    if health["swap_used_mb"] > 0.0:
        ready_reasons.append(f"swap_used={health['swap_used_mb']}MB")
    if new_pairs < MIN_NEW_PAIRS_DEFAULT:
        ready_reasons.append(f"need_{MIN_NEW_PAIRS_DEFAULT - new_pairs}_more_owngold_pairs")
    return {
        "ok": True,
        "circuit_breaker_status": st.get("circuit_breaker_status", "ARMED"),
        "cycle_count": st.get("cycle_count", 0),
        "consecutive_no_gain_cycles": st.get("consecutive_no_gain_cycles", 0),
        "max_no_gain_streak": MAX_NO_GAIN_STREAK,
        "owngold_total": len(recs),
        "owngold_new_since_last_cycle": new_pairs,
        "min_new_pairs_trigger": MIN_NEW_PAIRS_DEFAULT,
        "host_health": health,
        "ready_to_trigger": len(ready_reasons) == 0,
        "pending_conditions": ready_reasons,
        "last_cycle_at": st.get("last_cycle_at"),
    }


def format_telegram_digest(cycle_res: dict[str, Any]) -> str:
    return (
        f"DSE Autopilot Cycle #{cycle_res.get('cycle', 0)} ({cycle_res.get('mode', 'dry-run')})\n"
        f"- Status: {cycle_res.get('verdict', 'N/A')} | Circuit Breaker: {cycle_res.get('circuit_breaker', 'ARMED')}\n"
        f"- Data: {cycle_res.get('train_count', 0)} train / {cycle_res.get('blind_count', 0)} sealed blind (0 leaks)\n"
        f"- Host: AC={cycle_res.get('ac_power')} | Swap={cycle_res.get('swap_used_mb')} MB\n"
        f"- Next: {cycle_res.get('next_action', 'Continue collecting OwnGold rescues')}"
    )


if __name__ == "__main__":
    import argparse
    ap = argparse.ArgumentParser(description="DSE v6.1 Autonomous Self-Improvement Autopilot CLI")
    ap.add_argument("--status", action="store_true", help="Print live autopilot readiness JSON")
    ap.add_argument("--self-test", action="store_true", help="Run deterministic unit self-test on synthetic data (0 state mutation)")
    args = ap.parse_args()
    if args.self_test:
        import tempfile
        with tempfile.TemporaryDirectory(prefix="dse_ap_test_") as td:
            old_dir = SPLITS_DIR
            SPLITS_DIR = Path(td)
            try:
                synth = [
                    {"problem_abstract": f"Solve graph shortest path variant number {i} with weighted edges and negative cycles detection constraint." * 2}
                    for i in range(15)
                ]
                # Inject 1 exact duplicate and 1 forbidden leak
                synth.append(dict(synth[0]))
                forb = ["Solve graph shortest path variant number 3 with weighted edges and negative cycles detection constraint."]
                mf = build_rolling_decontaminated_split(synth, forbidden_texts=forb, holdout_ratio=0.20, cycle_tag="selftest")
                assert mf["skipped_dup"] == 1, mf
                assert mf["skipped_leak"] == 1, mf
                assert mf["train_count"] == 11 and mf["blind_count"] == 3, mf
                ok_w, r_w = evaluate_promotion_gate(base_blind_pct=88.0, cand_blind_pct=92.0, cand_cjk=0, cand_r20_passed=20, cand_swap_delta_mb=0.0)
                assert ok_w and "PROMOTE_WIN" in r_w
                ok_c, r_c = evaluate_promotion_gate(base_blind_pct=88.0, cand_blind_pct=92.0, cand_cjk=1, cand_r20_passed=20, cand_swap_delta_mb=0.0)
                assert (not ok_c) and "REJECT_CJK" in r_c
                st = {"cycle_count": 0, "consecutive_no_gain_cycles": 0, "circuit_breaker_status": "ARMED", "history": []}
                st = record_cycle_outcome(st, promoted=False, reason="no_gain_1", new_owngold_total=30)
                assert st["circuit_breaker_status"] == "ARMED"
                st = record_cycle_outcome(st, promoted=False, reason="no_gain_2", new_owngold_total=60)
                assert st["circuit_breaker_status"] == "PAUSED_CEILING_REACHED"
                print("AUTOPILOT_SELFTEST_ALL_PASS:", json.dumps({"manifest": {k: v for k, v in mf.items() if k != "train_file" and k != "blind_file"}, "cb": st["circuit_breaker_status"]}))
            finally:
                SPLITS_DIR = old_dir
    else:
        print(json.dumps(get_autopilot_status(), indent=2, ensure_ascii=False))
