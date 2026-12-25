# ClassPi portable platform manifest (sanitized)

**Version 1.0 · 25 December 2026 · Ritsu · Setup scope: mock-first**

A partner recreates the project from the reviewed public source repository and dependency lock, not from another person's disk or home directory. This is a specification and observed platform inventory, **not an SD-card image, exported live configuration, or verified fresh Pi installation**.

| Item | Existing Pi (observed by Kiwi via read-only SSH, 18:55 CET) | Recommended fresh partner target |
|---|---|---|
| Hardware/OS | Raspberry Pi, Debian GNU/Linux 13.8 Trixie; Raspberry Pi reference image 2026-12-11 / pi-gen stage4 | Raspberry Pi 4; Raspberry Pi OS Lite 64-bit, Trixie |
| CPU/kernel | `aarch64`; dpkg `arm64` | `aarch64` / `arm64` |
| Boot | Default `graphical.target`; Xorg installed | Headless Lite default; verify actual service/autostart separately |
| Python | System Python 3.13.5 | System Python 3.13.x |
| uv | Not present on observed Pi | Pinned official uv 0.13.15 ARM64, or reuse an already installed exact version |
| Source | Reviewed project Git commit, not existing private files | Clone `https://github.com/YumiRDF/Classpi.git`, choose reviewed commit |
| Dependencies | Cloud x86_64 locked environment checked on Python 3.12.16 and 3.13.5; not installed on Pi | `uv sync --locked --no-dev` using system Python 3.13, project-owned `.venv` |
| Runtime | Not deployed/verified on actual Pi yet | Default mock mode, loopback HTTP 8080, no settings write token, MQTT off/unconfirmed, no location/real weather; optional explicit private-LAN read-only binding |

The owner approved keeping the existing 64-bit OS and later reviewing a headless target transition. Do not reflash or uninstall its graphical environment. Lite 64-bit is the recommended **separate fresh-device** target. Owner/partner provide their own user account, hostname, secure password or SSH key, Wi-Fi access and approved local network. Do not copy these values or the existing Pi disk, home directory, SSH private keys, GitHub device authorization, package-manager credentials, live SQLite state, Wi-Fi configuration, browser tokens, logs or school broker settings into the repo or partner device. No actual hostname, serial number, IP address, account name or credential belongs in this manifest.

## Setup provenance and safeguards

- Only missing bootstrap Debian packages `git`, `curl` and `ca-certificates` may be installed by `scripts/install-pi.sh`; an APT simulation guards against upgrade/removal of existing system packages, then installs with no recommended extras, no upgrade/remove flags. No full system upgrade or Pi reflash.
- The script checks an actual Pi device-tree model, Trixie/ARM64/system Python 3.13, clean Git source and public lock sources before syncing. It reuses installed exact uv or stores a private versioned copy in the current user's tool directory without replacing another uv or modifying shell profiles. Official pinned archive: [uv 0.13.15 ARM64 release](https://github.com/astral-sh/uv/releases/tag/0.13.15), file `uv-aarch64-unknown-linux-gnu.tar.gz`, [published checksum](https://releases.astral.sh/github/uv/releases/download/0.13.15/uv-aarch64-unknown-linux-gnu.tar.gz.sha256) `9c7ffc5ef480251577f6388ef1c09b5d717a61df5b23bdbd03ebf63ee9102767`. Download is verified before extracting the expected executable. No unpinned downloaded shell is executed.
- Project environment ownership is marked. An existing unmarked/incompatible virtual environment is not replaced. Locked dependencies use public PyPI, not copied machine-specific secrets; no system Python package installation. The app starts from its prepared venv without installation on start.
- `scripts/start-pi.sh` clears inherited app configuration and starts only mock mode with no token/MQTT. Bare invocation binds loopback; explicit `--lan` binds a locally assigned private RFC1918 Ethernet/Wi-Fi IPv4, never an internet-facing wildcard, VPN/container or guessed address. The owner chooses an approved LAN; no firewall, port-forward, network or systemd change is made. Local generated state is owner-private, marked and separate from another user's data.
- Real sensor drivers, exact electrical wiring, a secure administrator route, authorized teacher MQTT configuration/location and Pi/headless service deployment are separate future gates.

**Observed QA evidence:** official ARM64 archive checksum and expected member path verified in a temporary cloud download; ARM executable was not run. Installer and starter Bash syntax and safe target rejection checked. Cloud starter dry-run fixtures and actual isolated loopback mock startup/restart passed; no actual ARM64 package install, Pi, LAN phone/PC, service, physical hardware or fresh OS verification. See [deployment component evidence](../docs/components/deployment.md) for exact scope and results.
