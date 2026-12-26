# ClassPi – public project development notes

This school-facing summary describes product milestones, evidence and remaining work. Internal development records, operational configuration and private conversations are maintained separately. It is not a release certificate.

## 25 December 2026 – Requirements and software prototype

- Reviewed the school brief, set measurable [requirements and acceptance gates](requirements-matrix.md), and defined the [public engineering responsibilities](../agents/README.md).
- Implemented independent simulated sensor sources, local SQLite history/statistics, configurable ventilation logic, a read-only-by-default classroom dashboard and offline-safe integration scaffolding. Mock readings were clearly labeled; real electrical/physical operation not claimed.
- Completed isolated application tests on supported Python environments and JavaScript logic checks. Installed and ran the reviewed **mock** software on the existing ARM64 Raspberry Pi; observed desktop browser access and retained synthetic history on process restart. [Pi mock evidence](evidence/2026-12-25-pi-mock-install.md).
- A seven-day synthetic storage benchmark and consistent backup/restore were checked independently. Actual long-term on-device storage, headless boot and hardware remain unverified. [Storage evidence](evidence/2026-12-25-storage-retention-recovery.md).

## 26 December 2026 – Engineering verification and documentation

- Maintained the [parts inventory](hardware/inventory.md) and electrical identification/safety gates. Independently reviewed corrected component and enclosure geometry as provisional concept evidence only; real measurements, fit, approved printing, wiring and physical indicator results remain separate.
- Independent review found a simulated rapid-restart freshness problem and an isolated network-observer timeout problem. Corrected fixtures and the blank first-power evidence template were reviewed and published at [fixture integration commit](https://github.com/YumiRDF/Classpi/commit/02caa67004103a945c290846c63cead611409863). The integrated 146 Python tests and 24 subtests passed; this does not prove actual sensor timing or school network behavior.
- Classroom dashboard mock UI source was published at [UI source commit](https://github.com/YumiRDF/Classpi/commit/f4e871bef31981b6b4bfd911022197198d6cb64f); this source publication does not establish a new Pi deployment or live physical product. Independently reviewed mock evidence and pending mobile/actual-product checks are separate.
- Backend clock/source safety corrections require independent verification and return handling before release. Passing an isolated suite or migration test does not override a safety regression. No actual Pi database migration claimed.
- Maintained German [team overview](team-rundown-de.md), [partner briefing](partner-briefing-de.md), [installation guide](installation-de.md), [technical explanations](technical-guide.md), and [presentation rehearsal](marketplace-rehearsal-de.md). Public role summaries explain project responsibilities; detailed operating records stay private.

## Next

Complete safe hardware identification/assembly, actual sensor and LED verification, headless Pi and approved network/MQTT/weather tests, fresh partner installation and the two-student demonstration. See the [living requirements matrix](requirements-matrix.md) for precise current status. Final release and teacher submission remain subject to actual acceptance evidence.
