# ClassPi product refinement — UI-POLISH-01

**Owner:** Kohaku, Dashboard & UX • **Date:** 26 December 2026 • **Candidate:** local review, not deployed

## Scope and design rationale

The classroom-facing product (not Mission Control) now presents itself as a professional environmental instrument. Warm paper, quiet forest greens, dark matte ventilation panel, distinctive original airflow mark and restrained surface borders establish identity without school-specific claims. The recommendation is prominent while independent sensor readings, exact provenance and decision evidence remain legible. DHT22 teal/round and BME280 plum/square/dashed traces retain visual identification without relying only on color. Outdoor modeled data and connection health remain separate, not blended with the room. A local SVG weather icon is chosen from the reported WMO condition code; the interface does not infer a new weather reading.

No backend, API, threshold policy, storage, MQTT or hardware implementation changed. `GET /api/v1/status`, `GET /api/v1/history`, `GET/PATCH /api/v1/settings`, metric IDs/units and settings authorization remain as before. Mock/live, unavailable/stale/fault behavior, simulated or completed LED command versus independently observed physical illumination, gaps/nulls and authoritative history summaries are unchanged in meaning. Reason details show only existing recognized sensor IDs, metrics, and finite value/threshold or discrepancy/tolerance fields, never fabricated measurements. Axis tick precision now uses the interval between ticks so narrow actual ranges do not repeat indistinguishable labels.

## Localization and local assets

English defaults to `en` / English (UK) number/date formatting; German uses `de` / German number/date conventions, including decimal comma and localized dates. Native language selector updates visible static and dynamic labels, error/status/help copy, known backend reason/validation messages, label/aria text and `html.lang/title`. Unknown backend details remain original to avoid silently changing meaning. Sensor IDs, canonical values, server epochs, actual integrations and settings drafts are preserved. Only `classpi.ui-language` may be saved to localStorage; blocked storage falls back to in-memory choice. No credentials, sensor data or drafts are saved there. No translation service or external request is introduced.

Fonts are unmodified IBM Plex Sans and Space Grotesk regular/bold TTF assets with their original SIL Open Font License 1.1 copyright/license text in `web/assets/fonts/` (~624 KB total); system fonts are fallbacks. The ClassPi mark and weather symbols are original local SVG. No CDN, npm runtime, online font service, externally sourced image or tracking dependency is added. Files are served under the existing FastAPI `/assets/` mount.

## Actual verification (cloud environment, no physical hardware)

| Check | Observed result and scope |
|---|---|
| `node --check web/assets/locale.js` and `node --check web/assets/dashboard.js` | Passed. |
| `node --test web/tests/logic-test.cjs` | 8/8 passed with real JS/DOM stubs: earlier API/ventilation/LED/freshness/history/permissions regressions; German locale safety states, unchanged JSON values, draft and unknown-detail preservation, distinct narrow-range chart ticks. |
| `PYTHONPATH="$PWD/src" <locked-project-venv>/bin/python web/tests/entrypoint-smoke.py` | Passed actual FastAPI mock in-process: local index, locale JS, dashboard, fonts 200; independent sensors, mock LED, 500 aligned buckets, unconfigured weather/disabled MQTT, settings denied without configured admin. |
| Ruff check and format check `web/tests` | Passed. |
| Actual managed cloud browser desktop fixture | At 1348px document client/scroll width both 1348. Real candidate CSS/HTML/JS, synthetic same-origin REST mock fixture. Visually reviewed Overview and German History (two distinct traces and deliberate null gaps). Switched German/English, confirmed translated mock and simulated LED/physical caveats, localized readings 21,5 and 1.013,2 with original raw tooltips, read-only Settings (disabled edit), reload remembered selected language. |
| Actual narrow browser fixture | 360px and 320px iframe viewports (actual inner client widths 345px and 305px due to scrollbars). Both widths had equal client and scroll width for English/German Overview, and German History/Settings. Visual inspection showed navigation, source warning and recommendation wrapping cleanly; adjusted smallest header to separate status row. These are genuine Chromium narrow layouts, not physical phones. |
| Optional full scripted Playwright browser harness | Updated locale/resource and responsive checks; installed managed Chromium executable is unavailable in CLI. The interactive cloud browser observations above are real but do not substitute for every scripted case, keyboard/authorized mutation QA or true device/LAN tests. |

Preview used an isolated temporary non-production REST fixture with synthetic weather and mock history. The fixture is **not packaged in web/**, no authentic measurements or provider result is implied. Neither UI candidate nor fixture has been installed on the actual Pi or exposed publicly. Real phone and desktop over LAN, physical LED observation, actual sensors, external weather/school MQTT, device recovery/boot and independent accessibility/performance QA remain acceptance gates.

## Handoff

Kohaku → Kiwi for design/merge decision; Ritsu for independent browser/device QA; Shigure and Kazane for provenance and contract review; Koyori for updated bilingual product and AI-assisted development documentation. Review the isolated local commit and reproduce the tests before merging. Revert the candidate commit to restore the prior frontend; no backend/data migration or settings change is required. Do not copy development-only Mission Control graphics/chat into this product.

### UI-POLISH-02 narrow-phone refinement (26 December)

Independent review found the German 320px recommendation headline at y712–797. The separately versioned small CSS patch compresses the preamble and places refresh metadata below the recommendation on narrow phones, preserving the complete mock/live warning and all timestamps. At actual Chromium 320px-frame/305px inner viewport the German verdict measured y590–675, metadata below the hero at y1242, client and scroll width both 305, and the explicit mock warning remained visible. A small long-label wrap adjustment prevents the German recommendation kicker from overlapping the quality badge. Node 8/8, API smoke, Ruff and diff checks passed; the updated scripted narrow-browser assertion is written (CLI Chromium unavailable). No physical phone/LAN or Pi release. Independent Ritsu/Chihaya recheck requested.
