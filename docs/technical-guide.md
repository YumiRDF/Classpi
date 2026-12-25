# ClassPi — integrated technical guide

**Actual Pi mock checkpoint v1.2 · 25 December 2026 · Maintainer: Koyori · Team baseline v1.9.0**

**Status: installed and operating in MOCK mode on an actual ARM64 Raspberry Pi, not a physical classroom release.** The reviewed public source `addfe05b8054071399bdb188b19f40a9a333e1b2` was cloned, installed and started on the existing Pi; actual Windows Chrome desktop local-network views and short history retention after process restart were observed. All sensor values and LED commands remain simulated. Live hardware acquisition/illumination, mobile/full browser testing, headless systemd deployment, fresh partner Lite install, actual weather and school MQTT acceptance remain unverified. Earlier controlled cloud results and later actual Pi observations are separately documented. See [actual Pi mock evidence](evidence/2026-12-25-pi-mock-install.md).

The school brief requires dual temperature and humidity sensors, a headless Raspberry Pi, accessible mobile/desktop dashboard, useful retained and charted measurements, analytics, adjustable LED/dashboard ventilation guidance, Open-Meteo weather, raw MQTT transmission, SSH maintenance, GitHub source and AI logs. The student team will demonstrate the product at the marketplace on 29 January 2027. See the [requirements matrix](requirements-matrix.md) for precise acceptance gates and the [public AI-use summary](ai-use-summary.md) for project methodology; detailed teacher-requested conversation documentation remains separate and private.

## 1. What runs now, and how the parts fit

```text
Fixed DHT22 mock script --> separate adapter read --+
Fixed BME280 mock script -> separate adapter read --+--> validated collector
                                                       |  (one process/writer)
                                                       v
                                                SQLite WAL storage
                                                 |            |
                                           history/stats     committed sample event
                                                 |            |      |
                         validated revision <--- settings    |  MQTT worker
                                                 |            |  (disabled by default)
                                                 v            |
                               ventilation decision ID        |
                                    |             |           |
                             simulated LED       status API <-+--- weather worker/cache
                             command result       |                   (unconfigured)
                                                  v
                                        local browser (REST, HTML/CSS/JS/SVG)
```

One Uvicorn process hosts a FastAPI app, one local collector/writer, SQLite state and browser assets. The two independent **mock** sensor adapters produce new scripted acquisitions on each collection round; one recommendation feeds both the UI and mock LED command sink. All data flows carry source, time, unit, quality and mode where applicable. Cached weather and MQTT are isolated background components that do not delay the local sampler or decision. The app supplies their safe default states without selecting outbound transports. The browser requests data and never controls GPIO or calls weather/MQTT directly.

Mock scripts and controlled clocks make deterministic tests possible before physical hardware is identified or wired. Mock data is visibly labeled, separate from hypothetical live history, and cannot publish to the real school broker or control physical lamps. See [architecture decisions](architecture.md) and [API contract](api-contract.md) for the agreed baseline.

## 2. Raspberry Pi target and physical hardware (Hotaru)

Requirements: SC-001, SC-007, SC-009, ENG-001/002. Component source: [mock sensor and LED implementation](components/sensors.md), [sensor contract](sensor-contract.md).

### Operating-system fundamentals

Kiwi performed a read-only SSH inspection on 25 December 2026. **Observed target:** Raspberry Pi OS 64-bit (Debian 13.8, Trixie), pi-gen 2026-12-11 stage4 reference, aarch64/arm64, default graphical.target with Xorg present, Python 3.13.5; uv absent at the initial inspection. The owner accepted retaining the existing OS instead of reinstalling. The later headless transition requires reviewed SSH/recovery access and owner-authorized boot-target change. For a separate fresh install, Raspberry Pi OS Lite 64-bit is recommended ([official guide](https://www.raspberrypi.com/documentation/computers/getting-started.html)). No operating-system, package or boot change occurred during that initial read-only inspection. Later, the reviewed public-source installer installed the pinned project-local uv 0.13.15 and 19 locked production dependencies on the existing Pi without OS upgrade; foreground mock start passed. The systemd/boot target was not changed.

Linux runs the program, manages hardware interfaces, storage, networking and services. A headless appliance does not require the desktop environment to serve a web UI. The observed installed desktop configuration is not a headless auto-start pass. The cloud checks and later actual ARM64 mock install support application software compatibility on this existing Pi, not real hardware driver support or a fresh Lite installation.

### Physical parts in the school brief — not wired or verified

| Part | Function and principle | Practical safety/limitation |
|---|---|---|
| Raspberry Pi 4 | Small Linux computer acting as controller, storing and serving data, reading hardware interfaces and managing the network. | Exact permissions, interface settings and actual service still pending. GPIO signals use 3.3 V logic, never apply 5 V to a GPIO pin. |
| USB-C supply | Supplies electrical power to the Pi/peripherals. | Supply voltage is not GPIO signal voltage. Adequate power and peripheral compatibility require actual checks. |
| DHT22 | Its sensing elements and internal electronics represent temperature and relative humidity as a digital reading; a driver decodes an integrity-checked frame. | DHT22 measures temperature (°C) and RH (%), no pressure or CO₂. Actual module and pull-up/pin labels require identification. |
| BME280 | Measures temperature, relative humidity and atmospheric pressure. Driver obtains digital values and calibration data and applies manufacturer compensation; the exact board interface must be verified before wiring. | BME280 provides temperature (°C), RH (%) and absolute pressure (hPa), not sea-level corrected and not CO₂. Confirm chip/board identity, logic and interface. |
| Jumper wires | Carry power, common reference and digital signals between approved endpoints. | Owner wires only after confirmed pin maps and electrical checks, with device/module unpowered. |
| Traffic-light LED module | Intended to show green/yellow/red from the backend recommendation through appropriately driven GPIO-compatible outputs. | A software GPIO-write result cannot prove light emission. Polarity, current limiting, supply and signal levels are not yet identified; do not wire/energize. |

Primary device references: [ASAIR AM2302 datasheet](https://www.aosong.com/uploadfiles/2025/04/20250417105409216.pdf), [Bosch Sensortec BME280 datasheet](https://www.bosch-sensortec.com/media/boschsensortec/downloads/datasheets/bst-bme280-ds002.pdf), [Raspberry Pi hardware documentation](https://www.raspberrypi.com/documentation/computers/raspberry-pi.html).

After the initial product-page blocks, owner-supplied listing screenshots identify two ordered products at the **listing level**, not verified physical boards:

- Traffic light ASIN `B0F5PXL3RM`: advertised GERUI mini LED module, 3.3–5 V, red 13 mA, yellow 13 mA, green 25 mA. The actual pin order, common terminal/polarity, resistor/driver circuit and load conditions are not known. Because the listed green current alone exceeds an individual Pi GPIO's stated 16 mA maximum, **direct GPIO drive is not approved**. Hotaru's provisional architecture uses a separately rated driver/current-limiting path that keeps load current/voltage away from GPIO; choose the topology only after physical board identification. See the [traffic-light identification/safety gate](hardware/traffic-light.md).
- Second product ASIN `B0CRTRL54T`: advertised ARCELI ENS160+AHT21 combined breakout (two boards). The ENS160 metal-oxide gas sensor estimates TVOC, equivalent CO₂ (eCO₂) and a related indoor index; eCO₂ is an **algorithmic estimate, not directly measured CO₂**. The AHT21 measures temperature/RH and supplies ambient compensation context for the gas sensor. Warm-up, first-use conditioning, valid/ready state, actual breakout regulator and I²C logic/pull-up topology, address and independent failure behavior must be verified before wiring or coding live use. One board is proposed initially, since both boards' AHT21 have a fixed address and would conflict on one bus. This is an optional expansion, not an accepted new measurement or MQTT/ventilation feature. See the [additional sensor identification](hardware/ordered-item-02.md).

No physical power supply selection, direct GPIO connection, pin map, wiring, chip ID measurement or live reading is authorized/observed from screenshots alone. The owner provides real front/back board photos and performs any subsequently approved wiring with power disconnected. Extra measurements must not silently change the mandatory DHT22/BME280 baseline or school MQTT topic set.

### Implemented mock sensor and LED component

Accepted commit `bca4436df5da70482bc35b44599c1dbbf0ad16cb`. `src/smart_classroom/sensors/mock.py` exports `MockSensor`, `FixtureRead`, `make_mock_sensors` and `MockLed` via the package facade. Each sensor advances its own deterministic fixture script, returning a copied normalized acquisition with a newly captured UTC epoch millisecond timestamp. One sensor's read never advances the other's state.

Example **simulated** DHT22 sample:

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

All expected metrics appear in registry order. Valid values must be finite and within sensor numeric sanity guards; null `invalid` or `unavailable` metrics remain explicit. A normalized attempt is `ok`, `partial` or `error` depending on how many metrics are valid. A simulated corrupt DHT frame can invalidate both readings; dependent failed BME280 values can be explicitly invalidated. Errors never recycle a previous successful value or substitute the other sensor's reading. The injected clock makes time tests reproducible; an invalid clock/configuration is rejected without pretending it measured data.

`MockLed.write()` takes an existing decision ID and green/yellow/red desired level. Its returned status is `simulated`, injected `error` or disabled `not_attempted`, with the command's own completion time where applicable; bounded in-memory history is diagnostic only. It never energizes GPIO or verifies physical illumination. Real wiring and timed drivers are future work.

## 3. Local collector, data storage and analytics (Shigure)

Requirements: SC-001/004/005/006/007/009, ENG-002. Source: [actual backend component](components/backend.md), accepted commit `5dbbe972d8361e0f6eb69bbf032dca7e7bfb9462`.

| Implemented source under `src/smart_classroom/` | Responsibility |
|---|---|
| `__main__.py`, `settings.py` | `python -m smart_classroom` entrypoint and validated environment/default/persistent threshold configuration. One Uvicorn worker, reload and proxy header trust disabled. |
| `app.py` | FastAPI `create_app`/lifespan, state-directory lease, routes, controlled read/write authorization and local static frontend. Live mode rejected before real adapters/transport are enabled. |
| `models.py`, `collector.py` | Schema/units/numeric validation; independent worker-thread adapter attempts; persisted sample events; scheduled rounds and local status. |
| `storage.py` | SQLite WAL, atomic sample/settings transactions, mode separation, indexed latest/history queries and exact bounded statistics. |
| `ventilation.py` | Eligibility/freshness, configurable thresholds and hysteresis, disagreement/fault quality and shared decision object. |

Runtime uses Python 3.12–3.13, FastAPI, Uvicorn and standard-library SQLite/threading/time functionality; uv resolves the locked environment. The collector acquires an OS advisory lock in the state directory; a second instance using the same state is refused. It performs an initial mock collection and runs independent scheduled adapter reads on a monotonic cadence (default 60 seconds). A wall clock timestamps each capture; a failed/invalid/malformed attempt is not silently made current. Each accepted sample is assigned a unique ID, atomically saved with its expected metric rows, then exposed to local decision/status and nonblocking integration consumers using `sensor.sample.v1` with `mode=mock`. Freshness is separately computed (default 180 seconds) from capture time and current validity. Repeated status reads do not trigger sensors or external network requests.

### Database and useful long-term history

State contains `measurements.sqlite3`, optional WAL/SHM sidecars while open, and collector lock. The tables store unique sample attempts, metric rows (including null invalid/unavailable readings) and persisted configuration revision. WAL and atomic transactions preserve coherent attempts. One writer and a separate read-only history snapshot avoid chart queries blocking the sensor writer unnecessarily. Failed readings and time gaps stay visible; mock/live provenance is explicit.

At minute cadence, a continuous year estimates roughly 1.05 million attempt rows and 2.63 million metric rows. This is a **row-count estimate**, not measured disk use. The project retains raw rows and does not auto-delete. A sparse long-range fixture was tested; continuous Pi storage growth, capacity planning, retention decision and safe backup/recovery still need actual evidence. Never backup solely the main live DB file without considering its WAL; use the supported consistent backup/controlled-stop procedure.

The history API accepts a metric, sensor selection and UTC half-open interval and returns aligned time buckets with independent series. A maximum 366-day query range and ≤1000 buckets per sensor (automatic width aims ≤500 and no shorter than sampling interval) keep browser requests bounded. Each bucket and total-period summary includes min/max/mean/count over **valid raw values**; an empty bucket has count 0, null numeric stats. For 21.5 and 22.5 plus one missing reading the mean is 22.0 °C from two valid values, not from dividing by all three. Whole-period mean is total valid sum / count rather than unweighted bucket means. The UI displays gaps; it never invents measured continuity.

## 4. Ventilation policy and command feedback (Shigure, Hotaru, Kohaku)

The school requires adjustable automatic guidance shared by a traffic-light LED and a dashboard. **Temperature/humidity are not a CO₂ measurement, occupancy inference or air-safety certification.** The actual implemented mock backend:

1. Selects latest valid and fresh temperature/humidity for each distinct sensor; a recent error cannot be hidden behind older successful data.
2. For each of the two metrics, compares the maximum eligible source magnitude with configurable yellow/red thresholds. Threshold crossing upward is immediate. Hysteresis holds a previous higher level until the value falls below its threshold minus the configured margin, avoiding rapid flicker. Proposed initial comfort/demo thresholds are actual defaults in `settings.py`: 24/28 °C and 60/70% RH with margins 0.5 °C and 3 percentage points.
3. Chooses the worst eligible level. Missing, stale, failed or excessive-disagreement inputs impose at least yellow caution, never falsely healthy green, while a valid red is not masked. With no valid inputs it reports a yellow desired level plus explicit stale/unavailable quality and reason. Pressure is not a ventilation input.
4. Emits one `decision_id`, desired level green/yellow/red, structured reasons, quality and computed time. The backend dispatches the same decision to the simulated LED sink and exposes it through REST. API and LED have separate status/associated decision IDs; an older command is labeled pending/out-of-date. A simulated command is not an actual light; even a future successful real GPIO call must be separately matched with owner observation of the physical LED.

Configuration updates are validated atomically with an optimistic revision. After approved settings are persisted the service recalculates the recommendation, rather than a browser inventing changes. Unit/API tests exercised mock policy, freshness/faults and revision/write behavior; actual physical LED/dashboard parity remains pending.

## 5. REST and classroom dashboard (Shigure, Kohaku)

Requirements: SC-003/005/006/007/008/009, ENG-002. Source: [dashboard implementation](components/dashboard.md), accepted commit `2bdf27b5a735f001bc5b9962d8fbfdcc88e964fb`.

FastAPI serves `web/index.html` at `/` and local CSS, JS and SVG under `/assets/`, not the test files, source tree, configuration or database. No npm build or external CDN asset is required at runtime. Browser JS uses DOM, Fetch and standard SVG to display actual API responses, not a hardcoded healthy dataset. Main sections are Overview, History and Settings. On small screens the CSS is designed to reflow, but actual mobile/full responsive rendering still needs independent testing.

| Route | Real implemented purpose |
|---|---|
| `GET /api/v1/status` | Coherent local snapshot: mode, server time, independent samples and per-sensor health/freshness, decision, associated LED command, storage/collector, weather and MQTT state. |
| `GET /api/v1/history` | Required metric and `from_ms`, `to_ms`, optional sensor selection and bucket width/auto. Valid mode-specific aligned buckets, chart statistics and explicit missing intervals. |
| `GET /api/v1/settings` | Reads authoritative persisted revision, thresholds, read-only sampling and permitted write state. |
| `PATCH /api/v1/settings` | Applies validated partial thresholds with matching revision only when local administration is authorized; returns authoritative new settings. No mutation on invalid data/permission/conflict. |

The browser normally refreshes status every 8 seconds while visible and history independently every 60 seconds for the rolling view. This refresh is not sensor acquisition. It uses text and markers for provenance/quality, shows actual sensor names and units, chart bucket gaps, exact server statistics and weather/source/health distinctions. A failed connection leaves the previous snapshot explicitly aged/not current; no readable status means waiting/error, not fabricated green.

**Authorization is tighter than early design:** settings writes are denied by default. Even if a token is configured, only the actual loopback request peer can mutate, and must supply the valid token; forwarded headers are not trusted. Wrong/missing permitted credential, unauthorized peer/no write path, conflicting revision or invalid input yields the documented 401/403/409/422 responses, without leaking a credential. The browser does not persist secrets and must never send an admin bearer token over shared plaintext LAN HTTP. A future remote administration route requires reviewed secure access. One actual Windows/Chrome desktop local-network path was observed against the Pi mock; the device address is omitted. Mobile access and broader approved classroom network/QR options are still to be verified.

Node fixture/DOM-stub logic and local HTTP/entrypoint checks passed. Two independent cloud browser attempts remained blocked before viewport assertions. Later Kiwi observed real Windows Chrome rendering the Overview (mock label, both sensor cards, simulated chart and diagnostics), History (four samples per sensor and statistics), and Settings (editing disabled) from the actual Pi. This is bounded desktop rendering evidence, not the missed full browser/mobile/keyboard/accessibility/interaction suite. Do not infer broader acceptance from HTTP 200 or the desktop check.

## 6. Weather and MQTT implementation (Kazane)

Requirements: SC-008/009, ENG-002. Source: [integration component](components/integrations.md), accepted commit `082daa5ba1836a351347554ed285fb61356b2475`. Implemented in `src/smart_classroom/integrations/{weather,mqtt,runtime}.py`.

The real app lifespan currently calls `make_integrations(mode, state_dir)` with no approved location or real transport. It reports weather unconfigured and MQTT disabled; merely importing the component has no network side effect. Controlled fixtures can inject a provider and isolated MQTT client to run their worker/state machine tests. A collector offers a persisted sample event through a nonblocking interface. Integration status getters are cached snapshots; external workers do not hold the local sampler/decision hostage.

### Outdoor weather

Open-Meteo provides modeled current conditions for a configured location, unlike the physical indoor channels. The typed `WeatherConfig`, `build_open_meteo_url`, parser and `WeatherCache` implement selected forecast quantities in known units (temperature/RH/apparent temperature/weather code/recent precipitation/wind speed), validated provider time and successful retrieval timestamp. A cache stores a coherent last-good snapshot, including location/mode provenance, and can persist it atomically. Partial responses preserve missing fields as null; malformed or failed refreshes retain the prior data with explicit error/freshness. Healthy interval defaults 15 minutes; age limit 30 minutes; retries back off. The UI separately identifies source and model/fetch age; old weather is not passed off as current. An explicit real HTTPS adapter exists for future reviewed wiring, but the normal mock runtime does not select it and actual weather/location retrieval is unverified. Reference: [Open-Meteo documentation](https://open-meteo.com/en/docs).

### Raw MQTT

MQTT is a publish/subscribe protocol; the Pi publishes topic/value messages to a broker for subscribers. The school expects raw numeric payloads, not JSON or chart averages. `map_sample()` maps only eligible live, known, finite valid source metrics of correct units. The owner's confirmed group ID is **`04` as a string** (leading zero preserved), reflected in the revision-1 fixture/documentation change `cc4e97f1422987a7eab3ccc3a1224e8a07547b56`. The runtime default still leaves group unset and publication disabled. This is a configuration input, not a publication or teacher namespace confirmation.

| Sensor and metric | Topic suffix under `<confirmed-prefix>/04/` | Illustrative source payload |
|---|---|---|
| DHT22 temperature | `dht22/temperatur` | `22.3` |
| DHT22 humidity | `dht22/luftfeuchte` | `51.0` |
| BME280 temperature | `bme280/temperatur` | `22.6` |
| BME280 humidity | `bme280/luftfeuchte` | `50.5` |
| BME280 pressure | `bme280/luftdruck` | `1007.4` |

The illustrative numbers above are arbitrary examples, not measured values or copied assignment examples. The brief has inconsistent namespace/spelling instructions; do not guess actual broker or publication configuration. Group `04` does not resolve them. A teacher-approved configuration, live hardware path/live event and explicit transport are gates for actual publication. Current default config has no approved school transport and remains disabled.

`MQTTPublisher` owns its bounded ephemeral queue, worker steps, fresh-event checks and connection/ACK state; offer/enqueue is nonblocking. Dropped/expired/unacknowledged values are counted. After disconnect the worker discards old queued data and client generation, resumes with new fresh live samples and never replays old data as current. Proposed QoS 1 acknowledgement is broker delivery evidence only, not a subscriber guarantee or exactly-once claim. A Paho transport helper exists for reviewed future integration; fixture tests use controlled fake transport/stub behavior, not a real broker. Outdoor location and school network remain pending. Reference: [Paho client documentation](https://eclipse.dev/paho/files/paho.mqtt.python/html/client.html).

## 7. Run configuration, installation and SSH (Ritsu, Kiwi)

Sources: [README quick start](../README.md), [deployment component](components/deployment.md), [deployment scaffold](../deploy/README.md), [Pi mock evidence](evidence/2026-12-25-pi-mock-install.md).

The existing ARM64 Pi passed the reviewed source clone, install dry-run/actual install and read-only foreground LAN start. Main installation commands for the approved public checkout:

```sh
git clone https://github.com/YumiRDF/Classpi.git
cd Classpi
bash scripts/install-pi.sh
bash scripts/start-pi.sh --lan
```

This prepares a scoped project environment, not an OS image or systemd installation. The existing OS remained unchanged; actual independent fresh partner Lite setup is still pending.

The runnable Python CLI is `uv run --no-sync python -m smart_classroom` after `uv sync --locked` in a reviewed checkout with supported Python/uv installed. Standard local mock variables read by `AppConfig.from_env()`:

| Configuration | Behavior/default |
|---|---|
| `SMART_CLASSROOM_MODE` | `mock`; live explicitly rejects startup until approved implementation. |
| `SMART_CLASSROOM_STATE_DIR` | `.smart-classroom-state` default; use separate temporary state for tests and persistent protected state for later service. |
| `SMART_CLASSROOM_HOST`, `SMART_CLASSROOM_PORT` | `127.0.0.1`, `8080`; no public binding. |
| `SMART_CLASSROOM_SAMPLE_INTERVAL_S`, `SMART_CLASSROOM_STALE_AFTER_S` | 60 seconds, 180 seconds by default (three capture intervals); shorter test intervals are mock-only. |
| `SMART_CLASSROOM_WEB_DIR` | Checked-out `web/` directory, unless reviewed override. |
| `SMART_CLASSROOM_ADMIN_TOKEN` | Unset by default (writes disabled); private configuration for approved loopback operator only. |

No invented weather/broker environment variables are active in the actual mock app. Their typed settings and transport wiring require reviewed integration later.

`pyproject.toml` limits Python to ≥3.12,<3.14; `uv.lock` pins resolved dependencies. The provisional systemd unit starts a single release's prepared Python environment on the Pi with a dedicated unprivileged service user, persistent state directory and loopback defaults. Its device isolation deliberately prevents physical access in mock mode. The systemd service files are not installed; the observed actual Pi run is a user-started foreground mock. The design separates versioned code/environment from writable database/cache and private runtime config, so upgrades do not overwrite state. Do not run unauthorized services or widen origin/network permissions to make a demonstration work.

SSH provides authorized command-line maintenance on the local network. The actual platform inspection succeeded and the foreground mock process was stopped/restarted on the Pi; an installed systemd service lifecycle, reviewed update/rollback and headless/reboot remain untested. After approved installation, `systemctl status smart-classroom --no-pager` and `journalctl -u smart-classroom --no-pager` can observe the unit; reviewed start/stop/restart/enable/reboot actions require operation authorization and recovery plan. Prepare a separate verified candidate and SQLite-aware backup before update; retain previous compatible release and use the controlled rollback procedure. No raw-copy-only live WAL database backups or destructive overwrite.

## 8. Observed verification checkpoint — what has and has not passed

Component commits reviewed and accepted into the mock prototype:

| Component | Exact accepted local commit | Observed component checks |
|---|---|---|
| Hotaru sensors/traffic light mock | `bca4436df5da70482bc35b44599c1dbbf0ad16cb` | 20 unit/pytest tests, 24 subtests; targeted lint/format and mock example. [Evidence](evidence/2026-12-25-mock-sensors.md). |
| Kazane integration module | `082daa5ba1836a351347554ed285fb61356b2475` | 28 targeted pytest, fixture-only weather/cache/MQTT/isolated runtime and targeted lint/format; no external provider/broker. |
| Shigure backend | `5dbbe972d8361e0f6eb69bbf032dca7e7bfb9462` | 25 targeted pytest, mock event/storage/history/ventilation/API/settings, local process/restart and targeted lint/format. |
| Kohaku web UI | `2bdf27b5a735f001bc5b9962d8fbfdcc88e964fb` | 6 JS logic tests with DOM stubs, static and mock entrypoint/HTTP checks. No browser viewport pass. |
| Verified platform and catalog identity documentation | `52b9febafdb3ef63961c1f8764ad81e79c8556cd` | Read-only real OS/platform observation and traffic-light ASIN lookup; no wiring/electrical tests. |

Ritsu recorded independent integrated validation at local candidate `37524668aafd6c8664e55bf0a4e99eacdb7491f4` (application/dependency/test/web/deploy inputs confirmed matching; roster/other later documentation changes require affected checks again). See the [committed candidate verification record](components/deployment.md).

- **Cloud Linux x86_64, Python 3.12.16 and 3.13.5:** 73 locked Python tests plus 24 subtests passed **on each** interpreter; one TestClient/httpx deprecation warning, not a failed test. uv lock check passed. Six Node logic tests passed. HTTP in-process entrypoint/static assets and independent sensor IDs/matching simulated LED, 500 bounded history buckets, default read-only behavior passed. Global lint and format passed at the recorded check before subsequent roster-tail changes.
- **Actual local CLI mock-process smoke, both interpreters:** isolated temporary state and loopback, three sequential processes; root/API, independent samples and simulated decision, bounded history/invalid sensor-metric request, read-only default, test-only authorized loopback settings revision update and conflict handling; previous history retained and settings persisted after restart. Graceful-shutdown logs were observed. This is not a Pi boot/reboot or real measurements.
- **Independent cloud browser gate BLOCKED:** independent QA worker Chihaya reproduced six logic tests and HTTP evidence, but Chromium executable unavailable and managed browser couldn't reach temporary loopback origin. No rendered viewport assertions. The approved bounded Playwright 1.62.0 pinned Chromium headless-shell download to temporary private storage was denied HTTP 403, stopped without executable installation or alternate source. No rendered assertion, visual/mobile/keyboard or accessibility pass in those cloud attempts.
- **Later actual Pi and desktop check:** Kiwi observed the public clone at `addfe05b8054071399bdb188b19f40a9a333e1b2`, installer/start dry-runs and actual installed/start operations on Debian 13.8 Trixie ARM64/Python 3.13.5; pinned uv archive checksum and 19 production dependencies; no OS upgrade. One Windows client had HTTP 200 and mock API status; actual Chrome rendered Overview, four history samples per sensor with stats and disabled threshold edits. Stop/restart retained prior simulated history and advanced counts 1/1 to 2/2. [Full sanitized evidence](evidence/2026-12-25-pi-mock-install.md).
- **Remaining actual gates:** real drivers, actual hardware acquisition, safe wiring/physical LED observation, headless systemd deployment/reboot/service operations, independent fresh partner Lite install, mobile/full browser/classroom LAN, real weather/MQTT, long-duration disk sizing/backup/restore, hosted CI and final release/submission.

These are precisely bounded test observations. They support parts of the school requirements but do not close any final physical, classroom, public-release or marketplace gate. Later source/config changes require affected checks against the exact revised candidate. Refer to the [requirements matrix](requirements-matrix.md), [handover](handover.md) and [QA acceptance plan](test-plan.md) before declaring readiness.

## 9. Team work and student demonstration

The agent engineering workflow is separate from the product. The owner initially directed six specialist departments under Kiwi, versioned instructions and reviewed handovers with bounded subteams. Baseline 1.11.0 adds actual mechanical and 3D design head Takumi, giving 11 registered members: Kiwi, seven leads and three existing assistants (Chihaya, Fuyune and Suzune). Takumi’s three planned future seats are unfilled. Registration is not a simultaneous activity count. CAD from privately supplied component photos is provisional, with measurements/fit, thermal and physical safety gates pending. Private development HQ artwork remains separate from the classroom product. The owner requested separate twice-hourly lead reviews and all-hands, with real participation only, and [owner-approved checkpoints distinct from reviewed candidates](release-checkpoints.md). The public reviewed worker structure is represented by [GitHub-friendly hierarchy](../agents/README.md), [manifest](../agents/manifest.json) and [versioning procedure](worker-versioning.md); real reported activity remains private. The HQ is a project coordination aid, not a classroom data source or Pi dependency. [Public AI-use summary](ai-use-summary.md) explains the student and AI roles without exposing conversation records or private links; detailed project logs go only through the teacher-approved private route.

At the marketplace both students should be able to explain: what each sensor measures; why their raw values/time/units remain independent; how local SQLite history and valid-value means/charts work; how a threshold changes the shared recommendation and command; why software write success is not a physical observation; how modeled weather differs from indoor measurements; why MQTT uses one raw numeric value per topic; how the service can run headlessly and what happens during outages. Label any mock demonstration honestly if real tests are unavailable. The final reproducible installation and actual test evidence must be updated after the gated physical deployment.

## 10. Component reference index and remaining inputs

- [Sensors and traffic-light adapter](components/sensors.md), [identified catalog entry/safety boundary](hardware/traffic-light.md): exact module/board photos, safe owner wiring and physical readings/colors pending.
- [Backend](components/backend.md): actual mock software target verified; real driver integration, long-term sizing/backup and full system verification pending.
- [Dashboard](components/dashboard.md): actual desktop Chrome LAN check observed; mobile/full browser, classroom access and styling/language review pending.
- [Integrations](components/integrations.md): school/location/prefix/broker and authorized live external verification pending; group 04 confirmed.
- [Deployment/QA](components/deployment.md), [setup procedure](../deploy/README.md): existing actual ARM64 mock installation verified; separate fresh partner Lite, systemd service/SSH lifecycle, headless reboot and rollback pending.
- [Requirements](requirements-matrix.md), [AI-use public summary](ai-use-summary.md): final release and teacher submission cutoff/route/rubric, documentation and two-student demo rehearsal pending.

The installed existing-Pi mock software and desktop demonstration are important verified milestones. It is **not** the final classroom product or a claim that the assignment is complete.
