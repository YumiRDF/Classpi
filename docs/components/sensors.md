# Sensors and traffic-light adapter — mock-first component

**Maintainer:** Hotaru · **Implementation handoff:** HW-MOCK-001 v0.1 · **Date:** 2026-12-25  
**Interface baseline:** `docs/sensor-contract.md` v0.2; `docs/api-contract.md` v1.0 revision 1.  
**Current state:** implemented and tested in mock mode only. No physical sensor driver, wiring, actual GPIO output or Raspberry Pi test is certified by this component.

## Purpose and requirements

The school requires independent temperature and relative-humidity readings from the DHT22 and BME280 (SC-001), BME280 pressure as a source measurement in the MQTT stream (SC-009), and a ventilation dashboard and LED traffic light that share one recommendation (SC-007). ENG-001 requires electrical safety and confirmed real hardware, and ENG-002 requires explicit failure and recovery behavior. The mock adapters allow the backend, UI, integration and QA teams to develop and test those interfaces before the exact physical parts have been identified and wired. They do not satisfy the physical or central-broker acceptance gates.

## Architecture and files

```text
fixed fixture scripts + injected/test clock
           │
    MockSensor (DHT22 / BME280 independently)
           │ normalized sensor sample (no mode field)
           ▼
 collector → event envelope mode=mock → storage / analytics / UI
           │
    ventilation decision (decision_id, desired_level, ...)
           ├─→ dashboard recommendation
           └─→ MockLed.write() → simulated / error / not_attempted report
                                 (no physical lamp observation)
```

| File or symbol | Role |
|---|---|
| `src/smart_classroom/sensors/__init__.py` | Public facade exporting `FixtureRead`, `MockSensor`, `make_mock_sensors`, and `MockLed`. |
| `src/smart_classroom/sensors/mock.py` | Compiled fixture templates insulated from caller mutation; stable ordered metric registry, numeric guards, clock validation, sample normalization, independent script progression, and simulated LED command/result history. |
| `FixtureRead` | Specifies this attempt's values, explicitly invalid/dependent fields, and known error codes. |
| `MockSensor(sensor_id, fixtures, *, clock_ms=None)` | Independent device adapter exposing a read-only `sensor_id` and `read()`. |
| `make_mock_sensors(*, clock_ms=None, fixtures=None)` | Returns a list of DHT22 then BME280 mock adapters, each with a separate script. |
| `MockLed(*, clock_ms=None, fail_decision_ids=(), enabled=True, history_limit=1024)` | Simulated traffic-light receiver; `write(decision)` produces a command report, `history` returns copies of recent mock evidence. |
| `tests/unit/test_sensors.py` | Deterministic contract and fault tests; can run using standard-library `unittest` or the team's locked pytest environment. |

Runtime dependencies are Python standard library only: clock (`time`), finite number checks (`math`), small data containers (`dataclasses`, `collections`), and independent in-memory locks (`threading`) for each adapter/history. There is **no** GPIO, I²C/SPI, third-party sensor library, network request, installer, or Pi access in this package. The mock uses Python 3.12 in the current cloud tests.

## Interfaces, measurements and units

`read()` returns exactly `{sensor_id,captured_at_ms,status,measurements,error_code}`. Each expected metric appears exactly once, in registry order. Its entry is `{metric,value,unit,quality}`. The backend attaches the shared event `mode=mock` outside the sample; mode values are exactly `mock|live`. These mock adapters must not be used with a live event envelope. The default fixture yields DHT22 21.5 °C / 48.2% RH and BME280 21.7 °C / 47.9% RH / 1013.2 hPa, clearly **illustrative** values. No randomness or fake real-hardware claim is involved.

| Sensor | Metric | Unit | Inclusive validation bounds |
|---|---|---|---|
| DHT22 | `temperature_c` | `°C` | −40 to 80 |
| DHT22 | `humidity_pct` | `%` | 0 to 100 |
| BME280 | `temperature_c` | `°C` | −40 to 85 |
| BME280 | `humidity_pct` | `%` | 0 to 100 |
| BME280 | `pressure_hpa` | `hPa` | 300 to 1100 |

These are sanity guards from the referenced manufacturer datasheets in the sensor contract, not guarantees of measurement accuracy or a claim that the actual modules have been identified. BME280 pressure means measured absolute (not sea-level corrected) pressure. Neither sensor measures CO₂.

## Step-by-step operation and fault behavior

1. `make_mock_sensors()` creates both registered adapters. If no fixture is supplied for one sensor, its own default fixed valid fixture is used; the other sensor's script and state remain independent. For a known missing-device case supply an explicit `FixtureRead(error_codes=("not_detected",))`, not an empty script.
2. Each `MockSensor` compiles its fixture entries using `_normalize_fixture()`: only registered metric names are allowed, valid numeric values are finite and within the immutable order/range contract; `None` or an omitted value becomes `unavailable`/null; invalid type, range, integrity or explicitly invalid dependent metric becomes `invalid`/null. Value precision is preserved and never clamped, rounded or averaged. Known no-device/configuration/access faults invalidate availability for the attempted sensor; a confirmed DHT22 frame checksum fault makes the complete frame invalid. BME280 dependent failures can be represented by explicitly invalidating every affected metric; the mock does not calculate real compensation.
3. The sample-level result is `ok` for all valid values, `partial` for a mix of valid and missing/invalid, or `error` for no valid values. A stable prioritized `error_code` is present for every non-ok result; either explicitly scripted causes or inferred `read_error`/`invalid_value` are selected. Contradictory all-valid fixtures declaring a fault, unknown schema fields/error codes, and empty scripts are rejected as programming/configuration errors before collection.
4. Each call to `read()` obtains a new UTC Unix epoch millisecond capture time from its clock, including faults; it selects the next script result (holds the final step for further simulated acquisitions) and returns fresh copies of the structured measurement entries. The timestamp is checked to be a nonnegative safe integer. Default clock is `time.time_ns() // 1_000_000`, and an injected clock makes tests reproducible. Invalid clock input raises a configuration error without consuming the fixture step; the collector owns clock-anomaly handling rather than inventing time. Separate script indices and locks prevent one sensor's reads from advancing another's state or concurrent calls corrupting its own index. Repeated fixture values are new *mock acquisitions*, not recycled timestamps from older real data.
5. The collector, not this adapter, decides capture scheduling, atomic persistence of attempts and nullable metric rows, age/staleness, thresholds, history mode isolation, and valid-only aggregation/publication. No old value is substituted into a failed sample. If a sensor reports a fault, the other remains independently usable. Real hardware retry/deadline limits are documented in the interface contract but are **not implemented or timed here**; the mock returns immediately and intentionally does not sleep.
6. `MockLed.write()` validates a nonempty string decision ID and one of `green`, `yellow`, `red`. It follows the backend's single decision, and does not compute thresholds, use sensor readings, or expose GPIO. Success returns `write_status=simulated`, not real `ok`; a decision matching a scripted fault ID returns `error` and `mock_write_error` with this attempt's timestamp; disabled output returns `not_attempted`, `output_disabled` and null timestamp without calling the clock. Invalid decisions are rejected before creating a command record. Extra backend decision fields are allowed and ignored. Every result has exactly `{decision_id,write_status,last_write_at_ms,error_code}`. The bounded in-memory command history (1024 most recent by default) includes `mode=mock`, desired level and copied result; it is only diagnostic mock evidence, not durable storage or actual LED readback.

A successful real GPIO call (future work) would still **not** prove the lamp lit. Physical test evidence must record owner-observed red/yellow/green/off separately with its decision ID, expected color, actual visual observation and timestamp. Likewise a stale or failed sensor cannot silently imply good air; Shigure's policy chooses yellow caution for unusable inputs and must explain uncertainty. This adapter does not independently implement that policy.

## Run and independently verify

From the repository root, a small interaction with an injected simulated clock:

```bash
PYTHONPATH=src python - <<'PY'
from itertools import count
from smart_classroom.sensors import FixtureRead, MockLed, make_mock_sensors

clock_ms = count(1798210000000, 1000).__next__
dht, bme = make_mock_sensors(clock_ms=clock_ms, fixtures={
    "dht22": [
        {"temperature_c": 21.5, "humidity_pct": 48.2},
        FixtureRead(error_codes=("checksum_error",)),
        {"temperature_c": 22.0, "humidity_pct": 49.0},
    ],
})
print("MOCK ONLY", dht.read())  # valid DHT22 acquisition
print("MOCK ONLY", dht.read())  # whole DHT22 frame invalid, both values null
print("MOCK ONLY", bme.read())  # independent BME280 unaffected
print("MOCK ONLY", dht.read())  # recovery uses new capture timestamp
led = MockLed(clock_ms=clock_ms, fail_decision_ids=("fault",))
print("MOCK ONLY", led.write({"decision_id": "demo", "desired_level": "yellow"}))
print("MOCK ONLY", led.write({"decision_id": "fault", "desired_level": "red"}))
PY
```

Actual checks executed on the shared cloud workspace, 2026-12-25 (Python 3.12.16; simulation only):

| Check | Reproduction command | Observed result |
|---|---|---|
| Mock unit tests | `PYTHONPATH=src PYTHONDONTWRITEBYTECODE=1 python -m unittest discover -s tests/unit -p 'test_sensors.py' -v` | **20 tests passed.** Independent metric registry/schema and capture clocks, inclusive boundaries, invalid/corrupt/missing values, partial readings, per-sensor progression and recovery, error precedence, nonrecycled timestamp, mock LED status/error/disabled behavior, and bounded/copy-safe history. |
| Locked test environment | `uv run --no-sync pytest -q tests/unit/test_sensors.py` (after shared locked setup is prepared) | **20 passed, 24 subtests passed.** |
| Documented interaction example | Run the `MOCK ONLY` script above with the injected clock. | **Passed:** valid DHT22 → checksum failure → independent valid BME280 → valid DHT22 recovery; LED `simulated` then injected `error`, with distinct timestamps. |
| Targeted code lint/format | `uv run --no-sync ruff check src/smart_classroom/sensors tests/unit/test_sensors.py` and `uv run --no-sync ruff format --check src/smart_classroom/sensors tests/unit/test_sensors.py` | **All checks passed; 3 files already formatted** after formatting the two assigned source/test files. |

These checks support QA SENS-01–03 and the mock command portion of LED-01. They do **not** establish SQLite persistence, threshold-policy correctness, dashboard parity, MQTT publication, hardware-driver timing/retry behavior, wiring, actual LED color/off observation, or physical monitoring. Those require integration tests with Shigure/Ritsu and separate HW-01–03 tests on confirmed hardware. No attempt has been made to energize a pin, read a real sensor, install a hardware dependency or access any Pi for this task.

## Configuration and extension

The mock component is configured only with the Python constructor/factory inputs above; no new application environment variables or hardware pins were introduced. Use `fixtures={"dht22": [...], "bme280": [...]}` to independently script values, `FixtureRead` to select invalid or known fault steps, `clock_ms` to control timestamps (must return integer UTC milliseconds), and `fail_decision_ids` / `enabled` / `history_limit` for mock LED testing. Each script repeats its last step after it runs out; a planned recovery must explicitly include a subsequent valid fixture step. New mock commands are in-memory and independent of persisted collector evidence. No secrets, device addresses, Wi-Fi details or school credentials are needed in fixtures.

Future physical implementations can share the adapter interface but must be separate, explicitly enabled and verified against the exact module variants. The project owner must provide photos or exact product links and board pin labels for both sensors and the LED module; confirm voltage/interface, pull-ups, I²C chip/address, GPIO pins, LED polarity and resistors before any owner wiring. Use 3.3 V-compatible GPIO signals and power down before wiring. Do not select or wire from generic diagrams or install hardware dependencies until the actual parts and OS are verified. Test physical acquisition under bounded retries, sensor placement, temperature/humidity disagreement, controlled faults, and observed physical LED parity with Ritsu; keep measured values independent and preserve limitations.

## Handover

HW-MOCK-001 v0.1 is proposed to Shigure and Ritsu for code/interface review. Requirement IDs: SC-001, SC-007 and SC-009 (hardware-side support), ENG-001/002 (safe mock isolation and fault boundaries). Review package exports and result shape, rerun unit/lint checks, confirm backend ingestion and correct mode/decision handling, and preserve the separate physical-evidence gate. Koyori may use this document for technical explanation/AI-use records. Kiwi owns integration approval; this exact implementation is not marked accepted until receiving roles explicitly review it.
