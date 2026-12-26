# ClassPi component — classroom dashboard and UX

**Implementation handoff UI-IMPL-01 · mock MVP v0.1 · Kohaku · 25 December 2026 · Team baseline v1.7**

**Product design refinement UI-POLISH-01 · Kohaku · 26 December 2026 · candidate, pending Kiwi review.** The current source refines the classroom product presentation without changing the backend contract. See [Product polish review](dashboard-product-polish.md) for updated evidence, local fonts and bilingual behavior; the original Dec 25 evidence table below is historical.

## Purpose and requirements

The ClassPi browser dashboard makes the Raspberry Pi classroom monitor usable from a phone or desktop. The operator sees two independent indoor sensors, a single ventilation recommendation, LED command feedback, recorded history/statistics, weather and system diagnostics; an authorized local administrator can adjust ventilation thresholds. This is the classroom product, **not** the separate AI-team mission control.

Accountable UI requirements: SC-003 (responsive LAN access), SC-005 (history diagrams). Supports SC-001 (independent sensor values), SC-002/004 (headless/history), SC-006 (statistics), SC-007 (thresholds and LED guidance), SC-008 (weather), SC-009 (MQTT health), SC-017 (demonstration), ENG-001/002 (truthful safety/resilience evidence). The earlier proposal [UX design v1.0](../ux-spec.md) and accepted [REST contract](../api-contract.md) / [integration contract](../integration-contract.md) define the design. This implementation follows the final three-level backend decision with yellow fault caution instead of the earlier provisional fourth/unavailable level. ClassPi follows the existing repository title without unconfirmed school branding or location. The current candidate offers English/German interface labels, a warm light instrument palette and a restrained dark ventilation-guidance panel.

**Current state:** the backend mock MVP returns explicitly simulated readings and LED commands. This frontend does not contain a hardcoded successful sample dataset or retrieve real weather itself. Without successful API responses it presents waiting/unknown/error states. No physical or live classroom status is verified.

## Architecture, entrypoints and dependencies

```text
Pi FastAPI /                -> web/index.html
           /assets/*        -> web/assets/ (CSS, JavaScript and SVG)
           /api/v1/status   <- polling overview, device/integration states
           /api/v1/history  <- selected metric/sensors/interval, bounded buckets
           /api/v1/settings <- read current revision / authorized loopback PATCH

Browser: state + rendering -> accessible HTML sections and local SVG chart
```

| File | Role / entrypoint |
|---|---|
| `web/index.html` | Semantic header, persistent provenance/connection state, Overview, History, Settings sections; form labels, status regions and navigation. |
| `web/assets/dashboard.css` | Responsive desktop/mobile grid, light environmental-instrument palette, semantic traffic-light/health colors with text, focus states, reduced motion and local OFL IBM Plex Sans/Space Grotesk with system fallbacks. |
| `web/assets/dashboard.js` | Plain browser JavaScript: `boot()`, `showView()`, `request()`, `refreshStatus()`, independent renderer functions, `refreshHistory()`/`drawChart()`, `loadSettings()`/`saveSettings()`, validation and lifecycle. No bundler or external package required at runtime. |
| `web/assets/locale.js` | Local EN/DE dictionary, localized labels, number/time conventions, persisted language choice and accessibility metadata. |
| `web/assets/fonts/` | Unmodified local OFL font files and their license texts. |
| `web/assets/favicon.svg` | Original geometric room-monitor mark; no third-party graphics. |
| `web/tests/logic-test.cjs` | Node built-in test runner and minimal DOM stubs executing the real JS functions against exact contract examples. |
| `web/tests/entrypoint-smoke.py` | Actual FastAPI mock application smoke via in-process TestClient and temporary state directory; no browser, network or physical devices. |
| `web/tests/browser-smoke.py` | Optional Playwright Chromium fixture smoke, deterministic request interception of actual local frontend assets and synthetic REST data. Needs installed Playwright and browser executable. |

Shigure's app serves only `web/index.html` at / and `web/assets/` under /assets; API routes are separate and `web/tests/` is not served. The browser has no Python, GPIO, MQTT, sensor, cloud provider or backend process execution capability. It uses standard DOM, Fetch, URLSearchParams, SVG and ResizeObserver when available (window resize fallback). There are no CDN scripts/styles/fonts/images, trackers, service worker, server-side UI dependencies or npm build/install. Browser localStorage stores only the language preference (`classpi.ui-language`), with fallback if storage is blocked; no measurements, credentials, drafts or personal details are persisted there. The Open-Meteo attribution link is a user-clicked link, not an external fetch dependency.

## Actual data contracts

The frontend consumes and validates the accepted API shape; unknown additive response fields are ignored. It does not redefine hardware or backend enums.

| API | UI input/output contract |
|---|---|
| GET /api/v1/status | `mode=mock\|live`, `server_time_ms`, `settings_revision`, latest separate `sensors[]`; each metric has ID/value/unit/quality and its attempt's `captured_at_ms`. `health.sensors` tracks freshness and last attempt/valid times; `health.collector` and `health.storage` are separate. One `ventilation` decision with ID, desired level green/yellow/red, quality/reasons and computed time; `led` reports its associated decision ID, write status and completion time, not measured light. `weather`, `health.mqtt` use the integration contract, including timestamps and nulls. |
| GET /api/v1/history | Metric temperature_c/humidity_pct/pressure_hpa, independent supported sensor IDs, UTC `from_ms`, `to_ms` half-open range, `bucket_ms=auto`. Returns selected mode, metric/unit, aligned bounded buckets per series (start, end, count, min, max, mean; null stats for empty) and exact whole-period per-series summary. The chart accepts at most 1000 buckets per series and validates boundaries, counts and missing-data semantics; it rejects mismatched history provenance rather than blend histories. |
| GET /api/v1/settings | Authoritative revision, `writes_enabled`, ventilation threshold values and read-only sampling interval/stale-after seconds. Visitor writes are disabled unless the server authorizes them; browser additionally checks a loopback origin. |
| PATCH /api/v1/settings | Only current revision + changed ventilation fields. JSON, ephemeral approved admin bearer credential, same-origin loopback only. Confirm authoritative new revision/config before changing displayed settings; 401, 403, 409, 422 and transport failures retain drafts and label the situation. |

Indoor canonical measurements: DHT22 temperature (°C), RH (%); BME280 temperature (°C), RH (%), absolute pressure (hPa). Display labels explicitly identify sensor, unit and raw value (tooltip; displayed numbers can round for readability). All source JSON timestamps are UTC epoch milliseconds, formatted locally with date/time and time-zone name in the page; browser last-response time is separate from sensor capture. `null`, nonfinite, wrong-unit, invalid or unavailable readings are not zero.

Example **read-only** requests while running the reviewed local mock app (address/port must be the actual configured service; examples are localhost dev, not school LAN):

```sh
curl -fsS http://127.0.0.1:8080/api/v1/status
curl -fsS http://127.0.0.1:8080/api/v1/settings
# Choose the FROM/TO UTC milliseconds from the actual service's current time.
curl -fsS "http://127.0.0.1:8080/api/v1/history?metric=temperature_c&sensor_ids=dht22,bme280&from_ms=FROM&to_ms=TO&bucket_ms=auto"
```

An authorized settings update sends an object such as `{"revision":0,"ventilation":{"temperature_yellow_c":25}}` only if that revision and schema are actually current, and with an approved credential in the Authorization header. This is a schema example, not a recommended classroom threshold or claim it was applied.

## Step-by-step behavior and trade-offs

### Status and overview
1. The browser starts without invented values, requests `/status` and `/settings`, displays persistent UNKNOWN until server mode is known, then uses a prominent **MOCK · SIMULATED** or confirmed **LIVE MODE** indicator on every view. Mock mode explicitly says readings, history, weather fixtures and successful LED commands are simulated. Every history chart also labels its own provenance.
2. While visible, status requests repeat after ~8 s, with a 12 s request deadline and no overlapping status fetches. Browser focus/connection events prompt a check, never prove LAN reachability. Status network failure retains the last successful snapshot as last known, shows the last-received timestamp and retry. A status older than 3 polling intervals is not current and is refreshed when the tab becomes visible. The server still owns capture cadence; browser polling never requests a sensor read.
3. `renderSensors()` looks up each mandatory metric and unit independently. `measurementState()` requires a finite valid latest measurement, confirmed mode/current connection and consistent server/sample times, per-sensor last-valid timestamp/freshness, and known freshness limit where available. Prior historically fresh health cannot substitute for a newer failed attempt. Cards identify missing/partial/stale values and actual attempt/last-valid times separately.
4. `renderVentilation()` never reproduces threshold logic. It reads the shared backend decision; a valid yellow fallback with degraded/stale/unavailable quality stays yellow with explicit reasons. Green is shown as **Within configured thresholds**, not air safety/CO₂ measurement. A lost connection de-emphasizes the old recommendation and desired traffic-light graphic, rather than a false current green. A contradictory green/non-fresh response is unavailable rather than trusted.
5. The traffic-light drawing depicts the desired recommendation, not physical hardware. `renderLed()` separates pending/older decision ID, completed command, failure, simulated/no GPIO, and no attempt; status `ok` in live mode only means write completed. Both decision time/ID and command time/ID are available as display/text/title. **Physical illumination not independently verified** stays visible; no UI claim replaces the owner's observed physical color.
6. Weather card displays modeled outside conditions, model valid time vs cache retrieval time, source attribution and independent disabled/unconfigured/unavailable/stale/fresh/error/partial states. Null individual metrics remain unavailable, recent precipitation is mm for provider interval, unknown WMO codes remain unknown. No browser fetches Open-Meteo directly. MQTT health indicates transport, last publish attempt, last broker ACK and skipped count separately. A connected broker or ACK does not prove teacher receipt. Sensor, collector, storage, MQTT, weather and browser reachability remain separate.

### History and statistics
1. History filter changes choose temperature, RH or pressure, a supported period (1h/24h/7d/30d) and at least one sensor; pressure exposes BME280 only. When switching back to temperature/RH, both sensors are selected by default. The query uses server time when available, aligns to an exact requested interval, asks the backend for auto buckets and keeps query requests independent of status polling.
2. `refreshHistory()` aborts outdated requests and rejects stale generation replies, mismatched selected metric/sensor IDs/mode/interval, unbounded bucket shape or invalid aggregate/null-count semantics. Mode changes clear retained history. While a rolling chart is visible, refresh is scheduled at ~60 s; no client history polling while settings view is open or tab hidden. Clearly show loading, no valid samples, error or a retained last-successful interval.
3. SVG axes are generated locally from view width/time bounds and actual min/max values; y range pads observed data, labels keep correct metric unit. Each series draws a solid/dashed path and distinct markers. A missing bucket ends a path and next valid one begins a new path; no line spans a gap. Individual/small-series markers and optional min/max whiskers are local graphics. Series summary uses **the server's exact selected-period statistics**, not a mean of bucket averages; displayed precision does not alter readings. Empty samples show count 0, unavailable numeric fields.
4. Pointer/touch and keyboard Left/Right/Home/End choose a bucket and show its time interval, mean/min/max/count and sensor names in text below the plot. SVG scales with the container; summaries remain accessible without interpreting color alone. No chart library or external CDN is needed. Overview uses the same data/selection as detailed history; retained historical snapshots never imply current device health.

### Settings and authorization
1. GET loads authoritative revision and all supported threshold fields, read-only sampling. The default mock server has writes disabled. `settingsCanEdit()` requires server `writes_enabled=true`, explicit loopback hostname (localhost/127.0.0.1/::1), current status and known mode, and no settings fetch error. LAN visitors never receive a token prompt, even if an inconsistent response claims writes enabled. The backend additionally checks actual request peer and configured credential. Shared LAN HTTP must not carry admin secrets; a secure broader path needs later review.
2. An authorized operator explicitly selects Edit; the form starts with saved values and validates finite values, threshold ordering and hysteresis/disagreement ranges locally for usability. Backend validation remains authoritative. Save sends only changed known ventilation values and current revision; a token is taken from the password input at submission, cleared immediately and not persisted in URL, browser storage, assets, logs or application state. No duplicate in-flight PATCH.
3. Success requires a validated authoritative response with larger revision. Display the returned settings, acknowledge the revision, and refresh status so the next reported backend decision/LED command is shown rather than locally predicted. A validation/auth/network failure or revision conflict retains the draft and explains next actions (server field errors aligned to controls); conflict requires explicit discard and reload rather than silent overwrite. Credentials are cleared after request and when access is unavailable. Cancel discards local draft without writing.
4. No configuration secrets, host details, group guesses or private credentials are shown. Rendering uses textContent/DOM nodes for API strings rather than HTML injection. Backend controls authorization; same-origin requests and no public exposure are deployment gates.

## How to run and independently verify

From the reviewed repository root after locked backend dependency installation:

```sh
# Exact actual mock entrypoint; set a unique temporary state directory first.
export SMART_CLASSROOM_MODE=mock
export SMART_CLASSROOM_STATE_DIR="$(mktemp -d)"
export SMART_CLASSROOM_HOST=127.0.0.1
export SMART_CLASSROOM_PORT=8080
uv run --no-sync python -m smart_classroom
# Open http://127.0.0.1:8080/ in a local browser. Stop the dev service normally.
```

The example binds only to localhost. Use an unused port and fresh private temp state; do not overwrite an active service or actual measurement database. For actual school LAN, follow Ritsu/Kiwi's reviewed deployment procedure; no port forwarding/public access. Live mode remains unapproved/unavailable in the current backend.

Reproducible checks (the Node check needs Node; browser fixture test uses Python Playwright and an installed Chromium, not a project runtime dependency):

```sh
node --check web/assets/dashboard.js
node --test web/tests/logic-test.cjs
uv run --no-sync python web/tests/entrypoint-smoke.py
uv run --no-sync ruff check web/tests
uv run --no-sync ruff format --check web/tests
# Optional real browser fixture test after verifying browser available:
python web/tests/browser-smoke.py
# Or specify a known installed Chromium executable and optional evidence folder:
python web/tests/browser-smoke.py --browser-executable /path/to/chromium --screenshots /path/to/private-test-artifacts
```

Actual evidence observed by Kohaku on 25 Dec 2026, cloud workspace, Node v24.24.0 and project Python 3.12:

| Check | Observed result | Evidence limit |
|---|---|---|
| Node syntax check + `node --test web/tests/logic-test.cjs` | **6 passed, 0 failed** | Real frontend functions executed in Node with DOM stubs and exact contract JSON fixtures: response mode/summary/gaps validation, latest failure vs historical freshness, yellow fallback/invalid green, simulated and mismatched LED, weather/MQTT state, loopback settings/validation and disjoint SVG paths. Not a real rendered browser test. |
| `uv run --no-sync python web/tests/entrypoint-smoke.py` (equivalent shared `.venv/bin/python` command observed) | **Passed** | Actual FastAPI mock factory with temporary DB via in-process TestClient, / and local CSS/JS 200, test script not served, independent sensor IDs, simulated LED, weather unconfigured/MQTT disabled, 500 aligned history buckets, default settings mutation returns 403. No actual network socket/device or browser. TestClient emitted an httpx deprecation warning but passed. |
| Static HTML reference check | **Passed** | 94 unique IDs, all label targets/static JS references and 3 local resources present. Not a visual/accessibility pass. |
| Targeted Ruff lint/format (web/tests) | **Passed** | Both Python smoke scripts linted/formatted; no implementation claim for unrun browser assertions. |
| Optional `python web/tests/browser-smoke.py` | **Blocked at browser startup; no assertions executed** | Playwright installed in the cloud executor, but the Playwright-managed Chromium executable is missing and system Chromium wrapper target is absent. No new browser was downloaded or installed; no screenshots, actual browser layout, input behavior or keyboard tests are claimed. Ritsu's independent browser reviewer is to run against the reviewed artifact in a browser-equipped environment. |

Proposed browser smoke includes desktop/mobile widths 1280/360/320px, chart gap/keyboard/pressure filters and server stats, simulated mode, loss/recovery, failed latest sensor, LED decision mismatch, authorization/validation/revision paths, credential clearing/no durable storage, loopback vs LAN visitor and no unexpected network requests. Those are **test cases written, not pass results**, until an actual browser run is observed. Actual phone/PC on approved LAN, real readings, UI-to-physical LED parity, external weather/school MQTT, headless install/reboot and physical acceptance remain pending. QA should independently check contrast, keyboard focus, readable layout and chart hover/touch on real browsers. Current component evidence supports UI-01/02/03, API-01, LED-01 and simulated entrypoint work only in the explicitly stated scopes; LAN-01/OFF-02 and physical/actual gates are unverified.

## Extension, configuration and limitations

- Add/translate copy in index.html, renderer label maps and the reviewed local locale.js dictionary; colors, breakpoint grids and type scale in dashboard.css. Keep canonical metric IDs/units and stored telemetry unchanged in both locales. Current identity is ClassPi, not a school-specific theme. Optional design personalization, CSV export and additional chart ranges may follow baseline.
- New verified hardware requires coordinated sensor/metric registry addition in backend and frontend METRICS/SENSOR_METRICS/SENSOR_LABEL and tests; never enable unverified features by adding a UI card alone. Decide any extra thresholds through the shared policy contract; the UI has no independent thresholds algorithm.
- Polling constants in dashboard.js are chosen conservatively, separate from configured capture interval and provider refresh; benchmark actual Pi/browser behavior before tightening. Viewer local time formatting is for readability; source epochs unchanged.
- Settings limits match reviewed schema; accepted server permissions and revision handling govern writes. An unreviewed deployment must keep write disabled. No public admin/SSH or network exposure. No credentials in demo evidence.
- Browser tooling is optional for development, absent from runtime dependencies; chart uses standard SVG. Complete actual browser smoke and accessibility checks before claiming responsive UI acceptance. Ritsu owns full CI and device/browser evidence; any harness dependencies must be reviewed/pinned there.
- Shigure serves index/assets and accepted API; Kazane's actual mock endpoint weather/MQTT shape was independently checked with TestClient and remains separate; no direct integrations network activity by UI. Koyori links verified UI evidence to README/requirements/demo. Kiwi approves integration and any deployment/release.

**Handoff UI-IMPL-01** — Kohaku → Kiwi, Shigure, Ritsu, Koyori (Kazane for integration display review). Status: proposed / under review. Artifacts: `web/index.html`, `web/assets/{dashboard.css,dashboard.js,favicon.svg}`, `web/tests/{logic-test.cjs,entrypoint-smoke.py,browser-smoke.py}`, this documentation. Reviewed v1 contracts retained; tightened loopback-only settings rule adopted from Kiwi/Shigure. Use the commands above to reproduce and explicitly accept or return issues against the candidate artifact/commit. The original UI-IMPL-01 handoff had no commit by Kohaku. UI-POLISH-01 is now proposed separately as a reversible local candidate commit, without publication, real Pi change or physical hardware claim.
