# Sensor and LED adapter contract

**Version:** 0.2 (revised for review) · **Owner:** Hotaru · **Date:** 2026-12-25  
**Reviewers:** Shigure (backend), Ritsu (QA); integration approval: Kiwi.

This is the hardware-to-collector interface for the mandatory DHT22 and BME280 sensors. It defines testable semantics, not an installed driver or confirmed wiring. No measurements below are live. The actual module variants, GPIO configuration, additional sensors, and LED electrical details remain unverified.

## 1. Normalized sensor capture

Each sensor's `read()` produces **one independent sample per bounded acquisition attempt**. Return only normalized sensor data using the following JSON-compatible shape; mode/provenance, database identifiers, event IDs and API envelopes belong to the collector/backend outside this shape. The shared event/record `mode` is exactly `mock` or `live`.

```json
{
  "sensor_id": "dht22",
  "captured_at_ms": 1798210000000,
  "status": "ok",
  "measurements": [
    {"metric": "temperature_c", "value": 21.5, "unit": "°C", "quality": "valid"},
    {"metric": "humidity_pct", "value": 48.2, "unit": "%", "quality": "valid"}
  ],
  "error_code": null
}
```

| Field | Type and contract |
|---|---|
| `sensor_id` | String; exactly `dht22` or `bme280`, stable across restarts. IDs identify separate physical channels, never a fused sensor. Future sensors need an approved new ID and their own metric registry. |
| `captured_at_ms` | Nonnegative safe integer UTC Unix epoch milliseconds at completion of this acquisition attempt (also populated for failures); never recycled from a prior attempt. Each sensor captures its own time and need not be simultaneous with the other; schedule and elapsed time with monotonic time. The backend owns stable sample IDs and clock-anomaly handling. |
| `status` | String enum `ok`, `partial`, `error`; determined by measurement quality below. |
| `measurements` | Array of objects with the four exact fields shown, one entry per expected metric in registry order, no duplicates or unsupported fields; include failed metrics rather than omitting them. |
| `metric` | String ID from the registry. |
| `value` | Finite real JSON number (not a boolean/string, NaN or infinity) when `quality=valid`; otherwise JSON `null`. Preserve the driver's source measurement in the specified unit without averaging, rounding to display precision, clamping, offset correction, or weather-derived replacement. Manufacturer compensation and exact unit conversion are allowed (e.g. Pa divided by 100 for hPa); do not apply altitude/sea-level pressure correction. |
| `unit` | Exact canonical string `°C`, `%`, or `hPa`, as registered. `%` means percentage relative humidity, not a 0–1 fraction. |
| `quality` | String enum `valid`, `invalid`, `unavailable`. `valid` means a finite, in-range reading from this acquisition. `invalid` means a returned reading is malformed, non-finite, out of range, or lacks integrity. `unavailable` means no trustworthy reading was obtained (disconnect, timeout, unconfigured module, failed read, missing dependency, etc.). |
| `error_code` | Stable snake_case enum or JSON `null` exactly when `status=ok`; never a traceback, exception string, or secret. See section 2. |

### Metric registry and validity guards

Bounds are inclusive sanity checks based on the AM2302/DHT22 and Bosch BME280 sensor specifications, not proof of calibration, classroom comfort, or rated measurement accuracy. RH measurements are not valid under all condensation or temperature extremes even when numeric values pass these guards. In particular, DHT22's specified normal RH working scope is narrower than its numeric humidity range, and BME280's humidity operating envelope depends on temperature.

| Sensor | Metric | Unit | Inclusive numeric guard |
|---|---|---|---|
| `dht22` | `temperature_c` | `°C` | −40 to 80 |
| `dht22` | `humidity_pct` | `%` | 0 to 100 |
| `bme280` | `temperature_c` | `°C` | −40 to 85 |
| `bme280` | `humidity_pct` | `%` | 0 to 100 |
| `bme280` | `pressure_hpa` | `hPa` | 300 to 1100 |

The BME280 pressure is absolute measured pressure, not sea-level pressure. DHT22 has no pressure metric. DHT22 and BME280 must each expose their own temperature and RH; never substitute one sensor for the other. No CO₂ claim is supported by either sensor.

Primary references: [ASAIR AM2302 datasheet](https://www.aosong.com/uploadfiles/2025/04/20250417105409216.pdf), especially measurement characteristics and normal RH scope; [Bosch Sensortec BME280 datasheet](https://www.bosch-sensortec.com/media/boschsensortec/downloads/datasheets/bst-bme280-ds002.pdf), operating ranges and humidity/pressure sections. Guard values checked against these documents on 2026-12-25. Exact physical modules still require identification.

## 2. Failure, partial data and freshness

- `ok`: all registered metrics valid; `error_code=null`.
- `partial`: at least one valid metric and at least one non-valid metric; `error_code` non-null.
- `error`: zero valid metrics; `error_code` non-null.
- Use partial results only if the valid fields are actual trustworthy measurements from **this** acquisition. For an invalid DHT22 checksum/frame, reject the entire frame. BME280 compensation may depend on the temperature conversion: invalidate affected dependent readings if that prerequisite fails. Never combine a current metric with an old cached one into a new reading.
- Catch expected transport/driver faults at the adapter boundary, classify them, and preserve the freshness timestamp of the last valid measurement in the collector; never fabricate a successful value to recover a failure. Return a failure sample, keep the other sensor collecting, and emit rate-limited diagnostic context separately. A failure remains visible immediately even if the previous good value is still within its freshness window.
- The backend stores every capture attempt and all expected metric rows, including `null` values with invalid/unavailable quality and the corresponding capture status/error metadata, so failures and history gaps remain auditable. Only valid finite source values participate in analytics aggregates and raw MQTT publication; failed/null values never do. It may display a last-good value only with its original timestamp and a clearly marked failure/stale status. Staleness is a **derived** per-sensor/per-metric property (`now - last valid captured_at_ms`), not a new sensor sample or `quality` enum. Missing readings render as unavailable and never as zero; never chart across missing intervals as if they were measured.
- Nominal sample cadence is backend configurable (proposed 60 seconds); proposed freshness cutoff is more than three configured sample periods. Do not have overlapping captures of the same physical bus/adapter or block the whole collector on a hung sensor. Use a monotonic scheduler and bounded timeouts. For DHT22 retries, wait at least two seconds between physical read starts; design target: at most three physical attempts inside an eight-second bounded acquisition. BME280 target: at most three attempts inside a two-second bounded acquisition. Tune only with real hardware and coordinate changes with Shigure/Ritsu. The retry count is internal; return one normalized result per scheduled acquisition.
- Sample validity does not imply sensor agreement or good air quality. Compare simultaneous-ish readings during real hardware acceptance, document sensor placement/heat bias, and preserve each raw value. A stale/failed critical reading must never silently yield a healthy green recommendation; policy/hysteresis remains Shigure's responsibility.

### Stable sample error codes (v0.2; unchanged from v0.1)

| Code | Meaning |
|---|---|
| `not_configured` | Required adapter identity/configuration not set. |
| `permission_denied` | GPIO/I²C access rejected by OS. |
| `not_detected` | Confirmed missing sensor at its configured interface/address. |
| `chip_mismatch` | Detected chip is not the expected sensor (e.g. BMP280 presented as BME280). |
| `timeout` | Bounded acquisition deadline reached. |
| `checksum_error` | Confirmed corrupted DHT frame or comparable integrity failure. |
| `read_error` | Transport/decode/read failure without a more specific established code. |
| `invalid_value` | Missing trust in returned value because of type, non-finiteness, invalid range or a dependent calculation. |
| `driver_error` | Import/init/library/driver failure not established as one of the above. |

For multiple observed errors in a single attempt, select one sample-level primary code using the order in this table (first applicable); `quality` on each expected metric identifies which metrics failed. If the driver cannot establish a particular cause (e.g. an ambiguous transient DHT exception), use `read_error` rather than guessing `checksum_error` or `not_detected`. Additional diagnostic detail may be logged separately, never used as undocumented schema fields. No live retry, software installation or hardware test has been performed for this contract.

### Example: BME280 partial capture (simulated)

The humidity measurement in this fixture is genuinely unavailable while temperature and pressure were returned by the fake adapter at this attempt's time.

```json
{
  "sensor_id": "bme280",
  "captured_at_ms": 1798210000540,
  "status": "partial",
  "measurements": [
    {"metric": "temperature_c", "value": 21.7, "unit": "°C", "quality": "valid"},
    {"metric": "humidity_pct", "value": null, "unit": "%", "quality": "unavailable"},
    {"metric": "pressure_hpa", "value": 1013.2, "unit": "hPa", "quality": "valid"}
  ],
  "error_code": "read_error"
}
```

### Example: DHT22 failed checksum (simulated)

```json
{
  "sensor_id": "dht22",
  "captured_at_ms": 1798210060000,
  "status": "error",
  "measurements": [
    {"metric": "temperature_c", "value": null, "unit": "°C", "quality": "invalid"},
    {"metric": "humidity_pct", "value": null, "unit": "%", "quality": "invalid"}
  ],
  "error_code": "checksum_error"
}
```

## 3. LED output: command versus physical result

The ventilation rule engine is owned by Shigure. It decides a single traffic-light state, with a unique decision ID, using valid/fresh input and configured thresholds. The GPIO adapter consumes this state; it must not recalculate thresholds or infer sensor health from its pins.

**Proposed adapter handoff to backend (aligned with Shigure's draft):** accept `decision_id` (string) and `desired_level` (`green`, `yellow`, `red`). Return `{decision_id,write_status,last_write_at_ms,error_code}`. The agreed `write_status` enum is `pending`, `ok`, `error`, `not_attempted`, `simulated`; `last_write_at_ms` is the UTC epoch-millisecond completion time of the *attempt for this decision*, including a failed real attempt, or `null` for pending/not-attempted (never recycle an earlier decision's write timestamp). `error_code` is `null` on success/pending/simulation, and a stable adapter error code on error or not-attempted due to an unavailable/unconfigured output; any unattempted state carries clear reason/context in the status display. Real `ok` means GPIO calls completed, not verified illumination; `simulated` signifies a successful fake command and records history without touching pins (simulated attempts use the fake clock). For a failed mock command return `error` with explicit event/API `mode=mock`. Disabled/unconfirmed hardware must return `not_attempted` and never be opened by the simulated driver. Shigure accepted the explicit LED command status `simulated` on design review; it is distinct from the event/record `mode=mock`. Ritsu accepted overall design with this distinction pending shared API alignment; revised handoff still requires acceptance of this version.

- Missing/stale critical inputs and unresolved sensor faults: Shigure proposes fail-safe yellow when no fresh inputs, with quality/reason separate and fresh red never masked; the dashboard must present this as uncertainty/fault, not safe conditions. The LED follows that same single decision. On startup and controlled shutdown, establish a de-energized/off state when supported; this lifecycle safety action is not a separate ventilation decision. On a write error, attempt to de-energize safely only if configuration is confirmed, report the error, and do **not** assert physical off. Never energize multiple traffic colors at once. Do not energize GPIO while polarity/voltage/pin assignments are unconfirmed.
- In real hardware acceptance, the owner observes each red/yellow/green (and off) command and confirms the corresponding physical lamp. Ritsu records `decision_id`, expected output, GPIO command result, human-observed output, observation timestamp and test pass/fail separately. Observation must match the specific test command. Prior physical observations do not imply continuous physical readback. A command error or mismatched visual result fails the relevant acceptance check even if the UI recommendation is correct.
- The dashboard should display the desired traffic-light recommendation and any command failure/disabled/simulation state. The LED command report is not proof of actual physical state; show a manual observation only as dated test evidence, never as a live signal. Require explicit receipt/acceptance of the field names by Shigure and Ritsu before implementation.

## 4. Deterministic simulated fixtures and acceptance cases

The real and mock adapters expose the exact same capture shape; in mock mode use an injected clock and fixed scripted samples, no random output required. Backend event/response envelopes and persisted records use exactly `mode=mock` for the mock adapter and `mode=live` for real acquisition. Separate mock and live history; mock mode never publishes to the school's real broker or energizes real pins. Mock LED records commands; mock sensor failures do not produce invented successes. Resetting the fake clock and script reproduces the same data and statuses.

| Fixture | Expected behavior | Receiver check |
|---|---|---|
| Both valid | DHT22 21.5 °C / 48.2%; BME280 21.7 °C / 47.9% / 1013.2 hPa, timestamps deliberately offset; 2 and 3 metric objects, respectively. | Shigure ingests both, preserves values/units/IDs/timestamps independently, plots and maps raw numeric values without hidden fusion. |
| DHT checksum failure | DHT22 error sample above; independent valid BME280 capture follows. | No fake DHT value, other sensor proceeds, current failure and last-good age distinguished. |
| Partial BME | Partial sample above. | Store the complete attempt and all three metric rows, including humidity with `value=null` and unavailable quality; only valid temperature/pressure numbers aggregate or publish. Missing humidity is a gap and an unhealthy/partial status. |
| Invalid numeric | Try 101% RH, 200 °C, 0 hPa, boolean, string, `NaN`, and infinity; use an actual finite inclusive-boundary control. | Each invalid candidate normalizes to null and invalid quality without clamping, appropriate capture status and error code; valid boundary control passes numeric guard. |
| Stale and recovery | Fake clock advances past freshness threshold with no new valid DHT capture; then a valid DHT recovery at its own later time. | Derived stale age/state changes; the previous good timestamp never moves forward; valid recovery is a new distinct sample. No healthy green while a required input is unknown. |
| Ventilation decision boundaries | Inject valid samples at, below and above configured thresholds, and disagreement/failed combinations. | Verify backend hysteresis and shared decision ID; exact simulated LED commands match UI decision; no hardware claim. |
| LED error | Fake GPIO write throws on a known decision; test disable and simulation separately. | Verify desired level remains visible, command error/not-attempted/simulated is explicit, off best-effort/fault is reported without lamp assertion. |
| Real acceptance (pending) | Identify and wire both exact modules and LED; independent sensor readings, observed red/yellow/green/off, faults/placement/heat comparison. | Ritsu and owner record actual test commands and observations; no simulation counted as a physical pass. |

## 5. Hardware safety, open decisions and handoff

The owner performs physical wiring only after Hotaru confirms exact module photos or product links, board pin labels, supply/logic levels, pull-ups, I²C address/driver identity and traffic-light module polarity/resistors. Raspberry Pi GPIO is 3.3 V only: never apply 5 V to a GPIO signal; power off before wiring. Do not choose pins or module power connections from generic pictures. Additional ordered sensors remain optional until confirmed and their scope is agreed. No GPIO pin assignments, wiring directions, or installed driver are certified by this document.

Handoff **HW-CONTRACT-001** is proposed to Shigure and Ritsu. It is an explicit design version (`docs/sensor-contract.md` v0.2), not a completed driver. The returned v0.1 issues from Shigure/Kazane were corrected: shared mode enum `mock|live`; retain null metric rows and attempt metadata, aggregate/publish valid numbers only. Shigure accepted LED command write status `simulated`; Ritsu accepted the v0.1 QA design. Re-review requested for the revised artifact. Requirement IDs: SC-001 (independent DHT22/BME280 measurements), SC-007 (ventilation LED/UI support), SC-009 (raw source measurement integrity and BME280 pressure), ENG-001 (hardware safety), ENG-002 (fault resilience support). Related history/analysis consumers: SC-004/005/006. Koyori's requirements matrix v1.0 accepted by Hotaru as a design gate on 2026-12-25; no requirements are certified implemented. Evidence: reviewable schema/examples and vendor numeric-range references; a Python standard-library JSON/registry/status-quality/range check in the cloud on 2026-12-25 passed all three documentation fixtures (2/2 valid, 2/3 valid, and 0/2 valid metrics respectively). This is documentation-level evidence only, not executable adapter behavior or a hardware test. Review the exact schema, registry order, quality/error/null truth table, fixture expectations and GPIO-vs-observation distinction; accept or return issues explicitly. Wiring/module confirmation, real adapter implementation, and real-hardware acceptance are separate future gates. Kiwi owns final contract acceptance and integration.
