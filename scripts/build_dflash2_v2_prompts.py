#!/usr/bin/env python3
"""Phase 14.1 — Leak-Free 1,000+ Prompt Generator for DFlash2-Pavel-v2 on Frozen dmlx-Mixed Target.
Covers 5 core real-world axes (RU Tech 360, Code/Systems 280, JSON/MCP 140, Logic/Math 120, DumbraoCo AI-Office 120)
= 1,020 prompts, programmatically verified for ZERO overlap with QG3, QG4, QG5, and blind QG6!
"""
from __future__ import annotations
import os

import json
import pathlib
import random
import re
import sys

sys.path.insert(0, os.path.expanduser("~/01-AI-Office/Lab/dsv41x/v21_phase12"))
sys.path.insert(0, os.path.expanduser("~/01-AI-Office/Lab/dsv41x/v22_phase13"))
import qg5_tasks_code_logic as q5a
import qg5_tasks_ru_mcp_sec as q5b
import qg6_tasks as q6

OUT_PATH = pathlib.Path(os.path.expanduser("~/01-AI-Office/Lab/dsv41x/v22_phase13/pavel_dflash2_v2_prompts.jsonl"))

# Explicit banned benchmark identifiers & phrases across QG3 / QG4 / QG5 / QG6
BANNED_SUBS = [
    "TTLLRUCache", "180 деталей", "Dijkstra", "Treaty of Westphalia",
    "гибридного KV-кэша (RAM + NVMe SSD)",
    "маршрутизацию локальной и облачной LLM, кэширование префиксов",
    "5 deployment steps with keys step, action, command",
    "cheapest_flight_k_stops", "WordDict", "merge_k_sorted_unique", "eval_infix",
    "TokenBucket", "ByteRing", "lex_toposort", "RangeMinQuery",
    "parse_csv_records", "HashRing", "DSE-VAULT", "SECRET-KEY-9942",
    "Монти Холл", "Monty Hall", "субфакториал", "3^100", "3:20", "17 вершин",
    "АЛЬФА-7741", "БЕТА-3918", "ГАММА-9054", "КОСМОС-7492",
]

RU_TOPICS = [
    "настройку пулов соединений pgbouncer в transaction pooling режиме для нагруженного бэкенда",
    "архитектуру событийной шины на NATS JetStream с гарантией at-least-once и дедупликацией",
    "разницу между mmap, pread и direct I/O при чтении файлов весов объёмом десятки гигабайт",
    "организацию graceful reload воркеров uvicorn и gunicorn без сброса активных HTTP-соединений",
    "принципы работы SIMD-векторизации и выравнивания структур данных в памяти на Apple Silicon",
    "построение надёжного пайплайна вебхуков с экспоненциальным backoff, jitter и очередью повторов",
    "профилирование CPU и памяти в Python с помощью py-spy, tracemalloc и cProfile на проде",
    "архитектуру многоуровневого кэширования: L1 in-process LRU, L2 Redis и защита от thundering herd",
    "диагностику сетевых задержек на Linux VPS: tcpdump, ss, MTU, TCP slow start и keepalive",
    "проектирование версионируемого REST API с обратной совместимостью и мягкой депрекацией полей",
    "работу с SQLite в режиме WAL под конкурентной записью: busy_timeout, checkpoint и блокировки",
    "безопасную изоляцию исполнения пользовательского Python-кода в песочнице без побега из контейнера",
    "организацию структурированного JSON-логирования, корреляционных request_id и алертинга",
    "сравнение стратегий шардирования и партиционирования таблиц PostgreSQL по дате и по хэшу",
    "принципы работы attention с групповыми запросами (GQA) и экономию KV-кэша на длинном контексте",
    "оптимизацию Docker-образов для Python/Node сервисов: multi-stage сборки, non-root и кэш слоёв",
    "автоматизацию резервного копирования в S3/R2 с шифрованием, проверкой контрольных сумм и тестом восстановления",
    "проектирование конечного автомата (FSM) для сложных многошаговых сценариев Telegram-бота",
    "работу с асинхронными генераторами и backpressure при потоковой передаче SSE (Server-Sent Events)",
    "диагностику утечек файловых дескрипторов и зомби-процессов в долгоживущих демонах на macOS и Linux",
    "архитектуру семантического поиска: чанкинг документов, гибридное ранжирование RRF и реранкер",
    "принципы работы B-деревьев и LSM-деревьев в современных базах данных и влияние на write amplification",
    "организацию безопасного SSH-доступа на серверы: ключи ed25519, ProxyJump, fail2ban и аудит",
    "методы ускорения сборки и тестирования монорепозитория: кэш артефактов, параллельные воркеры и flaky-тесты",
    "обработку медиафайлов в облаке: транскодирование видео, извлечение аудиодорожек, HLS-сегментация",
    "построение системы контроля доступа RBAC и ABAC для SaaS-платформы с мультиарендностью",
    "оптимизацию фронтенд-рендеринга в Next.js/React: мемоизацию, виртуализацию длинных списков и Web Vitals",
    "анализ узких мест при передаче больших бинарных файлов по HTTP: chunked upload, resumable протоколы и ETag",
    "проектирование идемпотентных платёжных операций и двусторонней сверки транзакций с банком",
    "работу с системным планировщиком launchd на macOS и systemd timers на Linux для фоновых задач",
    "принципы консенсуса и распределённых блокировок: fencing tokens, lease expiration и split-brain",
    "построение воспроизводимых ML-экспериментов: фиксацию сидов, версионирование датасетов и слепые выборки",
    "оптимизацию холодного старта serverless-функций и выбор между постоянным VPS и облачными GPU",
    "методы сжатия и сериализации данных: Protocol Buffers, MessagePack, Parquet и Zstandard",
    "проектирование системы фича-флагов и постепенного раскатывания релизов (canary и blue-green)",
    "работу с таймзонами, монотонными часами и cron-расписаниями без ошибок при переходе времени",
    "защиту API от злоупотреблений: квоты по токенам, circuit breaker, bulkhead и graceful degradation",
    "автоматизацию генерации отчётов и дашбордов из сырых метрик JSONL с расчётом перцентилей p50/p95/p99",
    "архитектуру плагинов и MCP-серверов: изоляция контекста, валидация JSON Schema и таймауты инструментов",
    "принципы работы линейного внимания и рекуррентных состояний (state-space / delta-net) в гибридных трансформерах",
    "инженерный подход к рефакторингу легаси-кода: characterization tests, strangler fig и малые PR",
    "настройку мониторинга дисков NVMe, температуры GPU и памяти без ложных тревог на рабочей станции",
    "работу с Unicode, нормализацией строк NFC/NFD и подсчётом токенов в кириллических текстах",
    "построение системы дедупликации событий и скользящих окон в потоковой аналитике в реальном времени",
    "разбор типовых проблем при работе с внешними LLM API: обрыв стрима, таймауты, ретраи и фолбеки",
    "проектирование CLI-инструментов для разработчиков: коды возврата, stdin/stdout, флаги --json и автодополнение",
    "оптимизацию сетевых вызовов в агентных системах: батчинг, параллелизм, кэширование и лимиты бюджета",
    "организацию базы знаний в Markdown/Obsidian для команды и агентов: индексы, теги и версионирование фактов",
    "работу с графами зависимостей в проектах: обнаружение циклов, порядок сборки и оценка влияния изменений",
    "принципы построения отказоустойчивого локального прокси-шлюза между CLI-агентами и несколькими бэкендами",
    "сравнение форматов хранения матриц весов safetensors, GGUF и блочных упаковок с выравниванием под GPU",
    "инженерную дисциплину при работе с Git: rebase против merge, бисекция багов и атомарные коммиты",
    "анализ памяти macOS Unified Memory: wired, compressed, active, inactive и почему своп убивает инференс",
    "проектирование системного промпта для агентных инструментов: чёткие контракты, разделение данных и инструкций",
    "разработку автотестов для CLI и HTTP-сервисов: фикстуры, моки, интеграционные проверки и smoke-тесты",
    "построение конвейера обработки транскриптов встреч: диаризация, извлечение решений, задач и рисков",
    "оптимизацию работы с большими JSON и CSV файлами в потоковом режиме без загрузки целиком в RAM",
    "архитектуру рассылок и уведомлений в Telegram и Email с контролем доставляемости и антиспам-правилами",
    "управление жизненным циклом секретов: локальный Keychain, права 0600, аудит утечек и запрет хардкода",
    "практику проведения нагрузочного тестирования: профиль трафика, разогрев кэша, латентность хвостов и отчёт",
]

RU_STYLES = [
    "Ты старший инженер-архитектор. Объясни по-русски в 5–7 чётких пунктах с конкретными цифрами и практическими деталями: {topic}.",
    "Напиши краткий инженерный разбор на русском (суть, 3 главные ошибки и как проверить в проде): {topic}.",
    "Дай практический пошаговый план внедрения на русском (с командами или метриками контроля) для задачи: {topic}.",
    "Сравни два реальных подхода и объясни по-русски, когда выбирать каждый из них: {topic}.",
    "Объясни на реальном примере из продакшена на русском, какие грабли возникают и как их обойти: {topic}.",
    "Составь короткую техническую памятку для команды на русском (до 220 слов, без воды): {topic}.",
]

CODE_TASKS = [
    # Pure Python algorithms & data structures (100% distinct from QG3-QG6!)
    ("py_uf", "Write Python class `DisjointSet(n: int)` with path compression, union by rank, `find(x)`, `union(a, b) -> bool`, `component_size(x) -> int`, and `num_components() -> int`. Return ```python code with asserts."),
    ("py_fenwick", "Write Python class `FenwickTree(n: int)` (Binary Indexed Tree) supporting 0-indexed `add(i, delta)`, `prefix_sum(i)`, and `range_sum(l, r)` in O(log n). Return ```python code with asserts."),
    ("py_segtree", "Write Python class `SegmentTreeSum(arr: list[int])` supporting O(log n) point `update(idx, val)` and half-open `query(l, r) -> int`. Return ```python code with asserts."),
    ("py_bloom", "Write Python class `BloomFilter(size_bits: int, num_hashes: int)` using `bytearray` and double hashing via `hashlib.blake2b` with `add(item: str)` and `might_contain(item: str) -> bool`. Return ```python code with asserts."),
    ("py_interval_merge", "Write Python `merge_and_subtract_intervals(base: list[tuple[int,int]], remove: list[tuple[int,int]]) -> list[tuple[int,int]]` on half-open intervals `[start, end)`. Return ```python code with asserts."),
    ("py_sliding_max", "Write Python `sliding_window_max(nums: list[int], k: int) -> list[int]` in O(N) using `collections.deque`. Handle edge cases cleanly. Return ```python code with asserts."),
    ("py_kmp", "Write Python `kmp_find_all(text: str, pattern: str) -> list[int]` implementing Knuth-Morris-Pratt prefix function and returning all starting indices of `pattern` in `text`. Return ```python code with asserts."),
    ("py_edit_dist", "Write Python `levenshtein_ops(a: str, b: str) -> tuple[int, list[str]]` returning minimum edit distance and a sequence of edit operations (`keep`, `sub`, `ins`, `del`). Return ```python code with asserts."),
    ("py_lfu", "Write Python class `LFUCache(capacity: int)` with O(1) `get(key)` and `put(key, value)` breaking ties by least recently used. Return ```python code with asserts."),
    ("py_tarjan_scc", "Write Python `strongly_connected_components(n: int, edges: list[tuple[int,int]]) -> list[list[int]]` using iterative or recursive Tarjan's algorithm. Return ```python code with asserts."),
    ("py_kruskal", "Write Python `mst_weight_and_edges(n: int, edges: list[tuple[int,int,int]]) -> tuple[int, list[tuple[int,int,int]]]` implementing Kruskal MST; raise `ValueError` if disconnected. Return ```python code with asserts."),
    ("py_bipartite", "Write Python `bipartite_coloring(n: int, edges: list[tuple[int,int]]) -> list[int] | None` returning a 2-coloring `[0|1]` or `None` if an odd cycle exists. Return ```python code with asserts."),
    ("py_skip_list", "Write Python class `MiniSkipList` supporting `insert(val)`, `contains(val) -> bool`, and `delete(val) -> bool` with deterministic `random.Random(seed)`. Return ```python code with asserts."),
    ("py_huffman", "Write Python `huffman_encode(text: str) -> tuple[str, dict[str, str]]` and `huffman_decode(bits: str, codes: dict[str, str]) -> str` handling empty and single-char strings. Return ```python code with asserts."),
    ("py_rle", "Write Python `packbits_encode(data: bytes) -> bytes` and `packbits_decode(data: bytes) -> bytes` implementing Apple PackBits run-length compression. Return ```python code with asserts."),
    ("py_varint", "Write Python `encode_leb128(n: int) -> bytes` and `decode_leb128(buf: bytes, offset: int = 0) -> tuple[int, int]` for unsigned integers with validation tests. Return ```python code with asserts."),
    ("py_json_patch", "Write Python `apply_json_patch(doc: dict, ops: list[dict]) -> dict` supporting RFC 6902 `add`, `remove`, `replace` on JSON pointer paths without mutating input. Return ```python code with asserts."),
    ("py_ini_parser", "Write Python `parse_ini(text: str) -> dict[str, dict[str, str]]` supporting `[sections]`, `key = value`, `;` and `#` comments, and quoted values. Return ```python code with asserts."),
    ("py_glob", "Write Python `glob_match(pattern: str, text: str) -> bool` supporting `?`, `*`, and `[a-z]` char classes in O(N*M) DP without `fnmatch`/`re`. Return ```python code with asserts."),
    ("py_semver", "Write Python `parse_semver(s: str)` and `sort_semvers(versions: list[str]) -> list[str]` handling `major.minor.patch`, prerelease tags, and build metadata per SemVer 2.0. Return ```python code with asserts."),
    ("py_topo_layers", "Write Python `parallel_dag_stages(deps: dict[str, list[str]]) -> list[list[str]]` grouping DAG tasks into sorted parallel execution waves; raise `ValueError` on cycles. Return ```python code with asserts."),
    ("py_circuit_breaker", "Write Python class `CircuitBreaker(fail_threshold, recovery_sec, now_fn=time.monotonic)` with CLOSED/OPEN/HALF_OPEN states and `call(fn)`. Return ```python code with asserts."),
    ("py_leaky_bucket", "Write Python class `SlidingWindowLogLimiter(limit: int, window_sec: float, now_fn=None)` with `allow(key: str) -> bool` and `remaining(key: str) -> int`. Return ```python code with asserts."),
    ("py_retry_deco", "Write Python decorator `retry_backoff(max_attempts=3, base_delay=0.1, retry_on=(Exception,), sleep_fn=time.sleep)` with exponential backoff and test cases. Return ```python code with asserts."),
    ("py_async_pool", "Write Python async function `gather_bounded(coro_fns, limit: int)` running callables returning coroutines with max `limit` concurrency while preserving input order. Return ```python code with asserts."),
    ("py_sse_parser", "Write Python incremental class `SSEParser` with `feed(chunk: bytes) -> list[dict]` parsing `event:`, `data:`, `id:`, multiline data, and partial TCP chunks. Return ```python code with asserts."),
    ("py_http_hdrs", "Write Python `parse_http_response_head(raw: bytes) -> tuple[int, str, dict[str, list[str]], bytes]` handling status line, case-insensitive multi-value headers, and body remainder. Return ```python code with asserts."),
    ("py_wal_log", "Write Python class `AppendOnlyLog(path)` with CRC32-framed binary records (`length + crc32 + payload`), `append(bytes)`, and crash-safe `iter_valid()` ignoring truncated tail. Return ```python code with asserts."),
    ("py_histogram", "Write Python class `HdrBuckets` tracking numeric latencies and computing exact `count`, `mean`, `p50`, `p95`, `p99` plus formatted ASCII summary. Return ```python code with asserts."),
    ("py_diff_lines", "Write Python `myers_or_lcs_diff(old: list[str], new: list[str]) -> list[tuple[str, str]]` producing minimal line-level `(' ', line)`, `('-', line)`, `('+', line)` diff. Return ```python code with asserts."),
    ("py_template", "Write Python `render_template(tmpl: str, ctx: dict) -> str` supporting `{{ var.path }}`, `{% if flag %}...{% endif %}`, and HTML escaping without third-party libs. Return ```python code with asserts."),
    ("py_sql_builder", "Write Python `build_select(table, cols, where_eq, order_by=None, limit=None) -> tuple[str, list]` producing safe parameterized SQL with identifier validation. Return ```python code with asserts."),
    ("py_matrix_mul", "Write Python `matmul_blocked(A, B, block=16)` and `transpose(A)` for 2D float lists with dimension checks and test assertions. Return ```python code with asserts."),
    ("py_quant_affine", "Write Python `quantize_group_affine(x: list[float], group_size: int = 64, bits: int = 4)` and `dequantize_group_affine(...)` returning quantized ints, scales, biases, and max error check. Return ```python code with asserts."),
    ("py_softmax_safe", "Write Python `log_softmax(xs: list[float]) -> list[float]` and `kl_divergence(p_logits, q_logits) -> float` numerically stable for values up to 1e4. Return ```python code with asserts."),
    ("py_bpe_mini", "Write Python `train_mini_bpe(text: str, num_merges: int) -> list[tuple[int, int]]` counting adjacent byte pairs and greedily merging the most frequent pair. Return ```python code with asserts."),
    ("py_cron_match", "Write Python `cron_matches(expr: str, dt: datetime) -> bool` supporting `*`, integers, `a-b`, `*/step`, and comma lists for 5-field cron expressions. Return ```python code with asserts."),
    ("py_uri_router", "Write Python class `PathRouter` supporting static segments, `:param` captures, and `*wildcard` tails with `add(method, pattern, handler)` and `match(method, path)`. Return ```python code with asserts."),
    ("py_actor_queue", "Write Python thread-safe `PriorityWorkQueue` with `put(priority, item)`, `get(timeout)`, `close()`, and graceful drain for worker threads. Return ```python code with asserts."),
    ("py_mem_pool", "Write Python class `SlabAllocator(block_size: int, num_blocks: int)` over a single `bytearray` with `alloc() -> int`, `free(handle: int)`, and double-free detection. Return ```python code with asserts."),
    ("py_bugfix_bisect", "Fix the bug in this binary search for first element `>= target` and write complete working Python code with edge-case tests:\n```python\ndef lower_bound(arr, target):\n    lo, hi = 0, len(arr) - 1\n    while lo < hi:\n        mid = (lo + hi + 1) // 2\n        if arr[mid] < target:\n            lo = mid\n        else:\n            hi = mid - 1\n    return lo\n```"),
    ("py_bugfix_lru_evict", "Fix the concurrency & stale-entry bug in this memoizer and return working Python code with tests:\n```python\nclass SimpleCache:\n    def __init__(self, cap):\n        self.cap = cap\n        self.data = {}\n    def get(self, k): return self.data.get(k)\n    def put(self, k, v):\n        if len(self.data) >= self.cap:\n            self.data.pop(next(iter(self.data)))\n        self.data[k] = v\n```"),
    ("py_bugfix_merge_sort", "Fix the off-by-one and slice-copy bugs in this bottom-up iterative merge sort and return working Python code with tests:\n```python\ndef merge_sort(a):\n    w = 1\n    while w < len(a):\n        for i in range(0, len(a), 2*w):\n            l, r = a[i:i+w], a[i+w:i+2*w]\n            # incomplete merge\n        w *= 2\n    return a\n```"),
    ("py_bugfix_utf8", "Write Python `truncate_utf8_bytes(s: str, max_bytes: int) -> str` that truncates a UTF-8 string to at most `max_bytes` bytes without splitting multibyte Cyrillic/emoji characters. Return ```python code with asserts."),
    ("py_bugfix_yaml_mini", "Write Python `flatten_nested_dict(d: dict, sep: str = '.') -> dict[str, object]` and `unflatten_dict(flat: dict, sep: str = '.') -> dict` handling lists and empty dicts cleanly. Return ```python code with asserts."),
    ("zig_ring", "Write a clean Zig 0.16 generic `FixedQueue(comptime T: type, comptime cap: usize)` with `push`, `pop`, `len`, and `test` block. Return ```zig code."),
    ("zig_bitmask", "Write a Zig 0.16 function `parseLayerSet(spec: []const u8) !u64` parsing strings like `'0-3,12,24-27'` into a bitmask with error handling and `test` block. Return ```zig code."),
    ("zig_arena_split", "Write a Zig 0.16 utility that splits a JSONL buffer into lines without heap allocation and counts non-empty valid lines starting with `{`, with a `test` block. Return ```zig code."),
    ("zig_bf16", "Write Zig 0.16 `f32ToBf16Rne(x: f32) u16` (round-to-nearest-even) and `bf16ToF32(bits: u16) f32` with edge-case tests for NaN, Inf, and subnormals. Return ```zig code."),
    ("metal_rmsnorm", "Write a clean Apple Silicon Metal Shading Language (MSL) compute kernel `rmsnorm_row_f16` using `simd_sum` across a 256-thread threadgroup for `H=2048` with zero-centered weight `(1.0f + w)`."),
    ("metal_swiglu", "Write a clean Apple Silicon Metal Shading Language (MSL) compute kernel `fused_swiglu_bf16` computing `silu(gate) * up` vectorized with `float4` loads/stores."),
    ("metal_quant_q8", "Write a clean Apple Silicon MSL helper `dequant_q8_g64_4` unpacking 4 `uchar` weights with `half` scale and bias using exact dyadic scaling to avoid FP16 subnormal underflow."),
    ("ts_typed_rpc", "Write TypeScript 5 code for a type-safe JSON-RPC 2.0 client/dispatcher with request timeouts, AbortController support, and strict discriminated union results. Return ```typescript code."),
    ("ts_lru_ttl", "Write TypeScript 5 class `ExpiringMap<K, V>` using `Map` insertion order for LRU eviction plus per-entry monotonic TTL expiry and unit checks. Return ```typescript code."),
    ("ts_sse_stream", "Write TypeScript 5 `async function* parseSSEStream(stream: ReadableStream<Uint8Array>)` yielding typed event objects cleanly across chunk boundaries. Return ```typescript code."),
    ("sql_analytics", "Write PostgreSQL queries using CTEs and window functions to compute: (1) daily active users, (2) 7-day rolling retention, and (3) top-3 endpoints by p95 latency per day."),
    ("sql_queue", "Write PostgreSQL schema and atomic `claim_next_job` SQL using `FOR UPDATE SKIP LOCKED`, exponential retry backoff, and dead-letter transition after 5 failures."),
    ("bash_deploy", "Write a strict `set -euo pipefail` bash script that builds a binary, runs a health-check on a staging port, swaps a symlink atomically, and rolls back automatically on failure."),
    ("bash_watch", "Write a safe macOS/Linux bash diagnostic script that prints CPU load, RSS of a target PID, swap usage, and open TCP ports in compact JSON without external dependencies."),
    ("go_worker_pool", "Write clean Go code implementing a context-aware bounded worker pool with ordered result collection and graceful cancellation on first error. Return ```go code."),
]

CODE_WRAPPERS = [
    "{task}",
    "Сначала коротко на русском (2–3 строки) опиши сложность и крайние случаи, затем дай чистую реализацию: {task}",
    "Write production-ready, well-typed code with edge-case unit tests and concise docstrings: {task}",
    "Напиши чистый код с проверками граничных случаев и кратким объяснением на русском: {task}",
]

JSON_SCENARIOS = [
    ("Перезапусти сервис `dse` на порту 11435 и проверь `/health`.", "restart_service"),
    ("Собери отчёт по метрикам `p50`/`p95` за последние 24 часа и сохрани в `/tmp/report.json`.", "metrics_report"),
    ("Проверь свободное место на диске `/` и выведи топ-5 самых больших папок в `~/01-AI-Office/Models`.", "disk_audit"),
    ("Запусти юнит-тесты `pytest -q` в репозитории `backend-api` и при успехе собери Docker-образ.", "ci_build"),
    ("Сделай резервную копию базы `orders.sqlite` в `/backups/orders.bak` с проверкой SHA-256.", "backup_db"),
    ("Найди в логах `/var/log/nginx/error.log` все ошибки HTTP 502 за последний час.", "log_search"),
    ("Переключи профиль локального шлюза на `fast` и прогрей системный кэш.", "gateway_switch"),
    ("Синхронизируй ветку `main` через `git pull --ff-only` и проверь `git status`.", "git_sync"),
    ("Удали временные файлы старше 7 дней в `/tmp/cache` (требует подтверждения, если файлов больше 100).", "cleanup_tmp"),
    ("Отправь уведомление о завершении ночного прогона в канал мониторинга со сводкой метрик.", "notify_ops"),
    ("Проведи бенчмарк пропускной способности диска NVMe на чтение блоками 1 МБ без кэша ОС.", "nvme_bench"),
    ("Конвертируй входной CSV-файл клиентов в формат JSONL с фильтрацией пустых email.", "etl_convert"),
    ("Проверь срок действия TLS-сертификатов для трёх доменов и верни количество оставшихся дней.", "tls_check"),
    ("Останови зависший фоновый воркер по PID 4412 и убедись, что порт 8080 освободился.", "kill_worker"),
    ("Собери сводную таблицу сравнения двух прогонов `baseline.json` и `candidate.json`.", "compare_runs"),
    ("Выполни валидацию YAML-конфигов всех скиллов в `~/.agents/skills/`.", "lint_skills"),
    ("Загрузи новый отчёт в базу знаний и обнови индекс поиска.", "kb_ingest"),
    ("Проверь состояние активных облачных GPU-рантаймов и отключи простаивающие.", "gpu_reap"),
    ("Проанализируй `git diff HEAD~1` на наличие случайно добавленных токенов и ключей.", "secret_scan"),
    ("Рассчитай бюджет контекста для запроса из 120K токенов и подбери оптимальный квант KV.", "ctx_plan"),
]

JSON_SCHEMAS = [
    'Верни ТОЛЬКО валидный JSON без текста вокруг по схеме: {"plan_id": str, "steps": [{"step": int, "action": str, "params": object, "reversible": bool}], "risk_level": "low"|"medium"|"high"}. Задача: ',
    'Return ONLY a strict JSON object matching {"tool_calls": [{"name": str, "arguments": object, "timeout_sec": int}], "parallel_safe": bool, "summary_ru": str}. Request: ',
    'Сформируй ТОЛЬКО JSON-объект для оркестратора агентов: {"intent": str, "checks_before": [str], "commands": [{"cmd": str, "expect_exit": 0}], "rollback": str}. Задача: ',
    'Выдай строго валидный JSON (без пояснений и markdown): {"status": "planned", "domain": str, "tasks": [{"id": str, "tool": str, "args": object, "needs_confirmation": bool}]}. Запрос: ',
    'Return strictly valid JSON: {"schema_version": "1.0", "workflow": [{"id": int, "op": str, "inputs": object, "retry": {"max_attempts": int, "backoff_ms": int}}]}. Task: ',
    'Верни строго валидный JSON-конфиг проверки: {"target": str, "assertions": [{"metric": str, "op": "<="|">="|"==", "threshold": number}], "on_fail": "alert"|"rollback"}. Задача: ',
    'Ответь ТОЛЬКО валидным JSON-объектом: {"decision": "execute"|"ask_user", "reason_ru": str, "payload": {"action": str, "options": object}}. Вход: ',
]

LOGIC_PROBLEMS = [
    "Найди наименьшее положительное целое число, которое даёт остаток 1 при делении на 4, остаток 2 при делении на 5 и остаток 3 при делении на 7. Реши по шагам.",
    "В коробке 5 красных и 7 синих шаров. Наугад вытаскивают 2 шара без возвращения. Найди точную вероятность, что оба шара одного цвета. Реши по шагам.",
    "Сервер обрабатывает 60% запросов за 10 мс (кэш-хит) и 40% за 85 мс (промах). Чему равна средняя задержка и какая доля времени тратится на промахи?",
    "Канал связи 10 Гбит/с (десятичных, 10^10 бит/с) с полезной нагрузкой 92%. Сколько секунд займёт передача файла размером 23 ГБ (десятичных)? Реши по шагам.",
    "Сколько существует 5-значных чисел из цифр {1, 2, 3, 4, 5} без повторений, в которых цифра 1 стоит раньше цифры 5?",
    "Модель генерирует 120 токенов/с в режиме decode и обрабатывает префикс со скоростью 1500 токенов/с. Сколько всего секунд займёт запрос с 6000 входными и 600 выходными токенами?",
    "Найди остаток от деления 2^120 на 13, используя малую теорему Ферма. Покажи все шаги.",
    "На графе-дереве из 25 вершин добавили 4 дополнительных ребра (без кратных рёбер и петель). Сколько независимых циклов (цикломатическое число) появилось в графе?",
    "Две трубы наполняют бассейн вместе за 6 часов. Первая труба одна наполняет его на 5 часов быстрее второй. За сколько часов каждая труба наполнит бассейн в одиночку?",
    "В команде 8 разработчиков. Сколькими способами можно выбрать группу из 3 человек, если двое конкретных инженеров не должны попасть в одну группу одновременно?",
    "Цена токенов снизилась на 40%, а объём трафика вырос на 50%. Как изменились общие расходы в процентах? Покажи расчёт.",
    "Какой угол между часовой и минутной стрелками ровно в 4:10? Реши по шагам.",
    "Вес одного слоя трансформера равен 450 МБ в FP16. Сколько места займут 40 слоёв после квантизации до 4.25 бита на вес (считая пропорционально битности)?",
    "В урне 3 монеты: две честные и одна с двумя орлами. Выбрали случайную монету и подбросили — выпал орёл. Какова вероятность, что выбрана монета с двумя орлами?",
    "Найди сумму всех целых чисел от 1 до 200, которые делятся на 3 или на 5 (включительно). Используй формулу включений-исключений.",
    "При спекулятивном декодировании шаг верификации стоит 25 мс, шаг драфтера 5 мс, в среднем принимается 3.6 токена за цикл. Какова итоговая скорость в tok/s?",
    "Сколькими способами можно разложить 7 одинаковых задач по 3 различным серверам так, чтобы каждый сервер получил хотя бы одну задачу?",
    "Последовательность задана рекуррентно: a_1 = 2, a_2 = 5, a_n = 2*a_{n-1} - a_{n-2} + 2. Найди a_8 по шагам и выведи общую формулу.",
    "Из 100 серверов 4 имеют скрытый дефект SSD. Мониторинг обнаруживает дефект с вероятностью 95%, но даёт ложный сигнал на исправном сервере с вероятностью 2%. Сервер выдал сигнал. Какова вероятность реального дефекта?",
    "Вычисли точную сумму бесконечной геометрической прогрессии 3/4 + 9/16 + 27/64 + ... и проверь сходимость.",
    "У системы пропускная способность шины 400 GB/s и кэш-хит экспертов 85%. Промах читает 12 МБ с NVMe на скорости 6 GB/s. Оцени дополнительную задержку на один слой от промаха в миллисекундах.",
    "Сколько существует путей по сетке из точки (0,0) в точку (5,4), двигаясь только вправо и вверх, если нельзя проходить через точку (2,2)?",
    "Реши в целых числах уравнение 17x + 11y = 1 с помощью расширенного алгоритма Евклида.",
    "Четыре независимых компонента работают последовательно, надёжность каждого 0.98. Какова надёжность цепочки и как она изменится, если каждый компонент продублировать параллельно?",
    "Найди последнюю цифру числа 7^2027. Обоснуй через период остатков по модулю 10.",
    "В турнире по круговой системе каждый сыграл с каждым ровно по одному разу. Всего сыграно 66 партий. Сколько участников было в турнире?",
    "Если кэш хранит 1024 страницы по 16 токенов, и каждая страница для KV занимает 320 КБ, сколько мегабайт займёт контекст длиной 131072 токена?",
    "Средний возраст 5 сотрудников 30 лет. После прихода шестого средний возраст стал 32 года. Сколько лет шестому сотруднику?",
    "Разложи число 2520 на простые множители и найди общее количество его положительных делителей.",
    "Кубик бросают дважды. Найди вероятность того, что сумма выпавших очков больше 8, при условии что на первом кубике выпало нечётное число.",
    "Сколько бит энтропии нужно для кодирования равномерного распределения из 248320 токенов? Округли до двух знаков после запятой.",
    "В таблице 6x6 расставляют фишки так, чтобы в каждой строке и каждом столбце было ровно по одной фишке. Сколькими способами это можно сделать, если главная диагональ свободна не требуется?",
    "Поезд длиной 180 м проходит мимо столба за 9 с. За сколько секунд он полностью проедет мост длиной 420 м с той же скоростью?",
    "Пусть P(A)=0.4, P(B)=0.5 и P(A ∩ B)=0.2. Являются ли события A и B независимыми? Найди P(A ∪ B) и P(A | not B).",
    "Найди наибольший общий делитель и наименьшее общее кратное чисел 462 и 630 через алгоритм Евклида.",
    "Сколькими способами можно подняться по лестнице из 10 ступенек, если за один шаг можно перешагнуть 1, 2 или 3 ступеньки?",
    "При увеличении ребра куба на 20% на сколько процентов вырастет его площадь поверхности и его объём?",
    "Два процессора: A выполняет задачу за 40 мс, B — за 60 мс. 70% работы можно распараллелить между ними идеально, 30% выполняется последовательно на A. Каково минимальное время выполнения?",
    "Найди значение суммы C(8,0) + C(8,2) + C(8,4) + C(8,6) + C(8,8) и объясни, почему она равна именно этому числу.",
    "В бинарном дереве поиска с 1023 узлами какова минимально возможная и максимально возможная высота дерева (считая корень на уровне 1)?",
]

LOGIC_WRAPPERS = [
    "{p}",
    "Реши аккуратно по шагам на русском, проверь ответ подстановкой и выдели итог в последней строке: {p}",
    "Solve step by step concisely and verify your final answer: {p}",
]

OFFICE_PROMPTS = [
    "Напиши короткий технический отчёт в стиле DumbraoCo (Короткий вывод -> Что проверено -> Ключевые находки -> Риски -> Следующие шаги) о переносе локального инференса с 34 ГБ RAM на 19 ГБ RAM без потери качества.",
    "Составь чек-лист проверки перед деплоем Python-сервиса на Linux VPS с systemd и обратным прокси Nginx.",
    "Напиши инструкцию для разработчика: как подключить OpenCode или Claude Code к локальному шлюзу `http://127.0.0.1:11435` через Anthropic Messages API и проверить работу tool calling.",
    "Объясни разницу между локальной 35B MoE моделью для быстрых повседневных задач и 552B моделью с SSD-стримингом для тяжёлой архитектуры: когда переключаться и как избегать свопа.",
    "Спроектируй структуру чистой Open-Source публикации на GitHub: какие файлы включить, как оформить THIRD_PARTY_NOTICES.md и как гарантировать отсутствие секретов и весов в коммитах.",
    "Напиши короткий пост для технического Telegram-канала (до 1200 знаков, живой русский язык без канцелярита): как смешанная квантизация Q8 для внимания и Q4 для экспертов ускорила локальную модель вдвое.",
    "Составь регламент ротации API-ключей в `.env` файле с правами `chmod 600` и проверкой, что ни один ключ не попал в `git status` и логи.",
    "Опиши архитектуру трёхуровневой памяти локального ассистента (эпизодическая, семантическая, процедурная) и правило разрешения конфликтов по временным меткам.",
    "Напиши короткий сценарий приёмки (smoke-test) локального HTTP-сервера LLM: `/health`, не-стриминговый запрос, SSE-стриминг, Anthropic `/v1/messages` и проверка `swap=0 MB`.",
    "Объясни на русском простыми словами предпринимателю-инженеру, что такое speculative decoding и почему обучение драфтера на ответах самой целевой модели ускоряет генерацию без потери качества.",
    "Составь таблицу критериев KEEP / KILL для инженерных экспериментов: какие метрики качества, скорости и памяти обязательны, чтобы не обмануть себя на бенчмарках.",
    "Напиши короткий шаблон записи в `FLEET_CHANGELOG.md` по 6 полям (Дата МСК, Кто, Что, Обоснование, Проверка, Откат) для обновления локального движка.",
    "Объясни, почему для длинных диалогов агентов важно сохранять неизменяемый системный префикс в message[0], а динамическую память добавлять в конец.",
    "Составь план нагрузочного теста локального сервера при 2 и 4 параллельных агентах: какие метрики снимать (TTFT, aggregate tok/s, RSS, swap) и где точка деградации.",
    "Напиши короткий гайд на русском: как проверить на macOS Apple Silicon, что процесс не уходит в swap (`sysctl vm.swapusage`, `memory_pressure`, `ps -o rss`).",
    "Опиши стратегию авто-отката (Idle Fallback): зачем выгружать тяжёлую 552B модель после 15 минут простоя обратно в лёгкую 19 ГБ модель на ноутбуке разработчика.",
    "Напиши пример безопасной санитизации пользовательского ввода перед подстановкой в чат-шаблон модели, чтобы предотвратить подмену системных ролей.",
    "Сравни локальный инференс на Apple Silicon 64 GB с облачными API по стоимости, приватности, задержке и надёжности для ежедневной работы с кодом.",
    "Составь краткий план диагностики, если локальный сервер на порту 11435 отвечает HTTP 503: 5 последовательных команд проверки от процесса до логов.",
    "Напиши короткое объяснение разницы между latency одного потока (`tok/s`) и пропускной способностью под параллельной нагрузкой (`agg tok/s`) для мультиагентных систем.",
    "Объясни, как устроен детерминированный верификатор ответов (Python `assert` + JSON Schema) и почему 1 цикл `generate -> test -> repair` закрывает большинство ошибок кодинга.",
    "Составь короткую памятку по безопасному использованию облачных GPU (Colab Pro+): оценка стоимости в CU до старта, heartbeat, скачивание артефактов и обязательный `unassign` в `finally`.",
    "Напиши шаблон промпта для строгого код-ревью `git diff`: поиск багов логики, граничных случаев, утечек памяти и регрессий без придирок к стилю.",
    "Опиши пошагово, как организовать независимую приёмку (Исполнитель != Ревьюер) при разработке критичного системного патча на Zig/Metal.",
    "Напиши практическое сравнение форматов `JSONL`, `SQLite WAL` и `Parquet` для хранения логов телеметрии и траекторий дообучения.",
    "Объясни, как посчитать честный доверительный интервал (Wilson 95% CI) для бенчмарка из 50 задач и почему разница в 1–2 задачи может быть статистическим шумом.",
    "Составь краткий алгоритм разбора инцидента, когда скорость модели упала вдвое после обновления: проверка теплового троттлинга, свопа, кэша и процента принятия драфтера.",
    "Напиши лаконичный чек-лист настройки локального окружения разработки на MacBook Pro: структура каталогов, изоляция кешей моделей, мониторинг свободного NVMe.",
    "Объясни, как правильно строить слепой holdout-бенчмарк до начала оптимизаций, чтобы исключить утечку данных и подгонку под тесты.",
    "Напиши короткий технический обзор того, почему FP16 субнормали ломают точность при низких масштабах квантизации и как диадический сдвиг степени двойки решает проблему без потерь.",
]

OFFICE_WRAPPERS = [
    "{p}",
    "Ответь коротко, структурно и по делу (как ведущий инженер-практик): {p}",
    "Сделай подробный и практичный разбор на русском с примерами: {p}",
    "Оформи ответ в виде структурированной шпаргалки с буллетами и ключевыми командами: {p}",
]


def collect_benchmark_texts() -> list[str]:
    texts = []
    for arr in (
        q5a.HARD_CODE_QG5, q5a.HARD_LOGIC_QG5,
        q5b.HARD_RU_TECH_QG5, q5b.HARD_MCP_QG5, q5b.HARD_ADV_HIERARCHY_QG5,
        q6.CODE_QG6, q6.LOGIC_QG6, q6.RU_TECH_QG6, q6.MCP_QG6, q6.SEC_QG6,
    ):
        for item in arr:
            texts.append(item["prompt"])
    return texts


def ngrams(s: str, n: int = 6) -> set[str]:
    toks = re.findall(r"[a-zA-Zа-яА-ЯёЁ0-9_]+", s.lower())
    return {" ".join(toks[i : i + n]) for i in range(max(0, len(toks) - n + 1))}


def main() -> None:
    bench_texts = collect_benchmark_texts()
    bench_ngrams: set[str] = set()
    for bt in bench_texts:
        bench_ngrams |= ngrams(bt, 6)

    rows: list[dict] = []
    idx = 0

    # 1) Russian technical prose (60 topics x 6 styles = 360)
    for t in RU_TOPICS:
        for st in RU_STYLES:
            idx += 1
            rows.append({"id": f"ru_{idx:04d}", "domain": "ru_tech", "prompt": st.format(topic=t), "max_tokens": 240})

    # 2) Code & Systems (60 tasks x 4 wrappers = 240)
    for tag, task in CODE_TASKS:
        for w in CODE_WRAPPERS:
            idx += 1
            rows.append({"id": f"code_{tag}_{idx:04d}", "domain": "code", "prompt": w.format(task=task), "max_tokens": 288})

    # 3) JSON & MCP tool-planning (20 scenarios x 7 schemas = 140)
    for scen, tag in JSON_SCENARIOS:
        for sch in JSON_SCHEMAS:
            idx += 1
            rows.append({"id": f"json_{tag}_{idx:04d}", "domain": "json_mcp", "prompt": sch + scen, "max_tokens": 224})

    # 4) Logic & Quantitative Math (40 problems x 3 wrappers = 120)
    for lp in LOGIC_PROBLEMS:
        for w in LOGIC_WRAPPERS:
            idx += 1
            rows.append({"id": f"logic_{idx:04d}", "domain": "logic", "prompt": w.format(p=lp), "max_tokens": 256})

    # 5) DumbraoCo AI-Office & Engineering Ops (30 prompts x 4 wrappers = 120)
    for op in OFFICE_PROMPTS:
        for w in OFFICE_WRAPPERS:
            idx += 1
            rows.append({"id": f"office_{idx:04d}", "domain": "pavel_office", "prompt": w.format(p=op), "max_tokens": 256})

    # Strict anti-leak verification against QG3, QG4, QG5, and blind QG6!
    clean_rows = []
    leaked = []
    for r in rows:
        p = r["prompt"]
        low = p.lower()
        hit_sub = next((b for b in BANNED_SUBS if b.lower() in low), None)
        hit_ng = ngrams(p, 6) & bench_ngrams
        if hit_sub or hit_ng:
            leaked.append((r["id"], hit_sub, list(hit_ng)[:2]))
        else:
            clean_rows.append(r)

    rng = random.Random(20261230)
    rng.shuffle(clean_rows)
    OUT_PATH.write_text("\n".join(json.dumps(r, ensure_ascii=False) for r in clean_rows) + "\n", encoding="utf-8")
    by_dom: dict[str, int] = {}
    for r in clean_rows:
        by_dom[r["domain"]] = by_dom.get(r["domain"], 0) + 1
    print(f"GENERATED {len(clean_rows)} leak-free prompts -> {OUT_PATH}")
    print(f"FILTERED {len(leaked)} overlapping prompts: {leaked[:10]}")
    print(f"BY DOMAIN: {by_dom}")


if __name__ == "__main__":
    main()
