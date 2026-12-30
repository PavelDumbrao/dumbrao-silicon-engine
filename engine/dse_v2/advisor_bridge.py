#!/usr/bin/env python3
"""
DSE v3.1 — Sovereign Cloud Advisor & Auto-Media Bridge (via AIE Model Hub).

Routes explicit advisor requests and multimodal (image/video/audio) payloads cleanly to
Pavel's verified AIE Model Hub (`https://your-llm-gateway.example.com`) with:
  - Direct TLS bypassing local Clash proxy (`ProxyHandler({})` — avoids SSL EOF on Mac)
  - Strict Privacy Guard (never sends local-only or raw system secrets to cloud)
  - Advisor role mapping:
      * advisor-opus   -> claude-opus-smart  (hard legacy refactoring, race conditions, security)
      * advisor-neon   -> gemini-4-neon      (1M+ docs, complex UI/3D, low-refusal research)
      * advisor-helium -> gemini-4-helium    ($0.09/1M fast photo/video/audio analyzer)
  - Clean offline fallback metadata so DSE can fall back to local fast-omlx / deepseek Vision.
"""
from __future__ import annotations

import copy
import json
import os
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

HOME = Path.home()
AIE_HUB_ENV_PATH = HOME / ".gemini" / "antigravity" / "secrets" / "cloud-hub.env"
DEFAULT_HUB_URL = "https://your-llm-gateway.example.com"

ADVISOR_ALIASES: dict[str, dict[str, str]] = {
    "advisor-opus": {"hub_model": "claude-opus-smart", "role": "deep-coding-security"},
    "cloud-opus": {"hub_model": "claude-opus-smart", "role": "deep-coding-security"},
    "opus-5-6": {"hub_model": "claude-opus-smart", "role": "deep-coding-security"},
    "claude-opus-5-6": {"hub_model": "claude-opus-smart", "role": "deep-coding-security"},
    "claude-opus-smart": {"hub_model": "claude-opus-smart", "role": "deep-coding-security"},
    "advisor-neon": {"hub_model": "gemini-4-neon", "role": "uncensored-research-1m-ui"},
    "cloud-neon": {"hub_model": "gemini-4-neon", "role": "uncensored-research-1m-ui"},
    "gemini-4-neon": {"hub_model": "gemini-4-neon", "role": "uncensored-research-1m-ui"},
    "neon": {"hub_model": "gemini-4-neon", "role": "uncensored-research-1m-ui"},
    "advisor-helium": {"hub_model": "gemini-4-helium", "role": "fast-media-vision-audio-video"},
    "advisor-media": {"hub_model": "gemini-4-helium", "role": "fast-media-vision-audio-video"},
    "cloud-media": {"hub_model": "gemini-4-helium", "role": "fast-media-vision-audio-video"},
    "gemini-4-helium": {"hub_model": "gemini-4-helium", "role": "fast-media-vision-audio-video"},
}

MEDIA_PART_TYPES = {"image_url", "image", "input_audio", "audio", "audio_url", "video", "video_url"}


def load_hub_config() -> tuple[str, str]:
    """Read AIE Model Hub base URL and API key from ~/.gemini/antigravity/secrets/cloud-hub.env."""
    base_url = os.environ.get("AIE_HUB_BASE_URL", "").strip()
    api_key = os.environ.get("AIE_HUB_API_KEY", "").strip()
    if (not base_url or not api_key) and AIE_HUB_ENV_PATH.exists():
        for raw in AIE_HUB_ENV_PATH.read_text(encoding="utf-8", errors="ignore").splitlines():
            line = raw.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            k, v = line.split("=", 1)
            k = k.strip().removeprefix("export ").strip()
            v = v.strip().strip('"').strip("'")
            if k == "AIE_HUB_BASE_URL" and not base_url:
                base_url = v
            elif k == "AIE_HUB_API_KEY" and not api_key:
                api_key = v
    return (base_url or DEFAULT_HUB_URL).rstrip("/"), api_key


def hub_configured() -> bool:
    _, key = load_hub_config()
    return bool(key)


def detect_media_kinds(messages: list[dict[str, Any]]) -> list[str]:
    """Return sorted media kinds present in OpenAI-style messages (e.g. ['image'], ['audio'], ['video'])."""
    found: set[str] = set()
    for m in messages or []:
        c = m.get("content")
        if not isinstance(c, list):
            continue
        for part in c:
            if not isinstance(part, dict):
                continue
            pt = str(part.get("type") or "").lower()
            if pt in ("image_url", "image"):
                found.add("image")
            elif pt in ("input_audio", "audio", "audio_url"):
                found.add("audio")
            elif pt in ("video", "video_url"):
                found.add("video")
    return sorted(found)


def resolve_advisor_alias(req_model: str) -> dict[str, str] | None:
    key = (req_model or "").strip().lower()
    return ADVISOR_ALIASES.get(key)


def _strip_local_only_fields(payload: dict[str, Any], hub_model: str) -> dict[str, Any]:
    out = copy.deepcopy(payload)
    out["model"] = hub_model
    out["stream"] = False
    for k in ("chat_template_kwargs", "engram_query", "reasoning_effort", "repetition_penalty", "min_p", "top_k"):
        out.pop(k, None)
    return out


def call_advisor_chat(
    payload: dict[str, Any],
    hub_model: str,
    timeout: float = 120.0,
    retries: int = 3,
) -> tuple[int, dict[str, str], bytes]:
    """Call AIE Model Hub /v1/chat/completions bypassing system proxy."""
    base_url, api_key = load_hub_config()
    if not api_key:
        err = json.dumps({"error": "AIE_HUB_API_KEY missing; cloud advisor unavailable"}).encode("utf-8")
        return 503, {"Content-Type": "application/json"}, err

    clean_payload = _strip_local_only_fields(payload, hub_model)
    body = json.dumps(clean_payload, ensure_ascii=False).encode("utf-8")
    url = base_url + "/v1/chat/completions" if not base_url.endswith("/v1") else base_url + "/chat/completions"

    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    last_err = "unknown error"
    for attempt in range(max(1, retries)):
        req = urllib.request.Request(
            url,
            data=body,
            headers={
                "Content-Type": "application/json",
                "Authorization": f"Bearer {api_key}",
                "User-Agent": "DumbraoSiliconEngine/3.1",
            },
            method="POST",
        )
        try:
            with opener.open(req, timeout=timeout) as resp:
                data = resp.read()
                hdrs = {k: v for k, v in resp.getheaders()}
                hdrs["X-DSE-Cloud-Model"] = hub_model
                return resp.status, hdrs, data
        except urllib.error.HTTPError as he:
            code = he.code
            try:
                err_data = he.read()
            finally:
                he.close()
            # Fast-fail on auth/billing/rate errors
            if code in (400, 401, 402, 403, 404, 429):
                return code, {"Content-Type": "application/json", "X-DSE-Cloud-Model": hub_model}, err_data
            last_err = f"HTTP {code}: {err_data.decode('utf-8', 'replace')[:240]}"
        except Exception as e:
            last_err = str(e)
        if attempt + 1 < retries:
            time.sleep(0.8 * (attempt + 1))

    err = json.dumps({"error": f"AIE Model Hub advisor '{hub_model}' failed: {last_err}"}).encode("utf-8")
    return 502, {"Content-Type": "application/json", "X-DSE-Cloud-Model": hub_model}, err


def check_hub_health(timeout: float = 6.0) -> dict[str, Any]:
    base_url, api_key = load_hub_config()
    if not api_key:
        return {"ok": False, "configured": False, "error": "AIE_HUB_API_KEY missing"}
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    url = base_url + "/health"
    req = urllib.request.Request(url, headers={"User-Agent": "DumbraoSiliconEngine/3.1"})
    t0 = time.perf_counter()
    try:
        with opener.open(req, timeout=timeout) as resp:
            raw = resp.read().decode("utf-8", "replace")
            return {
                "ok": resp.status == 200,
                "configured": True,
                "latency_ms": round((time.perf_counter() - t0) * 1000, 1),
                "url": base_url,
                "health": json.loads(raw) if raw.startswith("{") else raw[:200],
            }
    except Exception as e:
        return {"ok": False, "configured": True, "url": base_url, "error": str(e)}
