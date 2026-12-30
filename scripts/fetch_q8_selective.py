#!/usr/bin/env python3
"""Selective HTTP-Range fetcher for exact Q8_G64 tensors from nokeepai/Qwen4-35B-A3B-Unbound-MLX-8bit.
Avoids downloading the full 56.6 GiB repo (which is mostly 40 GiB of Q8 routed MoE + PLE tables):
fetches ONLY requested dense families (shared_expert, self_attn, linear_attn, ple, embed_tokens, lm_head, hc)
using safetensors header byte offsets!
"""
from __future__ import annotations
import os

import argparse
import concurrent.futures
import json
import struct
import time
import urllib.request
from pathlib import Path
from typing import Any

REPO = "nokeepai/Qwen4-35B-A3B-Unbound-MLX-8bit"
BASE_URL = f"https://huggingface.co/{REPO}/resolve/main"


def http_range(url: str, start: int, end: int, retries: int = 4) -> bytes:
    """Inclusive HTTP Range GET [start, end]."""
    last_err = None
    for attempt in range(retries):
        try:
            req = urllib.request.Request(url, headers={"Range": f"bytes={start}-{end}", "User-Agent": "dse-v3-lab/1.0"})
            with urllib.request.urlopen(req, timeout=60) as r:
                data = r.read()
                if len(data) == (end - start + 1):
                    return data
                last_err = RuntimeError(f"short range read {len(data)} != {end - start + 1}")
        except Exception as e:
            last_err = e
        time.sleep(1.0 * (attempt + 1))
    raise RuntimeError(f"HTTP range failed for {url} [{start}-{end}]: {last_err}")


def fetch_st_header(shard_fn: str) -> tuple[int, dict[str, Any]]:
    url = f"{BASE_URL}/{shard_fn}"
    raw8 = http_range(url, 0, 7)
    hlen = struct.unpack("<Q", raw8)[0]
    hjson = http_range(url, 8, 8 + hlen - 1)
    hdr = json.loads(hjson.decode("utf-8"))
    return 8 + hlen, hdr


def match_families(key: str, families: set[str]) -> bool:
    if key.startswith("mtp.") or key.startswith("visual.") or "ngram_embedding" in key:
        return False
    if not (key.endswith(".weight") or key.endswith(".scales") or key.endswith(".biases")):
        return False
    if "shared_expert" in families and (".mlp.shared_expert." in key or ".mlp.shared_expert_gate." in key):
        return True
    if "self_attn" in families and ".self_attn." in key and (".q_proj." in key or ".k_proj." in key or ".v_proj." in key or ".o_proj." in key or ".index_qk_proj." in key):
        return True
    if "linear_attn" in families and ".linear_attn.in_proj_" in key:
        return True
    if "linear_attn" in families and ".linear_attn.out_proj." in key:
        return True
    if "ple" in families and (".ple.key_proj." in key or ".ple.value_proj." in key):
        return True
    if "hc" in families and (".input_mix_weight_down." in key or ".input_mix_weight_up." in key or ".block_inject_weight." in key):
        return True
    if "embed" in families and ".embed_tokens." in key:
        return True
    if "lm_head" in families and "lm_head." in key:
        return True
    return False


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--families", default="shared_expert,self_attn,linear_attn,ple")
    ap.add_argument("--out", default=os.path.expanduser("~/01-AI-Office/Models/hf-cache/nokeepai-q8-selective.safetensors"))
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--workers", type=int, default=6)
    args = ap.parse_args()

    fams = {f.strip() for f in args.families.split(",") if f.strip()}
    idx = json.loads(urllib.request.urlopen(f"{BASE_URL}/model.safetensors.index.json", timeout=20).read())
    wmap: dict[str, str] = idx["weight_map"]

    by_shard: dict[str, list[str]] = {}
    for k, fn in wmap.items():
        if match_families(k, fams):
            by_shard.setdefault(fn, []).append(k)

    print(f"[q8-fetch] families={sorted(fams)} -> {sum(len(v) for v in by_shard.values())} tensors across {len(by_shard)} shards", flush=True)

    # Fetch safetensors headers in parallel
    tasks: list[tuple[str, str, int, int, str, list[int]]] = []
    tot_bytes = 0
    with concurrent.futures.ThreadPoolExecutor(max_workers=len(by_shard) or 1) as ex:
        futs = {ex.submit(fetch_st_header, fn): fn for fn in sorted(by_shard)}
        for fut in concurrent.futures.as_completed(futs):
            fn = futs[fut]
            data_base, hdr = fut.result()
            for k in sorted(by_shard[fn]):
                meta = hdr[k]
                s0, s1 = meta["data_offsets"]
                nb = s1 - s0
                tot_bytes += nb
                tasks.append((fn, k, data_base + s0, data_base + s1 - 1, meta["dtype"], meta["shape"]))

    print(f"[q8-fetch] Total payload: {tot_bytes / (1024**3):.3f} GiB ({len(tasks)} tensors)", flush=True)
    if args.dry_run:
        return

    # Coalesce adjacent/nearby ranges per shard to minimize HTTP requests!
    tasks.sort(key=lambda t: (t[0], t[2]))
    t0 = time.perf_counter()
    raw_blobs: dict[str, bytes] = {}
    meta_map: dict[str, tuple[str, list[int]]] = {}

    # Group contiguous/within-64KB tensors into batched range reads (<= 32 MB per chunk)
    chunks: list[tuple[str, int, int, list[tuple[str, int, int, str, list[int]]]]] = []
    for fn, k, a, b, dt, sh in tasks:
        if chunks and chunks[-1][0] == fn and a >= chunks[-1][2] and (a - chunks[-1][2]) <= 65536 and (b - chunks[-1][1]) < 32 * 1024 * 1024:
            cfn, c0, c1, items = chunks[-1]
            items.append((k, a, b, dt, sh))
            chunks[-1] = (cfn, c0, max(c1, b), items)
        else:
            chunks.append((fn, a, b, [(k, a, b, dt, sh)]))

    print(f"[q8-fetch] Coalesced into {len(chunks)} HTTP range requests (workers={args.workers})...", flush=True)

    def run_chunk(ch: tuple[str, int, int, list[tuple[str, int, int, str, list[int]]]]) -> list[tuple[str, str, list[int], bytes]]:
        fn, c0, c1, items = ch
        buf = http_range(f"{BASE_URL}/{fn}", c0, c1)
        out_items = []
        for k, a, b, dt, sh in items:
            out_items.append((k, dt, sh, buf[a - c0 : b - c0 + 1]))
        return out_items

    done_bytes = 0
    with concurrent.futures.ThreadPoolExecutor(max_workers=args.workers) as ex:
        for res in ex.map(run_chunk, chunks):
            for k, dt, sh, blob in res:
                raw_blobs[k] = blob
                meta_map[k] = (dt, sh)
                done_bytes += len(blob)
            if done_bytes % (256 * 1024 * 1024) < 32 * 1024 * 1024:
                print(f"  fetched {done_bytes / (1024**3):.2f}/{tot_bytes / (1024**3):.2f} GiB ({time.perf_counter()-t0:.1f}s)", flush=True)

    # Write single valid safetensors file
    out_path = Path(args.out)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    header_obj: dict[str, Any] = {"__metadata__": {"source": REPO, "families": ",".join(sorted(fams))}}
    ordered_keys = sorted(raw_blobs.keys())
    cur = 0
    for k in ordered_keys:
        dt, sh = meta_map[k]
        nb = len(raw_blobs[k])
        header_obj[k] = {"dtype": dt, "shape": sh, "data_offsets": [cur, cur + nb]}
        cur += nb
    hdr_bytes = json.dumps(header_obj, separators=(",", ":")).encode("utf-8")
    pad = (8 - (len(hdr_bytes) % 8)) % 8
    hdr_bytes += b" " * pad
    with open(out_path, "wb") as f:
        f.write(struct.pack("<Q", len(hdr_bytes)))
        f.write(hdr_bytes)
        for k in ordered_keys:
            f.write(raw_blobs[k])
    print(f"[q8-fetch] SAVED {out_path} ({out_path.stat().st_size / (1024**3):.3f} GiB) in {time.perf_counter()-t0:.1f}s", flush=True)


if __name__ == "__main__":
    main()
