# Third-Party Notices & Attributions

**Dumbrao Silicon Engine (DSE)** is released as a clean-room open-source collection of Metal/Zig patches, conversion/training scripts, benchmark suites, and meta-router tooling (**zero model weights included**).

This project builds upon and gratefully acknowledges the following upstream open-source projects, researchers, and model creators:

1. **`zouyee/dmlx`** — Native Zig/Metal/ANE inference engine for Apple Silicon ([Apache-2.0](https://github.com/zouyee/dmlx)). Our `patches/dmlx_mixed_oracle_a_v4.patch` adds 6 files (`+321/-10` lines) implementing selective Oracle-A `Q8_G64` dense loading and `BF16-MMA WK=8` Apple8 Metal kernels.
2. **`beamivalice/sushi`** — Specialized Apple Silicon STQ / SSD-streaming MoE engine ([GitHub](https://github.com/beamivalice/sushi)). Our `patches/dsv41x_sushi_v2.patch` implements zero-Xcode Runtime MSL JIT compilation, `H14` dynamic prefetch hysteresis, `MARKOV_Q8` kernels, per-layer `LAYER_TOPK`, non-NAX `SMAT` routing, and dead-stock layer release.
3. **`jundot/omlx`** — Continuous-batching MLX server for Apple Silicon ([GitHub](https://github.com/jundot/omlx)), used as our preserved Vision/rollback anchor (`fast-omlx`) and Qwen4 `affine8` 245K validation reference.
4. **Qwen Team (Alibaba)** — `Qwen/Qwen4-35B-A3B` (`Apache-2.0`), QSA Sparse Attention (`arXiv:2608.30320`), and GSPO (`arXiv:2507.18071`).
5. **DeepSeek AI** — `DeepSeek-V4.1-Flash-1214` architecture (`CED`, `CSA2`, `DSpark`, `mHC`, `Engram`).
6. **Community Checkpoint & Quantization Maintainers** — `nokeepai` (`Qwen4-35B-A3B-Unbound`), `peter21581` & `beamster` (`DeepSeek-V4.1-Flash-1214-Abliterated-Sushi-STQ-1.75bpw`), `rdsm`, `harness-hub`.
7. **Academic Research Cited in `docs/QWEN4_RL_512K_ROADMAP.md`** — SPROUT (`arXiv:2610.14405`), Orchard-SWE (`arXiv:2605.15040`), DAPO (`arXiv:2503.14476`), S* (`arXiv:2502.14382`), SWE-Master (`arXiv:2602.03411`), RISA (`arXiv:2608.22191`), SelfLoop-RL (`arXiv:2612.28220`), Post-Training Loops in Hybrid LLMs (`arXiv:2612.36244`), Crab (`arXiv:2604.28138`), and ReVeal (`arXiv:2506.11442`).
