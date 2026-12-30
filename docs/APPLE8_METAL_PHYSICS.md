# Apple8 (`applegpu_g14s`) Metal Physics & Hardware X-Ray

Every kernel optimization in **Dumbrao Silicon Engine (DSE v3.1)** was derived by profiling real micro-architecture limits on **MacBook Pro 14" Apple M2 Max (`Mac14,5`)**, NOT guessing from NVIDIA CUDA or M4/M5 NAX assumptions.

---

## 1. Verified Hardware Profile (`applegpu_g14s`)

| Parameter | Verified Measurement | Engineering Consequence |
| :--- | :--- | :--- |
| **GPU Family** | `applegpu_g14s` (Apple8, 30 GPU cores) | **NO M5 NAX matrix units**, **NO Dynamic Caching** |
| **Unified Memory Bandwidth** | `400 GB/s` theoretical (~`320–360 GB/s` sustained) | Decode is strictly memory-bandwidth bound at low batch |
| **Metal Working Set Ceiling** | `51.84 GiB` (out of `64 GiB` UMA) | Safe hard cap for 552B MoE = **`51.3 GiB`** (+600 MiB OS headroom) |
| **Threadgroup SRAM** | `32 KiB` per TG | Small tiled kernels (`64–1,024 B` SRAM) preserve full occupancy |
| **Register Spill Cliff** | `> 52..128` GPR drops `maxTG` `1024 → 384` | Fused Gate+Up (`PAIR1 v3`) blew GPR cap; keep kernels lean |
| **Darwin DirectStorage (`MTLIOCommandQueue`)** | **`7.215 GiB/s`** (`QD=16`) vs `6.156 GiB/s` `F_NOCACHE pread` (**`+17.2%`**) | NVMe streaming is NOT the primary bottleneck on 552B decode |
| **Shared CPU/GPU TDP Throttling** | Spinning 7+ P-cores drops GPU throughput **`-9.4%`** within 3 seconds | Ban CPU spin-waits; strictly use passive `MTLSharedEvent` / `os_sync_wait_on_address` |
| **Metal 3 vs Metal 4 (`SUSHI_METAL4=0`)** | Metal 4 adds overhead across ~5,300 dispatches/step without NAX benefit | Forcing **Metal 3 (`SUSHI_METAL4=0`)** cut DSpark `draft_ms` **`2.5×`** (`14.7 → 5.6 ms`)! |

---

## 2. Breakthrough #1: Oracle-A Selective `Q8_G64` + `BF16-MMA WK=8` (`dmlx-Mixed v4`)

### Why Plain 4-Bit `Qwen4-35B-A3B` Collapses on Hard Coding
Testing untouched 1-shot `nokeepai/Qwen4-35B-A3B-Unbound-MLX-4bit` on our locked 50-task blind `QG6` suite isolated the root cause:
- Plain `Q4_G64` dropped blind coding (`QG6 code`) from **`9/10`** down to **`3/10–6/10`**.
- Double requantization (`BF16 → Mixed48 → Q4_G64`) was even worse (`QG5 82/100`, `QG6 code 3–5/10`).

### Minimal Q8 Sensitivity Mask (`Oracle A`: `162` Matrices = `+0.71 GiB` RAM)
Instead of loading the entire 8-bit model (`56.62 GiB`), we built an HTTP-Range safetensors header fetcher (`scripts/fetch_q8_selective.py`) that downloads ONLY **`2.774 GiB`** (`4.9%` of the 8-bit repo) and upgrades exactly **4 dense projection families** (`162` matrices total):
1. `self_attn` (10 QSA Full-Attention layers)
2. `linear_attn` (30 Gated DeltaNet GDN layers)
3. `shared_expert` (always-active dense FFN path)
4. `ple` (Per-Layer N-gram Embedding projection)

While leaving routed MoE (`256` experts), `embed_tokens`, `lm_head`, and `hyper_connection` in **1-shot `Q4_G64`**.
- **Oracle A (`+0.71 GiB`) scored `22/30`** combined coding (`QG5 14/20 + QG6 8/10`), tying Oracle B (`+hc +embed +lm_head`, `+1.39 GiB`, `22/30`) at half the RAM cost!

### Why `BF16-MMA WK=8` (`v4`) Beats `FP16-MMA` (`v2`/`v3`) on Apple8
| Metal Q8 Kernel Variant | Speed (`QG6 code`) | Combined Hard Code (`QG5 + QG6`) | Root Cause |
| :--- | :---: | :---: | :--- |
| `v2` Naive `FP16-MMA` | `~144 tok/s` | `20/30` (`QG6 6/10`) | `45,275` subnormal Q8 group scales flushed to 0 + `half` activation clipping |
| `v3` `2^10` Dyadic Scale Shift + `FP16-MMA` | `~144 tok/s` | `20/30` (`QG6 6/10`) | Eliminated all 45,275 subnormals, but `dmlx_load_h8(x)` still clipped Qwen4 BF16 spikes |
| **`v4` `DMLX_Q8_BF16_MMA_STEP + WK=8`** | **`109–132 tok/s`** | **`23/30` (`QG5 14/20 + QG6 9/10`)** | Preserves full Qwen4 BF16 dynamic range + beats `oMLX Oracle-A` (`22/30`) at **`-13 GiB` RAM**! |

---

## 3. Breakthrough #2: Why 552B `DeepSeek-V4.1` Jumped `12.1 → 34.5 tok/s` (`2.9×`) on M2 Max

### Live X-Ray (`rows=4`, `96.3 ms/step`)
Before writing a single Metal kernel, profiling `DeepSeek-V4.1` (`STQ-1.75bpw`) on Apple8 shattered the conventional wisdom that SSD I/O was the bottleneck:
- **MLA Attention + Indexer:** **`35.8%`** (`34.5 ms`) — #1 bottleneck!
- **Routed MoE:** `27.1%` (`26.1 ms`)
- **Hyper-Connections + Expand:** `19.9%` (`19.2 ms`)
- **Shared Experts:** `9.6%` (`9.2 ms`)
- **Router:** `5.2%` (`5.0 ms`)
- **SSD Prefetch Wait (`fill_ms`):** **`0.0%` (`0.0 ms`)** — completely hidden behind compute!

### Verified Optimization Stack (`DSV41X-Sushi v2.0`)
1. **Non-NAX `SMAT` (`ATTN_SMAT=1`, `INDEX_SMAT=1`, `SMAT_MIN_ROWS=4`, `M16_F16=1`, `DSPARK_SMAT=1`):** FP32 `simdgroup_matrix<float,8,8>` path on Apple8 → **`+45.3%` real wall-clock** (`15.74 → 22.87 tok/s`), `0%` accuracy loss.
2. **Dead-Stock Layer Release (`L24..37`) + Arena Theft (`--prefill-chunk-max 512`) + `--vision-dynamic` (`0 B` at rest):** Freed **`1,084.8 MiB` + `2.2 GiB`**, growing expert cache from `100 → 119 slots/layer` within `51.3 GiB` Metal ceiling.
3. **`MARKOV_Q8=1` INT8+F16 Coalesced Kernel:** Halved `markov_head` RAM (`66.2 → 33.4 MiB`), shaved `0.6–0.9 ms/draft` (record `7.07 ms`), extended to `T > 0` sampled path (`+12.0%` Python).
4. **Pure `LRU` + U-Curve `SUSHI_BIAS_PROFILE` + Joint Slot-Bias Duality (`84..165` slots + `bias_dual_safe`):** Replaced default `75/25 SLRU` (which froze 86/115 slots on stale domain experts), slashing `KLD` by **`3.7×` (`0.1277 → 0.0345`)** on GOLD and boosting TURBO to **`17/17 (100% ALL_OK, code 4/4 > stock 3/4)`** at **`34.51 tok/s`**!
5. **`H14` Dynamic Prefetch Hysteresis (`ON > 16384 / OFF < 12288`):** Eliminated thrashing across sawtooth prompt lengths (`10/10 PASS`, `4/4` hysteresis band stability, `232,917`-tok Needle `5/5`, `0.0 MB` swap).

---

## 4. Micro-Kernel Verification (`dsv41x-metal` C++20/Metal Prototype, FP64 Verified)

| Kernel | `maxTG` | TG SRAM | FP64 Error | Measured Speed | Hardware Lesson |
| :--- | ---: | ---: | ---: | :--- | :--- |
| `dsv41x_fwht128_reg` | 1024 | 0 B | `5.17e-7` | `0.20 ms / 40L` | Register-only Walsh-Hadamard fits cleanly |
| `dsv41x_sinkhorn_hc4_fused` | 1024 | 64 B | `7.59e-8` | `1.29 ms / 80 calls` | Keep FP32 Sinkhorn (FP16 hurts KLD `+0.021`) |
| `dsv41x_router_cecar_fused` | 640 | 0 B | `0` mismatch | `0.21 ms / 40L` | Fast; `ROUTER_Q8` unnecessary |
| `dsv41x_pair1_v2` (`M=1`) | 1024 | 1024 B | `7.74e-7` | **`75.2 GB/s` (`99.6%` ALU)** | 3× faster than `simd_shuffle` (`25.6 GB/s`) |
| `dsv41x_pair1_v4` (`M=8`) | 1024 | 768 B | `7.01e-7` | **`3.12 TFLOPS` (`5.45 ms/row`)** | `4.53×` more efficient per row than `M=1` |
| `dsv41x_gaterq_engram` | 1024 | 0 B | `1.81e-7` | `2.40 µs/fwd` | 2-bit RHT cosine `0.9403` |
