#!/usr/bin/env python3
"""Build clean, ZERO-DUPLICATE dmlx-Mixed checkpoint (Oracle A: 162 dense matrices in Q8_G64:
shared_expert + self_attn + linear_attn + ple, everything else 1-shot Q4_G64).
Symlinks all 16 PLE head safetensors (10.9 GiB, untouched), and rewrites the 6 backbone shards
with the 1,086 Q8_G64 tensors spliced in-place so NO duplicate keys exist across shards!
"""
from __future__ import annotations

import gc
import json
import os
import shutil
import time
from pathlib import Path

import mlx.core as mx

from fetch_q8_selective import match_families

FAMS = {"shared_expert", "self_attn", "linear_attn", "ple"}
BASE = Path(os.path.expanduser("~/01-AI-Office/Models/dmlx-models/Qwen4-35B-A3B-Unbound-1Shot-Q4g64"))
Q8_SRC = Path(os.path.expanduser("~/01-AI-Office/Models/hf-cache/nokeepai-q8-tier1-all7.safetensors"))
DST = Path(os.path.expanduser("~/01-AI-Office/Models/dmlx-models/Qwen4-35B-A3B-Unbound-dmlx-Mixed"))


def main() -> None:
    t0 = time.perf_counter()
    if DST.exists():
        shutil.rmtree(DST)
    DST.mkdir(parents=True, exist_ok=True)

    # Copy metadata & symlink the 16 PLE head tables (no overlap with Oracle A!)
    for p in BASE.iterdir():
        if p.name == "model.safetensors.index.json":
            continue
        if p.is_file():
            if p.name.startswith("ple-head-") and p.name.endswith(".safetensors"):
                os.symlink(p, DST / p.name)
            elif not p.name.endswith(".safetensors"):
                shutil.copy2(p, DST / p.name)

    # Load Q8 selective override dict (~2.77 GiB, keep only FAMS = 1.43 GiB)
    q8_all = mx.load(str(Q8_SRC))
    q8_map = {k: v for k, v in q8_all.items() if match_families(k, FAMS)}
    del q8_all
    gc.collect()
    print(f"[dmlx-mixed] Loaded {len(q8_map)} Q8_G64 tensors for Oracle A ({time.perf_counter()-t0:.1f}s)", flush=True)

    idx = json.loads((BASE / "model.safetensors.index.json").read_text(encoding="utf-8"))
    wmap: dict[str, str] = dict(idx["weight_map"])
    backbone_shards = sorted({fn for fn in wmap.values() if not fn.startswith("ple-head-")})

    replaced = 0
    for fn in backbone_shards:
        raw = mx.load(str(BASE / fn))
        out = {}
        for k, v in raw.items():
            if k in q8_map:
                out[k] = q8_map[k]
                replaced += 1
            else:
                out[k] = v
        mx.save_safetensors(str(DST / fn), out)
        del raw, out
        mx.clear_cache()
        gc.collect()
        print(f"  wrote {fn} ({time.perf_counter()-t0:.1f}s)", flush=True)

    idx["metadata"] = {"format": "dmlx-mixed-oracle-a-1shot-nodupe"}
    (DST / "model.safetensors.index.json").write_text(json.dumps(idx, indent=2), encoding="utf-8")
    print(f"[dmlx-mixed] DONE in {time.perf_counter()-t0:.1f}s! Replaced {replaced}/{len(q8_map)} tensors (ZERO duplicates!).", flush=True)


if __name__ == "__main__":
    main()
