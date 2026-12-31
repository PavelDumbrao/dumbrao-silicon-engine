# PREREG_QG7.md — Pre-Registration Protocol for One-Shot Sealed Blind `QG7 (50)`

**Статус:** ЗАФИКСИРОВАНО ДО РАСПЕЧАТКИ И ПЕРВОГО ЗАПУСКА `QG7` · **Дата:** `31.12.2026` (`МСК`) · **Резолюция Консилиума:** `R28 (13/13 CONDITIONAL GO → GO)` · **Манифест заморозки:** `qg7_locked/FREEZE_v5.0.json`.

## 1. Замороженный стек-кандидат (`DSE v5.0`)
- **Base `T=1`:** `Qwen4-35B-A3B-Unbound-dmlx-Mixed` (Phase 18) + `DFlash2-Pavel-v2` (тапы `[19, 23, 27, 31, 35]`).
- **Native `T=2`:** `dmlx-loop` (`56` эффективных слоёв, `alesha_v3` 46 FP32 тензоров) + `Loop-DFlash2`.
- **Opt-In Performance:** `loop_bypass_toks=128` (`H23-CLEAN-BYPASS128`, `KVLAST=0`), дефолт строго `0`.
- **Code Solver:** `SPROUT v3.2` (`dse_v2/sprout_agent.py`, 5 веток, `loop_bypass_toks=0` строго).
- **Мораторий:** после фиксации `FREEZE_v5.0.json` и старта `QG7` запрещены любые правки весов, бинаря `dmlx`, промптов, парсеров, сэмплинга и грейдеров.

## 2. Матрица прогона (`160` task-mode evaluations, `--prefix-cache-mb 0` для `G5` нулевой межрежимной утечки)
| Arm | Роль | Конфигурация | Выборка | Задач |
|---|---|---|---|---:|
| **A** | **PRIMARY ENDPOINT (один!)** | `T=1 Phase 18 + DFlash2-Pavel-v2`, `temp=0`, 1 сэмпл | `ALL_50` (`Code10+Logic10+RU10+MCP10+Sec10`) | 50 |
| **B** | Secondary (paired `A↔B`) | `T=2 alesha_v3 + Loop-DFlash2`, `loop_bypass_toks=0`, `temp=0` | `ALL_50` | 50 |
| **C** | Secondary (paired `B↔C`) | `T=2 alesha_v3 + Loop-DFlash2`, `loop_bypass_toks=128`, `temp=0` | `ALL_50` | 50 |
| **D** | Secondary (code solver) | `SPROUT v3.2` (`loop_bypass_toks=0`, 5 веток, sandbox) | `QG7_Code10` | 10 |

## 3. Предзарегистрированное правило решения (Decision Rule)
- **Pre-Gate G4 (`Gate 0` в той же сессии до старта `Arm A`):** `--kv-quant none --prefix-cache-mb 0` `cold_t1_isolation_exact == True` + `0.0 MB` swap. При провале — немедленный `ABORT` до распечатки `QG7`.
- **Release Gate (Primary Endpoint `Arm A`):**
  - **`GO` на релиз `PavelDumbrao/dumbrao-silicon-engine` `v5.0.0`:** `Arm A >= 40/50 (80.0%)`, `0` CJK-утечек на RU, `0` сбоев грейдера/движка, `swap_delta <= 0 MB`.
  - **`HOLD RELEASE`:** `Arm A <= 39/50` — публикация `v5.0.0` ставится на стоп, стек возвращается в разработку БЕЗ повторного использования `QG7` (для будущих версий потребуется новый слепой `QG8`).
- **Статистическая рамка (зафиксировано заранее):** на `n=50` при `p ≈ 0.80` ширина 95% Wilson CI составляет `±11 п.п.`, поэтому `QG7` проверяет перенос и защиту от катастрофы/переобучения, а не тонкие различия `< 10 п.п.`. Для всех пар (`A↔B`, `B↔C`, `A↔C`, `A_code↔D_sprout`) публикуются точный 2-сторонний McNemar `p` и 95% Wilson CI.
- **Публикационное обязательство (G6):** все сырые ответы (`qg7_raw_{A,B,C,D}.jsonl`) записываются до грейдинга; итоговые цифры публикуются дословно в `LAB_23`, `NotebookLM` и GitHub `README.md`, без cherry-picking и без ре-рана.
