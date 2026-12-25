# ClassPi architecture decisions — mock MVP

**Status: design accepted; implementation begins in clearly labeled mock mode.**

- Python 3.12+ (Debian Pi compatibility to verify), uv, FastAPI + Uvicorn, one collector/writer, SQLite WAL, query aggregation at bounded ranges. No required network connection at startup.
- A sensor adapter's `read()` returns the exact sample shape in sensor-contract.md. Collector adds identity and mode, keeps independent measurements and attempts, persists UTC timestamps. Only valid finite numbers aggregate or publish.
- Backend is authoritative for persisted settings, per-metric history/statistics and shared ventilation decision. User-adjustable thresholds with hysteresis; safe yellow fallback and explicit quality for absent/stale readings, no claims of measured CO2.
- Browser consumes versioned /api/v1/status, /history and /settings, renders mock/live provenance, never silently interpolates missing data. Lightweight local frontend assets. Product frontend is not mission control.
- Weather and MQTT are independently managed integrations. Weather location unknown; MQTT remains disabled until teacher confirms all parameters. Integration failure cannot stop local samples, database or recommendations.
- Default sampling 60 seconds; three-period stale guard, no fixed destructive retention until rationale and sizing verified. Chart queries are bounded, include exact min/max/mean/count and explicit gaps.
- Operator configuration writes require an approved secure path/token and revision validation. Visitor dashboard remains read-only by default; do not transmit bearer secret over shared plain HTTP.
- Real hardware drivers and physical wiring validated only after exact modules are identified; the human owner wires. Initial MVP uses deterministic simulated adapters.
- Development in reviewed role-owned paths; uv lock and CI, local tests and explicit hardware-only release gates. Pi deployment only after reviewed mock MVP and safe wiring/setup. See test-plan.md and documentation-standard.md.
