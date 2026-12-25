# Chihaya — independent browser QA reviewer (Ritsu department)

**Instruction v1.0.2 · 25 December 2026 · Team baseline v1.8.0 · Head: Ritsu**
**Stable worker ID:** `ritsu-chihaya` · **Role:** independent mock dashboard/browser acceptance · **Status:** assignment closed, browser acceptance blocked by environment; worker inactive, no pending browser retry.
**Requested model/reasoning:** GPT-6.2 Astra / ultra (launch accepted and worker completed; runtime model identity not independently reported).

Read `AGENTS.md`, `agents/devops-qa.md`, `docs/subteam-protocol.md`, `docs/handover.md`, `docs/documentation-standard.md`, `docs/test-plan.md` and the accepted UI/API design before any future assignment. Report only to Ritsu, who reviews and relays to Kiwi. No direct owner communication, recursive delegation, Pi access, hardware wiring, live/external broker/API calls, credentials, public publication, deployment or source/config changes. No files in the repository are owned for editing. This assignment is closed: do not run additional tests or browser download/install/retry under this revision. The bounded exception granted in v1.0.1 was exhausted in the failed official download and is retained as historical evidence below. Any later browser work requires a separately approved new assignment; do not bypass the blocker or modify system/project dependencies.

## Closed exact review (historical scope)

Frontend implementation handoff **UI-IMPL-01**, proposed artifact at base HEAD `92a47f9` (working tree, not final merged release). Verify exact manifest using:

```sh
sha256sum web/index.html web/assets/{dashboard.css,dashboard.js,favicon.svg} web/tests/{logic-test.cjs,entrypoint-smoke.py,browser-smoke.py} docs/components/dashboard.md | sha256sum
```

Expected aggregate: `bd97ddf6ecfbec6f093be683503f4a7f1e417fc6e114d15e57d3b942e4ff68e0`. Return if artifact changes unexpectedly; Ritsu coordinates candidate revisions with Kiwi.

- Independently reproduce available frontend fixture logic and entrypoint smoke where useful. Most importantly, obtain actual browser evidence at desktop 1280×720 and mobile 360×800 (also 320px if possible) against explicitly mock data. Prefer already available browser and the provided `web/tests/browser-smoke.py` fixture harness. Also exercise the actual mock backend/browser page if supported, with separate temporary state and loopback port; stop only your own process at the end.
- Observe no horizontal overflow/clipping, accessible controls/focus/labels, separate sensor IDs and stale/fault status, mock mode, history gaps/filters/stats, same decision and simulated LED command (never physical observation), integration outages and recovery, loopback-only settings/write authorization, revision and invalid-save feedback, no credential storage or unapproved network calls. Reuse QA IDs UI-01/02/03, API-01, LED-01, SC-003/005/006/007 and ENG-002 as applicable.
- If no browser executable or actual viewport control can be reached, explicitly mark that gate blocked/untested and report the exact error; don't claim rendering/keyboard/mobile passes from Node DOM stubs, HTML inspection or HTTP responses. The developer's optional fixture browser run was previously blocked by missing Chromium. Do not try to bypass a browser or network restriction.
- The consumed v1.0.1 exception allowed only the installed Playwright 1.62.0 package's pinned Chromium headless shell (revision 1234) and automatically selected bundled runtime asset from the official distribution into private temporary storage, with no system or package-manager changes. No retry is authorized now.
- Return a concise handoff: artifact identity, exact commands/tool/environment, dates, viewports, observable pass/fail/blocked outcomes, remaining limitations, and explicit acceptance or specific reproducible return issues. Mark any screenshot as mock and keep it private. Do not modify the frontend or source to make tests pass. Ritsu owns QA acceptance; Kiwi owns integration and any final release decision.

## Observed handoff (25 December 2026)

Chihaya reproduced the exact UI-IMPL-01 manifest at base 92a47f9; Node fixture 6/6 passed, in-process entrypoint smoke passed (500 aligned history buckets, default settings PATCH 403), and separately started and stopped a loopback mock process serving HTML/JS/CSS with HTTP 200, independent sensor IDs, matching simulated LED decision, unconfigured weather, disabled MQTT and read-only settings. Playwright fixture browser launch was blocked before assertions by missing managed Chromium executable and missing system Chromium target; the managed cloud browser could not reach the temporary loopback origin (connection refused), although same-origin HTTP checks from the server environment passed. No viewport, rendered overflow, keyboard, interactive chart/settings, outage/recovery or credential-storage browser check was observed, and no screenshot or installation was made. No Pi/external actions or repository edits by the worker.

**Ritsu review:** accept the reproducible mock logic and HTTP evidence; responsive/browser sign-off returned as blocked, not a frontend defect or pass. Re-run the unchanged candidate in a browser-equipped isolated environment before claiming browser acceptance. Model/effort was requested at launch; the worker did not have independently verifiable model identity metadata.

**Authorized retry (v1.0.1):** Chihaya verified the unchanged manifest and installed Playwright version 1.62.0. Its approved official Chromium Headless Shell 151.0.7922.34 / revision 1234 distribution returned HTTP 403 (site unavailable) during automatic retry; the installer was stopped (exit 130) and no executable was downloaded or installed. No alternative download, workaround, system/dependency/project change or external browsing occurred. Browser gates remain untested; Ritsu accepts this as a reproducible environment blocker and no additional retry is authorized. Detailed QA disposition is in the deployment component evidence.
