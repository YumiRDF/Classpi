# AI-assisted development of ClassPi — public project summary

**Checkpoint: 25 December 2026.** The Smart Classroom school project permits AI-assisted development. This document describes the working method and verified development milestones without publishing private conversation records, credentials, account details, live task-board links or personal data. The detailed, dated conversations and decisions are maintained separately for the teacher's approved private submission route.

## What the students direct

The student project owner supplied the required room-monitoring brief, decided to use a structured AI engineering team, requested clear quality gates and complete technical explanations, and reviewed the project's direction. The human team supplies actual sensor/product information, teacher-specific integration details and deployment authorization; it performs physical wiring and observes real hardware. Both students are responsible for understanding and demonstrating their product. AI-generated code or plausible data alone is not evidence that the hardware works.

The owner chose to preserve the installed Raspberry Pi OS 64-bit rather than reimage the existing device, with Raspberry Pi OS Lite 64-bit as the proposed fresh-device target. The owner also requested an easy, reproducible installation and a German briefing for the teammate. The team will share reviewed project source and installation instructions rather than clone an entire disk containing private credentials.

## How AI collaboration is organized

Kiwi is the single overseeing AI coordinator. Six specialists handle hardware/sensors (Hotaru), backend/data (Shigure), dashboard/UX (Kohaku), weather/MQTT/connectivity (Kazane), deployment/QA (Ritsu) and requirements/delivery/documentation (Koyori). The team maintains a shared, reviewed set of versioned project rules and scoped role instructions. The owner authorized bounded independent subteams. Baseline 1.9.0 validated 10 actually registered workers: Kiwi, six specialists, Chihaya (Ritsu’s independent browser QA), and Fuyune and Suzune (Kohaku’s character and room concept work). New graphics concepts await selection; no further live artwork change is certified at this checkpoint. The roster count is not a claim that everyone runs concurrently. Each worker's role, parent, instruction version/checksum and reviewed changes are tracked in the [team hierarchy](../agents/README.md), [roster](../agents/manifest.json) and [versioning procedure](worker-versioning.md). Actual live task status and owner action requests remain private.

AI-assisted workflow: review the brief → assign stable requirement IDs → agree interfaces → prototype against safe deterministic fixtures → produce documentation and commit-specific test evidence → obtain independent receiver review → integrate approved changes. The team uses the strongest worker configuration actually supported and distinguishes requested settings from independently verified model identity. Each handover records the artifact, interface, reproducible steps, observed result and remaining risks; work is not marked fully accepted just because code exists. See [handover protocol](handover.md) and [requirements matrix](requirements-matrix.md).

## What was actually produced and checked

The initial design and implementation on 25 December created:

- Independent deterministic simulated DHT22/BME280 sources and explicit fault behavior; simulated traffic-light command adapter.
- Local Python/FastAPI service, SQLite time-series storage, bounded analytics, validated revisioned thresholds and one ventilation decision.
- Locally served ClassPi browser UI consuming those API fields.
- Isolated weather and MQTT parsing/cache/worker logic, safe disabled/unconfigured defaults, and mock-first reproducible build/test/deployment scaffolding.
- Component descriptions explaining actual operation, constraints, tests and extensions, plus the integrated [technical guide](technical-guide.md) and [README](../README.md).

The recorded mock benchmark on the committed application candidate was **73 locked Python tests + 24 subtests passing on each of Python 3.12.16 and 3.13.5 in the cloud**, 6 JavaScript logic tests passing, local HTTP/entrypoint and isolated CLI stop/restart/persistence/settings checks passing, and lint/format passing at the recorded check. This demonstrates actual simulation code behavior, not physical measurements. See [mock sensor evidence](evidence/2026-12-25-mock-sensors.md) and [deployment/QA evidence](components/deployment.md).

The earlier independent cloud browser attempts remained blocked by an unavailable executable and denied authorized temporary pinned download. Later Kiwi cloned public candidate `addfe05b8054071399bdb188b19f40a9a333e1b2` on an actual ARM64 Raspberry Pi, successfully installed its pinned project environment, started the foreground read-only MOCK dashboard and accessed it from a real Windows desktop on the local network. Chrome rendered the overview, history/statistics and disabled settings; stop/restart retained and extended the simulated history. See [actual Pi mock evidence](evidence/2026-12-25-pi-mock-install.md). This shows functioning software on the existing Pi and one desktop client, not real measurement or a full browser/mobile acceptance pass. Independent fresh partner Lite install, actual systemd/headless boot, mobile/full classroom LAN/browser, physical sensor/LED operation, approved weather and school MQTT and final release remain unverified. The current service refuses live mode and its default integrations stay disabled/unconfigured. The owner will wire and observe real hardware only once exact parts and safe wiring are confirmed.

## Academic honesty and final delivery

Each documented test must identify the artifact/version, method, environment, actual observed result and untested scope. Mock readings are clearly labeled and are never presented as real classroom data. A successful GPIO command would still not prove the physical LED lit. AI assistance and its limitations will be explained in the demonstration; an explicitly labeled fallback is acceptable only as such, not as evidence of live operation.

The public repository is for reviewed project source and public-safe documentation. Detailed actual conversation files, credentials, unrelated personal information, internal/private links and live operational state are excluded from public delivery. The dated private AI logs will be supplied separately through the teacher-approved route. The marketplace target is 29 January 2027; final acceptance evidence and both students' understanding are still required.
