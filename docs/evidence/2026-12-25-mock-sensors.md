# Evidence — mock sensor and traffic-light adapter implementation

**Evidence record:** EVD-2026-12-25-HW-MOCK-001 · **Date:** 2026-12-25 · **Recorder:** Koyori  
**Handoff:** HW-MOCK-001 v0.1 · **Candidate commit:** `bca4436df5da70482bc35b44599c1dbbf0ad16cb` (`feat: add deterministic mock sensors and LED adapter`).  
**Evidence classification:** simulated unit/component implementation only. **Result: PASS for the observed checks below. Overall requirement disposition: NOT VERIFIED.**

## Scope and artifact

Hotaru implemented deterministic mock DHT22/BME280 adapters and a mock traffic-light command receiver. Shigure and Ritsu reviewed the component and independently reran the locked targeted checks; Kiwi accepted the handoff and committed the reviewed component. This is the first accepted classroom-product implementation component, **not** an installed physical driver, complete collector, operating dashboard, real MQTT publication or Pi deployment.

Artifacts at the candidate SHA:

- `src/smart_classroom/sensors/__init__.py`: public adapter facade.
- `src/smart_classroom/sensors/mock.py`: independent scripted sensor reads, validation and injected timestamps; mock LED command result and bounded diagnostic history.
- `tests/unit/test_sensors.py`: targeted deterministic tests.
- [Component technical documentation](../components/sensors.md): actual interfaces, inputs/outputs, algorithms, fault handling, examples, verification commands and untested hardware checks.

Requirement links: SC-001, SC-007, SC-009, ENG-001, ENG-002 (partial supporting evidence only). Design interfaces: [sensor contract](../sensor-contract.md) v0.2 and [API contract](../api-contract.md) v1.0 revision 1. Test catalogue: SENS-01–03 mock-side cases and mock command portion of LED-01 in [test plan](../test-plan.md).

## Observed checks

Environment: shared cloud development workspace, Python 3.12.16 as recorded by Hotaru, deterministic fixtures and injected clock, no actual Raspberry Pi or GPIO access. Tests observed/reported on 25 December; individual UTC run timestamps and raw test-log artifact IDs are not supplied in this record. The reviewed component commit above identifies the code; the shared locked dependency setup used for the pytest/lint checks is separate from the four-file component commit.

| Evidence ID / test scope | Observer(s), reproduction steps | Actual observed result |
|---|---|---|
| HW-MOCK-01 · SENS-01–03, LED-01 mock command portions | Hotaru: `PYTHONPATH=src PYTHONDONTWRITEBYTECODE=1 python -m unittest discover -s tests/unit -p 'test_sensors.py' -v` | 20 unit tests passed (as recorded in the component documentation). |
| HW-MOCK-02 · locked targeted repeat | Hotaru, Shigure and Ritsu independently: `uv run --no-sync pytest -q tests/unit/test_sensors.py` after shared locked environment setup. | 20 passed, 24 subtests passed; repeat result confirmed by Kiwi in the accepted handoff. |
| HW-MOCK-03 · static quality check | Targeted `uv run --no-sync ruff check src/smart_classroom/sensors tests/unit/test_sensors.py` and `uv run --no-sync ruff format --check src/smart_classroom/sensors tests/unit/test_sensors.py`. | Targeted lint and format passed; Hotaru recorded 3 files already formatted. Kiwi confirmed the independent reviewer targeted checks passed. |
| HW-MOCK-04 · documented mock interaction | Hotaru ran the injected-clock example in [sensors.md](../components/sensors.md). | Simulated valid DHT22 → checksum failure → independent valid BME280 → valid DHT22 recovery; simulated LED success then injected error with distinct timestamps. No physical values observed. |

The tests cover the independent sensor identities and ordered metric registry, canonical units and finite numeric guards, explicit partial/fault/null results, checksum/dependency failures, script independence and recovery, valid boundary handling, fresh capture timestamps, clock/configuration validation and copy-safe results. Mock LED checks cover green/yellow/red command IDs, `simulated` versus `error` and disabled `not_attempted`, timestamps and bounded/copy-safe history. This verifies the implemented mock adapter behavior within the targeted suite. It does not show real driver timing, GPIO operation, independent physical illumination, collector/API/storage integration or any network service.

## Requirement disposition

| Requirement | What this evidence supports | Missing acceptance (final status) |
|---|---|---|
| SC-001 | Passed mock independent DHT22/BME280 schema, units, validity, faults and capture independence. | Actual identified/wired sensors on the Pi with measured temperature/RH, timed independent captures and physical fault/placement checks: **NOT VERIFIED**. |
| SC-007 | Passed mock command receiver for desired levels/decision IDs, explicit simulated/error/disabled status. | Adjustable ventilation decision policy, settings persistence, dashboard/driver parity and owner-observed actual LED colors: **NOT VERIFIED**. LED-01 is only partially covered. |
| SC-009 | Passed simulated source-side five-metric shape, including BME280 pressure and null/invalid handling. | Publisher mapping, local/authorized central broker delivery and teacher-confirmed configuration: **NOT VERIFIED**. No MQTT publication was performed. |
| ENG-001 | Mock isolation/no GPIO access and documented electrical/wiring boundary; targeted mock failure and disabled-output checks passed. | Exact module identity, electrical compatibility, safe owner wiring, and physical driver/LED/sensor fault tests: **NOT VERIFIED**. |
| ENG-002 | Passed deterministic mock independent faults/recovery and output failures. | Full collector freshness, storage/restart, UI, offline/network/integration and physical resilience tests: **NOT VERIFIED**. |

## Receiver acceptance and limitations

Shigure (backend) and Ritsu (QA) independently reran the locked targeted component suite and relevant checks and accepted HW-MOCK-001 v0.1; Kiwi accepted the implementation and committed the component on 25 December 2026. Koyori records the handoff as accepted for this narrow mock implementation. Any later source changes require rechecking affected cases against the new reviewed SHA; this evidence remains attached to the candidate above.

Actual modules, electrical part identification and pinout, owner wiring, actual driver acquisition behavior with retries/deadlines, and HW-01–03 remain pending. The collector, API/storage, configurable threshold logic, dashboard and real weather/MQTT acceptance are distinct handovers. Do not use any simulated value as a real classroom measurement or a simulated command as a real LED observation. No hardware/publication authorization, test or result is inferred.
