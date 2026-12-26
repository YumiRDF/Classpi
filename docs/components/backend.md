# Data, history and ventilation backend

**Component verification candidate v0.1.2 · 26 December 2026 · Mock MVP**
**Contract:** [API v1.0](../api-contract.md), revision 2, with loopback-only administration. This is a cloud-tested **simulation**, not a verified Raspberry Pi or classroom release.

## Purpose and requirements

The backend is the common source of truth for both the classroom dashboard and ventilation indicator. It collects each mandatory sensor independently, keeps raw timestamped readings and failures across restarts, answers bounded historical chart/statistic requests, and computes one shared recommendation. It isolates network weather and MQTT failures from local monitoring.

- SC-001: independent DHT22/BME280 data and valid/fault state.
- SC-004/005/006: durable time series, bounded history and min/max/mean/count for charts and analysis.
- SC-007: one configurable ventilation decision with separate LED command feedback.
- SC-003/008/009, ENG-002: support the frontend and independent integration health/resilience.
- SC-002/010/012: entry point and persistence support headless/reproducible service. Actual Pi boot, LAN, SSH and fresh-device verification remain Ritsu's gates.

## Architecture and owned code

```text
Mock adapters (Hotaru)       Weather/MQTT workers (Kazane)
  DHT22.read() ─┐                      ▲
  BME280.read() ├─ collector ───────────┤ committed event
                │       │              │ nonblocking offer
                │       ▼              │
                │    SQLite WAL ───── read-only history snapshots
                │       │
                │   policy engine ───► shared decision ─► simulated LED writer
                │                       │                   │
                └──────────────── status snapshot ◄────────┘
                          FastAPI /api/v1 ── local web frontend (Kohaku)
```

| File | Implemented responsibility |
|---|---|
| `src/smart_classroom/__init__.py` | Package metadata. |
| `__main__.py` | `python -m smart_classroom`, a single Uvicorn worker, loopback by default, reload and proxy-header trust disabled. |
| `app.py` | Import-safe `create_app` factory, single-process/state-directory lease, FastAPI lifespan and endpoints, strict request/error handler, loopback-admin authorization, index and assets serving. |
| `models.py` | Exact adapter/event registry, units, validity bounds, JSON-safe numeric/timestamp validation, history query limits and error envelope. |
| `collector.py` | `Backend`: independent bounded adapter reads in worker threads; persist, evaluate, dispatch, nonblocking integration offer, cached status. A monotonic schedule avoids overlapping rounds and catch-up bursts. |
| `storage.py` | `Storage`: SQLite WAL, atomic attempt/settings transactions, raw rows, mode isolation, idempotency, indexed latest samples and read-only bounded aggregate snapshots. |
| `settings.py` | Runtime env configuration, validated persistent ventilation thresholds, optimistic revision, safe response view (no token). |
| `ventilation.py` | `VentilationEngine`: pure eligibility, hysteresis, disagreement/fallback, structured reasons, freshness helpers. |
| `tests/unit/test_backend_storage.py`, `test_backend_ventilation.py`, `test_backend_api.py` | Deterministic unit/API/mock integration checks using isolated temporary state. |

Python ≥3.12 and the shared locked project environment are maintained by Ritsu. Runtime uses FastAPI/Uvicorn and Python's stdlib (SQLite, locks, asyncio, time). Hotaru and Kazane own the `sensors/` and `integrations/` packages respectively; their adapter objects are imported in the lifespan, not opened on package import.

## Entrypoint and operation

1. Read deployment configuration; initial app permits **mock mode only**. Starting with `SMART_CLASSROOM_MODE=live` fails before enabling adapters or transport. No approved real adapters exist yet.
2. Acquire an OS advisory lock in the configured state directory (`collector.lock`). A second process attempting the same directory fails instead of producing duplicate measurements. File presence by itself is not a lock; OS releases it on process exit. Open the SQLite database and validate persisted settings/schema.
3. Start the optional integrations façade with default no location/no transport and MQTT disabled. If integration startup raises, use an explicit failing/unavailable local status; do not prevent sampling. Default runtime has no external workers/network requests.
4. Instantiate Hotaru's deterministic DHT22/BME280 mock adapters and MockLed. Load last persisted attempts/settings for current mode; create initial decision; dispatch simulated startup command. Perform an initial acquisition before yielding the service lifespan, so first status reflects actual mock adapter attempts rather than hardcoded API rows.
5. The collector launches each sensor read separately via a worker thread (one attempt per sensor per collection round, no overlapping rounds). Each attempt has its own completion timestamp. The adapter returns source metrics in canonical units. An unexpected adapter exception produces a truthful failed-attempt record with null metrics; a structurally malformed adapter result is rejected, not stored as invented data, and its source is excluded from current decisions until a new accepted attempt. The other sensor continues.
6. Validate and atomically append each normalized sample and every expected metric row; assign UUID once per event. Identical repeated sample IDs are idempotent and do not republish or re-evaluate; conflicting IDs fail. Select latest sample by greatest capture timestamp, using persisted sequence to break ties. Update latest-valid timestamps independently. Local persistence succeeds before the integration receives a nonblocking event, and network outcomes cannot roll back data.
7. Compute and enqueue the single decision from eligible latest readings and persisted thresholds. Serialize mock LED writes; expose associated decision ID/result separately. Superseded pending decisions may be replaced by a newer decision before dispatch so an outdated command is not replayed. A result for an already-superseded decision does not overwrite the latest pending result.
8. Schedule collection using monotonic cadence (default 60 s). Time-expiry checks run between collection rounds (tick up to every 0.5 s). At an actual freshness transition, status snapshot may also evaluate the transition and queue a pending decision before the next tick, preventing a falsely fresh green between ticks. Repeated GETs on unchanged state do not create new decisions, read sensors, call weather/MQTT transport, or write GPIO. Settings changes recompute after successful persistence.
9. On shutdown signal the collector and wait for its current bounded mock acquisition, invoke integration shutdown, close database/lease. Real-driver timeout/shutdown behavior remains to be validated when those drivers exist.

## Inputs/outputs and JSON contracts

Full fields, examples, units, error codes, topic mapping, and acceptance conditions are in [API v1](../api-contract.md), [sensor adapter contract](../sensor-contract.md) and [integration contract](../integration-contract.md).

- Adapters: `read() -> {sensor_id,captured_at_ms,status,measurements:[{metric,value,unit,quality}],error_code}`. Temperature °C and relative humidity % both sources, BME280 pressure hPa; error attempt includes all expected fields with null where not valid. Never use another sensor as replacement or silently correct source values.
- Backend event: `sensor.sample.v1` with opaque `sample_id`, `mode`, and exact sample. Database preserves mode and all raw valid and invalid/unavailable rows. Only finite valid source metrics are eligible for numeric analytics or live MQTT; mock event never school publish.
- Decision: unique `decision_id`, `desired_level` green/yellow/red, structured reasons, quality, UTC `computed_at_ms`. LED output includes decision ID, write status, last attempt completion time and stable error. Mock success is `simulated`; real GPIO and light observation are not available in this implementation.
- `GET /api/v1/status`: current coherent local data snapshot, separate sensor historical freshness/current sample quality, latest decision and LED result, collector/storage, cached weather and MQTT state. Local snapshot and integration states are separately synchronized; an integration update may be observed independently.
- `GET /api/v1/history`: required metric/from_ms/to_ms, optional comma-separated sensor_ids and bucket_ms or auto. Returns per-sensor aligned UTC [start,end) buckets and exact period summary. No invalid/missing number enters mean, min/max or count; empty bucket min/max/mean null and count 0, not zero readings or interpolated history.
- `GET /api/v1/settings`: revision, ventilation threshold config, read-only sampling, writes_enabled. `PATCH` requires revision and partial ventilation object; whole merged result validated and atomically persisted, conflict `409` on stale revision; invalid input `422`, missing/wrong permitted token `401`, no authorized local write path `403`. Media-type/JSON errors also normalized. No raw exception or credential in response. JSON body cap 16 KiB.
- Backend serves `GET /` from web/index.html and `/assets/` only from web/assets; does not expose tests, project root or state DB. A missing frontend index returns explicit 503 while API remains available.

## Ventilation algorithm and meaning

A deterministic comfort/ventilation recommendation from temperature and humidity only; it is **not CO₂, occupancy, or an air safety measurement**.

- Use latest valid/fresh attempt for each temperature/humidity channel, eligibility age inclusive of configured stale duration and no future timestamp. No old value substituted when latest attempt is failed. Pressure is stored/displayed but not used for ventilation.
- For each metric choose maximum eligible source magnitude for thresholds, preserving all independent raw values. Red/yellow thresholds are inclusive, and upward transitions immediate. Retain prior red until below the red limit minus per-metric hysteresis; retain prior yellow until below yellow minus hysteresis. Reset prior metric severity when unavailable, settings changed or process starts.
- Worst eligible severity wins; missing/stale/failed/disagreeing required inputs impose minimum caution yellow, never false green. A fresh red is never masked by missing input. With zero eligible inputs use yellow plus explicit stale/unavailable reason; distinguish historical recency from current sensor failure.
- Initial thresholds are configurable demonstration defaults (24/28 °C and 60/70 % RH with hysteresis 0.5 °C and 3 percentage points), not health standards. Validated disagreement thresholds 2 °C/10 percentage points default.
- Shared decision ID aligns backend and LED command. Simulated command success is not hardware operation. Later real software write success will still not prove light illumination; owner-observed red/yellow/green/off is separate Ritsu evidence.

## Storage, retention and recovery

State directory contains `measurements.sqlite3`, SQLite WAL/SHM sidecars while open, and collector lock. SQLite mode is WAL with foreign keys, busy timeout, full synchronous commit. Tables: `samples` (unique sample ID, persisted order, source/mode/time/status/error), `measurements` (one metric row per expected metric per sample, ordinal/unit/quality; nullable raw value), and one settings revision/JSON row. Sample/metric inserts are one transaction. Schema version 1; unsupported version or corrupted settings fails safe on startup rather than silently resetting historical data or thresholds.

History uses an indexed range query, grouped SQL bucket counts/min/max/sums. Separate read-only WAL connection with one snapshot for the query avoids holding the collector writer lock during chart aggregation; exact whole-period mean uses total of bucket sums divided by total valid count, not average of bucket means. Maximum requested range 366 days, ≤1000 buckets per sensor; aligned empty buckets retained. Auto width targets ≤500 points and is never shorter than sample interval.

Raw readings and failures are retained without automatic deletion. At 60 s cadence, continuous operation estimates 2 sensor attempts and 5 metric rows per minute (about 1.05 million samples/2.63 million metric rows in 365 days). This is a row-count estimate, **not measured disk growth or Pi performance**. The sparse long-range test contains 365 simulated attempts over a 366-day query range with 730 metric rows; no continuous-year storage performance claim. Actual disk growth, capacity monitoring, retention decision and backup/recovery verification remain later gates. Backups must use SQLite online backup or a controlled service stop/checkpoint; do not copy only a live main DB or overwrite existing data. Ritsu owns deployed state paths and verified rollback; no migration/deletion invoked here. Design references: [SQLite write-ahead logging](https://www.sqlite.org/wal.html) and [SQLite online backup](https://www.sqlite.org/backup.html).

## Configuration and security

Set environment values before starting service. Defaults use mock mode and loopback only; actual school access requires approved LAN/service configuration. Never include a real credential in repository, CLI output, public logs or frontend. The state directory and any weather cache are private.

| Environment variable | Initial value / constraint |
|---|---|
| `SMART_CLASSROOM_MODE` | `mock`; live fails closed until approved real implementation. |
| `SMART_CLASSROOM_STATE_DIR` | `.smart-classroom-state` relative to working directory; use a different local state path for isolated tests, and approved deployed state directory for service. |
| `SMART_CLASSROOM_HOST` / `SMART_CLASSROOM_PORT` | `127.0.0.1` / `8080`. Port 1–65535; no public binding or external tunnel. |
| `SMART_CLASSROOM_SAMPLE_INTERVAL_S` | 60; integer 1–86400. Low values for mock testing only; real hardware cadence requires Hotaru acceptance. |
| `SMART_CLASSROOM_STALE_AFTER_S` | three times interval if unset; integer ≥2× interval and ≤7 days. |
| `SMART_CLASSROOM_WEB_DIR` | repo web directory by default; optional approved override. Only index and assets served. |
| `SMART_CLASSROOM_ADMIN_TOKEN` | absent by default; sensitive, configure privately only for authorized administration. |

**MVP write authority tightening:** even with a token configured, `writes_enabled` is true only for the actual loopback request peer. Non-loopback PATCH returns 403 before checking credentials, including spoofed X-Forwarded-For. Frontend must not prompt or send token on a shared-LAN HTTP connection. Token comparison uses constant-time byte comparison; token not included in config repr, API or source. No approved TLS/reverse-proxy path exists yet; do not proxy insecure remote traffic to the loopback service or trust forwarded headers. Future secure classroom administration requires explicit jointly reviewed transport and peer policy, not widening this condition. Default local visitor settings read-only. This is stricter than the original draft server-wide token-configured interpretation of writes_enabled; field shape unchanged.

Weather/MQTT default factory has no injected transport or approved location/broker configuration; mock mode prevents school publication. Integration result status errors are separate and do not prevent local collector, history or ventilation. Do not expose SSH/dashboard to the public internet.

## Verification and reproduction

After Ritsu's locked environment setup, from the project root (not a live Pi):

```sh
uv sync --locked
uv run --no-sync pytest -q tests/unit/test_backend*.py
uv run --no-sync python -m smart_classroom
```

For isolated local service testing use a unique temporary state directory and free loopback port with the config variables above. On the same machine, visit the base URL or query `/api/v1/status`, `/api/v1/settings` and history using server_time_ms. Start with writes disabled. For authorized mock test writes use only a test credential, never a real shared-LAN token. Stop with Ctrl+C, restart with the same state directory, and compare retained history count.

**Observed 25 Dec 2026, locked cloud Python 3.12 environment — simulated/source-level only:**

| Check | Result |
|---|---|
| Targeted pytest `tests/unit/test_backend*.py` | **25 passed**, one Starlette TestClient/httpx deprecation warning (not a failed test). Storage idempotency/nullable rows/mode isolation/reopen, sparse long-range bounded history/exact gaps and weighted summary, independent decision and hysteresis/stale/fault boundaries, API/LED parity, revision/auth/concurrent settings, non-loopback denial, integration failure isolation, lock, live refusal. |
| Targeted Ruff check and format check for owned eight modules + three test files | Passed after formatting, no lint failures remaining. |
| Independent Hotaru adapter suite | 20 passed, 24 subtests passed. |
| Independent Kazane integration suite | 28 passed (same TestClient deprecation warning). |
| Actual `python -m smart_classroom` subprocess, temporary state, free loopback port, mock 1 s cadence/3 s expiry | HTTP 200 on root, dashboard CSS/JS and status/settings/history; status 2 sensors, simulated LED, default settings writes disabled, weather unconfigured/MQTT disabled. Collected new sample; two history counts [2,2], graceful stop/restart with same state gave [3,3] (retained + newly acquired mock sample). Both subprocesses stopped; no live data involved. |

Browser rendering, actual physical sensor values/LED lamp, live Pi installation/headless reboot, actual phone/desktop classroom LAN, secure shared-classroom write route, live Open-Meteo location retrieval and school-broker delivery are **not verified** here. Long-duration continuous-insertion performance/backup/recovery still require deployment testing. A failing actual hardware adapter must be bounded and independently fault-contained before enabling live mode.

## Maintenance and extension

For a new sensor: Hotaru confirms exact module/capability and updates shared registry/adapter contract; agree new metric/unit/validity with backend and Kazane, update validation, chart filters and tests. Never name CO₂ from DHT22/BME280; new metrics must correspond to identified real sensor capabilities. No extra software dependencies added by this assignment. Keep schema upgrades versioned and non-destructive; do not change shared fields unilaterally.

For settings/policy: revise thresholds via authorized loopback UI, retain stable units and revision behavior; changes to defaults/semantics go through the accepted contract and deterministic boundary tests. For future live mode, review real sensor/LED adapter factory, driver timeout/no-overlap/shutdown and safe wiring, network and admin gate, then explicitly implement enabling it through Kiwi-reviewed handoff; do not merely remove the current refusal. Weather/MQTT approved configs and transport injection remain Kazane/Kiwi's responsibility. The provider getter and nonblocking sample offer interfaces are already connected to the collector.

**Student explanation:** Each sensor is a separate measuring instrument. The Pi records exactly what each reported (or that it failed) with time and unit, computes a recommendation from fresh values and thresholds, and sends that same recommendation to UI and LED. SQLite remembers measurements, whereas the charts summarize selected history; gaps are honest missing data. MQTT/weather are optional network workers so local measurements stay useful without internet. A simulated LED command demonstrates software logic, not physical hardware operation.

### BACKEND-IMPL-001 — proposed handoff

From Shigure → Kiwi, Kohaku, Kazane, Ritsu. Requirement IDs SC-001, 003–009, ENG-002; supports SC-002/010/012. Artifacts: owned eight backend modules, three backend test files and this component document, v0.1.0 (no specialist commit; Kiwi integrates exact version). Review/reproduce with commands above. Kohaku verifies actual UI/API compatibility and truthful statuses; Kazane reviews committed event/worker gates; Ritsu repeats suite and actual entrypoint/restart smoke, then separate deployment/physical gates; Kiwi owns final integration. Open risks: identified real hardware, safe admin transport, broker/group/topic/location approval, actual Pi/LAN and long-term storage/backup evidence. Receiver acceptance pending; no claim of release readiness.

## Clock correctness and current-source safety (mock verification)

The data and API source in this candidate distinguishes trustworthy current local acquisitions from archived raw values, rejects malformed source responses without fabricating an event, and preserves each sensor's historical values and timestamps. Local clock anomalies impose caution, quarantine time-uncertain data from time-based statistics, and provide explicit source and history-status metadata. A stable interval observed while the collector is running is required before recovery; a timestamp correction or restart alone cannot restore healthy current status. The collector stores an active-run marker and stable checkpoint to distinguish a normally stopped process from an unresolved interrupted acquisition window. All original raw rows, IDs, units, values and UTC timestamps remain immutable. A dispatch-boundary clock check prevents a newly commanded green state based on a detected time anomaly.

The additive SQLite v2 migration must first be tested on a disposable copy of a consistent pre-migration v1 backup. Older software rejects v2; rollback restores the separately retained v1 copy with any later raw observations reconciled separately, not by changing the schema version flag. No physical Raspberry Pi migration, real driver, clock service or production release is certified by these tests. See [synthetic backend verification](../evidence/2026-12-26-backend-clock-verification.md) and [API data contract](../api-contract.md). Frontend current-source/error and history-quality presentation, actual mobile/desktop checks and physical validation remain required.
