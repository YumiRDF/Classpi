# ClassPi — Smart Classroom

Raspberry Pi 4 classroom environmental monitoring and ventilation guidance, built by a student-led AI-assisted team.

**Für unseren Teampartner:** [Wer macht was? Aktuelle Teamübersicht auf Deutsch](docs/team-rundown-de.md) · [Partner-Übersicht](docs/partner-briefing-de.md) · [Installation](docs/installation-de.md).

**Development status (25 December 2026): mock prototype v0.1.0 installed and run on an actual ARM64 Raspberry Pi; desktop Chrome verified on the local network. Not a physical classroom release.** The accepted source contains simulated independent sensors, SQLite history and analytics, one ventilation policy, simulated traffic-light commands, a local dashboard, settings and isolated weather/MQTT components. The default application deliberately refuses live mode; it does not read actual hardware or contact the school broker. See the [requirements and evidence matrix](docs/requirements-matrix.md).

## What works in the mock prototype

- Independent simulated DHT22 temperature/RH and BME280 temperature/RH/pressure, with timestamps and explicit faults.
- Local persistence, bounded charts/analytics, and a validated threshold policy with separate simulated LED command feedback.
- Locally served HTML/CSS/JavaScript/SVG dashboard; read-only by default, with authorized loopback-only settings writes.
- Weather and raw MQTT parsing/publishing/cache/queue behavior under controlled fixtures; normal mock operation has weather unconfigured and MQTT disabled.
- Reproducible locked Python environment, foreground service, tests and a reviewed mock-only systemd deployment scaffold.

The actual Pi mock installation, read-only local-network access from a Windows desktop, rendered Chrome views and simulated history retention after process restart are observed. Physical sensors, wiring and actual indicator colors; mobile/full browser testing; independent fresh partner Lite install, systemd/headless boot; authorized real weather and school MQTT remain unverified.

## Quick start on a Raspberry Pi — mock only

Historical source actually observed on the existing Pi in MOCK mode: `addfe05b8054071399bdb188b19f40a9a333e1b2`. This is evidence from that date, not the default revision for a new installation. Later reviewed mock/fake-only source is public, but publication does not approve any target installation. Before starting on an approved Pi with Raspberry Pi OS Trixie 64-bit, system Python 3.13, Git and a permitted private LAN, obtain the **full 40-character Git commit explicitly approved for that installation**. First clone into a new directory and inspect the source:

```sh
git clone https://github.com/YumiRDF/Classpi.git &&
cd Classpi &&
git rev-parse HEAD
```

Compare the complete output with the approved commit before running any installer. If it differs, stop. Only in this new clean checkout, after the exact revision has been explicitly selected and is present locally, you may select it with `git switch --detach FULL_APPROVED_SHA` (replace `FULL_APPROVED_SHA` with that full commit), then verify `git rev-parse HEAD` again. If it is unavailable or still differs, stop; do not guess a revision, change an existing project checkout, or install from moving main.

Only after selecting the correct source, use Bash and replace the placeholder with the same explicitly approved full lowercase 40-character hexadecimal commit. The reusable check requires Git to successfully verify HEAD, an exact match and a clean checkout (including untracked files). It runs before installation and again before startup; if any check or the installer fails, stop:

```sh
APPROVED_SHA='FULL_APPROVED_SHA'
classpi_source_guard() {
  local expected="${APPROVED_SHA:-}" actual dirty
  if [[ "$expected" =~ ^[0-9a-f]{40}$ ]] &&
     actual=$(git rev-parse --verify HEAD) &&
     [[ "$actual" == "$expected" ]] &&
     dirty=$(git status --porcelain=v1 --untracked-files=all) &&
     [[ -z "$dirty" ]]; then
    return 0
  fi
  printf '%s\n' 'STOP: exact approved source not verified or checkout not clean.' >&2
  return 1
}
classpi_source_guard && bash scripts/install-pi.sh &&
  classpi_source_guard && bash scripts/start-pi.sh --lan
```

Open the URL printed by the start script from another device on that approved LAN. The app is read-only MOCK; stop it with Ctrl+C. For a precheck, after defining the same function and approval, use `classpi_source_guard && bash scripts/install-pi.sh --dry-run` or `classpi_source_guard && bash scripts/start-pi.sh --lan --dry-run`. Use the guard again before every actual install or start. It is local to this Bash session; in a new terminal first define it again with the same verified approval. If the check or function is missing or fails, stop; do not run the script without it or force-clean files. If Git or the required bootstrap packages are missing, or for a fresh Lite Pi, follow the [German beginner guide](docs/installation-de.md) and [deployment procedure](deploy/README.md).

The four main actions (clone, enter directory, install, start) passed at the historical addfe source on the existing ARM64 Pi, with pinned uv 0.13.15 and locked production dependencies, no OS upgrade. One Windows desktop using Chrome rendered Overview, History and Settings. The application still refuses live sensor mode. See [actual Pi mock evidence](docs/evidence/2026-12-25-pi-mock-install.md) and the [preflight source/target distinction](docs/pi-session-preflight-de.md). The partner's fresh Lite Pi has not yet been independently tested.

## Development quick start — local mock only

These commands are for a reviewed full source checkout on a Linux/POSIX development machine. Use Python **3.12 or 3.13** and uv. Python 3.12.16 and 3.13.5 were both tested in the cloud on x86_64; that is not ARM64/Pi installation proof.

**26 December, scoped offline rehearsal:** independently verified public source content at `208651da26b5f0683f3db3dd86da65402811a5bb` (the same accepted application source as cbec) in a fresh content-equivalent x86-64 tree; the actual Git commit object was not locally available, so this is not a verified fresh Git checkout. With separate empty environment/cache directories, uv 0.13.15 `lock --check --offline --no-python-downloads` passed on installed Python 3.12.16 and 3.13.5 (26 packages, lock unchanged). A complete approved local hash-pinned dependency set was unavailable: offline `uv sync`, fresh packaged import, default mock startup/restart and fresh-environment suite were **NOT RUN / BLOCKED**. No external download or cache workaround was attempted. This is lock consistency only, not a fresh installation or actual ARM64/Pi/partner/LAN result.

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

**Observed checkpoint:** Ritsu verified the application inputs at local candidate `37524668aafd6c8664e55bf0a4e99eacdb7491f4`. Locked Python: 73 tests and 24 subtests passed on each cloud interpreter (one TestClient deprecation warning); Node logic: 6/6 passed; local HTTP/entrypoint, isolated process/restart/retained SQLite history/settings and global lint/format passed at the recorded check. Later changes require rechecking affected gates. At that cloud checkpoint, rendered browser tests were blocked before assertions by unavailable Chromium; an authorized pinned temporary browser download was denied. The separate later actual Pi/Windows Chrome desktop observation described above supersedes the general desktop-availability blocker only, not the missed cloud/browser assertions or mobile coverage. No live sensor, physical LED, mobile, headless systemd, external broker or hosted-CI acceptance is claimed. See [deployment verification evidence](docs/components/deployment.md).

## Raspberry Pi installation — existing Pi passed in mock; fresh partner Pi pending

The actual target has Raspberry Pi OS 64-bit, Debian 13.8 (Trixie), ARM64 and Python 3.13.5, with graphical boot configuration. uv was absent at the original inspection; the reviewed project installer later installed pinned uv and the locked private project environment on this Pi. Retain the existing OS; do **not** reimage or switch boot targets merely to try the mock.

For a separate fresh-device test, use **Raspberry Pi OS Lite 64-bit** ([official getting-started guide](https://www.raspberrypi.com/documentation/computers/getting-started.html)) and a reviewed local-network SSH/recovery path. For a separate fresh-device attempt, follow the reviewed script and verify:

- Identify all sensor and traffic-light module variants, power/logic/pin labels and electrical compatibility. Follow the [sensor component](docs/components/sensors.md) and [traffic-light identification gate](docs/hardware/traffic-light.md); the project owner wires the hardware only after review, unpowered. Never feed 5 V into Pi GPIO signals.
- Read-only check the target OS/architecture, Python, uv and current boot target. Verify supported Python and approve a compatible uv release before installing it; [uv installation guidance](https://docs.astral.sh/uv/getting-started/installation/) is the upstream reference. Actual existing-Pi project installation is verified; independent fresh partner setup and APT bootstrap path are pending.
- Use the exact reviewed candidate and a clean source checkout. With the verified supported Python executable available, follow [the deployment scaffold](deploy/README.md). For the staged systemd release environment its proposed dependency command is `uv sync --locked --no-dev --python /usr/bin/python3`, only after interpreter compatibility is checked. The development test suite above uses the full dev environment.
- Run the read-only static candidate check `bash deploy/preflight.sh .`, then reproduce the isolated mock smoke. A preflight pass is not deployment or hardware acceptance.

The reviewed [mock service template](deploy/smart-classroom.service) uses a dedicated unprivileged user, loopback-only configuration, release-specific virtual environment and persistent private state. It is not yet installed on the actual Pi. Its device isolation intentionally blocks GPIO. **Do not remove the application's live-mode refusal or service device protections to obtain a demo.**

After approval, the [future service lifecycle, headless transition, update and rollback procedure](deploy/README.md) defines the staged checks. A verified installed service can be inspected with `systemctl status smart-classroom --no-pager` and `journalctl -u smart-classroom --no-pager`; actual start/stop/restart/enable/reboot require reviewed deployment and recovery steps. Retain the previous release and consistent SQLite backup before updates. The existing Pi was reached from one actual Windows desktop on the approved LAN; verify mobile and intended classroom access separately. Never expose SSH or the dashboard publicly or send an admin credential over shared plaintext HTTP.

## Documentation and traceability

- [How every component works](docs/technical-guide.md): implemented mock architecture, data flow, configuration, limitations and verification.
- Components: [sensors](docs/components/sensors.md), [backend](docs/components/backend.md), [dashboard](docs/components/dashboard.md), [integrations](docs/components/integrations.md), [deployment/QA](docs/components/deployment.md).
- [School requirements and acceptance](docs/requirements-matrix.md) · [Test plan](docs/test-plan.md) · [Deployment procedure](deploy/README.md).
- [Deutschsprachige Partner-Übersicht](docs/partner-briefing-de.md) · [Deutschsprachige Installationsanleitung](docs/installation-de.md) (reviewed setup with actual existing-Pi mock verification; fresh partner Lite installation pending).
- [Deutschsprachige Teamübersicht (versioniert)](docs/team-rundown-de.md) · [Engineering team and hierarchy](agents/README.md) · [Versioned worker roster](agents/manifest.json) · [Worker versioning](docs/worker-versioning.md).
- [Public AI-use summary](docs/ai-use-summary.md). Detailed conversation documentation is prepared separately for the teacher through the approved private submission route; live team activity and owner actions remain private.

Marketplace milestone: **29 January 2027**. The project is not ready for final submission until the remaining evidence and safety gates are resolved.
