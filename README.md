# ClassPi — Smart Classroom

Raspberry Pi 4 classroom environmental monitoring and ventilation guidance.

**Development status:** planning and mock-first implementation; physical sensor and school MQTT acceptance still pending.

## Target features
- Independent DHT22 and BME280 readings (temperature, relative humidity, pressure where supported).
- Headless operation, responsive local dashboard, durable time-series history and analytics.
- Adjustable ventilation recommendation shared by the dashboard and physical LED traffic light.
- Open-Meteo weather and configurable raw MQTT publishing.
- Reproducible uv-based installation, SSH maintenance and automated tests.

## Team workflow
Project implementation is organized into hardware, data/backend, UX, integrations, QA and requirements tracks with reviewed handovers. Mock data is clearly labeled, and physical hardware results are separately verified.

- [Engineering team and hierarchy](agents/README.md)
- [Versioned worker roster](agents/manifest.json)
- [Worker versioning and change procedure](docs/worker-versioning.md)

## Installation
The installation procedure will be completed and tested on a clean Raspberry Pi before release. No working deployment is claimed yet.

Marketplace milestone: 29 January 2027.
