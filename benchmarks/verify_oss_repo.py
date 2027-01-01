#!/usr/bin/env python3
"""Deterministic clean-room CI verifier for Dumbrao Silicon Engine (DSE v3.1)."""
from __future__ import annotations

import pathlib
import py_compile
import re
import subprocess
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent

FORBIDDEN_PATTERNS = [
    r"hstgr\.cloud",
    r"31\.97\.199",
    r"/Users/mac/",
    r"com\.pavel\.local-llm",
    r"sk-[A-Za-z0-9]{20,}",
    r"ghp_[A-Za-z0-9]{20,}",
    r"gho_[A-Za-z0-9]{20,}",
    r"AIza[0-9A-Za-z\-_]{20,}",
    r"(?i)\b(?:SavorHeart|PlusVibe|LecAPI|UnoRouter|BeatAPI|Lingsuan|Yiciyuang|Cubence)\b",
]


def main() -> int:
    errors: list[str] = []

    # 1. No committed __pycache__ or .pyc bytecode
    for pyc in sorted(ROOT.rglob("*.pyc")):
        if ".git/" not in str(pyc):
            errors.append(f"Committed bytecode found: {pyc.relative_to(ROOT)}")

    # 2. Syntax check all Python files in-memory (no .pyc writes!) + portable shebangs
    for pf in sorted(ROOT.rglob("*.py")):
        try:
            src_txt = pf.read_text(encoding="utf-8")
            compile(src_txt, str(pf), "exec")
        except Exception as e:
            errors.append(f"compile failed for {pf.relative_to(ROOT)}: {e}")
        first = src_txt.splitlines()[:1]
        if first and first[0].startswith("#!") and first[0].strip() != "#!/usr/bin/env python3":
            errors.append(f"Non-portable shebang in {pf.relative_to(ROOT)}: {first[0]}")

    # 3. Clean-room standalone import test of all 10 dse_v2 modules (must NOT depend on private host modules)
    imp_cmd = [
        sys.executable, "-B", "-c",
        "import sys; sys.path.insert(0, 'engine'); "
        "import dse_v2.office_pack, dse_v2.engram_memory, dse_v2.dse_doctor, "
        "dse_v2.secret_guard, dse_v2.advisor_bridge, dse_v2.sprout_agent, "
        "dse_v2.sprout_v4_oracle, dse_v2.flywheel_telemetry, dse_v2.council_ask, dse_v2.autopilot; "
        "print('ALL_10_DSE_V2_IMPORTED_OK')",
    ]
    proc = subprocess.run(imp_cmd, cwd=str(ROOT), capture_output=True, text=True)
    if proc.returncode != 0 or "ALL_10_DSE_V2_IMPORTED_OK" not in proc.stdout:
        errors.append(f"Clean-room dse_v2 import failed: {proc.stderr or proc.stdout}")

    # 4. Verify all local Markdown links resolve
    for md in sorted(ROOT.rglob("*.md")):
        txt = md.read_text(encoding="utf-8", errors="ignore")
        for m in re.finditer(r"\[[^\]]+\]\(([^)]+)\)", txt):
            href = m.group(1).strip()
            if not href or href.startswith(("http://", "https://", "#", "mailto:")):
                continue
            target = (md.parent / href.split("#")[0]).resolve()
            if not target.exists():
                errors.append(f"Broken link in {md.relative_to(ROOT)}: {href}")

    # 5. Verify zero forbidden private hostnames, /Users/mac paths, or live secrets
    for f in sorted(ROOT.rglob("*")):
        if not f.is_file() or f.name == "verify_oss_repo.py" or ".git/" in str(f):
            continue
        if f.suffix in (".png", ".jpg", ".safetensors", ".gguf"):
            errors.append(f"Unexpected binary/weight file committed: {f.relative_to(ROOT)}")
            continue
        if f.suffix == ".patch":
            continue
        txt = f.read_text(encoding="utf-8", errors="ignore")
        for pat in FORBIDDEN_PATTERNS:
            if re.search(pat, txt):
                errors.append(f"Forbidden pattern {pat!r} matched in {f.relative_to(ROOT)}")

    if errors:
        print("FAILED OSS REPO VERIFICATION:")
        for e in errors:
            print(" -", e)
        return 1

    print("PASS: All Python files compiled, all 10 dse_v2 modules imported standalone, all Markdown links resolved, 0 bytecode, 0 forbidden patterns, 0 weights.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
