# Evidence — AM2302 previous-conversion freshness candidate (fixture only)

**HW-FRESH-001 v0.1.1 (corrective review candidate) · 26 December 2026 · Hotaru → Shigure, Ritsu, Kiwi and Koyori.**

Accepted suggestion Hotaru-SUG-001 addresses a genuine requirement risk before writing a real driver. The [ASAIR AM2302 manual](https://www.aosong.com/uploadfiles/2025/04/20250417105409216.pdf), §5.1, says a read returns the prior conversion, so startup/after an idle interval (including ordinary 60 s capture cadence) must not use that frame as a newly measured result. The current [sensor contract](../sensor-contract.md) requires fresh data from this attempt and completion UTC timestamp; [actual app](../../src/smart_classroom/app.py) still explicitly prevents live mode. No live driver exists or is introduced.

## Candidate and rationale

- [Fake clock/previous-conversion transport and conservative capture policy](../../tests/unit/am2302_freshness_fixture.py), SHA-256 `a4524148cd0b8b32b1ead676e3b74a6bc02782c3865e87f9b835e23d930c059b`; [regression tests](../../tests/unit/test_am2302_freshness.py), SHA-256 `c54b83397c70ccffeb963791dc9c9dc5e52a5df0ab34b010a0b5a5eb7c98728f`.
- Test-only, unregistered under `tests/unit/`, never imported by the application, no real GPIO/sensor/bus/library, no real sleeps or Internet. Only fake transport obeys an injected monotonic deadline; actual transport must later enforce hardware timeouts/forced exchange and demonstrate sensor conversion/freshness. No code change to production app, adapter exports, collector, MQTT, schema/API or hardware settings.
- Cold-start wait >2 s; on a newly initialized adapter with unknown preceding transaction, additionally wait ≥2 s from initialization using the monotonic clock. The previous owner must actually have stopped and the new instance must have exclusive bus ownership; a real driver/service must establish this before applying the quiet period. Task cancellation alone is not proof of physical bus release. Each scheduled acquisition discards its first verified exchange as a prime (prior conversion age unknown). Wait ≥2 s after prior fake exchange completion (stricter than start-spacing), then accept a finite in-range checksum-successful frame only after proven priming **within that same attempt**. After any failed/corrupt/cached or otherwise unproven exchange, reset priming. The next valid exchange cannot be accepted as fresh merely because a value looks plausible; require another known exchange. Equal numeric values may be genuine, so value equality is not a freshness proof. Limit ≤3 fake starts and ≤8 s elapsed including all waits and timeouts. Fake generations are a test oracle only, not a feature supplied by the actual sensor; real-driver transport must explicitly establish actual bus exchanges/no cache later.
- Return the unchanged normalized DHT22 attempt, including both metrics with original units and current UTC attempt-completion timestamp. Never advance last-valid timestamp with an unproven frame; use null/unavailable or invalid metrics and existing prioritized fault codes (timeout/checksum/read_error/invalid_value). A failed attempt can still persist as a history gap. No attempt to change throughput, timestamp semantics, shared contracts or mandatory dual-sensor behavior.

## Returned v0.1.0 and correction

**Returned by Ritsu; reproduced by Hotaru.** Original fixture/source and 17 tests passed their initial selected cases but missed an immediate new-instance restart on a still-powered device. The old instance's second exchange ended at monotonic **4051 ms**; a fresh instance initialized at that same time started its first exchange at **4051 ms**, quiet gap **0 ms** versus required ≥2000 ms. It returned an apparently valid 22.2 °C fresh-shaped frame despite the spacing violation. This was an isolated fake transport defect, not an actual physical sensor observation. See the [returned exact counterexample](am2302-freshness-v0.1.0/returned-rapid-restart.json), [exact archived v0.1.0 source](am2302-freshness-v0.1.0/am2302_freshness_fixture.py.txt), [tests](am2302-freshness-v0.1.0/test_am2302_freshness.py.txt) and [original evidence](am2302-freshness-v0.1.0/evidence-v0.1.0.md.txt). The archived source/test SHA-256 values are `08049705dffecf26b1dfda550191e40540eec74673489a68e8b69bac71c80c6f` and `eb48bfbcb47b7aef722186188ce8cd8a5ade32cd399525c8e6982a009954e010`. Shigure had accepted the original test-only receiver interface/result scope; that does not supersede the subsequent independent timing return.

Reproduce the exact historical negative without importing old code into runtime:

```sh
PYTHONPATH=src python - <<'PY'
import runpy
old = runpy.run_path("docs/evidence/am2302-freshness-v0.1.0/am2302_freshness_fixture.py.txt")
c = old["FakeClock"]()
step = old["Step"]
d = old["FakePreviousConversionTransport"](c, [
    step((21.1,49)), step((8,15)), step((22.2,48)), step()
])
old["FreshCaptureFixture"](c,d).read()
prior = d.trace[-1].end_ms
s = old["FreshCaptureFixture"](c,d,power_on_ms=0)
s.read()
assert d.trace[2].start_ms-prior == 0  # reproduced return, NOT acceptance
PY
```

**v0.1.1:** add quiet time based on adapter initialization, not power-on alone. Verified immediate restart now has prior end 4051 ms and new first start **6051 ms**, gap **2000 ms**; fresh 22.2 °C fixture result within restart acquisition **4050 ms**. Three additional test cases cover immediate restart, 1000 ms near-rapid restart, and new instance after a timed-out previous exchange. Prior stored conversion remains discarded; the corrected candidate still requires independent re-review. Preserve these original failed results for versioned lessons. Do not equate an object-local lock or stopped asyncio task to proven exclusive, physically quiescent transport. Future driver/service lifecycle must prove no concurrent reader, stop completion, hard bus timeout and conservative quiet period after unknown predecessor. No production lifecycle or clock anomaly behavior changed here.

## Observed checks

Cloud, Python 3.12.16 locked repo environment, isolated fake transport and temporary SQLite databases, no network/device. Full corrected test suite **93 passed, 24 subtests passed**, one existing dependency deprecation warning from Starlette TestClient. Targeted candidate contributes **20 test cases**; scope includes startup and long idle, process restart retaining old conversion including rapid restart and post-timeout quiet guard, repeated equal valid values vs cached, timeout/checksum/read recovery, failure after valid prime, malformed/out-of-range values, non-overrun elapsed budget, spacing between attempts and wall-clock adjustment, actual existing collector/storage/ventilation pipeline with independent BME. Initial lint/format check returned one unsorted import and formatting differences; fixed and reran, both source files lint/format clean. Initial v0.1.0 15-case implementation test passed; explicit long-idle process restart and inability-to-start-within-deadline cases brought that to 17, then Ritsu’s rapid-restart return exposed the missing quiet guard. v0.1.1 adds three cases (20 final) and passed full regression/lint/format. Python 3.13.5 pure standard-library smoke of the previous cold success → checksum fault null → fresh recovery passed; corrected rapid-restart smoke independently observed 2000 ms gap and fresh 22.2 °C within 4050 ms. 3.13 pytest not installed, no full suite or dependency installation attempted there.

| Contract gate | Reproducible fixture observation |
|---|---|
| Cold / idle / restart | Distinct fake original stored generations and values discarded; following generation requested within attempt accepted. Repeated equal numerical values accepted only when verified exchange; a cached second frame rejects the attempt. |
| Timing and faults | >2 s from fake powerup, ≥2 s both start spacing and from previous completion and new initialization, ≤3 starts/8 s including waits and fake transport. First failed prime may recover via two proven exchanges within three starts; failed second can only re-prime on third, no success. Invalid/checksum/timeout attempts produce nulls and stable error codes. |
| Persistence / last-good | Three existing mock collector rounds: initial good DHT, failed DHT + valid independent BME, recovered DHT. Six mock sample records and zero live rows; two null metric rows for failed DHT; prior DHT last-good timestamp unchanged and only healthy first/recovery samples count in exact temperature history, BME count all three. |
| Ventilation / LED | Healthy fixture green initially, no green during failed DHT, independent BME valid; matching simulated decision/LED ID, fresh recovery resumes green. No actual LED or physical observation. |
| MQTT | All actual mock-provenance events passed to pure mapper yield zero messages; isolated live-*shaped* failed DHT input also yields zero. BME and recovered DHT live-shaped **mapping-only** inputs yield 3 and 2 respectively. No live storage/event sink, actual broker or publication. |
| Test isolation | Two new test files only; app live gate unchanged. Ruff checks/format pass. |

Reproduce from repository root with the approved locked environment:

```sh
uv run --no-sync pytest -q -p no:cacheprovider tests/unit/test_am2302_freshness.py
uv run --no-sync pytest -q -p no:cacheprovider tests
uv run --no-sync ruff check tests/unit/am2302_freshness_fixture.py tests/unit/test_am2302_freshness.py
uv run --no-sync ruff format --check tests/unit/am2302_freshness_fixture.py tests/unit/test_am2302_freshness.py
```

Pure 3.13 smoke used `PYTHONPATH=src:tests/unit` with fake Step inputs, including the corrected rapid-restart sequence; it does not prove a locked Python 3.13 full-suite result.

## Receiver handoff gates

- **Shigure:** review attempt shape and preserved completion timestamp, failed sample storage gap, source independence, last-good, caution and pure-MQTT fault exclusion. No schema/API or timing policy alteration without explicit coordinated review.
- **Ritsu:** independently rerun the exact fixture and full locked suite, challenge stale-frame sentinel and deadline/recovery tests; verify actual backend/mapper and fixture-only isolation. This is pre-driver policy evidence, not real hardware timing/IO or physical sensor acceptance. Return any issue instead of self-approval.
- **Hotaru:** after safe exact board and pin plan/approval, choose real driver/transport capable of forced non-cached bus exchange with verified conversion semantics and hard timeouts; no real code or hardware activation approved by this fixture.
- **Koyori:** trace to SC-001/004/007/009/ENG-002, distinguish fixture success from still pending actual HW-01/02/03. Lesson: a plausible checksum-valid stored previous conversion can look fresh without controlled priming, so require evidence of within-attempt conversion and reject uncertainty rather than stamp a new success time. Second lesson: prior bus activity survives adapter object reset; preserve conservative restart quiet period and verify exclusive real lifecycle/transport. Repeat on actual driver review; prototype proof does not certify electrical/sensor performance.

Handoff proposed pending genuine receiver review. No physical change, wiring, purchase, print, live enablement, external publish or code push performed.
