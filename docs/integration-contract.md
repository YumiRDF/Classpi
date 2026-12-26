# Smart Classroom — weather, MQTT and LAN integration contract

**Design v1.1 revision 3 (review candidate) · 26 December 2026 · Maintainer: Kazane (Integrations) · Team baseline v1.12.0**

Revision 1 recorded group string `04` and provisional fixture topics. Revision 2 added the observed existing-Pi local bookmark and a fixture-only LAN transition policy (KAZANE-SUG-001, candidate v0.1.0). Revision 3 corrects the independent review return: a silent observer must expire LAN trust even when no new snapshot arrives (candidate v0.1.1). Weather/MQTT schemas and runtime defaults are unchanged; no deployed network, service, physical hardware or live broker action follows from this contract candidate.

**Proposed handoff:** Shigure (backend), Kohaku (dashboard), Ritsu (QA), Kiwi (integration approval). This is a design/fixture contract, not implementation or a live test report. Requirements: SC-003 (LAN access), SC-008 (weather), SC-009 (MQTT), ENG-002 (resilience); supports SC-002, SC-012, SC-017.

## 1. Boundaries

- Python backend owns both external integrations; the browser reads the same-origin `GET /api/v1/status`. It never fetches weather directly, connects to MQTT, holds broker credentials or performs GPIO operations.
- Separate bounded weather and MQTT workers, independently supervised. Commit local sample/history and compute ventilation without either network worker's success. Never wait for broker ACK or weather response on the collector/LED path. Do not send indoor sensor values to Open-Meteo.
- Use Shigure's `server_time_ms` and UTC epoch-millisecond convention. Keep indoor sensor freshness, external weather validity and MQTT transport/delivery separate. Weather is informational, not an input to mandatory LED thresholds.
- Test with injected clock, HTTP fixtures and a fake publisher/local isolated test broker, not the school broker. Mock source events never publish to the school. Establish hardware, WAN, and school-broker evidence separately.

## 2. Open-Meteo weather (SC-008)

### Configuration and provider adapter

Logical settings (namespacing/serialization coordinated with Shigure and Ritsu before coding):

| Setting | Default / validation |
|---|---|
| `weather.enabled` | `true`; missing location prevents any request |
| `weather.latitude`, `weather.longitude` | `null`; owner-approved location only, finite WGS84 latitude [-90,90], longitude [-180,180]; both required |
| `weather.refresh_s` | 900 s, one background request per interval on healthy service; never on each dashboard refresh |
| `weather.freshness_s` | 1800 s; independently check provider time and cache retrieval time |
| `weather.timeout_s` | 5 s total request deadline; configurable bounded timeout |

Use HTTPS GET `https://api.open-meteo.com/v1/forecast` with these query parameters (real coordinates supplied from private runtime settings, no default guess):

```text
latitude=<configured latitude>
longitude=<configured longitude>
current=temperature_2m,relative_humidity_2m,apparent_temperature,weather_code,precipitation,wind_speed_10m
temperature_unit=celsius
wind_speed_unit=kmh
precipitation_unit=mm
timeformat=unixtime
timezone=GMT
```

Open-Meteo provides modeled current conditions, not measurements from an outdoor sensor at the Pi. Convert provider `current.time` (UTC seconds) to milliseconds exactly once. `current.precipitation` describes the preceding provider interval, ordinarily 15 minutes; display as recent precipitation in mm, not a daily total or mm/h. See [official forecast API documentation](https://open-meteo.com/en/docs). Display linked attribution to [Open-Meteo](https://open-meteo.com/) alongside the card; use for this non-commercial educational demonstration under the provider's [terms](https://open-meteo.com/en/terms) and [licence](https://open-meteo.com/en/license). Reassess terms if actual commercial deployment is proposed.

Validate HTTP success, JSON structure and requested units, finite numeric values (not booleans/strings/NaN/inf), humidity 0–100%, nonnegative precipitation/wind, integer WMO weather code 0–99, and plausible provider timestamp (not more than 900 seconds ahead of retrieval time). Unknown WMO code: display “Unknown conditions” with code, never guess. Require at least one valid requested numeric metric and a valid common provider time. Missing or explicit null provider metrics become null in the same snapshot with `partial_response`; a malformed non-null value, wrong declared unit, missing time or entirely empty values fails the refresh. Never combine values from different timestamps into one snapshot.

### Status shape (agreed draft with Shigure)

In `GET /api/v1/status`, weather is an independent `weather` object. All keys below exist in every state. `location` reports configured request coordinates (not the provider grid-cell center), or `null` if unconfigured. `observed_at_ms` is the weather provider’s modeled valid time, **not** a physical observation. `fetched_at_ms` records the successful cache retrieval time. Both are `null` until a validated snapshot exists. Values are one object for a validated snapshot (six keys, missing provider metrics null), otherwise `null`.

| Field | Type / meaning |
|---|---|
| `status` | `disabled`, `unconfigured`, `unavailable`, `fresh`, `stale` |
| `source` | string literal `Open-Meteo` |
| `location` | object with numeric `latitude` and `longitude`, or null |
| `observed_at_ms`, `fetched_at_ms` | integer UTC milliseconds or null |
| `values` | object below (each metric number or null), or null when no usable snapshot exists |
| `error_code` | nullable string, latest sanitized refresh/config/cache/clock error; no exception text, URLs containing coordinates, or credentials |

| Provider field | API `values` field | Unit |
|---|---|---|
| temperature_2m | temperature_c | °C |
| relative_humidity_2m | humidity_pct | % RH |
| apparent_temperature | apparent_temperature_c | °C |
| weather_code | weather_code | integer WMO code |
| precipitation | precipitation_mm | mm per current provider interval |
| wind_speed_10m | wind_speed_kmh | km/h |

Stable empty-state response fragment (illustrative, no actual location or service result):

```json
{
  "weather": {
    "status": "unconfigured",
    "source": "Open-Meteo",
    "location": null,
    "observed_at_ms": null,
    "fetched_at_ms": null,
    "values": null,
    "error_code": "missing_location"
  }
}
```

Valid cached snapshot fragment (synthetic fixture only; coordinates and values are not our school or a live result):

```json
{
  "server_time_ms": 1800000000000,
  "weather": {
    "status": "stale",
    "source": "Open-Meteo",
    "location": {"latitude": 51.0, "longitude": 10.0},
    "observed_at_ms": 1799996400000,
    "fetched_at_ms": 1799996420000,
    "values": {
      "temperature_c": 6.4,
      "humidity_pct": 82,
      "apparent_temperature_c": 4.1,
      "weather_code": 3,
      "precipitation_mm": 0.0,
      "wind_speed_kmh": 13.7
    },
    "error_code": "timeout"
  }
}
```

### Cache lifecycle, freshness and error behavior

Use one last-known-good snapshot in memory, persisted atomically as `weather-cache.json` in the approved application state directory (for example Ritsu's systemd-managed state directory; not the source tree). Include schema version, configured coordinates, provenance (live versus mock fixture), provider time, retrieval time and values in stored record. Validate cache on startup; discard invalid/incompatible or other-location/mode records. Persist via temporary file in same directory then atomic replacement; if writing fails, keep valid in-memory snapshot, record cache error and do not claim persistence. Changing location or mode invalidates old snapshot before refresh. No real service requests in mock/CI mode; inject fixtures and keep mock data clearly labeled by parent `mode`.

| Status | Condition | Dashboard |
|---|---|---|
| disabled | Weather explicitly disabled | “Weather disabled”; timestamps and values null |
| unconfigured | Enabled but location absent/invalid | “Weather location not configured”; values null |
| unavailable | Configured but no usable snapshot yet (including first request pending/failure) | “Weather unavailable”; timestamps and values null; distinguish pending using null error |
| fresh | Valid matching snapshot, both retrieval age and provider age ≤ freshness threshold, clock sane | Values + provider attribution and modeled data time; valid cache may still be fresh after a refresh fails, show concise retry warning from error_code |
| stale | Matching snapshot exists but either freshness threshold exceeded, or current system clock is inconsistent | Last known values + explicit “Stale weather” label and model time/age; never show as live |

Compute age against `server_time_ms` on every status read, rather than only when fetching. Tolerate a provider time up to 900 seconds ahead of retrieval (model-time rounding); use nonnegative age within that tolerance. If time moves behind retrieval or provider time is outside tolerance, mark stale and report clock issue rather than presenting a negative age. At the 1800 s boundary age is fresh; strictly greater is stale. Last known data may stay stale indefinitely until refreshed or location/mode changes; UI must not imply freshness.

On successful response, atomically replace snapshot and clear previous fetch error; set `partial_response` instead when individual provider fields are missing; UI shows these as unavailable alongside the actual valid fields. A fresh timestamp does not certify every metric is present. On timeout, network/TLS error, 429, non-success HTTP, malformed response or wrong units/time, keep previous good snapshot and expose sanitized error enum: `missing_location`, `invalid_location`, `timeout`, `network_error`, `rate_limited`, `http_error`, `invalid_response`, `partial_response`, `clock_error`, `cache_io_error`. Retry after 30 s, exponentially back off to ordinary refresh interval (900 s), add bounded jitter, and honor a valid longer Retry-After on 429/503. No duplicate workers or fetch-on-view. Freshness continues to be computed during backoff. An integration worker fault must not crash or block sampling, storage, LED control or local API.

## 3. Raw MQTT publishing (SC-009)

### Required confirmation and safe defaults

The written brief's formal topic root is `ETV2628/<ID>/<sensor>/<messwert>`, but examples use `klasse/01/...`, including an apparent leading space before the first `temperatur`. Group `01` and `08` are examples. The owner confirmed our group identifier is exactly the string `04` (25 December 2026); preserve the leading zero. Use the formal prefix and whitespace-free metric spelling provisionally **for fixture contract only**. Never connect/publish to a school broker until Kiwi confirms actual settings with the owner/teacher. Do not try both prefixes or send test data to a guessed broker.

| Logical setting | Default / rule |
|---|---|
| `mqtt.enabled` | false |
| `mqtt.school_config_confirmed` | false; both this and enabled must be true before school connectivity |
| `mqtt.host`, `mqtt.port` | null; exact teacher-approved broker/address/port required |
| `mqtt.topic_prefix` | ETV2628 (provisional); confirm actual prefix and spelling/case |
| `mqtt.group_id` | null in code/default runtime; explicitly configure the confirmed project string `04` for the reviewed deployment (never numeric 4) |
| `mqtt.protocol` | MQTT 3.1.1 proposed, confirm teacher requirements |
| `mqtt.tls` | true proposed; verify hostname/certificate against trusted CA; do not weaken validation |
| `mqtt.ca_file` | null (system trust), use teacher CA when provided |
| `mqtt.username`, `mqtt.password` | absent by default; private env/secret configuration, never returned via status or included in repo/logs |
| `mqtt.qos` | 1 proposed; confirm teacher. v1 ACK semantics assume QoS1; any teacher-required QoS change requires reviewed status contract |
| `mqtt.retain` | false proposed; confirm teacher |
| `mqtt.max_sample_age_s` | 60; expired samples never published |
| `mqtt.ack_timeout_s` | 10; bounded worker-level wait, never collector wait |

Reject empty or malformed host/port/topic settings and MQTT wildcards; no leading/trailing whitespace or slash in individual topic segments. Use the owner-confirmed group `04` in reviewed deployment settings; confirm namespace, metric spelling (including whether example spacing is intentional), protocol, TLS/auth, cadence, QoS, retain and recovery/replay expectations before enabling. Do not normalize contradictory teacher settings silently. For a teacher-authorized isolated plaintext LAN broker, TLS-off is an explicit reviewed configuration only; never expose or log credentials and do not disable certificate checking on TLS.

### Raw event contract and topic mapping

Consume Shigure's committed sample event envelope: `event_type="sensor.sample.v1"`, unique `sample_id`, `mode="live"|"mock"`, and `sample` (Hotaru/Shigure's exact adapter object with `sensor_id`, `captured_at_ms`, measurement list and status/error). Measurement fields include `metric`, `value`, `unit`, `quality`. Only `mode="live"`, literal allowlisted sensor/metric, `quality="valid"`, correct canonical unit and finite numeric raw value may enter the configured school publisher. A partial sample may publish each individually valid measurement; no fabricated replacement for a failed measurement. Confirm Hotaru's exact adapter units with Shigure; canonical metric IDs and exact unit strings are below (unit `%` means relative humidity in percentage points).

| sensor_id | Raw metric | Unit | Configurable pattern | Provisional fixture for confirmed group `04` | Example payload |
|---|---|---|---|---|---|
| dht22 | temperature_c | °C | `<prefix>/<ID>/dht22/temperatur` | `ETV2628/04/dht22/temperatur` | `21.5` |
| dht22 | humidity_pct | `%` | `<prefix>/<ID>/dht22/luftfeuchte` | `ETV2628/04/dht22/luftfeuchte` | `48.2` |
| bme280 | temperature_c | °C | `<prefix>/<ID>/bme280/temperatur` | `ETV2628/04/bme280/temperatur` | `21.7` |
| bme280 | humidity_pct | `%` | `<prefix>/<ID>/bme280/luftfeuchte` | `ETV2628/04/bme280/luftfeuchte` | `47.9` |
| bme280 | pressure_hpa | hPa | `<prefix>/<ID>/bme280/luftdruck` | `ETV2628/04/bme280/luftdruck` | `1013.2` |

Send one UTF-8 decimal numeric payload per eligible reading (e.g. `21.5`, not a quoted string, JSON object, unit suffix, timestamp or aggregate). No calibration, averaging, fusion, display rounding or unit conversion inside MQTT mapping. The adapter supplies the verified canonical Celsius, relative humidity and hPa raw values; reject wrong unit rather than silently converting or rounding. Use locale-independent finite decimal rendering (e.g. decimal representation of the canonical value, without comma/exponent, preserving precision). Additional sensors/metrics are excluded until capabilities and teacher topic mapping are explicitly approved.

### Connection, delivery and outage behavior

Use one Paho MQTT client managed by a background publisher/supervisor, with versioned callbacks (Paho 2.x callback API v2; see [Paho client docs](https://eclipse.dev/paho/files/paho.mqtt.python/html/client.html)). Connect only under the configuration and live-mode gates; handle failed CONNACK, disconnect and publish/ACK independently. Separate connect retry schedule (1 s doubling up to 60 s, jitter, no concurrent connect storm). Use a unique nonsecret client ID for this Pi/group without exposing private data. Bounded ephemeral queue (e.g. 32 metric messages maximum, 60 s TTL). Collector uses nonblocking enqueue and keeps local history authoritative. On overflow/drop/expiry, count skipped metrics and never wait.

- QoS1/no retain proposed. A successful `publish()` return is **not** delivery proof; update last ACK only upon successful matching PUBACK (or bounded worker-only completion verification). Track outstanding sends by connection generation and message ID; late callbacks from previous generations must not update a new session. Broker ACK demonstrates transport delivery to broker, not subscriber/display/teacher acceptance.
- On disconnect, drop queued/unacknowledged historical readings rather than replaying them as fresh; payload has no source timestamp. For strict no-replay, end old client/session and discard its in-flight state before reconnect with a fresh client instance and clean session. Do not rely solely on automatic reconnect/clean session to clear the client's queued QoS messages. Resume on new live events, not a database backfill. QoS1 duplicate delivery or already-sent late receipt remains possible; no exactly-once claim. Teacher-confirmed replay behavior would require a separately reviewed contract.
- On ACK timeout/publish failure, report sanitized delivery error, count dropped/unacknowledged eligible messages and avoid retrying expired events. A reconnect/disconnect must not stall local sensor reads, storage, dashboard or LED control. Mock/test mode uses fake publisher or dedicated isolated local test broker, never actual school config.

### MQTT status API shape

`GET /api/v1/status.health.mqtt` always contains these fields; do not expose credentials, broker host, CA contents, raw exception text or per-event state. A separate local diagnostic log may contain safe operational details.

| Field | Type / meaning |
|---|---|
| `status` | `disabled`, `unconfigured`, `connecting`, `connected`, `disconnected`, `error` |
| `last_attempt_at_ms` | UTC epoch ms of last actual per-metric PUBLISH attempt, null if never attempted |
| `last_ack_at_ms` | UTC epoch ms of last successful matching QoS1 broker acknowledgement, null if none |
| `last_error_code` | nullable sanitized code for latest config/connect/publish error |
| `skipped_count` | nonnegative process-lifetime count of eligible live metric messages dropped/unacknowledged while active configured publication is intended; resets on process restart; do not count never-eligible mock/invalid/unsupported metrics |

```json
{
  "health": {
    "mqtt": {
      "status": "disabled",
      "last_attempt_at_ms": null,
      "last_ack_at_ms": null,
      "last_error_code": null,
      "skipped_count": 0
    }
  }
}
```

Status interpretation: disabled (intentionally off, including mock gate); unconfigured (enabled but missing/invalid/unconfirmed configuration); connecting (connection attempt in progress); connected (successful CONNACK and usable broker transport); disconnected (transport lost/unavailable, retry scheduled); error (explicit connection rejection, TLS/auth failure or worker failure; retry or wait for configuration repair). Connected does **not** imply recent successful ACK: show last ACK time independently, retain last ACK over temporary outage for diagnosis, and show warning if last_error_code set despite active transport. Error enum: `missing_configuration`, `unconfirmed_configuration`, `invalid_configuration`, `connect_timeout`, `network_error`, `tls_error`, `auth_error`, `broker_rejected`, `publish_error`, `ack_timeout`, `queue_full`, `sample_expired`, `worker_error`. Clear obsolete delivery error on successful ACK, config/connection error on verified recovery; preserve timestamps for prior events in the same process, except reset when school destination/mode changes. No secrets or real broker details in UI, examples or version control.

## 4. LAN access (SC-003, supports SC-002/SC-012)

Serve one responsive local dashboard + same-origin API from the Pi, proposed IPv4 port 8080. Bind loopback for development; configure LAN binding and firewall only on the owner/school-approved LAN interface/subnet. Only bind an explicitly approved and assigned private IPv4 or loopback; never use an IPv4/IPv6 wildcard listener. DHCP changes use the separate reviewed rebind design, not wildcard binding. No port forwards, public SSH/dashboard, arbitrary proxy/tunnel or external public service. Ritsu owns service/firewall deployment and restart/SSH operations; Kazane documents access and connectivity checks.

- Preferred friendly URL is `http://<verified-device-hostname>.local:8080/` when mDNS operates on the network. The existing actual Pi was verified from the owner's desktop via **`http://raspberrypi.local:8080/`** in MOCK mode; Avahi active and enabled. Keep the existing hostname. The earlier proposed alias `smartclassroom-04.local` was never deployed or verified; `classpi.local` did not resolve during the actual check. Neither is the verified bookmark. School Wi-Fi/phone access remain unverified. Actual service port is configurable/coordinated with Shigure/Ritsu. See [actual LAN evidence](evidence/2026-12-26-local-dashboard.md).
- Always provide confirmed IPv4 fallback `http://<Pi-LAN-IPv4>:8080/`. Generate QR locally from verified demo URL; no embedded third-party QR request, password or token. Use DHCP reservation if owner/network administrator permits, otherwise document how to obtain updated address via SSH or local router.
- Visitors get read-only dashboard access. Operator-only settings writes must be authenticated and validated server-side (Shigure and Kiwi own auth/authorization contract). Local network trust is not proof every visitor may control settings; where safe admin access is not available, keep write controls disabled pending agreed secure administration route. A bearer token over plain shared-LAN HTTP is not an encrypted security boundary; review transport/administration with Ritsu and Kiwi before enabling writes.
- Network isolation and DNS failures are separate: if mDNS lookup fails, try verified IP fallback; if IP works from Pi but not from phone/PC, check destination subnet, actual listening service/firewall and school Wi-Fi peer isolation through Ritsu/Kiwi. A failed LAN test is not solved by exposing SSH or HTTP publicly. If WAN is unavailable but LAN remains, local monitoring stays accessible. If entire LAN is down the Pi should still record local data; browser shows connection-lost state and last fetched snapshot explicitly aged/stale, not fabricated live values.
- No new `health.lan` fields in this v1.0 contract; a successful same-origin API request establishes that client's reachability at that time, not other devices. Kohaku handles polling fetch errors/last-success timestamps; QA records actual phone and PC tests separately. Weather/MQTT state remains independent of client connection health.

### 4.1 Mock-only rebinding policy candidate (KAZANE-SUG-001)

The existing foreground launcher binds one selected private IPv4 at process start. mDNS can track an address but cannot rebind the running server. The isolated `src/smart_classroom/integrations/lan_rebind.py` policy and `tests/unit/test_lan_rebind.py` exercise a future single-collector transition contract; **they are not connected to the entrypoint, NetworkManager, Avahi, interfaces, firewall, service unit or actual sockets**.

- Inputs are a fresh, complete **trusted local** inventory of active physical LAN profiles/interfaces, including active addressless links. The fixture models exact authorized local profile identifier + interface pairs, exactly one unambiguous currently assigned RFC1918 IPv4, and no competing active physical link. Unknown profile, failed/incomplete acquisition, ambiguous link/address, missing address and nonprivate/IPv6/wildcard candidates all select only loopback. A private IP or human-readable SSID alone is never authorization. Local identifiers stay out of public configuration.
- Raw dispatcher/DHCP hints only trigger a fresh inventory; never trust an event payload as a binding authorization. A trusted monotonic acquisition generation and timestamp (NOT event-payload, delivery or wall-clock time) identify each complete observation. Reject duplicate/reordered or expired arrivals; a newer stale/future/retrograde observation fails closed rather than renewing trust. An equal effective target with a genuinely fresh observation renews snapshot age without restarting or extending the settle timer. The fixture uses a 200 ms monotonic settle interval for newly changing approved targets; actual deployment interval remains subject to review. Loss/ambiguity selects loopback immediately. An uninterrupted burst of differing approved targets keeps visitor authorization closed until one settles; no new startup sample just because a duplicate observation arrives. The fixture bounds snapshot age to 30,000 ms by default (configurable strictly above settle time and at most 60,000 ms; these are fixture values, NOT deployed timeouts). At age >= the limit, including complete notification/observer silence, immediately withdraw logical authorization and select loopback without waiting for a replacement observation. A watchdog-facing explicit monotonic tick, timed authorization read, transition claim and revalidation all check expiry; there is no timeless permission getter. A late observation cannot prolong trust from its delivery time. A fresh approved observation can re-establish LAN eligibility. A malformed/regressing policy clock fails closed and raises for explicit handling. Effective identity includes profile/interface and IPv4, not merely the IP string.
- The policy immediately withdraws **logical** LAN authorization whenever current binding and desired authoritative target disagree, including approved-address debounce and transition. A future target adapter must independently implement and verify an autonomous monotonic freshness watchdog/heartbeat even when no events arrive, and an immediate host/interface/profile ingress guard (including established client traffic as applicable), revalidate complete current observations before bind and after start, reject unapproved/ambiguous networks and prevent any stale unauthorized reachability. This is a dependency, **not an implemented firewall or observed protection**. If it cannot be proven safe, retain loopback-only service rather than enable automatic LAN roaming.
- Claim only one serialized transition. Stop and drain the existing collector and verify its lease release **before** starting the replacement on the same invariant absolute private state directory. Revalidate the target after stop and immediately before start; if changed, do not start an obsolete LAN target. The test adapter exercises the existing app's real in-process mock lifespan, `CollectorLease`, SQLite and status/history/settings APIs; no network sockets or actual process manager are exercised. New effective changes make a new graceful handoff, while duplicate/reordered or unchanged observations make none.
- On a known failed/canceled LAN start with confirmed no residual collector, recover only to verified loopback using the same state and no stale copy. Restore no unauthorized old address. Do not retry the same failed target on duplicates. An unresolved stop/start or uncertain lease marks service unavailable/uncertain and prevents a second start; resolve actual process/lease recovery before any retry. If both startup attempts definitively fail, report no collector, not continued measurement. A later real changed validated snapshot may make a fresh attempt only if old collector termination is confirmed. No new public health fields or admin permission changes proposed.
- Separate approval and Ritsu implementation/review are required for an actual system unit and trusted snapshot adapter, ingress control and safe stop/start/rollback, target reconnect, cold boot, real same-school Wi-Fi, device isolation and mobile verification. No service change, port forward, reboot, kernel/firewall command or network scan was made by the fixture.

## 5. Acceptance cases (design, fixture and target gates; see evidence for executed cases)

| ID | Requirement | Reproducible verification / expected result |
|---|---|---|
| INT-W01 | SC-008 | Feed valid synthetic Open-Meteo current JSON + units through provider adapter. Assert exact metric names, ms timestamps, source, full snapshot and fresh status. No HTTP request per status poll. |
| INT-W02 | SC-008, ENG-002 | With injected clock, age either provider time or retrieval time across 1800 s; assert fresh at boundary, stale after; after timeout preserve last good cache, surface retry error, distinguish stale from unavailable with no cache. |
| INT-W03 | SC-008 | Test explicit missing provider field (null in coherent partial snapshot, error), malformed/wrong-unit value, invalid/future time, all-null response, HTTP failures and 429 Retry-After. Verify no mixed-timestamp or fabricated overwrite; bounded retry. |
| INT-W04 | SC-008, ENG-002 | Restart with validated state-directory cache, corrupt cache, changed location and mode; preserve only matching valid data, report cache failure without blocking collector. |
| INT-W05 | SC-008 | On actual configured Pi, fetch approved location through Open-Meteo, view model time/source/attribution, then lose external weather access; observe last-good fallback and no disruption to local sensing, history and LED policy. |
| INT-M01 | SC-009 | Feed valid DHT22 & BME280 live-shaped synthetic sample events with known metrics to isolated fake publisher fixture (explicitly test provenance; no school broker). Check exactly five mapped topic strings retaining `/04/` under the provisional configurable prefix and numeric byte payloads with independent sensor IDs; compare expected raw values; no calibration/merge. |
| INT-M02 | SC-009 | Enabled false, absent group configuration, unconfirmed broker/prefix, malformed topic, mock event, invalid/unavailable metric, wrong unit, unknown sensor, stale sample. Verify no school connection or publish; valid metrics from partially valid live sample treated independently. |
| INT-M03 | SC-009, ENG-002 | Use isolated local test broker/fake transport with fixture provenance, simulate unavailable broker, denial, disconnect/ACK timeout, queue overflow and recovery. Verify status + ACK/counters, bounded memory, no old event replay, next fresh sample sent after recovery; no collector waits. |
| INT-M04 | SC-009 | After teacher configuration confirmed and live actual sensor data available, verify five exact topics and payloads at intended central broker using approved receiver evidence and source-sample comparison; QoS1 broker ACK alone not proof of teacher display. Record observed acceptance; blocked until authorized details supplied. |
| INT-L01 | SC-003 | Boot planned service, open verified mDNS URL from actual phone and PC on approved LAN, then IP fallback; record device/browser, URL type, responsive dashboard and live freshness. Check settings authorization. |
| INT-L02 | ENG-002, SC-003 | With LAN intact, disconnect external weather and broker individually, then both. Verify new local sample/history/LED decisions and dashboard continue; integration indicators accurately degraded. Disconnect browser network then reconnect: last snapshot labeled stale, current data returns on successful polling. |
| INT-L03 | SC-002, SC-003 | Reboot actual headless Pi under configured service and recover LAN access, local history and independent integration freshness; confirm no public network forwarding. |
| INT-L04 | SC-002, SC-003, SC-010, ENG-002 | **Isolated fixture:** home → offline → approved school, simulated DHCP renew and bursts, duplicate/reordered input, unapproved and ambiguous profiles, stale transition and failed/uncertain start, monotonic snapshot-age boundary/observer silence, stale or delayed acquisition and expired in-flight plan, safe loopback recovery. Assert one collector/lease, exact prior stored rows and settings, no duplicate startup samples, invalid/wildcard target rejected, no logical authorization during stale/new transition. Separate target acceptance needed. |

Fixture/CI checks are separate from physical Pi and central-broker demonstrations. Coordinate these integration-case IDs with Ritsu’s authoritative `docs/test-plan.md`: INT-W01–04 → WX-01; INT-W05 → EXT-01/OFF-02; INT-M01–02 → MQTT-01/02; INT-M03 → MQTT-02/OFF-01; INT-M04 → EXT-02; INT-L01/L03 → LAN-01/SYS-01/03; INT-L04 → proposed LAN-01/SYS-01/03 and ENG-002 fixture extension (Ritsu mapping review pending); INT-L02 → OFF-01/02. Write exact commands/test names after implementation exists, log environment + commit + date + observed result. No physical/actual service acceptance is claimed by this design; refer to the specific checked evidence for executed fixture and desktop tests.

## 6. Open decisions and handoff record

- Group `04` is confirmed by the owner; Kiwi obtains owner-approved weather coordinates and remaining teacher-confirmed MQTT configuration (broker host/port, exact prefix/spelling/case including example whitespace, TLS/auth, protocol and delivery settings). Keep MQTT disabled/unconfirmed, with runtime default group unset, until all settings are reviewed.
- Shigure: confirms exact sample event/adapter unit contract, config model and status shape; timestamps and mode agreed in draft coordination. No LAN schema addition proposed.
- Kohaku: render weather status/age, attribution, error/retry and unavailable states, independent MQTT session/last-ACK and browser-connection state; no fabricated values.
- Ritsu: verify chosen port, approved LAN firewall/service/state directory and actual phone/PC connectivity; review offline/ACK test cases. Kiwi approves merge and any actual deployment. Do not expose public services.

### INT-H01 rev1 — integration contract design v1.0, group confirmation

- **From:** Kazane; **To:** Shigure, Kohaku, Ritsu; **Status:** proposed (receiver review required).
- **Requirement IDs:** SC-003, SC-008, SC-009, ENG-002; supports SC-002, SC-012, SC-017.
- **Artifact:** `docs/integration-contract.md`, design v1.0 revision 1; reviewed group configuration amendment to prior accepted v1.0. No commit in this assignment; Kiwi controls version integration.
- **Contract:** sections 1–4, including stable JSON field definitions, weather ages, metric topic mapping, safe defaults, acknowledgement and LAN constraints.
- **Review/reproduction:** read this file alongside `docs/requirements-matrix.md`, `docs/api-contract.md` and hardware adapter contract; compare schema, units, fixture examples, acceptance gates, and no silent changes. Section 5 is test specification, not executed tests.
- **Evidence:** requirements-matrix v1.0 reviewed and accepted for SC-003/008/009/ENG-002, 25 Dec 2026. Weather fields and MQTT status with `last_attempt_at_ms`, sample event mode and valid quality gate aligned in draft discussion with Shigure. Official provider/Paho docs consulted. Static design check parsed all three integration JSON examples and compared weather/MQTT field sets against Shigure’s status fixture; sample envelope, mock/live mode and canonical units align. Revision 1 reran `tests/unit/test_integrations.py`: 28 fixture/local ASGI tests passed, including all five exact `/04/` topics under the provisional configurable root; targeted Ruff lint and format passed. No Pi access, live weather/broker request, school publish, network configuration or physical/external acceptance test performed.
- **Risks/limitations:** confirmed project group `04`; unresolved teacher namespace/broker/delivery policy and approved weather location; actual LAN restrictions, Pi/service and hardware conditions unverified. Provider weather is model-derived, QoS1 can duplicate and ACK cannot prove recipient display.
- **Receiver acceptance:** Prior v1.0 accepted by Shigure, Kohaku, Ritsu and Kiwi. Revision 1 changes only the confirmed group fact and provisional fixture examples; receiver review pending. Kiwi integrates after verification.


### INT-H02 rev3 — LAN transition contract and isolated candidate

- **From:** Kazane; **To:** Shigure, Ritsu, Kohaku/Kiwi; **Status:** proposed receiver acceptance. Kiwi's KAZANE-SUG-001 disposition authorizes isolated mock policy/fixture work, not target deployment.
- **Requirements:** SC-002, SC-003, SC-010 and ENG-002; exact observed hostname recorded in Section 4, Section 4.1 and INT-L04 define new policy boundaries. Existing weather, MQTT, API schemas, collector runtime and physical interfaces unchanged.
- **Artifact:** fixture candidate v0.1.1 supersedes v0.1.0 for review (Ritsu returned the prior candidate for observer-silence expiry). See [isolated evidence](evidence/2026-12-26-lan-rebind-fixture.md). The fixture's original actual app lifecycle/state schema is unchanged. No implementation to install or enable.
- **Review:** Shigure checks invariant state, graceful collector/lease lifecycle, startup sample accounting and race/cancellation behavior; Ritsu independently reruns exact file hashes and verifies separations/gates; Kohaku retains existing offline/stale UI semantics. Kiwi resolves objections and controls merge. All actual school/mobile/cold-boot/NetworkManager/firewall safety gates remain unresolved; the classroom product must not claim roaming verified until actual evidence exists.
