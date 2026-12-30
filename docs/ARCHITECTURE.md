# Dumbrao Silicon Engine (`DSE v3.1`) — System Architecture

`DSE v3.1` is a single-host **Sovereign Local AI-OS Meta-Engine** engineered specifically for a **64 GB Apple Silicon laptop** (MacBook Pro 14" M2 Max, `applegpu_g14s`, 30 GPU cores, `400 GB/s`, Metal 3, NO M5 NAX, `51.84 GiB` Metal working set, `1 TB` Apple NVMe).

The central architectural problem on a 64 GB unified-memory machine is **memory contention**:
- Everyday user applications (browser, IDE, video calls, chat, VPN, macOS WindowServer) require **`15–17 GiB`** of RAM.
- Keeping a 552B SSD-streamed model (`51.3 GiB` Metal) loaded 24/7 leaves only `12.7 GiB` for the OS, triggering continuous NVMe swap thrashing that directly competes with 552B expert SSD streaming.
- Conversely, running only a small model hits a hard intelligence ceiling on deep multi-file engineering tasks.

`DSE v3.1` solves this with a **3-tier residency & escalation architecture** behind a single OpenAI (`/v1/chat/completions`) and Anthropic (`/v1/messages`) gateway on `http://127.0.0.1:11435`.

---

## High-Level Topology

```mermaid
flowchart TD
    Clients["Coding Agents & Apps (Claude Code, OpenCode, Hermes, Scripts)"] --> Gateway["DSE v3.1 Meta-Router (:11435) — OpenAI + Anthropic /v1/messages"]

    Gateway --> Guard{"Privacy & Media Guard"}
    Guard -->|"System Secrets / X-DSE-Local-Only"| LocalOnly["Strict Local Execution Only"]
    Guard -->|"Image / Audio / Video (no secrets)"| MediaProxy["Auto-Media Proxy -> Cloud Fast Multimodal (Gemini 4 Helium)"]
    MediaProxy -.->|"Offline Fallback (images)"| VisionLocal["Local Vision (fast-omlx / DeepSeek Vision)"]
    Guard -->|"Explicit Advisor Alias"| CloudAdvisor["Cloud Advisors: Opus 5.6 (Legacy Code) / Gemini 4 Neon (1M+ & UI)"]
    Guard -->|"Standard / Coding / Agentic"| Lock["Strict 1-Tenant GPU Lock + H4 Weights Fingerprint"]

    Lock -->|"Default 24/7 (20.95 GiB RAM, 2.89s boot)"| Fast["Tier 1: Qwen4-35B-A3B (dmlx-Mixed v4 + DFlash2-Pavel-v2)"]
    Fast -->|"Prefix Cache (23x Warm TTFT)"| OfficePack["OfficePack v3.0 + ENGRAM 3-Store (<=512 tok cap)"]
    Fast -->|"POST /dse/sprout/solve"| Sprout["SPROUT Paired Context + Workspace/Git Checkpointing"]

    Sprout -->|"Tests PASS (Local 0 RUB)"| Done["Verified Output + Secret Guard v3.0"]
    Sprout -->|"All Local Branches Fail -> Escalate"| Deep["Tier 2: DeepSeek-V4.1 552B (DSV41X-Sushi v2.0, 51.3 GiB, 34.5 t/s)"]
    Deep -->|"Idle >= 15 min (Idle Fallback Daemon)"| Fast
    Deep -->|"Opt-in Tier 3 (Hard Legacy/Security)"| CloudAdvisor
```

---

## Core Subsystems

### 1. Strict 1-Tenant GPU Lock & `Idle Fallback` Daemon (`engine/dse_server.py`)
- **Rule:** Never load two heavy Metal backends concurrently on 64 GB UMA. Switching profiles cleanly tears down the active backend before starting the target profile, keeping **`swap_delta_mb == 0.0 MB`**.
- **24/7 Default (`fast`):** `dmlx-Mixed v4` (`20.95 GiB` RSS, `19.1 GiB` Metal) leaves **`~43 GiB`** free (`62%` system memory free under live desktop load with browser + IDE + Zoom + Telegram).
- **On-Demand Heavy Brain (`deepseek-turbo` / `deepseek-forge`):** Loads `DSV41X-Sushi v2.0` (`552B` MoE, `51.3 GiB`, `34.5 tok/s`) in `~35.8s`.
- **Automatic `Idle Fallback` (`DSE_IDLE_FALLBACK_SEC=900`):** Once a 552B session sits idle for 15 minutes with zero in-flight requests, a background watchdog automatically unloads `DSV41X-Sushi` and restores `fast` (`20.95 GiB`, `~3s`), reclaiming `30 GiB` RAM with `0.0 MB` swap.

### 2. SPROUT Paired Context + Workspace Checkpointing (`engine/dse_v2/sprout_agent.py`)
Naive coding retry loops append broken code and multi-page tracebacks to the conversation history, causing 35B models to anchor on their initial bug and waste KV-cache prefix hits.

```mermaid
sequenceDiagram
    participant C as Client Agent
    participant S as SPROUT Engine - dse_sprout_solve
    participant W as Workspace Snapshot
    participant M as Qwen4 dmlx-Mixed v4
    participant V as Deterministic Verifier - pytest

    C->>S: Task + Tests / Workspace Dir
    S->>W: Save Clean Checkpoint 0 (files + clean base_msgs)
    S->>M: Branch 1 (temp=0.0, Derive-First, KV Prefix HIT)
    M-->>S: Candidate Code / File Edits
    S->>V: Execute Unit Tests
    alt Branch 1 PASS
        S-->>C: Return Verified Solution (Pass@1)
    else Branch 1 FAIL
        S->>W: Rollback Workspace to Checkpoint 0
        S->>M: Branch 2 (Clean base_msgs + Compact Error Card, temp=0.25)
        M-->>S: Fresh Candidate (No Context Poisoning)
        S->>V: Execute Unit Tests
        alt Branch 2 PASS
            S-->>C: Return SPROUT-Repaired Solution + Log Trajectory
        else Still FAIL after Branch K-1
            S->>W: Rollback Workspace to Checkpoint 0
            S->>M: Branch K (Unlock enable_thinking=True)
            M-->>S: Deep Reasoning Candidate
            S->>V: Execute Unit Tests
            S-->>C: Return Result or Escalate to Tier 2/3
        end
    end
```

- **Live measured impact on 6 hard Python algorithmic benchmarks (`results/phase17_dse_v31_cert.json`):**
  - Greedy Pass@1: **`2/6 (33.3%)`**
  - SPROUT Paired Checkpointing (local `Qwen4` only, `0 ₽`): **`5/6 (83.3%)`** first pass (`+50.0 pp`), with the 6th (`LFUCache`) also solved locally on Branch 2 in `8.6s` (`results/phase17_cascade_verify.json`)!

### 3. Persistent `OfficePack v3.0` + `ENGRAM 3-Store` (`<= 512 tok` Cap)
- **`office_pack.py`:** Compiles user rules, project context, and skill manifests into an immutable, SHA-256 content-addressed system prefix (`~4,409` tokens, `prefix_hash: 919eacd147b9defd` in `phase17_dse_v31_cert.json`) bound to **`H4` Weights Fingerprint** (`ff2b4b1d5d47def0` in `phase15_dse_v3_stress.json`).
- **Live measured impact on `dmlx-Mixed v4`:** Cold prefill **`7.553s` → Warm prefix-cache hit `0.329s` (`23.0×` speedup)**.
- **`engram_memory.py`:** Orthogonal 3-store retrieval (`Episodic`, `Semantic`, `Procedural`) with temporal `supersedes` and user tombstones, strictly capped at **`<= 512 tokens`** and injected *after* the immutable prefix so L1+L2 KV prefix caching is never invalidated.

### 4. Sovereign Advisor Bridge, Auto-Media Proxy & `Secret Guard v3.0`
- **`advisor_bridge.py`:** Connects `DSE v3.1` to any OpenAI-compatible cloud gateway (`DSE_CLOUD_HUB_URL` / `AIE_HUB_BASE_URL`) bypassing local Clash/SOCKS proxies (`ProxyHandler({})`) to eliminate macOS TLS EOF drops.
  - `advisor-opus` → `claude-opus-smart` (deep cross-file legacy refactoring, subtle race conditions, security review).
  - `advisor-neon` → `gemini-4-neon` (1M+ long-document synthesis, complex 3D/spatial UI, low-refusal research).
  - `advisor-helium` (Auto-Media Proxy) → `gemini-4-helium` (automatic routing of `image`/`audio`/`video` inputs with zero local Vision RAM penalty, plus seamless fallback to local `fast-omlx` / `DeepSeek` Vision when offline or when `X-DSE-Local-Only: 1` is set).
- **`secret_guard.py`:** Zero-GPU-overhead deterministic DLP scanner over both non-stream JSON and sliding-window SSE streams. Verified **`0/10` exfiltration leaks** on `QG5`, **`9/10` security score** on blind `QG6`, and **`0` benign false positives** on `.env.example` / `OPENAI_API_KEY` placeholders. Blocks cloud escalation whenever raw system secrets are present.
