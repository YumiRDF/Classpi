# Smart Classroom — test, deployment and release plan

**Plan v0.2 · Ritsu (DevOps & QA) · 25 December 2026 · Team baseline v1.5**

**Status:** proposed design for integration review. No tests have been executed, no Raspberry Pi has been accessed, and no deployment or release has occurred. Proposed paths, service names, test markers and interfaces below become binding only after Kiwi accepts the respective implementation contracts. The canonical requirement mapping in §3.1 follows Koyori's proposed requirements matrix v1.0; acceptance of its design is not verification of any requirement.

## 1. Quality strategy and responsibilities

- Create reproducible, deterministic unit, contract and integration tests before relying on physical wiring. Use injected fake clock, sensor adapters, GPIO sink, temporary independent SQLite database, controlled weather transport and local/fake MQTT broker. Fake data carries explicit simulation mode and cannot appear as real.
- Test live hardware as a separate gate on the actual Pi 4. Owner identifies and wires exact boards while powered off; owner observes physical LEDs. Verify software GPIO writes separately, since a write acknowledgement is not proof of illumination.
- Run the exact candidate commit throughout the acceptance sequence. Review contract/config/schema changes with affected leads before implementation, and record reproducible failures with the owning lead rather than bypassing a gate.
- No tests publish to the school broker or affect school network/credentials until teacher-confirmed broker settings and permission are available; mock tests never use production network addresses.
- Kiwi owns merge, deployment and release decisions. Hotaru owns sensor and GPIO adapters, Shigure backend/storage/API/decision engine, Kohaku frontend, Kazane weather/MQTT/LAN, and Koyori requirements and release documentation. Ritsu owns the shared verification matrix, CI, deployment/rollback and evidence handoff.

### Test environments (no substitution between them)

| Environment | Scope | What counts as evidence |
|---|---|---|
| CI / local simulation | Linux runner, controlled clock and data, no GPIO or external credentials | Automated test output for candidate SHA with run ID, test names, artifacts and exit status; not a physical pass |
| Local integration | Mock backend/fixture + built UI; fake or isolated local broker and HTTP server | API, MQTT and browser screenshots/logs reproducing actual run; explicitly simulated |
| Pi physical | Owner-authorized Pi, exact confirmed wiring and installed locked candidate | Actual independent readings, journal/health output, owner-observed LED color and phone/PC observations; no mock claims |
| External acceptance | Authorized real Open-Meteo and configured school MQTT | Timestamped redacted API/broker evidence of correct live behavior; separate from mock and may remain blocked |

## 2. CI implementation plan

**Proposed** test tree: `tests/unit/`, `tests/contract/`, `tests/integration/`, `tests/ui/`, `tests/hardware/`, `tests/fixtures/`. Register pytest markers `unit`, `contract`, `integration`, `ui`, `hardware`, `external`, `reboot`, `deployed`; require explicit opt-in for real GPIO/network/reboot tests. Default suite fails on attempted hardware or internet use. Test fixtures own their temporary DBs and clean up cleanly. Frontend assets should be bundled locally, not retrieved from a CDN during test or runtime.

Proposed GitHub Actions workflow `.github/workflows/ci.yml`: PR + push to integration branch; pinned verified versions or commit SHAs for checkout, uv installation and any actions added. Minimum runner Linux, Python version from `.python-version` (confirm Pi architecture and hardware package support). The following are **target commands**, not executed or existing commands yet; finalize them alongside package/group definitions:

```bash
uv sync --locked
uv run --no-sync ruff check .
uv run --no-sync ruff format --check .
uv run --no-sync pytest -q -m "not hardware and not external and not reboot and not deployed" --junitxml=reports/pytest.xml
```

- Fail CI if lockfile is stale or ignored, test run fails, tests are silently skipped without justification, lint errors occur, contract fixtures drift, or the test imports real hardware in simulation. Capture test result and the exact Git SHA. Keep CI logs and artifacts secret-free; do not persist live sensor DBs, credentials or private logs.
- Add a browser smoke test on the mock service (desktop and narrow mobile viewport, no overflow, loading/error/empty states, chart and threshold flow). The exact browser harness/dependencies must be pinned and reviewed with Kohaku; if browser harness unavailable during initial CI, mark relevant UI gate manual/pending until actually observed, not passed.
- CI is a merge gate, not the physical/demo gate. No production service or school broker connection from an unattended CI runner.
- Document intentional skips/reason in the run record. Do not rely on line-count coverage alone; cover acceptance-critical branches and failure paths mapped below.

## 3. Precise test catalogue

Test IDs below are Ritsu-owned stable test identifiers. The exact mapping to Koyori's authoritative requirement IDs appears in §3.1; the brief-area labels here are explanatory, not alternate requirement IDs. All cases initially **NOT RUN**.

| Test class / ID | Method and assertion | Brief area |
|---|---|---|
| Unit SENS-01 | Fixture returns independent DHT22 temperature/RH and BME280 temperature/RH/pressure; assert sensor identities, metric IDs, units, valid finite numbers and UTC capture timestamps. Never merge sensors or synthesize missing readings. | Dual sensors, MQTT |
| Unit SENS-02 | Inject timeout, CRC/checksum/invalid value, partial sample and I2C error; assert explicit error/quality state, unavailable/null value, no cached value as new capture, independent surviving sensor, bounded retries, no tight loop. | Dual sensors, reliability |
| Contract SENS-03 | Validate all sampled outcomes against reviewed Hotaru/Shigure schema and expected metric registry/order, including inclusive range boundaries, nulls, boolean/string/nonfinite/invalid numbers, duplicate/unknown fields and mismatched units. Assert status/validity/error-code truth table, per-attempt timestamp, corrupted DHT frame rejection and compensation-dependent BME invalidations; no fabricated recovery. Reproduce bounded retries with fake clock; enforce physical DHT retry interval when tested with real driver. | Dual sensors, storage |
| Unit DATA-01 | Deterministic independent sample fixture persisted in temp SQLite; verify raw values, timestamps, quality/status and query separation; malformed input cannot corrupt valid history. | Long-term storage |
| Integration DATA-02 | Stop collector; close and reopen file-backed DB with same config; verify old rows available, one collector resumes new samples without duplicate streams; simulated abrupt termination/transaction recovery yields readable DB. | Persistence, restart, headless |
| Unit DATA-03 | Fake clock and fixture query known min/max/mean/count, multi-sensor series, missing/error samples, no-data range and UTC boundaries. Verify no hidden averaging, numeric tolerance and aggregation bounds; raw record retention remains documented. | Analytics and historical chart |
| Unit/Review DATA-04 | Exercise the configured retention policy and long-range aggregation with a bounded large deterministic fixture: verify expected retained rows, aggregate alignment, bounded response count and no silent deletion of raw history. Review documented rationale for cadence, storage format, retention, estimated versus measured disk growth, and backup/recovery. Record dataset size and observed query behavior; do not claim a duration not tested. | Long-term storage, research |
| Contract API-01 | Across representative success, degraded, error, empty-range and stale payloads validate versioned API against agreed schema; invalid query/range/settings return deliberate error, no server crash. | Web UI, history, settings |
| Unit VENT-01 | Configurable green/yellow/red boundaries, including equality, reset, hysteresis/hold and stable clear states using fake clock; invalid threshold ordering/ranges rejected and settings persist. | Ventilation recommendation |
| Unit VENT-02 | Move one or both sensor inputs past freshness limit; inject sensor disagreement and invalid samples; assert explicit stale/degraded/unknown recommendation and no false green. Changing thresholds recalculates according to agreed decision rules. | Ventilation, data quality |
| Contract LED-01 | For each shared decision, API desired level/reasons/freshness/time and GPIO command originate from the same decision ID. Fake GPIO sink verifies commanded pins/states and fault case, not physical illumination. Record status `pending`, `ok`, `error`, `not_attempted`, `simulated` if finalized; command timestamp belongs to that attempt. Older decision ID never presented as current command, no mock success as real write, and disabled/unconfigured hardware never opens GPIO. Verify lifecycle off requests, no simultaneous traffic colors and best-effort safe de-energize on write failure without assertion of observed off. Distinguish commanded status, timestamp/result and physical observation. | LED and dashboard |
| Integration UI-01 | Render valid independent readings with units/timestamps, ventilation level and reasons, actual data mode label, diagnostic health, weather card, pressure and interactive history using agreed API fixtures. Verify the selected interval, per-sensor mean/count/min/max and units against the known fixture. | Mobile/desktop web, weather, history |
| UI UI-02 | Test 360×800 (also 320px narrow if feasible) and at least 1280×720; no unintended horizontal overflow/clipping, accessible nav/tap controls (~44px target), logical keyboard focus/order, labels, color plus text/marker, meaningful form errors, normal text contrast target 4.5:1 and reduced motion. Show distinct loading/empty/error/stale/fault, last successful refresh, mode labels on all views; recover visible state only after confirmed network success. Charts show gaps, no DHT22 pressure option, use exact authoritative stats or valid weighted bucket aggregation, never simple average of bucket averages. | Mobile/desktop web, charts, settings |
| Contract/UI UI-03 | Authorized valid threshold PATCH advances revision and confirmed refresh; unauthorized/disabled write is rejected, wrong token not logged, invalid field/conflicting revision/network interruption retains draft and shows explanatory status, no concurrent duplicate save, never predicts saved settings/LED state. Verify token handling follows reviewed API authority and no token in browser storage, URL, source or logs. | Configurable thresholds, authorized settings |
| Unit/contract WX-01 | Controlled HTTP success, timeout, DNS/connection error, non-2xx, rate limit, malformed and stale response; verify latest successful cache, source/fetch time, stale/unknown indicators, attribution and retry bounds. | Open-Meteo weather |
| Contract MQTT-01 | Inject known finite numeric raw values: capture independent DHT22 temperature/RH and BME280 temperature/RH/pressure messages. Check exact configured topic prefix/group/sensor/metric and decimal payload (no fusion/JSON/error substitute), no publication of invalid/missing attempts. | Raw MQTT |
| Integration MQTT-02 | Fake broker start absent then restore; simulate connection loss and acknowledgements. Verify bounded reconnect, no blocked collector thread, explicit disconnected/stale/last ack, and no replay of stale samples as fresh unless teacher confirms replay contract. | Raw MQTT, offline resilience |
| Integration OFF-01 | With normal local data flow, independently fail weather and MQTT, then both. For controlled intervals spanning multiple samples assert collector/history still grow, dashboard reachable, LED decision continues; weather and MQTT health independent of sensor health. Restore service and verify recovery without duplicate collector. | Offline operation, persistence, LED, integrations |
| Integration SYS-01 | Start and stop one app instance from clean process; confirm health endpoint/port, journal logs, no writes outside declared state/config and clean shutdown. Crash/restart with fixture verifies retained history and no competing collector. | Headless, SSH maintenance |
| Physical HW-01 | Owner confirms exact board IDs/voltage/pinout and verified wiring; probe BME280 I2C address and driver identity, independent DHT22/BME280 values with timestamps/units over at least 5 scheduled captures; record actual successful/failed attempts, independent comparison, placement/limitations. | Dual sensors |
| Physical HW-02 | After owner confirms wiring, run bounded LED diagnostic to command red/yellow/green/off separately under agreed safe procedure; record GPIO command output and owner's observed real color/off for each; never record actual color on software output alone. Then verify automatic dashboard/LED parity for fresh actual sensor readings using valid user-approved thresholds that select each achievable level around the observed readings. Record decision IDs and separately observed color, restore original settings afterward. If any level cannot safely be triggered, mark that physical parity case pending (diagnostic-only illumination is not proof of automatic policy). | Ventilation LED |
| Physical HW-03 | Controlled sensor fault/absence under safe owner-approved procedure (power off for physical disconnection); verify error/freshness and surviving independent paths. Use injection-only test if physical fault cannot safely be induced and mark physical test unverified. | Reliability, fault state |
| Physical LAN-01 | Pi headless dashboard accessed from real phone and real PC on permitted same LAN; open historical chart/settings diagnostic and QR / hostname or IP fallback. Compare actual displayed history, selected interval and statistics against retained readings; check sensor lines are separately identifiable and state is clearly live or simulated. Record actual observed layout, connection and any isolation limits. No internet exposure. | Headless, responsive access |
| Physical SYS-02 | Authorized clean locked install on clean Pi image or clearly identified clean isolated deployment, unprivileged service start/stop/status and restart over SSH; verify actual service runs correct commit and uses separate state directory. Isolated deployment is not proof of clean OS if not tested. | Reproducible README, SSH |
| Physical SYS-03 | After backup and consent, reboot headless Pi, verify it starts correct release automatically, recent history and settings retained, new samples arrive, no duplicate collection, LAN dashboard reachable. Record before/after commit, sample count, service state and timestamps. | Headless, storage, restart |
| Physical SYS-04 | Approved controlled update between reviewed local releases over SSH: record previous and candidate SHA, backup/integrity check, switch, startup and new samples; verify rollback procedure in the isolated fixture or authorized actual exercise and distinguish the evidence types. Never force a failure or overwrite live DB merely to demonstrate rollback. | SSH updates, recovery |
| Physical OFF-02 | In controlled authorized environment with LAN preserved, individually isolate WAN/weather and test broker; confirm sampling/history continue, dashboard/LED decisions remain available and statuses accurately show failures. Reload actual dashboard without WAN; verify local assets load without CDN or analytics dependencies. Restore connectivity and verify expected weather refresh/MQTT re-ack; never disrupt classroom network. | Offline/weather/MQTT |
| External EXT-01 | Authorized actual Open-Meteo request using configured location, correct fields, valid/fetched timestamps and linked attribution; show cached/stale state separately via controlled failure. | Weather |
| External EXT-02 | Only after group, address, port/TLS/auth, prefix and topic naming confirmed: capture broker observations for all five raw topics and payloads; compare to source samples and record actual ACK/receiver evidence and rate. No live publish until approval. | Raw MQTT |
| Release REL-01 | Reviewer follows fresh-device README from clean directory/image; verify locked dependencies, instructions for Pi OS/architecture, wiring, config, start/stop/status/update/rollback; prove known SHA and no undocumented manual fix. | GitHub, README, SSH |
| Release REL-02 | Review local/source and authorized remote GitHub release against the exact SHA/tag; verify docs, configuration examples and tests present; meaningful commits and reviewed evidence linked; inspect tracked files/history/diff for secrets, keys, credentials, device DBs and unrelated personal material. No push/publication performed as part of this test plan. | GitHub, commit history |
| Release REL-03 | Reopen actual dated AI collaboration files and log folder, review real prompts/responses or marked excerpts/omissions, resulting decisions and coverage; review privacy and confirm teacher-approved route and actual submission receipt before marking folder delivered. No assumption the AI log folder itself must be public. | AI logs, log folder |
| Release REL-04 | Only after owner-approved public release and privacy/secret review: verify the exact submitted GitHub URL loads without account-specific permission, matches reviewed release, and actual pre-submission route/cutoff and receipt documented. Publication/submission requires authorized release action, not this design. | Public GitHub link |
| Release REL-05 | Rehearse buyer-facing demo with both students able to explain architecture, live readings, chart/analysis, configurable LED ventilation, weather, MQTT and headless maintenance. Check actual operation and clearly labeled offline fallback, record rehearsal date and final readiness before marketplace; no invented teacher feedback. | Marketplace presentation |

**Contract notes pending Kiwi acceptance:** Hotaru's proposed v0.1 sensor record contains `sensor_id`, UTC `captured_at_ms`, overall `status=ok|partial|error`, full expected metric list of `{metric,value,unit,quality}`, stable `error_code`; valid measurements must be finite numeric, unavailable/invalid measurements null. Proposed raw IDs: `temperature_c` (°C), `humidity_pct` (%), `pressure_hpa` (hPa), with pressure only for BME280. Validate actual schemas as versioned by implementation leads; do not silently make proposals mandatory or break consumers. School brief's MQTT example prefix conflicts with formal prefix, and the first example shows an apparent space before `temperatur`; use configurable prefix, confirm exact spelling/whitespace and cadence/QoS/retain/replay expectations, and do not publish live until confirmed.

### 3.1 Canonical mapping to Koyori's requirements matrix v1.0

Every linked test below is planned, not run; the matrix remains **NOT VERIFIED**. One passing fixture case does not close an ID that requires actual or delivery evidence. Acceptance of the matrix design only confirms that its measurable gates are implementable and reflected in this plan.

| Requirement ID | Test IDs (all in §3 unless noted) | Essential acceptance evidence |
|---|---|---|
| SC-001 | SENS-01, SENS-02, SENS-03, HW-01, HW-03 | Schema/fault fixtures plus actual Pi independent sensors, exact board/wiring IDs and physical fault disposition |
| SC-002 | SYS-01, SYS-02, SYS-03, LAN-01 | Actual headless reboot without monitor/keyboard, service restart, history preserved and local dashboard reachable |
| SC-003 | API-01, UI-01, UI-02, LAN-01 | Responsive fixture and actual phone + PC access on intended LAN |
| SC-004 | DATA-01, DATA-02, DATA-03, DATA-04, SYS-03, SYS-04 | Storage rationale, long-range/retention fixture, actual persistence and backup evidence |
| SC-005 | DATA-03, DATA-04, UI-01, UI-02, LAN-01 | Known fixture, gap and actual recorded history chart with separate labels and selected time interval |
| SC-006 | DATA-03, API-01, UI-01, LAN-01 | Known interval's statistical results and actual dashboard display, with counts/units |
| SC-007 | VENT-01, VENT-02, LED-01, UI-01, UI-02, UI-03, HW-02, SYS-03 | Threshold boundaries/persistence and same decision ID; separate owner-observed actual LED results and actual dashboard parity |
| SC-008 | WX-01, UI-01, OFF-01, OFF-02, EXT-01 | Weather fixtures, actual Open-Meteo and configured location with independent local operation during failure |
| SC-009 | SENS-01, SENS-03, MQTT-01, MQTT-02, OFF-01, OFF-02, EXT-02 | Exact five raw topics in local broker tests plus authorized teacher-confirmed central broker observations |
| SC-010 | SYS-01, SYS-02, SYS-04, REL-01 | Actual Pi over SSH, status/start/stop/restart and controlled update with documented rollback/recovery |
| SC-011 | REL-02 | Version-controlled release present in authorized remote GitHub repo, verified SHA and safety |
| SC-012 | SYS-02, SYS-04, HW-01, REL-01 | Independently reproduce setup from README on fresh Pi or clean equivalent with separate real-hardware gate |
| SC-013 | REL-02 | Meaningful commit-history review and authoritative reviewed release SHA |
| SC-014 | REL-03 | Verified actual sanitized AI conversation files, coverage and marked omissions |
| SC-015 | REL-02, REL-04 | Public GitHub link verified without account-specific access and submitted before confirmed cutoff |
| SC-016 | REL-03 | Identifiable actual AI log folder, content/privacy review and teacher-approved submission evidence |
| SC-017 | REL-05 | Actual rehearsal, two students' ability to explain/demo and fallback clearly labeled |
| REC-001 | G1 CI, SYS-02, REL-01 | Locked uv setup reproducible on selected platform (recommended, not mandatory school mark) |
| ENG-001 | SENS-02, HW-01, HW-02, HW-03 | Exact hardware identification, safe wiring/power/voltage before owner actions and known limitations |
| ENG-002 | SENS-02, DATA-02, VENT-02, LED-01, UI-02, UI-03, WX-01, MQTT-02, OFF-01, SYS-01, SYS-03, OFF-02 | Real and simulated evidence for service/network/sensor failure, freshness, explicit mock/live and independent recovery |

## 4. Deployment reproducibility and safe rollback

**Target design**: user-approved SSH from the permitted network, unprivileged systemd service (proposed `smart-classroom.service`), release-specific source and virtual environment, separate state (`/var/lib/smart-classroom`) and restricted configuration/credentials (`/etc/smart-classroom.env` or reviewed equivalent). Proposed release root `/opt/smart-classroom/releases/<SHA>`, atomic `current` symlink. Exact paths, service user/group, config and OS prerequisites must be reviewed before implementation; do not assume installed OS/architecture, GPIO or I2C permissions. Keep SQLite DB and secrets out of release paths and public repo, set appropriate ownership and restrictive permissions. No concurrent changes on live Pi.

### Preflight and fresh install

1. Confirm power, actual board/pin identification, OS release (`cat /etc/os-release`), architecture (`uname -m`), Python/uv versions, required drivers, free disk and network reachability. Verify exact source SHA and Git working tree clean. Verify current service instance and state path without printing secrets. If requirements fail, stop; no speculative upgrade.
2. Install only documented necessary prerequisites with authorization. Clone or fetch approved repository into version-specific clean deployment directory, never overwrite active directory/data. Reproduce pinned environment with reviewed `.python-version` and `uv.lock`; proposed production command `uv sync --locked --no-dev --extra hardware` only if package defines and documents hardware extra. Test isolated mock/health startup before touching live service; use separate temporary DB and nonconflicting port/GPIO disabled.
3. Validate config file presence/schema without leaking values; require `MQTT_ENABLED=false` or equivalent until teacher config confirmed. Verify service user can read required hardware and write only state directory; do not run collector as root or chmod world-accessible secrets.
4. Install/verify unit explicitly after review, including appropriate working directory, environment file, unprivileged user, `Restart=on-failure`, restart delay, startup health and proper shutdown. One collector instance only; service startup must not need internet to download dependencies.
5. For initial live rollout, after Kiwi gate and authority to alter service, enable/start, inspect application health, journal and listening port; verify real sensors or explicitly display simulated mode. Use only approved LAN network and firewall configuration. A service being active is not proof of successful sampling.

### SSH operations (proposed; execute only on authorized target after verifying service name)

```bash
systemctl status smart-classroom --no-pager
journalctl -u smart-classroom --since "10 minutes ago" --no-pager
sudo systemctl start smart-classroom
sudo systemctl stop smart-classroom
sudo systemctl restart smart-classroom
sudo systemctl enable smart-classroom
```

Status/journal are diagnostic; state-changing commands need the agreed deployment window. For headless reboot use approved maintenance action only after state backup, verify reachable host again by SSH, service auto-start and new captures. Do not expose SSH or dashboard publicly. For ongoing updates, deploy a verified SHA to its isolated release directory, not unchecked `git pull` into live service.

### Update and rollback gate

- Before update capture known previous release SHA, service health, schema/config versions, last successful capture and sample count. Create a verified timestamped SQLite backup via supported online backup method or after clean service stop; **never copy only a live SQLite DB file while its WAL may contain uncheckpointed data**. Record safe private backup location and validate integrity and readable sample counts. Preserve compatible config and backup without revealing secrets.
- Build/install the new release and mock smoke test offline while old service stays active; confirm all release gates required for candidate. During authorized switch stop service, perform reviewed migration once if necessary, atomically select new release, start service. Validate exact SHA, service health, sample progression, dashboard and LED status under time-bounded smoke test. Keep prior release and backup.
- If smoke fails, stop new service, inspect journal, select previous release, and restore compatible state/config only if required by migration after explicit approval and backup of any newly collected data. Do **not** indiscriminately overwrite DB or destroy new records. Start previous service and verify SHA, health, prior history and new samples. Record failure and rollback outcome; return issue to owning specialist.
- Exercise rollback initially against fixture data in a disposable environment. Actual release rollback remains pending until approved and observed; if no migration-compatible rollback path is available, block production update.

## 5. Acceptance gates and severity

| Gate | Pass requires | Block/return if |
|---|---|---|
| G0 — Shared contracts | Reviewed interfaces and requirement IDs, test fixtures versioned, known blockers documented | Consumer has not explicitly accepted handoff or schema/units/health semantics conflict |
| G1 — Merge / simulated QA | Exact SHA passes owned unit/contract/integration tests and full available CI; no unreviewed drift, unacknowledged skips or secret leaks | Mandatory mock tests fail/skip without an agreed pending disposition; scope unverified |
| G2 — Clean install and physical | Actual Pi installation and independent sensor samples, owner-observed physical LED outcomes, SSH service lifecycle and retained state after reboot; real phone/PC LAN smoke | Actual hardware, clean install, reboot or LAN evidence missing; mock results cannot replace physical evidence |
| G3 — Integrations and resilience | Verified weather, authorized MQTT topics/payloads, failure recovery/offline tests; all required external config confirmed | Broker/group/prefix/auth unconfirmed, external permission absent, offline test unverified; mark applicable requirement Pending/Blocked |
| G4 — Demo/public submission | Koyori matrix all mandatory requirements tied to observed evidence on reviewed SHA, README clean-install verified, AI logs sanitized, demonstration and fallback rehearsed; Kiwi approval and public-release safety review | Missing mandatory evidence, unaccepted handoff, unresolved severity 1/2 issue, secret or privacy risk |

Use severity 1 = safety/security/data loss/deployment failure; severity 2 = mandatory requirement or materially broken core experience; severity 3 = nonblocking defect/optional enhancement. No claim of release readiness with an unresolved severity 1/2 issue or missing required physical/external evidence. A simulated preview may be demonstrated while real hardware is pending only if unmistakably labeled and not misrepresented as completed project acceptance.

## 6. Requirement-linked evidence sheet

Koyori's `docs/requirements-matrix.md` v1.0 is the authoritative list of stable requirement IDs. The mapping in §3.1 uses every published ID; if a later matrix or test contract changes, coordinate review before running the acceptance candidate. Never invent a parallel requirement identifier. A single requirement may need multiple independent evidence rows (e.g. dual sensors requires simulated schema plus actual Pi sample, LED requires synthetic GPIO decision and observed physical color). Use a new record whenever SHA, environment, test procedure or result changes.

Copy per test run/observation:

```markdown
### Evidence <unique run or observation ID> — <test ID>
- Requirement IDs: <exact ID(s) from requirements-matrix.md, mandatory/optional>
- Candidate SHA / artifact: <full SHA, path, schema/API/fixture version, locked dependency version>
- Test ID / title: <§3 ID and specific case>
- Evidence type: <simulated unit | simulated integration | Pi physical | external authorized | release review>
- Environment: <CI run ID or runner OS; actual Pi OS/arch; sensor models; browser/viewport; safe fixture config>
- UTC date/time / observer: <actual time; agent or human owner for physical observation>
- Reproduction steps / inputs: <actual commands, fixture name, setup; omit credentials>
- Expected acceptance: <precise observed gate>
- Actual observed result: <output/log artifact reference, sample counts, UI screenshot or owner-observed LED color; no invented values>
- Result: NOT RUN | PASS | FAIL | BLOCKED
- Requirement disposition: NOT VERIFIED | VERIFIED (simulation only) | VERIFIED (physical/actual where required) | FAILED | BLOCKED (per Koyori's matrix; an individual test pass does not imply overall requirement verification)
- Limitations / pending evidence: <explicit, distinguish simulated vs physical>
- Issue / responsible lead: <reference, next action, severity if failed/blocked>
- Receiver acceptance: <name, proposed/under review/accepted/returned, date, exact checks>
```

Store only sanitized, relevant project evidence. Screenshot and journal excerpts must not reveal credentials, private account details, unrelated chats or live personal data. Record owner LED observation independently from GPIO write status. Do not use stale earlier evidence as a pass for a changed SHA: re-run affected tests and retain earlier version clearly marked. Preserve unsuccessful test evidence as useful QA history.

## 7. Handover and open decisions

Ritsu hands this design (not an executed test report) to Kiwi and Koyori for cross-team review. Hotaru, Shigure, Kohaku and Kazane review contract-related cases as applicable; failing reproducible evidence later returns to responsible lead with exact SHA and specific change requested. Kiwi owns integration and release decision.

Outstanding: final sensor breakout/LED identification and owner wiring; agreed sample cadence/freshness/threshold semantics and API schema; Pi OS/architecture and hardware driver dependencies; exact service name/path, uv/Python/frontend harness lock; school group/broker/prefix/TLS/auth and weather location; approved installation/reboot/rollback test environment and owner access. No hardware/network test or external access has been attempted. No test passes exist yet.
