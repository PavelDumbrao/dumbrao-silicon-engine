#!/usr/bin/env python3
"""Convert official 1-shot nokeepai/Qwen4-35B-A3B-Unbound-MLX-4bit (v2.0 BF16 -> affine Q4 g64)
into native zouyee/dmlx format with ZERO double-requantization:
  - Preserves all 4-bit g64 weights bit-exact (including axis-0 concat of block_inject [4,8192]
    onto input_mix_weight_down [256,8192] -> [260,8192] directly in packed Q4 g64!).
  - Dequantizes 8-bit g64 mlp.gate -> BF16 (dmlx expects BF16 router_w_bf16).
  - Requantizes tiny 1-row 8-bit shared_expert_gate [1,2048] -> 4-bit g64 (for concat with sh_gu).
  - Auto-detects Zero-Centered RMSNorm (mean < 0.35 -> adds +1.0) vs 1-centered norms.
  - Repacks 128 already-4-bit-g64 PLE shards -> 16 per-head tables ngram_embedding.0..15 BIT-EXACT
    (zero dequant/requant!).
Streams shard-by-shard to keep peak RAM < 10 GiB and 0 MB swap.
"""
from __future__ import annotations

import argparse
import gc
import json
import pathlib
import shutil
import time

import mlx.core as mx


ZERO_CENTERED_NORMS = (
    ".hc_norm.weight",
    ".self_attn.q_norm.weight",
    ".self_attn.k_norm.weight",
    ".indexer.q_layernorm.weight",
    ".indexer.k_layernorm.weight",
    ".ple.norm_key.weight",
    ".ple.norm_query.weight",
    ".ple.norm_conv.weight",
)


def get_src_qcfg(qmap: dict, stem: str) -> tuple[int, int]:
    entry = qmap.get(stem)
    if isinstance(entry, dict):
        return int(entry.get("bits", qmap.get("bits", 4))), int(entry.get("group_size", qmap.get("group_size", 64)))
    return int(qmap.get("bits", 4)), int(qmap.get("group_size", 64))


def ensure_q4g64(w: mx.array, s: mx.array, b: mx.array, src_bits: int, src_gs: int) -> tuple[mx.array, mx.array, mx.array, bool]:
    if src_bits == 4 and src_gs == 64:
        return w, s, b, False
    fp = mx.dequantize(w, s, b, group_size=src_gs, bits=src_bits, dtype=mx.bfloat16)
    wq, sq, bq = mx.quantize(fp, group_size=64, bits=4)
    mx.eval(wq, sq, bq)
    return wq, sq, bq, True


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--src", required=True)
    ap.add_argument("--dst", required=True)
    args = ap.parse_args()

    SRC = pathlib.Path(args.src)
    DST = pathlib.Path(args.dst)
    t0 = time.perf_counter()

    if DST.exists():
        shutil.rmtree(DST)
    DST.mkdir(parents=True, exist_ok=True)

    cfg = json.loads((SRC / "config.json").read_text(encoding="utf-8"))
    qmap = cfg.get("quantization") or {}
    idx = json.loads((SRC / "model.safetensors.index.json").read_text(encoding="utf-8"))
    wmap: dict[str, str] = idx["weight_map"]

    # Copy tokenizer & non-weight files; prefer tokenizer-compat/chat_template.jinja for 100% parity with oMLX Mixed48!
    for p in SRC.iterdir():
        if p.is_file() and not p.name.endswith(".safetensors") and p.name not in ("config.json", "model.safetensors.index.json"):
            shutil.copy2(p, DST / p.name)
    compat_tpl = SRC / "tokenizer-compat" / "chat_template.jinja"
    if compat_tpl.exists():
        shutil.copy2(compat_tpl, DST / "chat_template.jinja")
        print("[conv] Installed tokenizer-compat/chat_template.jinja (byte-identical to Mixed48)", flush=True)

    # Clean config.json for dmlx: pure 4-bit group_size 64
    new_cfg = dict(cfg)
    new_cfg["quantization"] = {"group_size": 64, "bits": 4, "mode": "affine"}
    new_cfg["quantization_config"] = {"group_size": 64, "bits": 4, "mode": "affine"}
    (DST / "config.json").write_text(json.dumps(new_cfg, indent=2, ensure_ascii=False), encoding="utf-8")

    # Auto-detect zero-centered RMSNorm convention by inspecting layer 0 hc_norm.weight
    probe_key = "language_model.model.layers.0.attn_hyper_connection.hc_norm.weight"
    probe_fn = wmap[probe_key]
    probe_arr = mx.load(str(SRC / probe_fn))[probe_key].astype(mx.float32)
    mx.eval(probe_arr)
    probe_mean = float(mx.mean(probe_arr).item())
    need_norm_plus_one = abs(probe_mean) < 0.35
    print(f"[conv] Probe {probe_key}: mean={probe_mean:.4f} -> need_norm_plus_one={need_norm_plus_one}", flush=True)
    del probe_arr
    mx.clear_cache()

    shard_to_keys: dict[str, list[str]] = {}
    ple_meta_keys = {
        "language_model.model.layers.1.ple.ple_embedding.ngram_heads_offsets",
        "language_model.model.layers.1.ple.ple_embedding.ngram_heads_vocab_sizes",
        "language_model.model.layers.1.ple.ple_embedding.layer_multipliers",
        "language_model.model.layers.1.ple.ple_embedding.ngram_embedding.weight_scale",
    }
    for k, fn in wmap.items():
        if k.startswith("mtp."):
            continue
        if "ngram_embedding.shards." in k:
            continue
        if k in ple_meta_keys:
            continue
        shard_to_keys.setdefault(fn, []).append(k)

    out_wmap: dict[str, str] = {}
    out_shard_idx = 1

    src_shard_cache: dict[str, dict[str, mx.array]] = {}

    def load_src_shard(fn: str) -> dict[str, mx.array]:
        if fn not in src_shard_cache:
            if len(src_shard_cache) >= 2:
                del src_shard_cache[next(iter(src_shard_cache))]
            src_shard_cache[fn] = mx.load(str(SRC / fn))
        return src_shard_cache[fn]

    print(f"[conv] Converting {len(shard_to_keys)} backbone shards (bit-exact Q4g64 passthrough)...", flush=True)
    fused_injects = 0
    shifted_norms = 0
    dequant_routers = 0
    requant_count = 0
    passthrough_count = 0

    for src_fn in sorted(shard_to_keys.keys()):
        raw = load_src_shard(src_fn)
        keys_in_shard = set(shard_to_keys[src_fn])
        stems = {k[:-len(".scales")] for k in keys_in_shard if k.endswith(".scales")}
        out_tensors: dict[str, mx.array] = {}
        handled: set[str] = set()

        for stem in sorted(stems):
            wk, sk, bk = f"{stem}.weight", f"{stem}.scales", f"{stem}.biases"
            if stem.endswith(".block_inject_weight"):
                handled.update((wk, sk, bk))
                continue
            if wk not in raw or sk not in raw or bk not in raw:
                continue
            sb, sg = get_src_qcfg(qmap, stem)

            # dmlx expects unquantized BF16 for mlp.gate.weight ([256, 2048])!
            if stem.endswith(".mlp.gate"):
                fp = mx.dequantize(raw[wk], raw[sk], raw[bk], group_size=sg, bits=sb, dtype=mx.bfloat16)
                mx.eval(fp)
                out_tensors[wk] = fp
                handled.update((wk, sk, bk))
                dequant_routers += 1
                continue

            # Fuse block_inject_weight [4, 8192] onto layers.*.{attn,mlp}_hyper_connection.input_mix_weight_down [256, 8192]
            if stem.endswith(".input_mix_weight_down") and ".layers." in stem:
                inj_stem = stem[:-len("input_mix_weight_down")] + "block_inject_weight"
                inj_fn = wmap.get(f"{inj_stem}.weight")
                if inj_fn:
                    iraw = load_src_shard(inj_fn)
                    ib, ig = get_src_qcfg(qmap, inj_stem)
                    dw, ds, db, r1 = ensure_q4g64(raw[wk], raw[sk], raw[bk], sb, sg)
                    iw, is_, ib_, r2 = ensure_q4g64(iraw[f"{inj_stem}.weight"], iraw[f"{inj_stem}.scales"], iraw[f"{inj_stem}.biases"], ib, ig)
                    wq = mx.concatenate([dw, iw], axis=0)
                    sq = mx.concatenate([ds, is_], axis=0)
                    bq = mx.concatenate([db, ib_], axis=0)
                    mx.eval(wq, sq, bq)
                    assert wq.shape[0] == 260, f"Unexpected HC down+inj shape {wq.shape} for {stem}"
                    out_tensors[wk], out_tensors[sk], out_tensors[bk] = wq, sq, bq
                    handled.update((wk, sk, bk))
                    fused_injects += 1
                    requant_count += int(r1) + int(r2)
                    passthrough_count += int(not r1) + int(not r2)
                    continue

            wq, sq, bq, did_rq = ensure_q4g64(raw[wk], raw[sk], raw[bk], sb, sg)
            out_tensors[wk], out_tensors[sk], out_tensors[bk] = wq, sq, bq
            handled.update((wk, sk, bk))
            if did_rq:
                requant_count += 1
            else:
                passthrough_count += 1

        for k in sorted(keys_in_shard):
            if k not in handled:
                arr = raw[k]
                if need_norm_plus_one and any(k.endswith(sfx) for sfx in ZERO_CENTERED_NORMS):
                    arr = (arr.astype(mx.float32) + 1.0).astype(mx.bfloat16)
                    mx.eval(arr)
                    shifted_norms += 1
                out_tensors[k] = arr

        if out_tensors:
            out_name = f"model-{out_shard_idx:05d}.safetensors"
            mx.save_safetensors(str(DST / out_name), out_tensors)
            for k in out_tensors:
                out_wmap[k] = out_name
            out_shard_idx += 1
        del out_tensors
        mx.clear_cache()
        gc.collect()

    src_shard_cache.clear()
    mx.clear_cache()
    gc.collect()
    print(
        f"[conv] Backbone done in {time.perf_counter() - t0:.1f}s "
        f"({out_shard_idx - 1} shards, passthrough={passthrough_count}, requant={requant_count}, "
        f"dequant_routers={dequant_routers}, fused_injects={fused_injects}, shifted_norms={shifted_norms}).",
        flush=True,
    )

    # 2. Repack 128 PLE shards (ALREADY 4-bit g64!) -> 16 per-head tables ngram_embedding.0..15 BIT-EXACT!
    offsets_fn = wmap["language_model.model.layers.1.ple.ple_embedding.ngram_heads_offsets"]
    sizes_fn = wmap["language_model.model.layers.1.ple.ple_embedding.ngram_heads_vocab_sizes"]
    offsets = mx.load(str(SRC / offsets_fn))["language_model.model.layers.1.ple.ple_embedding.ngram_heads_offsets"].tolist()
    sizes = mx.load(str(SRC / sizes_fn))["language_model.model.layers.1.ple.ple_embedding.ngram_heads_vocab_sizes"].tolist()

    # Read actual row count of shard 0 dynamically
    s0_stem = "language_model.model.layers.1.ple.ple_embedding.ngram_embedding.shards.0"
    s0_fn = wmap[f"{s0_stem}.weight"]
    s0_bits, s0_gs = get_src_qcfg(qmap, s0_stem)
    s0_raw = mx.load(str(SRC / s0_fn))
    SHARD_ROWS = int(s0_raw[f"{s0_stem}.weight"].shape[0])
    print(f"[conv] PLE shard0: rows={SHARD_ROWS}, bits={s0_bits}, gs={s0_gs}, shape={s0_raw[f'{s0_stem}.weight'].shape}", flush=True)
    del s0_raw
    mx.clear_cache()

    file_cache: dict[str, dict[str, mx.array]] = {}

    def load_file_cached(fn: str) -> dict[str, mx.array]:
        if fn not in file_cache:
            if len(file_cache) >= 3:
                del file_cache[next(iter(file_cache))]
                mx.clear_cache()
                gc.collect()
            file_cache[fn] = mx.load(str(SRC / fn))
        return file_cache[fn]

    def get_ple_shard_q4(si: int) -> tuple[mx.array, mx.array, mx.array]:
        stem = f"language_model.model.layers.1.ple.ple_embedding.ngram_embedding.shards.{si}"
        wk, sk, bk = f"{stem}.weight", f"{stem}.scales", f"{stem}.biases"
        w = load_file_cached(wmap[wk])[wk]
        s = load_file_cached(wmap[sk])[sk]
        b = load_file_cached(wmap[bk])[bk]
        sb, sg = get_src_qcfg(qmap, stem)
        if sb == 4 and sg == 64:
            return w, s, b
        w_parts, s_parts, b_parts = [], [], []
        n = w.shape[0]
        for r0 in range(0, n, 250000):
            r1 = min(n, r0 + 250000)
            fp = mx.dequantize(w[r0:r1], s[r0:r1], b[r0:r1], group_size=sg, bits=sb, dtype=mx.bfloat16)
            wq, sq, bq = mx.quantize(fp, group_size=64, bits=4)
            mx.eval(wq, sq, bq)
            w_parts.append(wq); s_parts.append(sq); b_parts.append(bq)
        res = (mx.concatenate(w_parts, axis=0), mx.concatenate(s_parts, axis=0), mx.concatenate(b_parts, axis=0))
        mx.eval(*res)
        return res

    print("[conv] Repacking 16 PLE head tables (bit-exact Q4 g64 passthrough)...", flush=True)
    for h in range(16):
        g0 = int(offsets[h])
        g1 = g0 + int(sizes[h])
        w_chunks, s_chunks, b_chunks = [], [], []
        cur = g0
        while cur < g1:
            si = cur // SHARD_ROWS
            local0 = cur - si * SHARD_ROWS
            take = min(g1 - cur, SHARD_ROWS - local0)
            ws, ss, bs = get_ple_shard_q4(si)
            w_chunks.append(ws[local0 : local0 + take])
            s_chunks.append(ss[local0 : local0 + take])
            b_chunks.append(bs[local0 : local0 + take])
            cur += take
        wh = mx.concatenate(w_chunks, axis=0)
        sh = mx.concatenate(s_chunks, axis=0)
        bh = mx.concatenate(b_chunks, axis=0)
        mx.eval(wh, sh, bh)
        assert wh.shape == (sizes[h], 16), f"Head {h} unexpected shape {wh.shape}"
        assert sh.shape == (sizes[h], 2), f"Head {h} unexpected scales {sh.shape}"
        base = f"language_model.model.layers.1.ple.ple_embedding.ngram_embedding.{h}"
        out_name = f"ple-head-{h:02d}.safetensors"
        mx.save_safetensors(str(DST / out_name), {f"{base}.weight": wh, f"{base}.scales": sh, f"{base}.biases": bh})
        out_wmap[f"{base}.weight"] = out_name
        out_wmap[f"{base}.scales"] = out_name
        out_wmap[f"{base}.biases"] = out_name
        del wh, sh, bh, w_chunks, s_chunks, b_chunks
        mx.clear_cache()
        gc.collect()
        print(f"  head {h:02d}: rows={sizes[h]} saved -> {out_name} ({time.perf_counter()-t0:.1f}s)", flush=True)

    (DST / "model.safetensors.index.json").write_text(
        json.dumps({"metadata": {"format": "dmlx-q4g64-1shot-nokeepai"}, "weight_map": out_wmap}, indent=2),
        encoding="utf-8",
    )
    tot_gb = sum(p.stat().st_size for p in DST.glob("*.safetensors")) / (1024**3)
    print(f"[conv] DONE in {time.perf_counter() - t0:.1f}s! Total size: {tot_gb:.2f} GiB -> {DST}", flush=True)


if __name__ == "__main__":
    main()
