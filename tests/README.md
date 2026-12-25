# Test suite

This directory contains automated evidence linked to the requirement IDs in [requirements-matrix.md](../docs/requirements-matrix.md) and [test-plan.md](../docs/test-plan.md). The code is being built; the existence of this README is not proof of any test result.

## Safe default run

Run from the repository root using the locked development dependencies:

```sh
uv sync --locked
uv run --no-sync ruff check .
uv run --no-sync ruff format --check .
uv run --no-sync pytest -q
```

By default pytest excludes tests marked `hardware`, `external`, `reboot`, or `deployed`. All default tests must be deterministic and independent of real GPIO, an actual service, credentials, the internet, and the school broker. Inject a fake clock, isolated temporary state/SQLite, fake sensor/LED and integration transports, and synthetic samples with explicit mock provenance. A test that genuinely requires a physical Pi, live weather/broker, a reboot or an installed service must be marked correctly and run separately only after the required approval. Do not remove markers to make CI green.

The workflow checks both Python 3.12 and 3.13 using the same dependency lock; a passing simulation or CI run cannot establish Pi compatibility, real sensor readings, observed LED illumination or central MQTT delivery. A pytest exit code indicating no tests were collected is not a pass. Browser checks and actual phone/PC observations must be recorded with the corresponding environment.

## Evidence

Use stable QA test IDs from the test plan (e.g. `SENS-01`, `VENT-02`) and map to Koyori's exact requirement IDs. Record the candidate SHA, test and environment, timestamp, expected behavior, actual output, status and limitations; distinguish simulated results and physical observations. Existing tests may group multiple cases under a single stable ID. Keep failures and blocked cases visible. Never include a real admin token, school credentials, unrelated personal data or raw device database in a committed fixture or log.
