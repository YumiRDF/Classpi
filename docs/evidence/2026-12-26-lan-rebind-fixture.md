# ClassPi LAN rebinding fixture — candidate v0.1.1

**26 December 2026 · Kazane → Shigure / Ritsu / Kiwi · KAZANE-SUG-001 / INT-L04**

Scope: isolated mock-only policy and regression fixture; no installation/deployment, real profiles, system commands, network sockets, GPIO or school/external access. Requirement IDs SC-002/003/010, ENG-002. Kiwi authorized this bounded candidate; independent receiver review still required.

## Why this was needed

[Actual local-dashboard evidence](2026-12-26-local-dashboard.md) verified the existing Pi's `raspberrypi.local:8080` bookmark on the home network in MOCK mode and the running launcher binding one private IPv4. A name can resolve after a network move while the old service still listens on the previous address. This fixture models a defensible future rebind; the actual Pi and its startup session were not changed. The earlier possible alias was not tested/deployed. See [integration contract rev3](../integration-contract.md), section 4.1.

## Changed files (candidate)

- `src/smart_classroom/integrations/lan_rebind.py` — pure policy and serialization of one rebinding plan, logical authorization vs settle window, explicit observed outcomes, bounded monotonic snapshot expiry and timed permission checks; no live adapter.
- `tests/unit/test_lan_rebind.py` — synthetic snapshots and actual app mock ASGI lifespan, collector lease rejection, temporary SQLite content/settings/history assertions; no live bind.
- `docs/integration-contract.md` — design revision 3 (observed hostname, proposed transition/freshness contract, categorical no-wildcard rule, INT-L04 and receiver handover).
- This evidence record.

Baseline implementation files taken from the integrated ClassPi mock source; no runtime source, app settings/API, service, launcher or schema outside the two new Python files changed. Exact SHA-256 for the unchanged app, collector, storage and settings files are recorded below along with new artifacts. No public commit or owner-approved release claimed.

## Independent reviewer return and corrected scope

Ritsu returned unchanged candidate v0.1.0 (39 targeted tests, full 112 tests + 24 subtests on each supported Python version): trusted HOME snapshot generation 1 at 0ms, no further observations, then claim at 600,000ms did not withdraw ongoing LAN authorization. Explicit failure input already worked; observer silence had no expiry. Revision v0.1.1 retains that original artifact, all 39 prior test cases and existing data/lease checks, adds capture-time freshness and 14 extra tests including exact expiry and lifecycle recovery. Valid trusted observation age is measured at acquisition, not delivery, using the same injected monotonic clock. The default 30,000 ms snapshot max age and 200 ms settle are fixture values only; configurable age must exceed settle time and be <=60,000 ms. Expire exactly at age >= limit, including complete observer silence; timed logical authorization and explicit watchdog tick, claim and prestart revalidation all evaluate expiry. Invalid or regressing clock clears trust and raises. New valid acquisition of the same effective binding refreshes age without a restart or settle extension.

This is a peer-review correction, not evidence that an actual timer or firewall is installed. A deployment adapter must independently schedule/check watchdog deadlines even without events, collect fresh authoritative observations, immediately fail closed if the observer/clock/guard fails, enforce ingress independently, and serialize verified stop/start. The policy cannot schedule watchdog ticks or revoke traffic itself.

## Reproducible checks and actual observed outcomes

Run in a reviewed checkout with its locked development environment, Python 3.12/3.13 as available; the tests create isolated temporary state only. Use `PYTHONPATH=src` to make the tested source unambiguous.

```sh
PYTHONPATH=src python -m pytest -q -p no:cacheprovider tests/unit/test_lan_rebind.py
PYTHONPATH=src python -m pytest -q -p no:cacheprovider
ruff check src tests
ruff format --check src tests
node --test web/tests/logic-test.cjs
```

| Observed run | Result |
|---|---|
| Targeted policy and actual app mock-lifecycle fixtures, Python 3.12.16 | 53 passed (39 retained + 14 expiry cases), one pre-existing FastAPI/Starlette test-client deprecation warning. |
| Full existing safe-collection Python test suite + new fixture, Python 3.12.16 | 126 passed, 24 subtests passed; same warning. |
| Ruff check and formatting for src/tests | All checks passed; 22 files already formatted. |
| Existing Node DOM-logic tests, Node 24.24.0 | 6 passed in the reviewed isolated checkout; unchanged API-contract fixture present. |
| Full safe Python regression, CPython 3.13.5 | 126 passed, 24 subtests passed; same warning. Reused the previous isolated locked Python 3.13 environment; verified imports resolved to the v0.1.1 fixture source. No package download, target connection or Pi install in this revision. |

Fixture assertions include:

- Exact approved local profile/interface and one assigned RFC1918 IPv4; no wildcard, virtual or mismatched interface, unknown profile, competing link, ambiguous addresses, IPv6/CGNAT/public/link-local/malformed address. Unknown/failed/offline inventory yields loopback.
- Trusted generation ignores repeated/reordered observations, identical binding never extends the settling window, two varying approved DHCP addresses coalesce into one stable transition. No logical authorization of an old LAN address during changes or in-flight plans. Revalidation rejects stale plans after stop; a race during start is recorded without reauthorizing the stale target.
- **Actual in-process ClassPi mock app**: 8 startups including initial loopback, home, offline fallback, school, stable DHCP renewal, guest fallback, a known synthetic failed-target recovery to loopback, then recovered approved binding. 7 handoffs followed by one final graceful shutdown. Attempt to run a second app using the same state is rejected by the real existing collector lease on each handoff. No new startup sample from duplicate/old/unchanged/ambiguous events when existing loopback is already correct. The same temporary database retains exact prior raw rows across starts, 16 sample attempts and 40 measurement rows total, settings revision and values unchanged, independent per-sensor history, SQLite integrity check OK. No real sensor or MQTT publication.
- 14 new expiry cases: original long silence reproducer and exact boundary, duplicate/reordered evidence cannot refresh, fresh same binding refresh without restart, delayed acquisition uses original timestamp, expired/future/retrograde input rejects trust, target expires during settle or in-flight before/after start, bad monotonic policy clock closes trust, bounded age configuration (4 bad values). A second **actual in-process mock app** fixture observes silence, immediate logical denial and one loopback replacement, stale/expired duplicate rejected with no new startup sample, fresh approved recovery. Across 4 startups, exact previous SQLite rows and unchanged settings survive (8 sample attempts/20 metric rows), active lease rejection, integrity check OK. No actual network/firewall or service hook.
- Known start failure can recover only to loopback with existing state; no same-target retry storm. Unconfirmed start/stop blocks further starts, never reports a healthy collector. No recovery of an old unauthorized LAN binding.

The 200 ms debounce and 30 s freshness bound are fixture values, not measured NetworkManager timing. No actual observer heartbeat or watchdog scheduler is provided. The policy's logical LAN authorization is **not** an enforced firewall, nor does the fixture prove actual network isolation. Real deployment requires a trusted local observation adapter, immediate effective ingress denial including in-flight changes, independently verified ordered service stop/start/lease and rollback, approved home/school profiles, target DHCP/peer isolation and mobile tests, and separate owner-approved cold boot. Until then keep existing foreground setup and only report actual observed home access.

## Review and rollback

Reproduce tests at the exact reviewed candidate, inspect source for state-dir and lease preservation, review logical authorization vs actual target ingress boundary, no live activation. These files are isolated from the entrypoint, so to reject/roll back the candidate restore the last independently approved files (v0.1.0 was returned and is not an accepted rollback baseline), or remove the two isolated candidate-only Python files and restore the preceding pre-candidate integration contract and evidence status; no OS/service/database migration or recovery is needed. The real systemd service template remains loopback by default. A future applied adapter will require its own versioned operational rollback and actual verification evidence.

### Candidate identity (SHA-256)

```text
97cdc1744e795bf1abbc7abc026254dd47a2f58c7e17260e5f3b9b3c86d95069  src/smart_classroom/app.py
ef07e7e1d19cca4e87da47c59fd142140f04ef3dab63ccb50f1a9b00217006d8  src/smart_classroom/collector.py
999f95b867a0e2eecd90a5ad06f1f27fef10905a1097e8b48aad510b6dd0a623  src/smart_classroom/storage.py
e1d1ad1ae929e63091fe6f197cb676fb75794ec6318c878cfe4102c30b2c1c22  src/smart_classroom/settings.py
ea70ead6152855925f5c3ff6db11fb43b2dfb8370362c15def0dd59898aae63a  src/smart_classroom/integrations/lan_rebind.py
1803ec34c39115b1140d0a92c292fb97ff73f90574bacdff00cc681383932221  tests/unit/test_lan_rebind.py
cae38ebe2a02084ee64f7eb74f77ce918ab969e5328a29456d904cad32849927  docs/integration-contract.md
bad6c3160717987b5683236ceef95d2e64147cad85c5b79c15ee6701006ae67a  uv.lock
```
