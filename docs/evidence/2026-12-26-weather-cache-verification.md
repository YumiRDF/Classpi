# Weather cache freshness and clock integrity

**Date:** 26 December 2026  
**Scope:** SC-008 (weather information) and offline resilience. Isolated synthetic test evidence, not actual classroom weather, physical hardware, a deployed service or an external integration test.

## Finding and correction

A deterministic fake-provider test exposed a clock problem: a retrieved weather snapshot was marked fresh, then stale after its 30-minute freshness period, but became fresh again when UTC was moved backwards without retrieving any new data. The correction retains the original modeled values, provider time and retrieval time while also bounding elapsed age using a monotonic clock. Once a model observation is stale or affected by a detected clock inconsistency, it cannot become fresh again merely because UTC changes. A validated newer model observation can restore freshness. Repeating an older or identical model timestamp does not reset elapsed model age.

A persisted matching cache remains available as clearly stale last-known data after a process restart until a validated newer observation establishes current freshness. Timeout and clock-error handling retain last-good data; a delayed response crossing a detected clock discontinuity or shutdown cannot replace the accepted cache. The existing weather status fields and provider timestamps remain unchanged. Weather is informational and does not participate in the ventilation decision. This describes the implemented freshness behavior for the weather component and supersedes the earlier design's less conservative cache-freshness rule.

## Reproduction and results

Run from the reviewed checkout with the locked development dependencies. The fixtures use injected clocks and fictional provider responses.

```sh
PYTHONPATH=src python -m pytest -q -p no:cacheprovider tests/unit/test_weather_clock.py tests/unit/test_integrations.py
PYTHONPATH=src python -m pytest -q -p no:cacheprovider
ruff check src tests
ruff format --check src tests
node --test web/tests/logic-test.cjs
```

| Observed isolated check | Result |
|---|---|
| Targeted weather and integration tests | 41 passed, including 13 new weather-clock tests |
| Full safe Python regression, Python 3.12.16 and 3.13.5 | 159 tests + 24 subtests passed on each version |
| Source/test lint and format | Passed |
| Existing Node dashboard logic tests | 6 passed |
| Independent EN/DE DOM fixture check | Explicit stale/clock-error presentation retained; passed |

The independent review reproduced the targeted and full regression results. The new fixtures cover exact age thresholds, UTC rollback, repeated or regressing model time, restart, location/mode mismatch, timeout, invalid clock, delayed response, cache-write race, shutdown, and recovery. Weather remains stale where elapsed freshness cannot be established. The 1-second paired-clock discrepancy threshold is a local detection heuristic, not a certificate of synchronized UTC.

No real weather-provider requests, MQTT publication, hardware actions or service changes were made. Actual configured provider acceptance, real browser/mobile rendering, target behavior and physical acceptance remain separate checks. No change to broker, LAN, collector, runtime activation or API response schema is included here.
