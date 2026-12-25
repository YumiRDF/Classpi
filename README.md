# ClassPi — Smart Classroom

Raspberry Pi 4 classroom environmental monitoring and ventilation guidance, built by a student-led AI-assisted team.

**Development status (25 December 2026): runnable local mock prototype, package v0.1.0. Not a classroom release.** The accepted source contains simulated independent sensors, SQLite history and analytics, one ventilation policy, simulated traffic-light commands, a local dashboard, settings and isolated weather/MQTT components. The default application deliberately refuses live mode; it does not read actual hardware or contact the school broker. See the [requirements and evidence matrix](docs/requirements-matrix.md).

## What works in the mock prototype

- Independent simulated DHT22 temperature/RH and BME280 temperature/RH/pressure, with timestamps and explicit faults.
- Local persistence, bounded charts/analytics, and a validated threshold policy with separate simulated LED command feedback.
- Locally served HTML/CSS/JavaScript/SVG dashboard; read-only by default, with authorized loopback-only settings writes.
- Weather and raw MQTT parsing/publishing/cache/queue behavior under controlled fixtures; normal mock operation has weather unconfigured and MQTT disabled.
- Reproducible locked Python environment, foreground service, tests and a reviewed mock-only systemd deployment scaffold.

Physical sensors, wiring and actual indicator colors; real browser layout and phone/PC LAN; fresh Pi installation/headless service operation; authorized real weather and school MQTT all remain unverified.

## Quick start — local mock only

These commands are for a reviewed full source checkout on a Linux/POSIX development machine. Use Python **3.12 or 3.13** and uv. Python 3.12.16 and 3.13.5 were both tested in the cloud on x86_64; that is not ARM64/Pi installation proof.

1. Check out the reviewed candidate with its `pyproject.toml`, `uv.lock`, `src/`, `web/`, `tests/` and `deploy/` together. Do not mix files from different releases.
2. With uv and a supported interpreter already available, run from that checkout:

```sh
python3 --version
uv --version
uv lock --check
uv sync --locked
uv run --no-sync pytest -q
```

3. Start the mock app in a fresh temporary state directory and on an unused loopback port:

```sh
QA_STATE=$(mktemp -d)
SMART_CLASSROOM_MODE=mock SMART_CLASSROOM_STATE_DIR="$QA_STATE" \
  SMART_CLASSROOM_HOST=127.0.0.1 SMART_CLASSROOM_PORT=8080 \
  SMART_CLASSROOM_ADMIN_TOKEN= uv run --no-sync python -m smart_classroom
```

4. On the same computer, open **http://127.0.0.1:8080/**. You should see explicit simulated data and the local ClassPi overview, history and settings. If a browser is unavailable, inspect the read-only API from another terminal on that computer:

```sh
curl -fsS http://127.0.0.1:8080/api/v1/status
curl -fsS http://127.0.0.1:8080/api/v1/settings
```

The service defaults to a 60-second sampling interval and 180-second freshness limit. For a short isolated mock restart smoke, use the [deployment README](deploy/README.md), which documents the test-only one-second cadence, bounded history query and reuse of the same temporary state directory after stopping. Never use the shortened interval for physical sensor acquisition.

Stop the foreground process with Ctrl+C. Do not start a second collector on the same state directory. Keep temporary databases and all credentials out of Git. The mock launch binds only to localhost; it is **not** a public server or a classroom LAN deployment.

### Reproduce the local verification

```sh
uv run --no-sync ruff check .
uv run --no-sync ruff format --check .
uv run --no-sync pytest -q
node --check web/assets/dashboard.js
node --test web/tests/logic-test.cjs
uv run --no-sync python web/tests/entrypoint-smoke.py
bash -n deploy/preflight.sh
python3 scripts/validate_roster.py
```

Node is needed only for frontend development tests, not runtime. The optional [browser smoke harness](docs/components/dashboard.md) requires an approved installed Playwright/Chromium environment; no browser download or workaround is part of these instructions.

**Observed checkpoint:** Ritsu verified the application inputs at local candidate `37524668aafd6c8664e55bf0a4e99eacdb7491f4`. Locked Python: 73 tests and 24 subtests passed on each cloud interpreter (one TestClient deprecation warning); Node logic: 6/6 passed; local HTTP/entrypoint, isolated process/restart/retained SQLite history/settings and global lint/format passed at the recorded check. Later changes require rechecking affected gates. Actual rendered desktop/mobile browser tests were blocked before assertions by unavailable Chromium; an authorized pinned temporary browser download was denied. No viewport, real Pi/live sensor, physical LED, classroom LAN, external broker or hosted-CI acceptance is claimed. See [deployment verification evidence](docs/components/deployment.md).

## Raspberry Pi installation — staged, not yet validated on a fresh Pi

The actual target has Raspberry Pi OS 64-bit, Debian 13.8 (Trixie), ARM64 and Python 3.13.5, with graphical boot configuration. uv was absent at the read-only platform inspection. The owner agreed to retain that installation; do **not** reimage the existing device or switch boot targets merely to try the mock.

For a separate fresh-device test, use **Raspberry Pi OS Lite 64-bit** ([official getting-started guide](https://www.raspberrypi.com/documentation/computers/getting-started.html)) and a reviewed local-network SSH/recovery path. Before any installation:

- Identify all sensor and traffic-light module variants, power/logic/pin labels and electrical compatibility. Follow the [sensor component](docs/components/sensors.md) and [traffic-light identification gate](docs/hardware/traffic-light.md); the project owner wires the hardware only after review, unpowered. Never feed 5 V into Pi GPIO signals.
- Read-only check the target OS/architecture, Python, uv and current boot target. Verify supported Python and approve a compatible uv release before installing it; [uv installation guidance](https://docs.astral.sh/uv/getting-started/installation/) is the upstream reference. No Pi package installation is claimed yet.
- Use the exact reviewed candidate and a clean source checkout. With the verified supported Python executable available, follow [the deployment scaffold](deploy/README.md). For the staged systemd release environment its proposed dependency command is `uv sync --locked --no-dev --python /usr/bin/python3`, only after interpreter compatibility is checked. The development test suite above uses the full dev environment.
- Run the read-only static candidate check `bash deploy/preflight.sh .`, then reproduce the isolated mock smoke. A preflight pass is not deployment or hardware acceptance.

The reviewed [mock service template](deploy/smart-classroom.service) uses a dedicated unprivileged user, loopback-only configuration, release-specific virtual environment and persistent private state. It is not yet installed on the actual Pi. Its device isolation intentionally blocks GPIO. **Do not remove the application's live-mode refusal or service device protections to obtain a demo.**

After approval, the [future service lifecycle, headless transition, update and rollback procedure](deploy/README.md) defines the staged checks. A verified installed service can be inspected with `systemctl status smart-classroom --no-pager` and `journalctl -u smart-classroom --no-pager`; actual start/stop/restart/enable/reboot require reviewed deployment and recovery steps. Retain the previous release and consistent SQLite backup before updates. When LAN access is approved, verify the local hostname/IP and actual phone and PC access. Never expose SSH or the dashboard publicly or send an admin credential over shared plaintext HTTP.

## Documentation and traceability

- [How every component works](docs/technical-guide.md): implemented mock architecture, data flow, configuration, limitations and verification.
- Components: [sensors](docs/components/sensors.md), [backend](docs/components/backend.md), [dashboard](docs/components/dashboard.md), [integrations](docs/components/integrations.md), [deployment/QA](docs/components/deployment.md).
- [School requirements and acceptance](docs/requirements-matrix.md) · [Test plan](docs/test-plan.md) · [Deployment procedure](deploy/README.md).
- [Deutschsprachige Partner-Übersicht](docs/partner-briefing-de.md) · [Deutschsprachige Installationsanleitung](docs/installation-de.md) (review draft; actual Pi installation not yet verified).
- [Engineering team and hierarchy](agents/README.md) · [Versioned worker roster](agents/manifest.json) · [Worker versioning](docs/worker-versioning.md).
- [Public AI-use summary](docs/ai-use-summary.md). Detailed conversation documentation is prepared separately for the teacher through the approved private submission route; live team activity and owner actions remain private.

Marketplace milestone: **29 January 2027**. The project is not ready for final submission until the remaining evidence and safety gates are resolved.
