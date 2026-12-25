# Evidence — Raspberry Pi mock installation and desktop-browser check

**Date:** 25 December 2026  
**Evidence ID:** EVD-2026-12-25-PI-MOCK-01 · **Observer:** Kiwi · **Recorded by:** Koyori  
**Exact publicly cloned source candidate:** `addfe05b8054071399bdb188b19f40a9a333e1b2`  
**Scope:** Actual Raspberry Pi ARM64 software installation and foreground **mock mode**; desktop client on the local network. No physical-sensor acceptance. This record contains only sanitized observed results, not private connection information, detailed conversations or the school assignment.

## Target and reproduction

Actual target: Raspberry Pi OS 64-bit, Debian 13.8 (Trixie), ARM64, graphical boot, system Python 3.13.5. This is the existing Pi, **not an independent clean installation on the partner's recommended Raspberry Pi OS Lite**. The reviewed public repository was cloned and its commit identity checked. The observed four main commands were:

```sh
git clone https://github.com/YumiRDF/Classpi.git
cd Classpi
bash scripts/install-pi.sh
bash scripts/start-pi.sh --lan
```

The installer and LAN starter were each also checked with their dry-run option before actual execution. Use only a reviewed source candidate and the [approved installation guide](../installation-de.md). This is a foreground read-only simulation service, not an installed systemd boot service.

## Observed results

| Check | Observation | Result and scope |
|---|---|---|
| Source identity | Public clone at the exact candidate SHA above. | PASS, reviewed public prototype source retrieval only. |
| Installer dry-run | Detected the actual supported Pi architecture/OS/Python and displayed the plan. | PASS, dry-run only. |
| Actual installer | APT prerequisites already present; pinned official uv 0.13.15 ARM64 archive checksum verified; private project venv and 19 locked production dependencies installed. No OS upgrade. | PASS, actual existing ARM64 Pi application installation. No APT package-install path exercised. |
| Team roster validator | Baseline 1.9.0, 10 registered workers validated. | PASS, versioned project organization, not a sensor test or concurrent worker count. |
| LAN starter | Dry-run passed and actual read-only MOCK service started in foreground. | PASS on the existing Pi in mock mode. No systemd installation, boot-target change or physical adapter enabled. |
| Local network/HTTP/API | Windows client HTTP 200; API reports two separate simulated sensors, simulated LED command, weather unconfigured, MQTT disabled, settings writes false. | PASS, one real desktop local-network path with simulated data. |
| Stop/restart and history | Foreground service stopped/restarted; previously recorded sample counts were retained and advanced from 1/1 to 2/2 (DHT22/BME280). | PASS, actual Pi mock history retained and new simulated acquisitions appended. No power-loss, headless reboot, backup/restore or long-duration storage result. |
| Actual desktop browser | Windows Chrome rendered Overview with explicit mock label, independent sensor cards, simulated chart and diagnostics; History rendered four samples per sensor and statistics; Settings showed threshold edits disabled. | PASS, observed rendered desktop prototype views only. No mobile viewport, full accessibility/interaction suite or authorized settings edit observed in this session. |

Earlier independent cloud browser attempts remain legitimately **blocked** (browser unavailable and approved pinned external download denied). This later actual desktop Chrome observation is separate and does not retrospectively pass those missed assertions.

## Requirement implications

- SC-001: independent **simulated** source readings now operate on actual Pi software; real sensors/wiring still NOT VERIFIED.
- SC-003/005/006: real desktop local-network access and rendered mock overview/history/statistics observed; mobile, physical measurement charts and complete browser usability remain NOT VERIFIED.
- SC-004: short actual Pi mock history persists across process restart; long-term sizing, backup/recovery and actual sensor storage remain NOT VERIFIED.
- SC-007: simulated command and recommendation display observed; physical color/automatic hardware parity and actual settings-write path remain NOT VERIFIED.
- SC-008/009: safe unconfigured weather and disabled MQTT displayed; no real external call or central-broker publication; NOT VERIFIED.
- SC-002/010/012/015 and REC-001: actual Pi mock installation/start/stop and public clone observed. The final school release/submission, actual SSH service lifecycle/systemd/headless boot, independent fresh partner Lite install and full reproducibility gates remain NOT VERIFIED.
- ENG-001/002: no GPIO accessed; actual mock restart and desktop network path observed. Safe physical wiring, real faults and full resilience remain NOT VERIFIED.

The public prototype is a verified software milestone on actual hardware, not a final classroom release. A separate fresh partner Pi installation, mobile browser checks, exact physical module verification, owner wiring and physical observations, reviewed systemd/headless deployment and authorized real weather/MQTT acceptance are still required. Test scope and results must be rechecked when relevant source or configuration changes. This note intentionally omits actual addresses, identity/account details, connection secrets, private dashboards and raw conversation/assignment records.
