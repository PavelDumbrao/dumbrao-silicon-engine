#!/usr/bin/env python3
"""Phase 14.1 — DFlash2-Pavel-v2 Trainer directly on Frozen `dmlx-Mixed` Target!
Upgrades over Phase 11 (`train_dflash2_mlx_pavel.py`):
  - Stage 1 (`rollout`): Generates leak-free greedy on-policy trajectories directly from OUR FROZEN
    `dmlx-Mixed` binary (`Qwen4-35B-A3B-Unbound-dmlx-Mixed` + `DFlash2-Pavel-v1` greedy deterministic
    at ~120-160 tok/s, N=4 parallel!).
  - Stage 2 (`extract`): Loads exact bit-matched 1-shot `oracle-a-tier1-core` target (identical 1-shot
    Q4g64 MoE + identical 1-shot Oracle-A Q8g64 Attention/GDN/SharedExpert/PLE, zero Hadamard!) with
    `_omlx_drafter = object()` capturing exact `[19, 23, 27, 31, 35]` `attention_input` taps matching
    `dmlx`'s `encodeQ4CopyTaps`.
  - Stage 3 (`train`): Supports 800-1,000+ trajectories, 49,152 active vocab (stronger Russian + Code
    coverage!), FP32 master weights, strict bit-parity selftest before step 1, Cosine LR, and FULL
    248,320-vocab CandidateSelector eval every epoch -> exports exact 81-tensor BF16 checkpoint
    `Qwen4-35B-A3B-Dflash2-Pavel-v2`!
"""
from __future__ import annotations

import argparse
import concurrent.futures
import gc
import json
import math
import os
import random
import subprocess
import sys
import time
import urllib.request
import weakref
from pathlib import Path
from typing import Any

os.environ.setdefault("MLX_MAX_OPS_PER_BUFFER", "25")
os.environ.setdefault("MLX_MAX_MB_PER_BUFFER", "256")

OMLX_SITE = "/Applications/oMLX.app/Contents/Resources/Python/framework-mlx-base/lib/python3.11/site-packages"
OMLX_RES = "/Applications/oMLX.app/Contents/Resources"
for _p in (OMLX_SITE, OMLX_RES):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import mlx.core as mx
import mlx.nn as nn
import mlx.optimizers as optim
from mlx.utils import tree_flatten, tree_map
import numpy as np

# Reuse exact parity-tested DFlash2 forward, active head builder, evaluator, and exporter from v20
sys.path.insert(0, os.path.expanduser("~/01-AI-Office/Lab/dsv41x/v20_dse"))
import train_dflash2_mlx_pavel as base_df2

DMLX_BIN = Path(os.path.expanduser("~/01-AI-Office/Lab/engines/dmlx/dmlx"))
DMLX_MODEL_DIR = Path(os.path.expanduser("~/01-AI-Office/Models/dmlx-models/Qwen4-35B-A3B-Unbound-dmlx-Mixed"))
ORACLE_TARGET_DIR = Path(os.path.expanduser("~/01-AI-Office/Models/oracle-test/oracle-a-tier1-core"))
DRAFT_STOCK_INIT = Path(os.path.expanduser("~/01-AI-Office/Models/omlx-models/Qwen4-35B-A3B-Dflash2"))
DRAFT_V1_SERVE = Path(os.path.expanduser("~/01-AI-Office/Models/omlx-models/Qwen4-35B-A3B-Dflash2-Pavel-v1"))
PROMPTS_V2 = Path(os.path.expanduser("~/01-AI-Office/Lab/dsv41x/v22_phase13/pavel_dflash2_v2_prompts.jsonl"))
WORK_V2 = Path(os.path.expanduser("~/01-AI-Office/Lab/dsv41x/v22_phase13/dflash2_pavel_v2_work"))
EXPORT_V2 = Path(os.path.expanduser("~/01-AI-Office/Models/omlx-models/Qwen4-35B-A3B-Dflash2-Pavel-v2"))


def load_stratified_prompts(prompts_path: Path, max_prompts: int, seed: int) -> tuple[list[dict], list[dict]]:
    rows = [json.loads(l) for l in prompts_path.read_text(encoding="utf-8").splitlines() if l.strip()]
    rng = random.Random(seed)
    by_dom: dict[str, list[dict]] = {}
    for r in rows:
        dom = r.get("domain", "misc")
        by_dom.setdefault(dom, []).append(r)

    train, val = [], []
    for dom in sorted(by_dom):
        arr = list(by_dom[dom])
        rng.shuffle(arr)
        nv = max(8, min(20, len(arr) // 10))
        val.extend(arr[:nv])
        train.extend(arr[nv:])
    rng.shuffle(train)
    if len(train) + len(val) > max_prompts:
        train = train[: max(1, max_prompts - len(val))]
    print(f"[DFlash2-v2] Stratified prompts: train={len(train)} val={len(val)} total={len(train)+len(val)}", flush=True)
    return train, val


def stage1_dmlx_rollout(
    train_p: list[dict],
    val_p: list[dict],
    out_jsonl: Path,
    port: int = 11447,
    workers: int = 4,
) -> None:
    all_items = [("train", r) for r in train_p] + [("val", r) for r in val_p]
    if out_jsonl.exists():
        existing = [json.loads(l) for l in out_jsonl.read_text(encoding="utf-8").splitlines() if l.strip()]
        if len(existing) >= int(0.95 * len(all_items)):
            print(f"[stage1-dmlx] Reusing {len(existing)} existing rollouts at {out_jsonl}", flush=True)
            return

    subprocess.run([os.path.expanduser("~/.local/bin/local-llm"), "stop"], check=False)
    subprocess.run(["/usr/bin/pkill", "-f", f"dmlx.*{port}"], stderr=subprocess.DEVNULL)
    time.sleep(1.5)

    env = os.environ.copy()
    env["DMLX_QWEN4_DFLASH2_DIR"] = str(DRAFT_V1_SERVE)
    log_p = out_jsonl.parent / "stage1_dmlx.log"
    lf = open(log_p, "wb")
    cmd = [
        str(DMLX_BIN), "serve",
        "--model", str(DMLX_MODEL_DIR),
        "--port", str(port),
        "--kv-quant", "q8",
        "--max-kv-size", "32768",
        "--speculative-mtp", "7",
        "--prefix-cache-mb", "1024",
        "--prefix-cache-entries", "16",
    ]
    proc = subprocess.Popen(cmd, stdout=lf, stderr=subprocess.STDOUT, env=env)
    try:
        t0 = time.monotonic()
        while time.monotonic() - t0 < 60:
            if proc.poll() is not None:
                raise RuntimeError(f"dmlx-Mixed exited early rc={proc.returncode}")
            try:
                with urllib.request.urlopen(f"http://127.0.0.1:{port}/health", timeout=2) as r:
                    if r.status == 200:
                        break
            except Exception:
                time.sleep(0.3)
        else:
            raise RuntimeError("dmlx-Mixed failed to boot for stage1 rollout")

        def ask(prompt: str, max_tokens: int) -> tuple[str, int]:
            payload = json.dumps({
                "model": "qwen4-35b-a3b-unbound-dmlx-mixed",
                "messages": [{"role": "user", "content": prompt}],
                "max_tokens": max_tokens,
                "temperature": 0.0,
                "chat_template_kwargs": {"enable_thinking": False},
            }).encode("utf-8")
            req = urllib.request.Request(
                f"http://127.0.0.1:{port}/v1/chat/completions",
                data=payload,
                headers={"Content-Type": "application/json"},
            )
            with urllib.request.urlopen(req, timeout=240) as r:
                d = json.loads(r.read().decode("utf-8"))
            content = (d["choices"][0]["message"].get("content") or "").strip()
            ntok = int(d.get("usage", {}).get("completion_tokens") or max(1, len(content) // 4))
            return content, ntok

        ask("Ответь ОК.", 8)
        print(f"[stage1-dmlx] dmlx-Mixed warm in {time.monotonic()-t0:.1f}s. Rolling out {len(all_items)} greedy trajectories (workers={workers})...", flush=True)

        t_gen = time.monotonic()
        results: list[dict | None] = [None] * len(all_items)
        done = 0
        tot_toks = 0

        def _job(idx_item):
            idx, (split, spec) = idx_item
            mt = min(288, int(spec.get("max_tokens", 256)))
            reply, ntok = ask(spec["prompt"], mt)
            return idx, split, spec, reply, ntok

        with concurrent.futures.ThreadPoolExecutor(max_workers=workers) as ex:
            futs = [ex.submit(_job, (i, it)) for i, it in enumerate(all_items)]
            for fut in concurrent.futures.as_completed(futs):
                idx, split, spec, reply, ntok = fut.result()
                done += 1
                tot_toks += ntok
                if len(reply) >= 24:
                    results[idx] = {
                        "split": split,
                        "id": spec.get("id", f"p_{idx}"),
                        "domain": spec.get("domain", "misc"),
                        "prompt": spec["prompt"],
                        "reply": reply,
                        "gen_tokens": ntok,
                    }
                if done % 50 == 0 or done == len(all_items):
                    dt = time.monotonic() - t_gen
                    print(f"  [stage1-dmlx] {done:4d}/{len(all_items)} | toks={tot_toks} | agg={tot_toks/max(dt,1e-3):.1f} tok/s ({dt:.1f}s)", flush=True)

        kept = [r for r in results if r is not None]
        out_jsonl.write_text("\n".join(json.dumps(r, ensure_ascii=False) for r in kept) + "\n", encoding="utf-8")
        print(f"[stage1-dmlx] Saved {len(kept)} on-policy rollouts ({tot_toks} toks) in {time.monotonic()-t_gen:.1f}s", flush=True)
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=10)
        except Exception:
            proc.kill()
        lf.close()
        subprocess.run(["/usr/bin/pkill", "-f", f"dmlx.*{port}"], stderr=subprocess.DEVNULL)
        time.sleep(2.0)


def stage2_extract_sharded(
    target_dir: Path,
    draft_init: Path,
    rollouts_jsonl: Path,
    work_dir: Path,
    max_seq_len: int = 480,
) -> None:
    """Memory-bounded Stage 2: streams features to chunked NPZ shards (200 seqs/shard) to stay strictly 0 swap!"""
    manifest_p = work_dir / "extract_manifest.json"
    emb_flag = work_dir / "target_head_embed.npz"
    if manifest_p.exists() and emb_flag.exists():
        print(f"[stage2-v2] Reusing cached sharded features at {manifest_p}", flush=True)
        return

    from omlx.model_settings import ModelSettings
    from omlx.utils.model_loading import maybe_apply_pre_load_patches, maybe_load_custom_quantization

    dcfg = json.loads((draft_init / "config.json").read_text())
    target_layer_ids = [int(i) for i in dcfg["dflash_config"]["target_layer_ids"]]

    t0 = time.monotonic()
    ms = ModelSettings(
        trust_remote_code=True,
        qwen4_ple_ssd_offload=False,
        mtp_enabled=True,
        dflash_enabled=False,
    )
    maybe_apply_pre_load_patches(str(target_dir), model_settings=ms, for_vlm=True)
    loaded = maybe_load_custom_quantization(str(target_dir), is_vlm=True)
    if loaded is None:
        from mlx_vlm import load as vlm_load
        model, processor = vlm_load(str(target_dir), trust_remote_code=True, lazy=True)
    else:
        model, processor = loaded
    lm = model.language_model
    tok = getattr(processor, "tokenizer", processor)
    mx.eval(lm.parameters())
    # Exact parity with dmlx encodeQ4CopyTaps (attention_input of layers 20,24,28,32,36)
    lm._omlx_drafter = object()
    lm.model._omlx_mtp_prime_host = weakref.ref(lm)
    print(f"[stage2-v2] Loaded exact 1-shot Oracle-A target in {time.monotonic()-t0:.1f}s (taps={target_layer_ids})", flush=True)

    inner = lm.model
    emb_mod = inner.embed_tokens
    lmh_mod = lm.lm_head
    head_meta = {
        "embed_scale": float(getattr(emb_mod, "embed_scale", getattr(inner, "embed_scale", 1.0))),
        "embed_quant": isinstance(emb_mod, nn.QuantizedEmbedding),
        "embed_bits": int(getattr(emb_mod, "bits", 0)),
        "embed_group": int(getattr(emb_mod, "group_size", 0)),
        "lmh_quant": isinstance(lmh_mod, nn.QuantizedLinear),
        "lmh_bits": int(getattr(lmh_mod, "bits", 0)),
        "lmh_group": int(getattr(lmh_mod, "group_size", 0)),
        "vocab_size": int(dcfg["vocab_size"]),
        "hidden_size": int(dcfg["hidden_size"]),
    }
    (work_dir / "target_head_meta.json").write_text(json.dumps(head_meta, indent=2))
    save_tensors = {}
    for k, v in tree_flatten(emb_mod.parameters()):
        save_tensors[f"embed.{k}"] = v
    for k, v in tree_flatten(lmh_mod.parameters()):
        save_tensors[f"lm_head.{k}"] = v
    mx.eval(list(save_tensors.values()))
    mx.save_safetensors(str(work_dir / "target_head_embed.safetensors"), save_tensors)
    emb_flag.write_text("ok\n")
    print(f"[stage2-v2] Saved frozen 1-shot embed_tokens + lm_head ({head_meta})", flush=True)

    records = [json.loads(l) for l in rollouts_jsonl.read_text(encoding="utf-8").splitlines() if l.strip()]
    shard_size = 160
    shards_dir = work_dir / "shards"
    shards_dir.mkdir(parents=True, exist_ok=True)
    buf: dict[str, list[dict]] = {"train": [], "val": []}
    shard_files: dict[str, list[str]] = {"train": [], "val": []}
    counts: dict[str, int] = {"train": 0, "val": 0}

    def flush_shard(sp: str) -> None:
        items = buf[sp]
        if not items:
            return
        sh_idx = len(shard_files[sp])
        out_p = shards_dir / f"{sp}_shard_{sh_idx:02d}.npz"
        arrs: dict[str, Any] = {"n": np.array(len(items), dtype=np.int32)}
        meta = []
        for i, it in enumerate(items):
            meta.append({"id": it["id"], "domain": it["domain"], "prompt_len": it["prompt_len"]})
            arrs[f"tok_{i}"] = it["tokens"]
            arrs[f"cat_{i}"] = it["cat_h_u16"]
            arrs[f"fin_{i}"] = it["final_h_u16"]
        arrs["meta_json"] = np.array(json.dumps(meta, ensure_ascii=False))
        np.savez(out_p, **arrs)
        shard_files[sp].append(str(out_p))
        counts[sp] += len(items)
        buf[sp].clear()
        gc.collect()
        print(f"  [stage2-v2] Flushed {out_p.name} ({len(items)} seqs, {out_p.stat().st_size/1e6:.1f} MB)", flush=True)

    t_cap = time.monotonic()
    for idx, rec in enumerate(records, 1):
        p_text = tok.apply_chat_template(
            [{"role": "user", "content": rec["prompt"]}],
            tokenize=False,
            add_generation_prompt=True,
            enable_thinking=False,
        )
        p_ids = tok.encode(p_text, add_special_tokens=False)
        g_ids = tok.encode(rec["reply"], add_special_tokens=False)
        full_ids = (p_ids + g_ids)[:max_seq_len]
        if len(full_ids) - len(p_ids) < 20:
            continue

        inp = mx.array(full_ids[:-1], dtype=mx.int32)[None, :]
        sink: list[mx.array] = []
        seq_cache = lm.make_cache()
        final_h = lm.model(inp, cache=seq_cache, capture_layer_ids=target_layer_ids, hidden_sink=sink)[0]
        assert len(sink) == len(target_layer_ids)
        cat_h = mx.concatenate([s[0] for s in sink], axis=-1)
        mx.eval(final_h, cat_h)
        del seq_cache

        sp = rec["split"]
        buf[sp].append({
            "id": rec["id"],
            "domain": rec["domain"],
            "prompt_len": len(p_ids),
            "tokens": np.array(full_ids, dtype=np.int32),
            "cat_h_u16": np.array(cat_h.view(mx.uint16)),
            "final_h_u16": np.array(final_h.view(mx.uint16)),
        })
        if len(buf[sp]) >= shard_size:
            flush_shard(sp)
        if idx % 50 == 0 or idx == len(records):
            print(f"  [stage2-v2] {idx:4d}/{len(records)} extracted ({time.monotonic()-t_cap:.1f}s)", flush=True)
            mx.clear_cache()

    flush_shard("train")
    flush_shard("val")
    manifest = {"counts": counts, "shards": shard_files, "target_layer_ids": target_layer_ids}
    manifest_p.write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    print(f"[stage2-v2] DONE in {time.monotonic()-t_cap:.1f}s: {counts}", flush=True)

    del model, lm, processor
    gc.collect()
    mx.clear_cache()


def stage3_train_sharded(args: argparse.Namespace) -> None:
    work_dir = args.work_dir
    mf = json.loads((work_dir / "extract_manifest.json").read_text())
    val_seqs: list[dict] = []
    for sp_path in mf["shards"]["val"]:
        val_seqs.extend(base_df2.load_split_npz(Path(sp_path)))
    train_shard_paths = [Path(p) for p in mf["shards"]["train"]]
    total_train_seqs = int(mf["counts"]["train"])
    print(f"[stage3-v2] train={total_train_seqs} ({len(train_shard_paths)} shards), val={len(val_seqs)}", flush=True)

    emb, lmh, embed_scale = base_df2.load_frozen_embed_and_head(work_dir)
    draft, raw_cfg = base_df2.load_omlx_exact_dflash2(args.draft_init, num_target_layers=40)
    draft.update(tree_map(lambda p: p.astype(mx.float32) if isinstance(p, mx.array) else p, draft.parameters()))
    mx.eval(draft.parameters())
    n_params = sum(p.size for _, p in tree_flatten(draft.trainable_parameters()))
    print(f"[stage3-v2] Trainable DFlash2 params: {n_params/1e6:.2f}M (init={args.draft_init.name}, FP32 master -> BF16 export)", flush=True)

    base_df2.run_bit_parity_selftest(draft, emb, embed_scale, lmh, val_seqs)

    B = int(draft.config.block_size)
    P_len = B - 1
    mask_id = int(draft.config.mask_token_id)
    emb_mult = embed_scale * float(draft.config.input_embedding_scale)
    out_mult = float(draft.config.output_multiplier)
    top_k = int(draft.config.selector_top_k)

    # Build active vocab across ALL train shards (streaming, zero RAM spike!)
    t_vh = time.monotonic()
    vocab_size = int(draft.config.vocab_size)
    counts = np.zeros(vocab_size, dtype=np.int64)
    tot_c = 0
    for sp_path in train_shard_paths:
        seqs = base_df2.load_split_npz(sp_path)
        for seq in seqs:
            toks = seq["tokens"]
            np.add.at(counts, toks, 100)
            P = seq["prompt_len"]
            tot_c += max(0, len(toks) - P)
            fh = mx.array(seq["final_h_u16"][max(0, P - 1) :: 6]).view(mx.bfloat16)
            if fh.shape[0] > 0:
                tl = lmh(fh)
                top16 = mx.argpartition(-tl, kth=15, axis=-1)[:, :16]
                mx.eval(top16)
                np.add.at(counts, np.array(top16, dtype=np.int32).reshape(-1), 1)
        del seqs
        gc.collect()
        mx.clear_cache()

    order_v = np.argsort(-counts)[: args.active_vocab]
    active_np = np.sort(order_v).astype(np.int32)
    tok_to_act = np.full(vocab_size, -1, dtype=np.int32)
    tok_to_act[active_np] = np.arange(len(active_np), dtype=np.int32)
    idx_mx = mx.array(active_np, dtype=mx.int32)
    if isinstance(lmh, nn.QuantizedLinear):
        train_head = nn.QuantizedLinear(int(draft.config.hidden_size), len(active_np), bias=False, group_size=lmh.group_size, bits=lmh.bits)
        train_head.load_weights([("weight", lmh.weight[idx_mx]), ("scales", lmh.scales[idx_mx]), ("biases", lmh.biases[idx_mx])], strict=True)
    else:
        train_head = nn.Linear(int(draft.config.hidden_size), len(active_np), bias=False)
        train_head.load_weights([("weight", lmh.weight[idx_mx])], strict=True)
    mx.eval(train_head.parameters())
    active_mx = idx_mx
    print(f"[stage3-v2] Active train_head={len(active_np)}/{vocab_size} built in {time.monotonic()-t_vh:.1f}s", flush=True)

    pos_w_np = np.exp(-np.arange(P_len, dtype=np.float32) / 7.0)
    pos_w_np = pos_w_np / np.mean(pos_w_np)
    pos_w_mx = mx.array(pos_w_np, dtype=mx.float32)

    t_eval = time.monotonic()
    v0 = base_df2.evaluate_full_vocab(draft, emb, embed_scale, lmh, val_seqs, anchors_per_seq=20)
    print(f"[VAL epoch0_init] ({time.monotonic()-t_eval:.1f}s) {json.dumps(v0)}", flush=True)
    best_score = v0["E_tok_k6"] + 0.5 * v0["E_tok_k8"]
    history = [{"epoch": 0, **v0}]

    rng = random.Random(args.seed)
    total_steps = max(1, (total_train_seqs * args.epochs) // args.grad_accum)
    warmup = max(6, int(0.06 * total_steps))

    def get_lr(step: int) -> float:
        if step < warmup:
            return args.lr * float(step + 1) / float(warmup)
        prog = float(step - warmup) / max(1, total_steps - warmup)
        return args.min_lr + 0.5 * (args.lr - args.min_lr) * (1.0 + math.cos(math.pi * min(1.0, prog)))

    opt = optim.AdamW(learning_rate=args.lr, betas=[0.9, 0.95], weight_decay=0.01)

    def seq_loss_fn(model, blk_emb, cat_h, anchors_mx, t_probs, gold_act, gold_valid, gold_full, prev_full):
        dh = base_df2.dflash2_forward_batched_anchors(model, blk_emb, cat_h, anchors_mx, B)
        u_logits = (train_head(dh.astype(mx.bfloat16)) * out_mult).astype(mx.float32)

        s_logp = u_logits - mx.logsumexp(u_logits, axis=-1, keepdims=True)
        kl_per = -mx.sum(t_probs * s_logp, axis=-1)
        kl_loss = mx.mean(kl_per * pos_w_mx[None, :])

        nll_gold = -mx.take_along_axis(s_logp, gold_act[:, :, None], axis=-1).squeeze(-1)
        ce_loss = mx.sum(nll_gold * gold_valid * pos_w_mx[None, :]) / mx.maximum(mx.sum(gold_valid * pos_w_mx[None, :]), 1.0)
        unary_loss = kl_loss + 0.20 * ce_loss

        u_det = mx.stop_gradient(u_logits)
        cand_act = mx.argpartition(u_det, -top_k, axis=-1)[..., -top_k:]
        cand_full = mx.take(active_mx, cand_act, axis=0)
        cand_u = mx.take_along_axis(u_det, cand_act, axis=-1)

        matches = cand_full == gold_full[:, :, None]
        in_topk = mx.any(matches, axis=-1)
        min_idx = mx.argmin(cand_u, axis=-1)
        slot_arange = mx.arange(top_k, dtype=mx.int32)[None, None, :]
        replace_mask = (~in_topk[:, :, None]) & (slot_arange == min_idx[:, :, None])

        gold_u = mx.take_along_axis(u_det, gold_act[:, :, None], axis=-1)
        eff_cand_full = mx.where(replace_mask, gold_full[:, :, None], cand_full)
        eff_cand_u = mx.where(replace_mask, gold_u, cand_u)
        eff_matches = eff_cand_full == gold_full[:, :, None]
        gold_slot = mx.argmax(eff_matches.astype(mx.int32), axis=-1)

        cs = model.candidate_selector
        h_proj = cs.hidden_projection(dh).astype(mx.float32)
        pred_emb = cs.predecessor_codebook(prev_full).astype(mx.float32)
        succ_emb = cs.successor_codebook(eff_cand_full).astype(mx.float32)
        edges = mx.sum(pred_emb[:, :, None, :] * h_proj[:, :, None, :] * succ_emb, axis=-1)
        sel_scores = eff_cand_u + edges
        sel_logp = sel_scores - mx.logsumexp(sel_scores, axis=-1, keepdims=True)
        sel_nll = -mx.take_along_axis(sel_logp, gold_slot[:, :, None], axis=-1).squeeze(-1)
        sel_loss = mx.sum(sel_nll * gold_valid * pos_w_mx[None, :]) / mx.maximum(mx.sum(gold_valid * pos_w_mx[None, :]), 1.0)

        return unary_loss + 1.0 * sel_loss

    val_and_grad = nn.value_and_grad(draft, seq_loss_fn)

    step = 0
    accum_grads = None
    accum_cnt = 0
    accum_loss = 0.0
    t_train = time.monotonic()

    for ep in range(1, args.epochs + 1):
        ep_t0 = time.monotonic()
        sh_order = list(train_shard_paths)
        rng.shuffle(sh_order)
        for sh_i, sp_path in enumerate(sh_order):
            seqs = base_df2.load_split_npz(sp_path)
            order = list(range(len(seqs)))
            rng.shuffle(order)
            for idx_i, s_idx in enumerate(order, 1):
                seq = seqs[s_idx]
                tokens = seq["tokens"]
                P = seq["prompt_len"]
                lo = P
                hi = len(tokens) - B
                if hi <= lo:
                    continue
                pool = list(range(lo, hi))
                n_a = min(args.anchors_per_seq, len(pool))
                anchors_np = np.array(sorted(rng.sample(pool, n_a)), dtype=np.int32)
                anchors_mx = mx.array(anchors_np, dtype=mx.int32)

                blk_ids = np.full((n_a, B), mask_id, dtype=np.int32)
                blk_ids[:, 0] = tokens[anchors_np]
                blk_emb = mx.stop_gradient((emb(mx.array(blk_ids, dtype=mx.int32)) * emb_mult).astype(mx.float32))
                cat_h = mx.stop_gradient(mx.array(seq["cat_h_u16"]).view(mx.bfloat16).astype(mx.float32)[None, :, :])

                offsets = np.arange(P_len, dtype=np.int32)[None, :]
                t_pos = anchors_np[:, None] + offsets
                gold_np = tokens[t_pos + 1]
                prev_np = tokens[t_pos]
                gold_act_raw = tok_to_act[gold_np]
                gold_val_np = (gold_act_raw >= 0).astype(np.float32)
                gold_act_safe = np.where(gold_act_raw >= 0, gold_act_raw, 0).astype(np.int32)

                fin_h = mx.array(seq["final_h_u16"][t_pos]).view(mx.bfloat16)
                t_logits = train_head(fin_h).astype(mx.float32)
                t_probs = mx.stop_gradient(mx.softmax(t_logits, axis=-1))

                loss, grads = val_and_grad(
                    draft, blk_emb, cat_h, anchors_mx, t_probs,
                    mx.array(gold_act_safe, dtype=mx.int32),
                    mx.array(gold_val_np, dtype=mx.float32),
                    mx.array(gold_np, dtype=mx.int32),
                    mx.array(prev_np, dtype=mx.int32),
                )
                mx.eval(loss, grads)

                accum_loss += float(loss.item())
                accum_cnt += 1
                if accum_grads is None:
                    accum_grads = grads
                else:
                    accum_grads = tree_map(lambda a, b: a + b, accum_grads, grads)
                    mx.eval(accum_grads)

                is_last_of_epoch = (sh_i == len(sh_order) - 1) and (idx_i == len(order))
                if accum_cnt >= args.grad_accum or is_last_of_epoch:
                    scale = 1.0 / float(accum_cnt)
                    mean_grads = tree_map(lambda g: g * scale, accum_grads)
                    mean_grads, gnorm = base_df2.clip_grad_norm(mean_grads, max_norm=1.0)
                    lr = get_lr(step)
                    opt.learning_rate = lr
                    opt.update(draft, mean_grads)
                    mx.eval(draft.parameters(), opt.state, gnorm)
                    step += 1
                    if step % 25 == 0 or step == 1:
                        print(
                            f"  [ep={ep}/{args.epochs} step={step:04d}/{total_steps} lr={lr:.2e}] "
                            f"loss={accum_loss/accum_cnt:.4f} gnorm={float(gnorm.item()):.3f} ({time.monotonic()-t_train:.0f}s)",
                            flush=True,
                        )
                    accum_grads = None
                    accum_cnt = 0
                    accum_loss = 0.0
                    if step % 15 == 0:
                        mx.clear_cache()
            del seqs
            gc.collect()
            mx.clear_cache()

        t_ev = time.monotonic()
        ve = base_df2.evaluate_full_vocab(draft, emb, embed_scale, lmh, val_seqs, anchors_per_seq=20)
        sc = ve["E_tok_k6"] + 0.5 * ve["E_tok_k8"]
        history.append({"epoch": ep, **ve})
        print(f"[VAL epoch{ep}] (ep={time.monotonic()-ep_t0:.0f}s eval={time.monotonic()-t_ev:.1f}s) {json.dumps(ve)}", flush=True)
        if sc > best_score:
            best_score = sc
            base_df2.export_omlx_safetensors(draft, raw_cfg, args.export_dir)
            print(f"[stage3-v2] NEW BEST! Exported 81-tensor BF16 -> {args.export_dir} (E_k6={ve['E_tok_k6']} E_k8={ve['E_tok_k8']})", flush=True)
        mx.clear_cache()

    (work_dir / "train_history.json").write_text(json.dumps(history, indent=2), encoding="utf-8")
    print(f"[stage3-v2] DONE in {time.monotonic()-t_train:.1f}s! Best score={best_score:.3f}", flush=True)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--stage", choices=["rollout", "extract", "train", "all"], default="all")
    ap.add_argument("--target-dir", type=Path, default=ORACLE_TARGET_DIR)
    ap.add_argument("--draft-init", type=Path, default=DRAFT_STOCK_INIT)
    ap.add_argument("--prompts", type=Path, default=PROMPTS_V2)
    ap.add_argument("--work-dir", type=Path, default=WORK_V2)
    ap.add_argument("--export-dir", type=Path, default=EXPORT_V2)
    ap.add_argument("--max-prompts", type=int, default=960)
    ap.add_argument("--rollout-workers", type=int, default=4)
    ap.add_argument("--epochs", type=int, default=5)
    ap.add_argument("--anchors-per-seq", type=int, default=32)
    ap.add_argument("--grad-accum", type=int, default=4)
    ap.add_argument("--lr", type=float, default=1.0e-4)
    ap.add_argument("--min-lr", type=float, default=8.0e-6)
    ap.add_argument("--active-vocab", type=int, default=49152)
    ap.add_argument("--seed", type=int, default=2026)
    args = ap.parse_args()

    args.work_dir.mkdir(parents=True, exist_ok=True)
    rollouts_jsonl = args.work_dir / "dmlx_mixed_rollouts.jsonl"

    if args.stage in ("rollout", "all"):
        train_p, val_p = load_stratified_prompts(args.prompts, args.max_prompts, args.seed)
        stage1_dmlx_rollout(train_p, val_p, rollouts_jsonl, workers=args.rollout_workers)
    if args.stage in ("extract", "all"):
        stage2_extract_sharded(args.target_dir, args.draft_init, rollouts_jsonl, args.work_dir)
    if args.stage in ("train", "all"):
        stage3_train_sharded(args)


if __name__ == "__main__":
    main()
