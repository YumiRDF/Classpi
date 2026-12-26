# Smart Classroom — REST and internal event contract

**Design v1.0, revision 2 · API prefix `/api/v1` · 26 December 2026**
**Status: isolated mock backend and weather candidate; aligned frontend and physical acceptance remain separate.**

Scope: mock-first MVP on Raspberry Pi 4; no hardware, broker, persistence or network test is certified by this design. See `docs/requirements-matrix.md`: SC-001, SC-003–009 and ENG-002 (SC-002 and SC-010 also depend on service/restart verification). This file defines shared field names, units and behavior before implementation. Changes to the contract require matching backend/frontend verification and documented review.

## 1. Common rules

- UTF-8 JSON, `Content-Type: application/json`; no NaN/Infinity, number-as-string, magic sentinel, or implicit zero for missing data. JSON `null` means missing/unavailable as specified.
- All timestamps are UTC Unix epoch **milliseconds**, nonnegative safe integer (≤ 2⁵³−1), regardless of UI locale. Durations ending in `_ms` and `_s` are milliseconds and seconds respectively.
- `mode` is exactly `mock` or `live`, chosen by the collector's startup configuration. Every persisted reading and internal event carries its mode. A mock reading never becomes live, never pollutes live history, and never reaches the school broker. Both modes use the same schema; the UI visibly labels mock mode.
- Sensor IDs and metric IDs are case-sensitive stable identifiers, not display labels. Unknown sensor or metric capabilities require an agreed extension; do not infer them from an unverified part. The mandatory MVP supports only:

  | Sensor ID | Metric IDs and units |
  |---|---|
  | `dht22` | `temperature_c` (°C), `humidity_pct` (% relative humidity) |
  | `bme280` | `temperature_c` (°C), `humidity_pct` (% relative humidity), `pressure_hpa` (hPa) |

- Preserve the independent adapter measurements in their stated units and source; no sensor averaging, interpolation, rounding to display precision, clamping, or silent calibration correction at ingestion. Manufacturer compensation and exact unit conversion are allowed; BME280 pressure is absolute measured pressure, not sea-level corrected. Derived analytics and decisions are separate from raw values. Numeric payloads are not required to use identical decimal precision across hardware.
- Version 1 accepts additive fields only following handoff review; consumers ignore unknown response fields but validate known fields. Removing/renaming a field, changing a unit or reinterpreting a status requires a coordinated contract version change.
- One active collector/writer, one current service mode, no separate sensor read for each API request. Network integration runs independently of collection and LED decisions; a failing network service cannot prevent local sampling/storage or local recommendation.

## 2. Sensor sample contract and internal event

A sensor adapter returns this exact object for each independent attempt:

```json
{
  "sensor_id": "dht22",
  "captured_at_ms": 1798218000000,
  "status": "ok",
  "measurements": [
    {"metric": "temperature_c", "value": 21.5, "unit": "°C", "quality": "valid"},
    {"metric": "humidity_pct", "value": 48.2, "unit": "%", "quality": "valid"}
  ],
  "error_code": null
}
```

| Field | Contract |
|---|---|
| `sensor_id` | Mandatory ID from registered inventory above. |
| `captured_at_ms` | UTC time at completion of this attempt, including unsuccessful attempts; DHT22 and BME280 timestamps are independent. |
| `status` | `ok` = all expected metrics valid; `partial` = at least one valid and one not valid; `error` = no valid metrics. |
| `measurements` | Full expected metric list in registry order above, exactly one entry per metric, no unsupported or duplicate metric. |
| `value` | Finite JSON number (not boolean) when quality is `valid`; otherwise `null`. |
| `quality` | `valid`, `invalid` (value was unusable), or `unavailable` (no value obtained). Freshness is computed separately, not an adapter quality. |
| `error_code` | `null` iff status is `ok`, otherwise stable code below. |

Validity guards (inclusive, not a guarantee of accuracy or operating conditions): DHT22 temperature −40…80 °C; BME280 temperature −40…85 °C; both humidity 0…100 %; BME280 pressure 300…1100 hPa. Adapter error codes in deterministic precedence order in case of multiple errors: `not_configured`, `permission_denied`, `not_detected`, `chip_mismatch`, `timeout`, `checksum_error`, `read_error`, `invalid_value`, `driver_error`. Use read_error or driver_error when the exact underlying fault is unknown; never guess checksum_error or not_detected. Failed dependent calculations are invalidated, not retained as apparently valid independent data. No traceback, credential, or raw exception string in public API data.

Example failed/partial attempt; do not substitute a prior valid pressure value:

```json
{
  "sensor_id": "bme280",
  "captured_at_ms": 1798218000200,
  "status": "partial",
  "measurements": [
    {"metric": "temperature_c", "value": 21.7, "unit": "°C", "quality": "valid"},
    {"metric": "humidity_pct", "value": 47.9, "unit": "%", "quality": "valid"},
    {"metric": "pressure_hpa", "value": null, "unit": "hPa", "quality": "unavailable"}
  ],
  "error_code": "read_error"
}
```

### Persisted event envelope

Collector assigns an opaque unique `sample_id` (string, UUID recommended) once per attempt and wraps the adapter output. Published internally to consumers **after** successful local persistence; an external publishing failure never rolls back the stored sample.

```json
{
  "event_type": "sensor.sample.v1",
  "sample_id": "ca3e6ba8-e258-444a-b517-ec8b00cb0d71",
  "mode": "mock",
  "sample": {
    "sensor_id": "bme280",
    "captured_at_ms": 1798218000200,
    "status": "ok",
    "measurements": [
      {"metric": "temperature_c", "value": 21.7, "unit": "°C", "quality": "valid"},
      {"metric": "humidity_pct", "value": 47.9, "unit": "%", "quality": "valid"},
      {"metric": "pressure_hpa", "value": 1013.2, "unit": "hPa", "quality": "valid"}
    ],
    "error_code": null
  }
}
```

Persist event and metric rows atomically in SQLite; unique sample ID, one metric per sample, mode-specific history and indexed sensor/time/metric lookups. Keep failure attempts and nullable metric rows for diagnostic gaps. Duplicate event ID with identical data is idempotent; same ID with different data is a contract error, never overwrite the original. Reject structurally malformed events or mode mismatch without inserting invented sensor data; expose collector failure and sanitized diagnostics. Archival/legacy rows retain capture-time ordering. Current source selection uses the latest confirmed local acquisition by acquisition sequence within a trusted local clock epoch; an older/replayed archival record cannot update current state or queue a measurement for publication. Raw records and timestamps are not rewritten.

Kazane consumes valid numeric metrics only, independently: `temperature_c` → `temperatur`, `humidity_pct` → `luftfeuchte`, `pressure_hpa` → `luftdruck`. No MQTT publication of a derived/invalid/unavailable metric or any mock event to the central broker. Exact topic prefix/group/connection details remain configurable and teacher-unconfirmed; central publishing disabled until confirmed. The internal event retains source time, but the school's wire payload is the requested raw number, not this event object.

## 3. Ventilation decision contract

One shared decision object is generated by the backend, consumed by both LED adapter and web API. It is not a measurement of CO₂, occupancy, air safety, or actual light emission.

```json
{
  "decision_id": "f4407618-c48d-424a-8d55-7d93b1a64922",
  "desired_level": "green",
  "reasons": [
    {
      "code": "within_thresholds",
      "message": "Both sensors report fresh temperature and humidity within configured thresholds.",
      "metric": null,
      "sensor_ids": ["dht22", "bme280"],
      "value": null,
      "threshold": null
    }
  ],
  "quality": "fresh",
  "computed_at_ms": 1798218000300
}
```

- `decision_id`: opaque unique string; generated on evaluation after accepted sensor sample, persisted settings change, startup, or freshness-state transition. Not regenerated by an HTTP GET. `computed_at_ms`: time of evaluation.
- `desired_level`: exactly `green`, `yellow`, `red` (one physical commanded color). Unknown data uses **yellow caution**, with quality and explicit reason; never a false green.
- `quality`: `fresh` (both sensors' latest temperature and humidity are valid/fresh and agree within tolerances), `degraded` (some useful fresh inputs, but at least one missing, failed, stale, or disagreeing), `stale` (no usable fresh input; prior valid ventilation data exists but is too old), or `unavailable` (no usable fresh input due to startup or latest failed attempts, including no prior valid data). Pressure does not affect ventilation quality.
- `reasons`: nonempty list of structured entries as above. Stable `code` values: `within_thresholds`, `threshold_yellow`, `threshold_red`, `hysteresis_hold`, `sensor_missing`, `sensor_stale`, `sensor_disagreement`, `no_usable_readings`. Human-readable `message` is not a machine interface; `metric` is a raw ID or null, `sensor_ids` is a list (may be empty for a general reason), `value`/`threshold` are finite numbers in that metric's units or null. Disagreement reasons use absolute difference and configured tolerance.

### Deterministic MVP decision policy

Proposed configurable initial thresholds in §6 are **project comfort/demo defaults**, not medical/CO₂ thresholds. Owner can revise them; no assumed school standard.

1. For each sensor, use only valid temperature/humidity from its **latest** attempt if `0 <= evaluation_time - captured_at_ms <= stale_after_s × 1000`. Never fallback to an older good reading when a newer attempt reports an error. Re-evaluate without new samples when data expires.
2. Independently for each of the two metrics, take the maximum of available eligible values for threshold evaluation; preserve both raw source readings and identify source(s) in reasons. For a metric, red on `value >= red`, yellow on `value >= yellow`, green otherwise. Ordered hysteresis rule: return red if raw severity is red or previous severity was red and `value >= red - hysteresis`; otherwise return yellow if raw severity is yellow or previous severity was yellow/red and `value >= yellow - hysteresis`; otherwise return green. Upward threshold crossings are immediate. Prior per-metric severity is absent at startup, after an accepted settings change, and when that metric has no eligible values; do not retain stale or obsolete severity.
3. Compute the worst eligible metric severity. If both sensors have fresh values for a metric and their absolute difference is **greater than** its disagreement tolerance, mark degraded. Any missing/failed/expired mandatory ventilation input also degrades quality. With anything other than `fresh`, impose a minimum desired level of yellow; an eligible red is never masked by missing or disagreeing inputs.
4. If no eligible inputs exist, return yellow and explicit `stale` or `unavailable` reason. Use stale if at least one prior valid temperature/humidity value exists and all last-valid relevant values are expired or time-anomalous; otherwise use unavailable (startup, or recent failed attempts despite unexpired historical values). Historical recency is not evidence that the present sensor is healthy. Green is allowed only with `fresh` quality. Startup before the first sample initializes a yellow/unavailable decision. The decision engine runs independently of weather and MQTT.

Internal `ventilation.decision.v1` event contains `event_type`, `mode`, and `decision` (exact object above). A corresponding `led.write.v1` result contains `event_type`, `mode`, and `led` object:

```json
{
  "event_type": "led.write.v1",
  "mode": "mock",
  "led": {
    "decision_id": "f4407618-c48d-424a-8d55-7d93b1a64922",
    "write_status": "simulated",
    "last_write_at_ms": 1798218000302,
    "error_code": null
  }
}
```

`write_status`: `not_attempted` (no command dispatched or output disabled/unconfigured), `pending` (current command in flight), `ok` (real GPIO calls completed, no observation), `error` (command failed), `simulated` (fake command succeeded, no GPIO access). Successful mock commands use simulated, never ok. `decision_id` is the command's associated decision or null before the first decision; `last_write_at_ms` is UTC completion time of that associated command attempt (including failure, injected clock for simulation), or null for pending/not_attempted. Never reuse an earlier decision's write timestamp. `error_code` is a stable non-secret string for error or not_attempted due to unavailable/disabled/unconfigured output; null for ok/simulated/pending or no attempt yet. Latest LED result may temporarily refer to an older decision ID: show it as pending/out-of-date relative to current recommendation. **Neither ID equality nor write_status=ok verifies physical LED illumination.** Mock mode means no physical verification. Human-observed colors are tracked separately in actual-hardware QA evidence, not inferred or fabricated by the API.

## 4. GET /api/v1/status

Returns one coherent current snapshot, including latest attempt per sensor, derived freshness, decision and independent LED/integration health. No synchronous sensor read, weather request or MQTT publish. Example:

```json
{
  "mode": "mock",
  "server_time_ms": 1798218001000,
  "settings_revision": 0,
  "sensors": [
    {
      "sensor_id": "dht22",
      "captured_at_ms": 1798218000000,
      "status": "ok",
      "measurements": [
        {"metric": "temperature_c", "value": 21.5, "unit": "°C", "quality": "valid"},
        {"metric": "humidity_pct", "value": 48.2, "unit": "%", "quality": "valid"}
      ],
      "error_code": null
    },
    {
      "sensor_id": "bme280",
      "captured_at_ms": 1798218000200,
      "status": "ok",
      "measurements": [
        {"metric": "temperature_c", "value": 21.7, "unit": "°C", "quality": "valid"},
        {"metric": "humidity_pct", "value": 47.9, "unit": "%", "quality": "valid"},
        {"metric": "pressure_hpa", "value": 1013.2, "unit": "hPa", "quality": "valid"}
      ],
      "error_code": null
    }
  ],
  "ventilation": {
    "decision_id": "f4407618-c48d-424a-8d55-7d93b1a64922",
    "desired_level": "green",
    "reasons": [
      {"code": "within_thresholds", "message": "Both sensors report fresh temperature and humidity within configured thresholds.", "metric": null, "sensor_ids": ["dht22", "bme280"], "value": null, "threshold": null}
    ],
    "quality": "fresh",
    "computed_at_ms": 1798218000300
  },
  "led": {
    "decision_id": "f4407618-c48d-424a-8d55-7d93b1a64922",
    "write_status": "simulated",
    "last_write_at_ms": 1798218000302,
    "error_code": null
  },
  "weather": {
    "status": "unconfigured",
    "source": "Open-Meteo",
    "location": null,
    "observed_at_ms": null,
    "fetched_at_ms": null,
    "values": null,
    "error_code": "missing_location"
  },
  "health": {
    "sensors": [
      {"sensor_id": "dht22", "freshness": "fresh", "last_attempt_at_ms": 1798218000000, "last_valid_at_ms": 1798218000000, "age_ms": 1000},
      {"sensor_id": "bme280", "freshness": "fresh", "last_attempt_at_ms": 1798218000200, "last_valid_at_ms": 1798218000200, "age_ms": 800}
    ],
    "collector": {"status": "running", "last_sample_at_ms": 1798218000200, "last_error_code": null},
    "storage": {"status": "ok", "last_write_at_ms": 1798218000201, "last_error_code": null},
    "mqtt": {"status": "disabled", "last_attempt_at_ms": null, "last_ack_at_ms": null, "last_error_code": null, "skipped_count": 0}
  }
}
```

### Status semantics

- `sensors`: zero or one sample per known ID; only include a sensor after at least one persisted attempt in current mode. On startup with no attempts, it is empty; health inventory still includes both IDs. A failure remains the latest visible sample even if older data was successful.
- `health.sensors`: one entry per configured sensor, including those with no sample. `last_attempt_at_ms` is the time of latest attempt; `last_valid_at_ms` is capture time of latest attempt containing at least one valid metric (may predate latest failure); null if never. `age_ms` measures server time since the last valid attempt or null if none/clock anomaly; `freshness` is `never` if no valid metric ever, `fresh` for last valid age ≤ configured stale duration, `stale` otherwise (or on time anomaly). Historical recency alone is not current usability: check sample status, per-metric quality and capture age. The latest sample's invalid/unavailable values remain null even while `freshness=fresh`.
- `health.collector.status`: `starting`, `running`, `degraded`, `error`, `stopped`. Last sample timestamp is last persisted attempt; errors are sanitized stable codes. `health.storage.status`: `starting`, `ok`, `error`; `last_write_at_ms` is last successful database write. Null timestamps mean no observation. A non-healthy sensor/integration is represented in the corresponding block, not a whole-API error when a coherent snapshot can be served.
- Additive `health.sensors[].current`: `{"usable":false,"fault_code":"invalid_sample","checked_at_ms":1798218060000}`. Unusable current state must be presented explicitly even if the historical raw record is numerically valid and its last-valid age is fresh. `checked_at_ms` is the latest known source-safety check/acquisition time, not a replacement measurement timestamp. Fault codes are `invalid_sample`, `sample_id_conflict`, `sample_write_failed`, `clock_uncertain`, or null for normal sample status/age (use existing raw per-metric quality). A malformed response has no normalized sample/measurement event, only a separate fault. A partially valid current sample still requires per-metric quality and ventilation caution. The older API without this optional object can retain the previous age/quality presentation.
- On time uncertainty, the displayed raw sample is the latest trustworthy local record (legacy fallback is last-known only); raw rejected/quarantined timestamps remain immutable. `last_attempt_at_ms` is the original latest normalized local capture, including quarantined raw data. A later malformed check is shown by `current.checked_at_ms` without fabricating a normalized measurement. Historical last-valid age is never extended by a rejected or clock-uncertain reading. A new trustworthy capture after a stable interval actually observed by the current process can restore current eligibility; elapsed downtime does not count. Local paired wall/monotonic continuity is not proof of correct absolute UTC.
- Raw local acquisition is staged untrusted and confirmed only with unchanged clock epoch. An unresolved interrupted run conservatively quarantines its latest uncheckpointed local acquisition window, with earlier checkpointed history retained. Orderly stopped service explicitly closes its run marker. Known clock uncertainty prevents a new green decision or new raw offer, and LED dispatch rechecks clock after acquiring its serialization lock. A persisted clock alarm, current fault and raw history are distinct. Read-only GETs do not perform hardware reads, writes to storage or publication.
- `weather.status`: `disabled`, `unconfigured`, `unavailable`, `fresh`, `stale`. `source` is `Open-Meteo`. `location` is null until configured, otherwise `{latitude,longitude}` numbers. `observed_at_ms` is provider **model valid time**, not indoor sensor observation; `fetched_at_ms` is successful cache retrieval time. No weather cache → timestamps/values null; valid cached result → `values` object. Keep last successful cache on external failure; expose latest error even while cache remains fresh, and mark stale when freshness policy expires. Example weather object:

  ```json
  {
    "status": "fresh",
    "source": "Open-Meteo",
    "location": {"latitude": 52.52, "longitude": 13.41},
    "observed_at_ms": 1798217400000,
    "fetched_at_ms": 1798218000000,
    "values": {
      "temperature_c": 4.2,
      "humidity_pct": 82,
      "apparent_temperature_c": 1.3,
      "weather_code": 3,
      "precipitation_mm": 0,
      "wind_speed_kmh": 13.8
    },
    "error_code": null
  }
  ```

  Location and weather above are fictional API fixtures; not the school location or retrieved weather. Kazane owns weather freshness/validation in docs/integration-contract.md; non-available provider metrics remain null within the same coherent timestamped snapshot (partial_response), rather than fabricated or mixed with older values. Show provider time and cache freshness. The cached observation cannot become fresh again solely because UTC moves backwards; a persisted matching cache is last-known stale until a validated newer model observation restores freshness. Monotonic age and clock-consistent fetch completion bound cache eligibility.
- `health.mqtt.status`: `disabled`, `unconfigured`, `connecting`, `connected`, `disconnected`, `error`. `last_attempt_at_ms` reflects most recent publish attempt; `last_ack_at_ms` the last confirmed publish acknowledgement (null if none); connection alone ≠ data delivery. `last_error_code` null or stable sanitized code, `skipped_count` nonnegative process-lifetime count of eligible live metric messages dropped/unacknowledged in active configured publishing mode; reconnecting alone is not a publish attempt. Broker credentials/host secrets never returned. School publication disabled until teacher configuration confirmed; mock source never publishes school values.
- UI should poll status independently of history, show response retrieval/connection age if request fails, retain prior display as stale—not fabricate new samples. Recommended visible-tab polling 5–10 s, backend default sample interval 60 s.

## 5. GET /api/v1/history

Raw measurements remain independent per sensor. Query returns bounded aligned time buckets and summary statistics for one metric; invalid and unavailable readings remain stored as fault evidence but do not enter numeric aggregates.

| Query parameter | Type and default |
|---|---|
| `metric` | Required registered metric ID. |
| `from_ms`, `to_ms` | Required epoch ms integers, `0 <= from_ms < to_ms`; interval half-open `[from_ms,to_ms)`. Maximum range 366 days. |
| `sensor_ids` | Optional comma-separated unique sensor IDs, default all configured sensors supporting the requested metric, in configured order. Every explicitly requested sensor must support the metric, otherwise 422. |
| `bucket_ms` | Optional integer milliseconds ≥ 1000 or literal `auto` (default). Auto = max(configured sampling interval ms, ceil((to_ms − from_ms)/500) rounded up to whole seconds). Explicit width implying >1000 buckets per series is rejected with 422, never silently truncated. |

Buckets align to `from_ms`, each covers `[start_ms,end_ms)`; last bucket may be shorter. Return exactly one point per bucket per series, including gaps. Each point aggregates eligible valid raw observations; `count=0` yields null min/max/mean. Aggregate mean = sum of eligible valid values / count; entire-range summary is computed from all eligible valid readings, not an unweighted mean of bucket averages. Clock-quarantined local rows remain stored unchanged but are excluded from time-based numeric aggregates. Legacy/imported rows retain original timestamps and are included with explicit unverified-provenance metadata. Mode is current service mode only; live and mock history are never mixed. The time query may have no readings and still returns 200 with explicit empty counts; no synthetic interpolation.

Additive top-level `time_quality` retains existing numeric series/point shapes: `{"policy":"local-time-v2","series":[{"sensor_id":"dht22","quarantined_count":1,"legacy_or_imported_count":2,"quarantined_per_bucket":[0,1],"legacy_or_imported_per_bucket":[2,0]}]}`. The per-bucket arrays align with the associated series points. Quarantined counts describe omitted valid metric values; legacy/imported counts describe included valid values whose local clock provenance is unverified. A bucket with only quarantined values has count zero and null statistics, not artificial interpolation. Expose time uncertainty, included legacy provenance and omitted counts. A known unpersisted alarm or query crossing an alarm epoch returns the existing temporary storage error for retry rather than serving suspect analytics. An unknown metadata policy requires conservative presentation.

Example request:

```text
GET /api/v1/history?metric=temperature_c&sensor_ids=dht22,bme280&from_ms=1798218000000&to_ms=1798218120000&bucket_ms=60000
```

Example response (mock fixture; two equally aligned buckets):

```json
{
  "mode": "mock",
  "metric": "temperature_c",
  "unit": "°C",
  "from_ms": 1798218000000,
  "to_ms": 1798218120000,
  "bucket_ms": 60000,
  "series": [
    {
      "sensor_id": "dht22",
      "summary": {"count": 2, "min": 21.5, "max": 22.5, "mean": 22},
      "points": [
        {"start_ms": 1798218000000, "end_ms": 1798218060000, "count": 1, "min": 21.5, "max": 21.5, "mean": 21.5},
        {"start_ms": 1798218060000, "end_ms": 1798218120000, "count": 1, "min": 22.5, "max": 22.5, "mean": 22.5}
      ]
    },
    {
      "sensor_id": "bme280",
      "summary": {"count": 1, "min": 21.7, "max": 21.7, "mean": 21.7},
      "points": [
        {"start_ms": 1798218000000, "end_ms": 1798218060000, "count": 1, "min": 21.7, "max": 21.7, "mean": 21.7},
        {"start_ms": 1798218060000, "end_ms": 1798218120000, "count": 0, "min": null, "max": null, "mean": null}
      ]
    }
  ]
}
```

SQLite indexed range queries and bounded bucket aggregation must never load unlimited history into a browser response. Provisional 60 s cadence produces 2 sensor attempt rows and 5 metric rows per minute: approximately 1.05 million samples/2.63 million metric rows per year if continuously running. Retain raw data by default; no automatic deletion until owner-approved retention policy. Actual DB disk growth/backup behavior must be benchmarked and documented separately; this estimate is row count, not measured disk use.

## 6. GET and PATCH /api/v1/settings

GET returns authoritative persisted settings (including defaults on fresh installation), never an admin token or MQTT credentials. Example:

```json
{
  "revision": 0,
  "writes_enabled": true,
  "ventilation": {
    "temperature_yellow_c": 24,
    "temperature_red_c": 28,
    "humidity_yellow_pct": 60,
    "humidity_red_pct": 70,
    "temperature_hysteresis_c": 0.5,
    "humidity_hysteresis_pct": 3,
    "temperature_disagreement_c": 2,
    "humidity_disagreement_pct": 10
  },
  "sampling": {"interval_s": 60, "stale_after_s": 180}
}
```

`revision` is integer, monotonically increasing, starts at 0. `sampling` is read-only in v1, deployment-configured positive seconds; stale period must be at least twice sampling interval. `writes_enabled` is server-controlled boolean indicating an admin credential is configured, not user authentication status. Defaults above are provisional comfort guidance for demonstration; they can be changed through the authorized endpoint.

PATCH requires `Content-Type: application/json`, current revision and a nonempty partial `ventilation` object, containing only recognized writable fields. Fields omitted are unchanged; nulls, strings, bools and unknown keys are rejected. Provisional LAN control: configure an owner-chosen admin credential in private server configuration (e.g. `SMART_CLASSROOM_ADMIN_TOKEN`), supplied by client in `Authorization: Bearer <token>` for mutation only. No token in source, query URL, logs, persisted settings, frontend bundle or browser durable storage. GET endpoints remain readable on approved local network; mutations fail closed without configured credential. Never expose the dashboard publicly; plain HTTP local network is not an encrypted security boundary and transport/security deployment must be reviewed by Ritsu/Kiwi before actual classroom use.

Validation of resulting full configuration:

- All numeric values finite, JSON numbers. `0 <= temperature_yellow_c < temperature_red_c <= 50`; `0 <= humidity_yellow_pct < humidity_red_pct <= 100`.
- Temperature hysteresis in 0…5 °C; humidity hysteresis in 0…20 percentage points. Neither may be greater than or equal to its red-minus-yellow gap; neither may exceed its yellow threshold, preventing an unreachable lower crossing within the setting domain.
- Disagreement tolerances must be positive, temperature ≤ 20 °C and humidity ≤ 100 percentage points.
- Reject any invalid resulting configuration atomically; do not partially modify RAM or DB. Settings mutation and revision check must be serialized/transactional. If revision mismatches, return 409 with current revision; client refetches then asks user to reconcile rather than overwriting.
- Every successful accepted nonempty PATCH persists full result, increments revision once, returns complete authoritative snapshot and triggers a new ventilation evaluation after commit. If DB write fails, preserve previous settings and decision.

Example valid request:

```json
{"revision": 0, "ventilation": {"temperature_yellow_c": 25, "temperature_red_c": 29}}
```

Example successful response:

```json
{
  "revision": 1,
  "writes_enabled": true,
  "ventilation": {
    "temperature_yellow_c": 25,
    "temperature_red_c": 29,
    "humidity_yellow_pct": 60,
    "humidity_red_pct": 70,
    "temperature_hysteresis_c": 0.5,
    "humidity_hysteresis_pct": 3,
    "temperature_disagreement_c": 2,
    "humidity_disagreement_pct": 10
  },
  "sampling": {"interval_s": 60, "stale_after_s": 180}
}
```

UI refetches status after PATCH and uses returned revision/config, never assumes LED already updated. Settings must persist across restart; test fixture writes with a test-only credential, never a provided real credential.

## 7. HTTP error and validation conventions

All API errors use the same JSON envelope, no local paths, private config, secrets, or stack trace. Fields that do not apply use empty array and null revision.

```json
{
  "error": {
    "code": "validation_error",
    "message": "Settings are invalid.",
    "fields": [
      {"path": "ventilation.temperature_red_c", "message": "Red threshold must be greater than yellow threshold."}
    ],
    "current_revision": null
  }
}
```

| HTTP status | Stable error code | Condition |
|---|---|---|
| 400 | `malformed_json` | Request JSON cannot be parsed. |
| 401 | `unauthorized` | Settings writes enabled but admin credential missing/invalid. |
| 403 | `settings_write_disabled` | No admin credential configured. |
| 404 | `not_found` | Unknown API route. |
| 405 | `method_not_allowed` | Unsupported method at known route. |
| 409 | `revision_conflict` | PATCH revision stale; `current_revision` set. |
| 415 | `unsupported_media_type` | PATCH not JSON. |
| 422 | `validation_error` | Invalid field, query range/limits/capability or other request semantics. |
| 503 | `storage_unavailable` / `service_unavailable` | Data/settings store unusable or no coherent response available. |
| 500 | `internal_error` | Unexpected sanitized server error. |

For 409, e.g.:

```json
{
  "error": {
    "code": "revision_conflict",
    "message": "Settings changed. Reload before applying an update.",
    "fields": [],
    "current_revision": 2
  }
}
```

Sensor, MQTT, weather and LED faults are ordinary status data (HTTP 200 where snapshot is available), not all-service HTTP failures. UI handles transient HTTP and network errors without treating last successful display as fresh. Same-origin browser API; no permissive cross-origin writes. No-cache/no-store for status/settings responses to prevent stale cached state; history responses can be refreshed and must reflect persisted data, not a static demo.

## 8. Review / acceptance gate

Proposed handoff Shigure → Kohaku, Kazane, Ritsu (and Hotaru for sensor/LED interface acknowledgment). Review this exact design version and report accepted/returned with issues through Kiwi; merge/implementation approval is separate.

- Kohaku: render the JSON examples as labeled mock fixtures, handle partial/failed/stale/no-sample states, aligned chart gaps, correct units/counts, LED ID mismatch, independent weather/MQTT state, validated settings save/conflict/authorization.
- Kazane: map all five valid raw metrics without conversion/aggregation beyond wire formatting; verify no central broker publication from mock mode, disabled or unconfigured integration; separately model weather cache/provider time and MQTT ack status. Teacher namespace/group and broker details remain pending.
- Ritsu: test deterministic independent samples, adapter range/quality validation and rejection of malformed events, mock/live isolation, bounded history (empty/gap/boundary/mixed sensor, weighted mean/count), restart persistence, threshold equality/hysteresis/disagreement/staleness, LED write failure and pending ID semantics, settings revision and invalid/unauthorized writes, network isolation. Real LEDs and measurements require actual owner-observed hardware evidence.
- Hotaru: confirm exact sample/status/error enum and LED outcome contract, separate physical observation. The final sensor module identification, wiring and actual readout remain a hardware acceptance task.
- Risks/pending: design only (JSON fixtures, no backend/hardware runtime exists yet); agree access/admin transport implementation, sensor-specific details and weather/broker configuration; optional hardware must extend the agreed sensor registry only after identification. On-date design choices and estimates are not confirmation of successful implementation.
