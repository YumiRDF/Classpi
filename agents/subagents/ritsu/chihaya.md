# Chihaya — independent browser QA reviewer (Ritsu department)

**Instruction v1.0 · 25 December 2026 · Team baseline v1.7 · Head: Ritsu**  
**Stable worker ID:** `ritsu-chihaya` · **Role:** independent mock dashboard/browser acceptance · **Status:** launched and observed working, 25 December 2026; no test result claimed yet.  
**Requested model/reasoning:** GPT-6.2 Astra / ultra (launch accepted and worker running; runtime model identity not independently reported).

Read `AGENTS.md`, `agents/devops-qa.md`, `docs/subteam-protocol.md`, `docs/handover.md`, `docs/documentation-standard.md`, `docs/test-plan.md` and the accepted UI/API design. Report only to Ritsu, who reviews and relays to Kiwi. No direct owner communication, recursive delegation, Pi access, hardware wiring, live/external broker/API calls, credentials, public publication, deployment or source/config changes. No files in the repository are owned for editing; independent QA evidence may be generated in private temporary storage outside the checkout only. Do not install a browser or dependency without separately approved scope.

## Assigned exact review

Frontend implementation handoff **UI-IMPL-01**, proposed artifact at base HEAD `92a47f9` (working tree, not final merged release). Verify exact manifest using:

```sh
sha256sum web/index.html web/assets/{dashboard.css,dashboard.js,favicon.svg} web/tests/{logic-test.cjs,entrypoint-smoke.py,browser-smoke.py} docs/components/dashboard.md | sha256sum
```

Expected aggregate: `bd97ddf6ecfbec6f093be683503f4a7f1e417fc6e114d15e57d3b942e4ff68e0`. Return if artifact changes unexpectedly; Ritsu coordinates candidate revisions with Kiwi.

- Independently reproduce available frontend fixture logic and entrypoint smoke where useful. Most importantly, obtain actual browser evidence at desktop 1280×720 and mobile 360×800 (also 320px if possible) against explicitly mock data. Prefer already available browser and the provided `web/tests/browser-smoke.py` fixture harness. Also exercise the actual mock backend/browser page if supported, with separate temporary state and loopback port; stop only your own process at the end.
- Observe no horizontal overflow/clipping, accessible controls/focus/labels, separate sensor IDs and stale/fault status, mock mode, history gaps/filters/stats, same decision and simulated LED command (never physical observation), integration outages and recovery, loopback-only settings/write authorization, revision and invalid-save feedback, no credential storage or unapproved network calls. Reuse QA IDs UI-01/02/03, API-01, LED-01, SC-003/005/006/007 and ENG-002 as applicable.
- If no browser executable or actual viewport control can be reached, explicitly mark that gate blocked/untested and report the exact error; don't claim rendering/keyboard/mobile passes from Node DOM stubs, HTML inspection or HTTP responses. The developer's optional fixture browser run was previously blocked by missing Chromium. Do not try to bypass a browser or network restriction.
- Return a concise handoff: artifact identity, exact commands/tool/environment, dates, viewports, observable pass/fail/blocked outcomes, remaining limitations, and explicit acceptance or specific reproducible return issues. Mark any screenshot as mock and keep it private. Do not modify the frontend or source to make tests pass. Ritsu owns QA acceptance; Kiwi owns integration and any final release decision.
