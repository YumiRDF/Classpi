# ClassPi component — weather, MQTT and LAN connectivity

**Implementation handoff INT-IMPL-01 rev1 · v0.1 mock MVP · Kazane · 25 December 2026**

Revision 1 records the owner-confirmed group string `04` and updates deterministic fixtures; runtime behavior remains unchanged and publication disabled.

## Purpose and requirement mapping

The school requires general outdoor weather (SC-008), five independent raw measurements sent to a central MQTT server (SC-009), and easy phone/PC access (SC-003). This component handles the external integrations without coupling them to the local sensor collector, SQLite history or ventilation policy (ENG-002). It supports headless startup and the reproducible installation/demonstration (SC-002, SC-012, SC-017). The accepted design is [integration-contract.md](../integration-contract.md); shared REST/event fields are defined by Shigure in [api-contract.md](../api-contract.md).

**Current MVP:** The ordinary application starts in explicitly simulated/mock mode. Weather has no configured location and MQTT is disabled. Neither integration opens a network connection or loads a real transport by default. Local sensing, storage, dashboard and LED simulation remain usable. This is not a claim that the actual school broker or outdoor weather has been verified.

## Architecture and implementation

```text
Hotaru adapters -> Shigure collector -> SQLite (committed sample event)
                                      |       |
                                      |       +-> nonblocking MQTT enqueue
                                      |             -> bounded queue -> independent publisher
                                      +-> local ventilation/LED (never waits for MQTT)

Explicit weather configuration -> independent fetch -> validated cache
                                                       |
Local browser <- /api/v1/status <- cached weather and MQTT health snapshots
```

All files below are owned by the integration component:

| File | Main entry points |
|---|---|
| `src/smart_classroom/integrations/__init__.py` | Public exports; importing has no network effect. |
| `weather.py` | `WeatherConfig`, `WeatherSnapshot`, `parse_open_meteo`, `build_open_meteo_url`, `fetch_open_meteo`, `WeatherCache`, `weather_status`. |
| `mqtt.py` | `MQTTConfig`, `RawMetric`, `map_sample`, `MQTTPublisher`, `MQTTClient` protocol, optional `PahoMQTTClient` / `make_paho_client`, `mqtt_status`. |
| `runtime.py` | `IntegrationRuntime`, `make_integrations`; separate worker lifecycle, cached status getters and nonblocking sample enqueue. |
| `tests/unit/test_integrations.py` | Deterministic provider/cache, MQTT mapping, fake transport, lifecycle and offline/reconnect tests. |

Python 3.12+ and standard-library threading/data structures implement worker isolation, parsing and state. Optional real transport helpers use the locked `httpx` and `paho-mqtt` dependencies only when explicitly selected; importing the component does not import either transport. Ritsu owns the dependency lock, service and LAN/firewall deployment.

### Actual backend connection

Shigure's app lifespan calls `make_integrations(config.mode, config.state_dir)`. Without explicit config/provider/factory injections, it starts no integration worker. The collector calls `enqueue_sample(event)` **after** successful local persistence. REST calls the cached getters, not a sensor read or outbound request:

```python
from smart_classroom.integrations import make_integrations

runtime = make_integrations("mock")  # offline by default; no real transports
runtime.start()
try:
    weather = runtime.get_weather_status()  # also accepts server_time_ms
    mqtt = runtime.get_mqtt_status()
    # Backend may offer a committed event via runtime.enqueue_sample(event).
finally:
    stopped = runtime.stop()  # bounded join; bool indicates workers stopped
```

`weather_status()` and `mqtt_status()` are standalone functions returning new safe default dictionaries. `IntegrationRuntime` exposes its cache/publisher for deterministic fixture stepping. Startup is idempotent for a single lifespan; create a new runtime for a new lifespan. Explicit transport injections are fixed before startup rather than changed under a running worker. Shigure's current app refuses live mode before actual hardware adapters are approved. Typed integration configuration is available for future reviewed wiring into deployment; the mock application does **not** parse or act on invented integration environment variables.

## Weather: data model, configuration and algorithm

The provider supplies modeled current weather for configured coordinates, not a local outdoor sensor reading. The six returned fields are `temperature_c` (°C), `humidity_pct` (%), `apparent_temperature_c` (°C), `weather_code` (WMO integer), `precipitation_mm` (preceding provider interval, not per-hour rate), and `wind_speed_kmh` (km/h). `observed_at_ms` is provider model valid time; `fetched_at_ms` is actual successful retrieval time, independent of indoor samples. All timestamps are UTC epoch milliseconds.

Typed `WeatherConfig` settings: `enabled=True`, `latitude=None`, `longitude=None`, `refresh_s=900`, `freshness_s=1800`, `timeout_s=5.0`. Validate location ranges and bounded timing values. No location guess, request or cache path is created merely by defaults. The provider endpoint and query mapping are in `build_open_meteo_url` and the [Open-Meteo forecast docs](https://open-meteo.com/en/docs). Dashboard attribution belongs alongside outdoor values.

1. An injected fetch callable receives the typed config. `fetch_open_meteo` is an explicit opt-in real HTTPS adapter with lazy httpx import, fixed endpoint, no redirects, 64 KiB response bound, certificate verification and total async request deadline. The default runtime does not select it; it is also blocked if directly injected into mock mode. Any other mock injection must be a fixture callable.
2. `parse_open_meteo` requires valid provider UTC seconds and units; converts time to milliseconds, maps six fields, validates types/ranges and requires at least one valid number. Missing or null provider metrics become null in one coherent partial snapshot with `partial_response`; malformed non-null metrics, incorrect units, invalid time or entirely empty values reject the snapshot. No mixing timestamps or invented values.
3. `WeatherCache.refresh()` runs only when due and permits one in-flight refresh at a time. Success replaces the immutable-concept last-good snapshot, including provenance and configured location. Every snapshot status returns a copy. Optional cache state is persisted via a same-directory temporary file, fsync and atomic replacement of `weather-cache.json` in the approved state directory. Mode/location/version or malformed cache invalidation prevents showing unrelated data; cache write failure leaves the coherent in-memory result usable with `cache_io_error`.
4. The normal worker interval is 15 minutes. Failure preserves the previous good snapshot and schedules monotonic exponential retries starting at 30 seconds, bounded by the healthy refresh interval with jitter; valid longer Retry-After on HTTP 429/503 is honored. On shutdown new refreshes stop, and provider results still waiting on transport are discarded.
5. The status getter computes freshness on **both** provider time and retrieval time against the server clock. Age exactly 1800 seconds is fresh; strictly older is stale. Provider times more than 900 seconds ahead are rejected; inconsistent current clock yields stale/clock_error. Errors remain visible even with a still-fresh cached result. No cache gives unavailable, and disabled/unconfigured states expose null values.

The REST shape is `weather={status,source,location,observed_at_ms,fetched_at_ms,values,error_code}`. Bad/missing location or disabled weather never initiates a request. Known network/timeout and unknown local worker failures (`worker_error`) remain distinct. No credentials, indoor readings, raw traceback, or request URL containing coordinates are returned in error fields. Approved weather location is local configuration, not a guess in the repository.

## MQTT: data model, configuration and algorithm

### Typed configuration and gating

`MQTTConfig` defaults `enabled=False`, `school_config_confirmed=False`, `host=None`, `port=None`, provisional `topic_prefix="ETV2628"`, `group_id=None`, `protocol="3.1.1"`, `tls=True`, `qos=1`, `retain=False`, `max_sample_age_s=60`, `ack_timeout_s=10.0`, `queue_size=32`. Optional `ca_file`, `username`, `password` are not shown in the config repr. Keep them out of source, public logs and status. Changing protocol/QoS/retain requires a reviewed update to ACK and freshness semantics. Plaintext is rejected unless a future reviewed isolated LAN deployment explicitly enables `allow_plaintext`; even then this implementation rejects credentials over plaintext. No auto-disabling TLS verification.

The owner confirmed the project group is exactly `04` (preserve the leading zero as a string). Its deployment setting must be explicitly supplied as `group_id="04"` after remaining teacher settings are reviewed; the code default stays `None`.

**School publication gates:** collector runtime must be live, event must be live, configuration must be complete, explicitly enabled and school-confirmed, and a client factory must be supplied. The actual current project app is mock-only, with no supplied transport. Even a complete typed configuration alone does not open a broker connection.

### Wire mapper and independent publisher

The input event is `event_type="sensor.sample.v1"`, a unique `sample_id`, `mode="mock"|"live"`, and an exact adapter `sample` with sensor ID, UTC capture time and measurements. Only individual `quality="valid"` finite numeric values in known metric ranges and **exact** canonical units `°C`, `%`, `hPa` can map. Invalid, stale, unavailable, unknown/malformed and mock data do not become school payloads. A partial attempt may send its independently valid fields. Duplicate metric entries are structurally ambiguous, so the pure mapper returns no messages for that event.

| Sensor | Internal metric | Metric suffix | Provisional fixture topic (confirmed group `04`) |
|---|---|---|---|
| dht22 | temperature_c | temperatur | `ETV2628/04/dht22/temperatur` |
| dht22 | humidity_pct | luftfeuchte | `ETV2628/04/dht22/luftfeuchte` |
| bme280 | temperature_c | temperatur | `ETV2628/04/bme280/temperatur` |
| bme280 | humidity_pct | luftfeuchte | `ETV2628/04/bme280/luftfeuchte` |
| bme280 | pressure_hpa | luftdruck | `ETV2628/04/bme280/luftdruck` |

`map_sample(event, topic_prefix, group_id)` yields `RawMetric` objects. Topics are `<prefix>/<ID>/<sensor>/<suffix>`; payload bytes are raw canonical numbers such as `b"21.5"` or `b"1013.2"`. Decimal fixed-point rendering avoids locale commas, exponents, display rounding, averaging, unit suffixes and JSON wrappers. The confirmed group ID remains the string `04`, not integer 4. Prefix `ETV2628` versus `klasse`, first example's spacing and actual broker details remain unconfirmed; the fixture topic examples demonstrate exact mapping with a provisional configurable prefix, not authoritative school settings.

1. `MQTTPublisher.offer(event)` validates/map events and only appends eligible messages when its configured transport is connected. It performs no network I/O; bounded queue overflow, disconnected drop and expired data count as skipped during enabled/configured live operation. Invalid/mock/unsupported messages are not eligible or counted as transport drops.
2. Worker `step()` executes at most one connection attempt or publication at a time. Connection retries use monotonic exponential backoff from 1 second to 60 seconds with jitter. Loss discards the queue and old client generation; next connection uses a fresh client. No database backfill or persistent replay as fresh, because wire payload carries no source timestamp.
3. The worker checks sample age again just before PUBLISH. It records `last_attempt_at_ms` only for actual publication. It updates `last_ack_at_ms` only if a matching successful QoS1 acknowledgement is observed from the current client generation and clock is valid. On ACK timeout/failure, count the unacknowledged message and queued drops, report error and reconnect with a fresh generation.
4. Optional `make_paho_client` lazily instantiates Paho callback API v2, MQTT 3.1.1, clean session, reconnect-on-failure disabled (the supervisor owns reconnect), unique nonsecret client ID, explicit verified TLS, and bounded connection/ACK waits. The adapter checks both the Paho publish result and `MQTTMessageInfo.is_published()` after the bounded wait. Transport details: [official Paho client documentation](https://eclipse.dev/paho/files/paho.mqtt.python/html/client.html).
5. Status is a separate snapshot `health.mqtt={status,last_attempt_at_ms,last_ack_at_ms,last_error_code,skipped_count}`. Connected transport is not proof of data delivery; timestamps are null until actual attempt/ACK. Counters are process-lifetime, not persistent. A broker PUBACK is not proof the teacher's receiving dashboard displayed it. QoS1 duplicates or already-sent late receipt remain possible; no exactly-once claim.

## LAN access, fault handling and safety

Shigure's app serves the local browser and API on the same origin. Ritsu owns the actual service binding/firewall and approved deployment; the current mock defaults to loopback. Proposed classroom access uses verified hostname/mDNS plus confirmed IPv4 fallback with a locally generated QR. Actual school Wi-Fi peer isolation/port/address, phone/PC access and link resolution remain untested. No router port forwarding, no public SSH/dashboard/tunnel and no claim that one successful client proves another can reach the service. Visitor dashboard remains read-only. Shigure's current app restricts settings mutation to configured loopback administration; no bearer secret over shared LAN plain HTTP.

Weather and MQTT run separate background threads; the collector's status getters and enqueue remain local operations. The runtime starts only explicitly injected/configured workers, shuts them down with one bounded join deadline (false result means a daemon operation is still winding down), and never runs a broker connection on the local API/collector thread. A conforming client/provider must honor its own bounded I/O contract. External outages should not interrupt the local history or ventilation; caches and errors are reported honestly, rather than fabricated values. If an injected transport ignores deadlines or an operating-system operation cannot cancel promptly, the bounded shutdown can return false. Actual long-running network/service behavior requires Pi acceptance.

## Reproduce the verification

From repo root after Ritsu's shared locked dependency sync:

```sh
uv run --no-sync pytest -q tests/unit/test_integrations.py
uv run --no-sync ruff check src/smart_classroom/integrations tests/unit/test_integrations.py
uv run --no-sync ruff format --check src/smart_classroom/integrations tests/unit/test_integrations.py
```

| Observed verification, 25 Dec 2026 (cloud Python 3.12.16; shared venv) | Result | Evidence scope |
|---|---|---|
| Component pytest command above | **28 passed** | Deterministic fixtures; invalid/partial provider fields, UTC units, dual freshness boundary, retry/429, persistence/mode/location, cache I/O, overlapping refreshes, shutdown-discard, explicit HTTP MockTransport, five raw MQTT topics retaining the confirmed group segment `/04/` under a provisional configurable prefix, quality/mode/config gates, queue/drop/expiry, ACK/reconnect, fake Paho client, independent weather/MQTT workers, actual default ASGI entrypoint. No physical or external observation. |
| Targeted Ruff lint and formatting | **Passed** | Component code/test formatting and static lint only. |
| Actual FastAPI application factory via in-process TestClient, temporary state directory | **200** from `GET /api/v1/status`; mode mock, both sensor IDs present, weather unconfigured and MQTT disabled | Backend entry-point integration with simulated adapters; no sockets used. FastAPI/Starlette emitted a TestClient deprecation warning about httpx; test still passed. |

The fake raw fixture is **not a real measurement**. The HTTP fixture uses in-process `httpx.MockTransport`; the Paho adapter test patches the client implementation with an isolated stub, not a live broker. These tests are component evidence for Ritsu's WX-01, MQTT-01/02 and offline isolation; the full system offline, actual LAN, Pi reboot, authorized external Open-Meteo and central receptor verification (OFF-02/LAN-01/EXT-01/EXT-02) remain pending. No SSH, physical wiring, real service request, school publish or deployment was performed. No commit was made by Kazane.

## Extension and handover

For future live integrations, Kiwi must obtain the approved location and teacher's remaining exact namespace, spelling, protocol, broker/port, TLS/auth, QoS, retain, cadence and replay policy; coordinate with Shigure/Ritsu before enabling any transport or runtime config. When live operation is separately approved and the actual hardware path is ready, the typed factory can receive a reviewed `WeatherConfig` plus `fetch_open_meteo`, and reviewed `MQTTConfig(group_id="04", ...)` plus `make_paho_client`. Do not bypass the mock-only app or confirmation gates to perform a demonstration. If teacher requires different QoS, replay or additional metrics, first revise the integration/API contract and appropriate acceptance tests; raw payload/channels and source provenance must stay explicit. Kohaku should use only the shared API (no direct provider calls or MQTT credentials). New sensor metrics require Hotaru/Shigure's registry plus teacher mapping review.

**Handoff INT-IMPL-01 rev1:** Kazane → Kiwi, Shigure, Kohaku, Ritsu, Koyori. Status: group confirmation amendment proposed after prior mock MVP acceptance at `082daa5`. Artifacts: `src/smart_classroom/integrations/`, `tests/unit/test_integrations.py`, this component explanation. Accepted design INT-H01 preserved; production configuration/actual hardware and external-service evidence explicitly pending. Reproduce the commands above against the reviewed commit and compare actual result; no receiver implementation acceptance is implied by previous design approval.
