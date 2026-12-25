# Smart Classroom — dashboard UX specification

**Design v1.0 · 25 December 2026 · Kohaku (Dashboard & UX)**  
**Status:** Proposed for cross-team review; implementation and all device tests pending.

## 1. Product and users

Build the **classroom monitoring dashboard**, not Kiwi's separate agent mission-control HQ. Students and teachers should be able to open the Pi's local web page on a phone or desktop and understand room conditions, ventilation guidance, measurement reliability and historical trends without specialist knowledge. The presentation should be attractive, quick to understand and based on real observations; the project owner must be able to explain it.

Primary goals:
- At a glance: Should we ventilate, and why? What do the two sensors actually measure? Are the readings current?
- In a few taps: Compare independent trends over time, see meaningful statistics and understand gaps.
- For authorized configuration: Review and adjust ventilation thresholds safely and see the confirmed result.
- During faults: Keep useful local monitoring available whenever the Pi service is reachable; acknowledge missing, stale or disconnected sources rather than making them look healthy.

## 2. Information architecture

Use one responsive, locally served web application. Three primary views/sections share persistent project title, mode, connection/freshness indicator and navigation. Actual local address and classroom/group label come from verified configuration; do not hardcode a school location or group.

| View | Contents |
|---|---|
| Overview | Ventilation recommendation + reason, LED command feedback, independent sensor values, outside weather (Open-Meteo), selected recent history preview, compact system-health summary. |
| History | Metric selector (temperature / relative humidity / pressure), sensor series selection, time range (1h / 24h / 7d / 30d when supported by data), interactive chart, displayed period and exact statistics, gaps/quality indicators. Pressure only offers BME280 among the mandatory sensors. |
| Settings | Current authoritative ventilation thresholds and other ratified settings, editable only if authorized; validation, save/cancel, conflict/error feedback. Diagnostics accessible from Overview and Settings: read timestamps, sensor faults, controller/LED command, local service, MQTT and weather independently. |

### Desktop layout — proposed, not final artwork

A centered fluid 12-column dashboard with modest gutters; main navigation on the top bar and all essential content visible without requiring a narrow sidebar. At typical 1280px width:

```text
┌──────────────────────────────────────────────────────────┐
│ SMART CLASSROOM   Overview  History  Settings   [MODE]  │
│ Classroom/group (if known)          Last status refresh  │
├─────────────────────────────────┬────────────────────────┤
│ Ventilation recommendation      │ Outside weather        │
│ RED / YELLOW / GREEN / UNKNOWN   │ Last update, source    │
│ Text + reason + data confidence  │                        │
│ LED command state (separate)    │ Local/integration health│
├─────────────────────────────────┴────────────────────────┤
│ Independent sensor comparison                            │
│ DHT22 °C / % RH      BME280 °C / % RH / hPa               │
│ Individual timestamp, quality, fault/stale information    │
├──────────────────────────────────────────────────────────┤
│ Room history   Metric/period   [Open detailed history]   │
│ Dual sensor lines, labeled axes, gap indicators           │
└──────────────────────────────────────────────────────────┘
```

### Mobile layout

At 360–390px, stack in reading order: header + mode/network state; ventilation; LED command; sensors; history preview; weather; health. Sensor panels remain clearly named; stack if a comparison grid makes numbers or labels cramped. Use an easily reachable three-item nav/section switcher with focus management. Time ranges and metric selectors wrap or scroll within their own controls, never force horizontal page scrolling. Detailed charts occupy the available width with tap/focus tooltips. On small screens collapse secondary diagnostics under a clearly labeled control, not critical faults. No hidden actions on hover only.

## 3. Visual direction (provisional)

A modern, calm environmental-monitoring instrument: generous spacing, readable numerals, compact cards, understated borders, and restrained color. Start with a light, neutral background and high-contrast ink; use stable distinct sensor-series colors (e.g. blue and violet) with line/marker differences and direct legend labels. Reserve green/yellow/red for semantic ventilation states and pair colors with icons/text; gray plus explicit text marks unknown/stale. Use restrained animation (loading indicators only if useful, reduced-motion respected). Base type at least 16px, normal readable labels, large tap targets; units adjacent to numbers. No custom mascot, logo, school branding, fixed room name, mandated language, or final palette until owner preference is known. Keep labels centralized for possible German/English localization. Use responsive CSS, local SVG/CSS symbols and locally bundled chart assets; no CDN fonts, analytics or unnecessary external network requests. Optional alternate theme after baseline.

## 4. Live overview and truthful status

### Provenance and freshness

- Permanent, textual mode label driven by the server's reported mode: **LIVE** only for confirmed live mode, **SIMULATED / DEMO DATA — NOT REAL MEASUREMENTS** for mock mode. Display prominently in all sections/screens and captured demo evidence, including historical data. If mode is absent or not trusted, show **Mode unknown** rather than LIVE. Never blend unlabeled simulated and physical histories; require provenance/filtering or isolated stores.
- Distinguish source measurement time (UTC timestamp displayed in configured/local classroom time, with date and zone available), server/last-response time, and browser connection. Do not equate browser polling with sensor sampling.
- Backend supplies sample/metric quality and freshness/fault status; display each independently, including reasons where available. Do not decide a reading is fresh solely because its numeric value exists. A last-known value can remain in subdued styling with an explicit stale/last-measured label and time; an unavailable value is shown as an em dash plus text, not zero. Invalid/nonfinite input never appears as a real value.
- While visible, poll the existing status endpoint at a conservative, configurable ~5–10s interval; no multiple overlapping in-flight requests or per-view sensor reads, pause when tab hidden, refresh on focus and offer a retry. On failed request, keep last successful readings clearly labeled and show a distinct local-connection warning with the last successful refresh time. If no usable status exists, show loading/error, not green or a fabricated dashboard. Cancel stale requests on navigation if needed.
- Display DHT22 temperature (°C) and RH (%), BME280 temperature (°C), RH (%) and pressure (hPa) as independent named channels with quality/times. Do not silently average, merge, or substitute one sensor for the other. Any difference or calibration correction must be labeled with its origin and not replace required raw measurements.

### Ventilation and LED

One backend-computed recommendation is the single source of truth (same decision as the LED controller). Do not duplicate its threshold logic in JS. Card combines text, icon, semantic color and backend reasons, e.g. **Ventilate now / Consider ventilation / Air conditions OK / Unavailable**; exact level enum and reason semantics follow the accepted API. Show decision freshness/quality, computed time, and explanation of thresholds if known. A stale/invalid recommendation is a **last known** recommendation, visually de-emphasized; no current green in a fault or unknown state. A degraded source is explicitly identified. Do not imply CO₂ was measured unless a real identified CO₂ sensor is integrated and its unit/quality verified.

Separate three concepts:
1. **Recommendation** — desired level and decision ID from Shigure.
2. **LED command** — write status, associated decision ID and last write time from Hotaru/backend. If decision IDs differ, say pending / command belongs to an older decision; never present it as applied to the latest recommendation. Show failed/unavailable commands distinctly. Write succeeded means only GPIO command succeeded, not proof of illumination.
3. **Physical LED observation** — only independently observed during wiring/hardware QA by the project owner; not inferred by the UI. Do not show actual physical color as verified without a real observation/input contract. Default visible wording: **Physical illumination not independently verified**.

### Weather and diagnostics

Weather is an outside, separately sourced panel, labeled Open-Meteo with configured location, model valid time and fetch time, and freshness/status; the model valid time is not a physical sensor observation. Include source attribution. Show cached/stale conditions or unavailable location, without pretending old/absent data are current. Internet loss does not mask local measurements or ventilation. MQTT shows disabled/not configured, connecting/offline/failed or healthy only as reported, with last acknowledged publication if provided; do not display credentials, invented group/broker details or conflate a broker failure with local monitoring failure. Device/measurement/LED/network statuses are separate, expandable and human-readable. No web SSH controls, arbitrary diagnostics command execution, public internet exposure or credential settings.

## 5. History and analytics interactions

- Explicit selected metric, sensor(s) and period; labels and axis units match active metric. Defaults proposed: temperature, both sensors, last 24h or available history; clear when selected range lacks coverage. Temperature and RH use independent DHT22 and BME280 lines, pressure uses BME280 only. Do not plot incompatible units on the same axis.
- Use bounded server history buckets; do not fetch every raw row on long ranges. Query on period/metric/series change and refresh only at reasonable intervals when viewing a rolling range, independent of status polling. Show server bucket size / aggregation (e.g. mean of samples) so a 7-day view doesn't look like individual raw points. Plot no point for null/empty buckets; break lines across missing or invalid observations, don't interpolate or invent continuity. Distinguish partial coverage and missing sensor series. Preserve min/max excursions through optional range/tooltip where the contract supplies them.
- Show a clear tooltip on pointer/tap/keyboard focus: sensor, date/time range, metric, value(s), unit and count. Offer chart legend/series toggles using text labels + contrasting marker styles. Provide an accessible text/table equivalent for displayed summary and selected points. History is still useful if the sensor is currently offline; historical data do not imply live health.
- Show min, max, mean, sample count per sensor for the selected period, ideally using the authoritative API summary. If deriving a mean over returned buckets, use sample-count-weighted mean only when the server guarantees the necessary bucket semantics and precision; never average bucket averages without weighting. Missing values are excluded, not zero. For zero valid values, display unavailable/no measurements with count 0. Distinguish raw vs aggregated view and note coverage/quality limitations. Loading, no history yet, partial history, stale network response and API error each get explicit text and retry path.
- Optional CSV export, custom date range, or advanced chart interaction only after mandatory chart/history/statistics and reliable LAN usage are accepted. No export of identifiers/secrets beyond intended readings.

## 6. Settings behavior

GET loads current authoritative settings and revision. Show only supported schema fields: thresholds with units and clear wording (yellow/red transition, optional hysteresis or sample delay if accepted), and any additional ratified settings. Do not invent threshold values, medical interpretation, CO₂ levels or assumed location. Show backend values exactly as validated. Clarify that threshold changes affect one shared ventilation policy, not sensor readings themselves.

Editable vs read-only authorization must be agreed by Kiwi/Shigure: read-only for general visitors; no unauthenticated write assumption. Shigure proposes `writes_enabled` plus an admin bearer token from approved owner configuration: if accepted, prompt for a token only when an authorized settings write is needed, keep it in page-session memory only, and never store it in local/session storage, source, URL, logs or rendered output. With writes disabled, show read-only settings and a meaningful explanation. Use labeled controls with inline accessible field errors; client validates for usability only, server remains authoritative. Maintain unsaved draft, explicit Save and Cancel/Reset-to-loaded-values; disable concurrent saves and never claim changed config before PATCH confirms new revision. For backend validation error retain draft and show exact field feedback, for stale/conflicting revision reload current settings with clear prompt and avoid overwriting someone else's update, for network failure keep draft and offer retry. On confirmed save display new authoritative state and revision/time and refresh status; wait for newly computed recommendation rather than predicting LED change locally. Confirm readability without leaking credentials, private locations or tokens in public assets/logs.

## 7. API integration — draft alignment, no unilateral schemas

Routes agreed for v1; detailed params, enums, schemas, authentication, statuses and error response semantics remain Shigure's versioned API handoff. Kazane owns weather/MQTT details.

| Route | UI intent and expected semantics |
|---|---|
| `GET /api/v1/status` | Mode and server time, separately named sensor samples (captured time, status, measurements with metric/value/unit/quality and error information); computed ventilation decision ID, desired level, reasons, quality/time; LED command decision ID/write status/last write; weather and MQTT health separately. Use authoritative stale/missing and provenance indicators, not guessed enums. |
| `GET /api/v1/history` | Range, selected metric/series, bounded UTC timestamp buckets or raw data per server contract. Mean/min/max/count, unit, missing buckets (null/count=0), aggregation/coverage and provenance; exact range, boundary alignment, limits and query keys from API handoff. |
| `GET /api/v1/settings` | Authoritative supported fields, revision/validation rules and permission information per accepted policy. |
| `PATCH /api/v1/settings` | Validated changes and appropriate revision/conflict behavior. Requires authorized configuration access; success returns authoritative revision/settings or documented refetch; failed validation/network/conflict never shown as saved. |

Latest draft field alignment (future acceptance required; not yet the final schema):

- Status: Shigure proposes `mode`, `server_time_ms`, sensor sample array (`sensor_id`, `captured_at_ms`, `status`, `measurements[]` with `metric`, `value`, `unit`, `quality`, and `error_code` where applicable). Separate `health.sensors` freshness (`never|fresh|stale`) and `last_attempt_at_ms`, `last_valid_at_ms`, `age_ms` differentiate fresh attempts from valid usable values. Ventilation fields include `decision_id`, `desired_level`, `reasons[]`, `quality`, `computed_at_ms`; LED includes `decision_id`, `write_status`, `last_write_at_ms`.
- History: draft query `metric`, `from_ms`, `to_ms`, optional comma-separated `sensor_ids`, `bucket_ms` integer or `auto`. UTC half-open intervals [from, to), buckets aligned to requested start, each bucket `start_ms`, `end_ms`, `count`, `min`, `max`, `mean`; empty `count=0` and stats null. Prefer accurate period-level aggregate and count; if only bucket averages are available, weighted aggregation requires valid counts and sufficient precision. Await provenance and server bounds.
- Settings: draft GET returns revision, ventilation threshold config, read-only sampling and `writes_enabled`; PATCH includes current revision and partial ventilation object, returns full revised snapshot, conflict 409. Authorization disabled/missing/incorrect-token handling follows final contract.
- Kazane proposes `weather.status` (disabled/unconfigured/unavailable/fresh/stale), source, configured location, `observed_at_ms` model valid time, `fetched_at_ms`, values (temperature, RH, apparent temperature, weather code, precipitation, wind speed) and error code; `health.mqtt.status` (disabled/unconfigured/connecting/connected/disconnected/error), last attempt/ack/error and skipped count. Separate integrations from device/sensor status, no client-side Open-Meteo fetch.

Proposed cross-team checkpoints before implementation: decide freshness enum/age limit and timestamps, sensor measurement/metric mapping, mock/live history separation, units/safe display precision, decision/LED IDs and command-status values, weather/cache status mapping, history range/bucket limits and accurate overall stats, settings editable authority/revision/errors. A stable decision ID mismatch is a pending/older write, not proof of a fault or actual illumination. Renamed or new fields require handover agreement and mock fixtures; no route/field change in UI without Shigure and affected agents.

## 8. Testable usability and reliability gates

These are proposed acceptance cases, **not completed test results**. Kohaku accepts Koyori's proposed requirements matrix v1.0 as a design contract (25 Dec 2026), including SC-003/SC-005 ownership and related UI support gates; observed implementation evidence remains NOT VERIFIED. First run deterministic mock fixtures and screenshot browser views, then repeat applicable checks against the same reviewed release on actual Pi with the owner's LAN devices, reporting separately. Ritsu records physical LED observations and system acceptance. Measure actual render/network timings on Pi; no invented performance results.

| Case / requirement ID(s) | Expected, observable pass |
|---|---|
| Phone and desktop layout (SC-003) | Test 360×800 (also 320px narrow if feasible) and 1280×720 or larger; no horizontal page overflow, clipping of major readings, controls or labels; nav and ventilation visible; mobile controls comfortably tappable (target ≈44px). |
| Keyboard/accessibility (SC-003) | Logical tab order, visible focus, meaningful labels, no hover-only chart details, text/marker alongside color, reduced motion; legible contrast (target 4.5:1 normal text), screen-reader meaningful status/summary and form errors. |
| Simulated provenance (SC-005, SC-006, ENG-002) | Mock API fixture with plausible numbers prominently marked simulated across Overview/History/Settings; no LIVE label; no unlabeled real/mock mixing. Unknown mode safely identified. |
| Normal independent sensors (SC-001, SC-003) | Five mandatory channels with correct named sensor/units, independent timestamps; labels, chart series and stats match fixture; no silently fused readings. |
| Sensor fail or stale (SC-001, SC-007, ENG-002) | One sensor missing/stale marked individually; other healthy readings remain usable. All invalid/stale gives unknown/unavailable recommendation; never falsely green. Show last-known timestamp and quality where applicable. |
| LED parity and failure (SC-007, ENG-001) | Render desired recommendation ID vs command status and timestamp separately. Matching success says command sent, not physical color verified. Older command shows pending/old, failed or unavailable explicitly shown; physical LED check recorded separately by owner/QA. |
| Network loss/recovery (SC-003, ENG-002) | While showing readings, fail status request(s); last-known data clearly stale/offline, last successful refresh visible, no false LIVE-current indication. Retry/recovery restores confirmed state; no initial fabricated values or overlay hiding fault. |
| History paths (SC-005, SC-006; supports SC-004) | Switch all supported metrics/periods/series; no pressure offered for DHT22; charts respect units/gaps/bucket size; weighted summary or backend exact stats match known fixtures (including unequal bucket counts). Empty/partial/error paths give clear explanatory UI; controls function via tap/keyboard. |
| Settings paths (SC-007, ENG-002) | GET defaults shown, permitted valid PATCH reflected only after confirmation and refresh; invalid draft kept with field errors, conflict/network failure not saved, duplicate save prevented; unauthorized visitor cannot change settings. No threshold/LED assumption. |
| Weather/MQTT fault independence (SC-008, supports SC-009, ENG-002) | Weather cache stale/error and MQTT disabled/offline states distinct; local sensor values, history and ventilation remain usable. Wrong or missing group/location never invented. |
| LAN / local assets (SC-003, supports SC-002, ENG-002) | On Pi, load same reviewed build via ordinary phone and desktop browser using agreed LAN address; network unavailable to internet but local network working: no CDN asset dependency; charts and local monitoring still function. Verify browser on both devices, tested address and commit documented by Ritsu. |

## 9. Development scope and handoff (design)

Implementation will own `web/`, with files and local asset bundle coordinated with Shigure and Ritsu. Plan: accept API/requirements/integration handoffs → build labeled fixture UI → reproducible browser checks → real Pi/LAN smoke and failure-state evidence → review and correct returned issues. No dependency or production deployment changes made during this design task.

**Handoff ID:** UX-DESIGN-v1.0 — Classroom product UX proposal  
**From / To:** Kohaku → Kiwi, Shigure, Kazane, Ritsu, Koyori  
**Status:** proposed (request review; no silent acceptance)  
**Requirement IDs:** SC-003, SC-005 (Kohaku accountable); SC-001, SC-002, SC-004, SC-006, SC-007, SC-008, SC-009, SC-017, ENG-001 and ENG-002 (UI supporting evidence/gates, accountable leads per Koyori's matrix).  
**Artifact:** `docs/ux-spec.md`, design v1.0 (25 Dec 2026; no commit by specialist).  
**Contract:** Four v1 REST routes above; independent measurements, UTC timestamps, units, quality, truthful mode/provenance and decision/LED feedback. Exact schemas and permissions pending acceptance; no API renamed.  
**Review:** Read this file and compare routes and states to accepted API/requirements/integrations handoffs. Review IA and test matrix; explicitly accept or return issues/required changes to Kohaku via Kiwi.  
**Evidence:** Design and test plan written from school brief, all-hands decisions, v1.5 baseline, Koyori's requirements matrix v1.0 and Shigure/Kazane draft interfaces. No UI, browser, simulated measurement, hardware, deploy or LAN test run; no result claimed.  
**Open decisions/risks:** exact schema and authority, history/provenance policy, integration settings/broker/location, owner visual/language preference, real hardware and device tests. Optional extras cannot delay mandatory baseline; existing safe design can progress before preferences arrive.  
**Receiver acceptance:** Pending review by named receiving roles. Update via handover record after explicit acceptance.
