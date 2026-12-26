# Partner installation and deployment (mock-only)

The partner-install and foreground-start scripts have been checked in the cloud and **actually installed/run on the existing ARM64 Raspberry Pi in MOCK mode**. Public clone `addfe05b8054071399bdb188b19f40a9a333e1b2`: installer dry-run/actual install, LAN starter dry-run/actual start, desktop HTTP/Windows Chrome rendering and retained mock history after process restart passed. See [sanitized actual Pi evidence](../docs/evidence/2026-12-25-pi-mock-install.md). An independent fresh partner Lite install, actual APT bootstrap installation, mobile/full browser tests, live sensors, GPIO, school MQTT, systemd deployment and reboot remain separate gates.

## Easiest partner setup (fresh Raspberry Pi OS Lite 64-bit)

Use the [one-command beginner setup](../docs/installation-de.md#schnellstart-ein-befehl-für-einen-neuen-pi)
with the exact approved source SHA. Git, curl and CA certificates must be installed
first; the beginner guide explains this separately. The setup command never invokes
sudo. It runs the existing pinned uv dependency installation only after a source
check. The local approval receipt permits subsequent `bash scripts/classpi.sh start --lan`,
`status`, and `stop` without repasting an approval function. Run `--dry-run` for a plan.
No automatic updates, boot service, port forwarding, real GPIO, MQTT, or settings writes.
The read-only mock dashboard runs in the foreground; Ctrl+C also stops it.

An existing unmarked environment or state directory is intentionally left unchanged.
Run a separately reviewed update with verified backup/rollback rather than changing
the saved approved SHA. A process started outside this wrapper cannot be stopped by
its `stop` command. The supervisor/service work below remains a separate deployment gate.

## Verified target and OS decision

On 25 December 2026 at 18:55 CET, Kiwi observed the following through already-authorized **read-only SSH**:

| Target property | Observed value |
|---|---|
| OS | Debian GNU/Linux 13.8 (Trixie), Raspberry Pi reference image dated 2026-12-11, pi-gen stage4 |
| Architecture | kernel `aarch64`; dpkg architecture `arm64` (64-bit) |
| Boot configuration | default `graphical.target`; Xorg installed |
| System Python | 3.13.5 (within the project's supported range) |
| uv | Absent at initial read-only inspection; project-local pinned 0.13.15 later installed with reviewed mock setup |

The owner agreed to **retain the existing 64-bit OS** rather than reimage the Pi, and transition to headless operation later. No OS, boot-target, package, service or network setting changed in this inspection. Xorg's presence and the default target are evidence of the current installed desktop/boot configuration, not proof of an actively attached display. The eventual *fresh-device* installation recommendation is Raspberry Pi OS Lite 64-bit, a separate reproducibility target; do not overwrite the owner's existing system to satisfy that check.

Before any authorized headless transition, verify existing SSH and network access, confirm a recovery/console path and back up needed state; record the current default boot target. After the approved service startup/stop/restart checks, review changing the default to `multi-user.target` and reboot only with explicit authorization and the recovery plan in place. Preserve the existing desktop packages and original target for rollback rather than uninstalling the GUI. Observe SSH reconnect, actual boot target, service state, stored history, new samples and LAN dashboard after the transition. These are future verification steps, **not completed actions**.

For a separate fresh partner target, prefer supported system Python 3.13.x and the pinned ARM64 uv setup. The later actual existing-Pi mock install completed with Python 3.13.5 and 19 locked production dependencies; no OS upgrade or systemd change was made. This verifies that scoped application setup on this Pi, not live driver compatibility or an independent fresh Lite installation.

## Local development and verification

Install uv and have a supported Python (3.12 or 3.13) available. No `.python-version` is forced, so a supported system Python on the Pi can be selected. From a checked-out source directory:

```sh
uv sync --locked
uv run --no-sync pytest -q
SMART_CLASSROOM_MODE=mock SMART_CLASSROOM_HOST=127.0.0.1 \
  SMART_CLASSROOM_ADMIN_TOKEN= uv run --no-sync python -m smart_classroom
```

Open `http://127.0.0.1:8080/` on that same computer and inspect `/api/v1/status`. Output must clearly identify mock mode. The service runs in the foreground; stop it with Ctrl+C. Do not start a second collector on the same state directory. See [test-plan.md](../docs/test-plan.md) and [deployment component documentation](../docs/components/deployment.md).

For an isolated QA smoke run after the integrated entry point is ready, use a fresh temporary state directory and a verified unused loopback port (18080 is an example):

```sh
QA_STATE=$(mktemp -d)
SMART_CLASSROOM_MODE=mock SMART_CLASSROOM_STATE_DIR="$QA_STATE" \
  SMART_CLASSROOM_HOST=127.0.0.1 SMART_CLASSROOM_PORT=18080 \
  SMART_CLASSROOM_SAMPLE_INTERVAL_S=1 SMART_CLASSROOM_STALE_AFTER_S=3 \
  SMART_CLASSROOM_ADMIN_TOKEN= uv run --no-sync python -m smart_classroom
```

In another terminal, read `http://127.0.0.1:18080/`, `/api/v1/status`, `/api/v1/settings` and a bounded `/api/v1/history` range covering the observed mock capture timestamps. Verify separately identified sensors, matching simulated LED command, weather unconfigured/MQTT disabled, settings writes disabled and persisted history. Stop with Ctrl+C, restart only after the process has terminated using the same temporary state directory, and repeat the old history query to verify restart persistence. The shortened interval is for this mock smoke run only, not a physical sensor or deployment cadence. Record commit/artifact, interpreter, observed values and results. Do not use any existing Pi database or actual credentials.

`deploy/preflight.sh [candidate-directory]` performs **read-only** static candidate checks (metadata, lock, entry point, frontend directory, interpreter version and clean Git identity). It intentionally fails before the application artifacts or reviewed release are ready. Success is not installation or runtime verification.

## Proposed installed release shape (pending target approval)

- Immutable/read-only versioned source directory: `/opt/smart-classroom/releases/<verified-sha>/` and that release's own `.venv`.
- Reviewed release symlink: `/opt/smart-classroom/current`.
- Dedicated unprivileged user/group `smart-classroom`; release content readable/executable as that user but not writable by the service.
- Persistent state: `/var/lib/smart-classroom` (created and restricted by systemd); private configuration: `/etc/smart-classroom.env` (root-owned, mode 0600, not in Git). No live DB or secret in release source.
- Entry point: the verified release's `.venv/bin/python -m smart_classroom`, with working directory at the release root for local web assets. Use a supported system Python on the Pi (explicit `uv sync --locked --no-dev --python /usr/bin/python3` **only after checking its version**) or an approved interpreter accessible to the service; a virtual environment pointing into a personal home directory is incompatible with the proposed `ProtectHome=true` setting. Dependencies are installed ahead of startup, not fetched at boot.
- `smart-classroom.service` is a hardened **mock** template, confined to loopback by default, with no privileged GPIO access. Do not simply switch it to live mode: real driver dependencies, device-specific least-privilege access, GPIO/I2C groups, adapter validation and physical wiring require a separately reviewed unit/config change. `PrivateDevices=true` deliberately blocks device access in this mock template.
- LAN binding and firewall rules must be verified on the intended local network, not guessed from a cloud environment. Visitor access is read-only. Backend lead's MVP policy restricts settings writes to requests from the actual loopback peer with the configured token; non-loopback HTTP requests fail closed and proxy headers cannot establish a trusted peer. Do not send an admin bearer token over shared plain HTTP; keep token unset until an approved secure operator administration path (e.g. SSH local forwarding to loopback or separately reviewed HTTPS implementation) is established. Never forward the dashboard or SSH publicly.

## Future authorized service lifecycle

Only after a clean installation/lock and unit review, an approved deployment window and successful mock/physical gates for the applicable mode, install and enable the reviewed unit on the target. A systemd unit is not evidence that a service is running. The proposed commands, for a verified installed `smart-classroom.service`, are:

```sh
systemctl status smart-classroom --no-pager
journalctl -u smart-classroom --since "10 minutes ago" --no-pager
sudo systemctl start smart-classroom
sudo systemctl stop smart-classroom
sudo systemctl restart smart-classroom
```

Enable for headless boot only after restart checks pass; observe the service and application status after installation, restart and authorized reboot. Verify independent measurements/explicit mock mode, persistent history, new sample progression and phone/PC access, not simply systemd's active flag. The team must record the exact artifact/SHA and real observations.

## Future controlled update and rollback

Prepare a new versioned release and lock its environment while the old service remains intact; smoke-test the new release in isolation with a separate temporary state directory and no real devices or external broker. Before authorized switch, capture old SHA/state, make a **consistent, verified private SQLite backup** (supported online backup or clean stop; never raw-copy just the live SQLite database while WAL is active), then stop, switch and start the approved candidate. One collector/writer at a time. Verify new SHA/health and sample progression. If it fails, stop and select the previous release; restore compatible backup only where migration recovery requires it, after preserving post-upgrade data and obtaining approval for any data replacement. Keep failure evidence and old release; do not overwrite or delete data casually.

The guarded partner mock installer and starter are provided. No automatic systemd deployment installer, firewall changer, reboot script or rollback executor is provided or verified. The reviewed mock foreground workflow is separate from those future gates.
