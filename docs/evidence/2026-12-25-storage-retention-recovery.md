# SC-004 storage sizing and backup/recovery — synthetic evidence

**25 December 2026 · Ritsu · STORAGE-QA-001 v1.0 · PASS for the bounded synthetic fixture only.**

Requirements: SC-004 (DATA-04 and isolated recovery portion of SYS-04), supporting SC-005/006 (bounded history and statistics) and SC-010/ENG-002 (maintenance and resilience). This supplements, but does not replace, the [actual Pi mock process-restart evidence](2026-12-25-pi-mock-install.md). The full physical SC-004 acceptance gate remains **NOT VERIFIED**.

## Exact candidate and reproduction

- Application candidate: `cada3ad35b712873334643dceec8622b1c40af9e`; application source, project metadata and dependency lock matched that commit at the run. The new isolated verification script is a reviewed QA artifact, not a change to the runtime or schema. The exact candidate above is the private development checkpoint. The publicly available application source and dependency lock are unchanged from the previously verified public prototype `addfe05b8054071399bdb188b19f40a9a333e1b2` (public branch comparison checked at acceptance); use the recorded storage/lock hashes to reproduce the runtime inputs.
- Script: [`scripts/verify-storage.py`](../../scripts/verify-storage.py), SHA-256 `2edbfa245855553b60f7d1ec7d4f36ca42d4227db528e99cfce3b52d3b976a8f`.
- `uv.lock` SHA-256: `bad6c3160717987b5683236ceef95d2e64147cad85c5b79c15ee6701006ae67a`; `src/smart_classroom/storage.py` SHA-256 `999f95b867a0e2eecd90a5ad06f1f27fef10905a1097e8b48aad510b6dd0a623`.
- Observed environment: cloud x86_64, Python 3.12.16, SQLite 3.55.0, existing synchronized project environment. Offline lock check resolved 26 packages; `uv sync --check --locked --offline --no-python-downloads` checked 25 installed packages and reported no changes; `uv pip check` reported all installed packages compatible. The imported storage module resolved to the reviewed checkout. Ruff lint and format checks passed for the script.

In a reviewed local checkout with the development environment installed from `uv.lock`, run:

```bash
uv sync --check --locked --offline --no-python-downloads
uv run --locked --offline --no-sync ruff check --no-cache scripts/verify-storage.py
uv run --locked --offline --no-sync ruff format --check --no-cache scripts/verify-storage.py
uv run --locked --offline --no-sync python scripts/verify-storage.py
```

The recorded Python run exited 0 and printed a JSON report. A second run in a fresh temporary directory passed all assertions and reproduced the logical hash and both logical allocation sizes; the existing storage regression suite (`uv run --locked --offline --no-sync pytest -q -p no:cacheprovider tests/unit/test_backend_storage.py`) then passed 7 tests in 0.05 s. Filesystem allocation and elapsed timings may vary across environments. Start with a correctly installed locked environment; do not use Python optimization (`-O`), since checks are assertions. The script creates its own private temporary directory and two synthetic databases; there is no user-selectable input path, no actual application state, no external service/device, no real measurements and no deployment. Its own temporary data is cleaned up automatically. It is an opt-in QA benchmark, not an actual backup utility or routine CI workload.

## Fixture and observed retention

`Storage.append_event(..., expected_mode="mock")` recorded both simulated sensors once per nominal minute for seven consecutive days of synthetic UTC timestamps beginning 1 January 2026. UUIDv5 gives reproducible 36-character IDs; the two sensors vary their bounded numeric values and fail at different deterministic intervals. DHT22 records two expected metric rows per attempt and BME280 three. Full errors retain all expected rows with `unavailable`/null; partial faults retain one `invalid`/null row and the valid remaining measurements. All events are committed by the production storage method with its existing WAL and synchronous settings. Timestamps advance synthetically, not in wall-clock time; the test does not run the collector or wait seven real days.

| Observed measurement | Day 1 (1,440 min) | Day 7 (10,080 min) |
|---|---:|---:|
| Sensor attempt rows | 2,880 | 20,160 |
| Measurement rows | 7,200 | 50,400 |
| OK / partial / error attempts | 2,818 / 34 / 28 | 19,728 / 238 / 194 |
| Valid / invalid / unavailable metric rows | 7,097 / 34 / 69 | 49,684 / 238 / 478 |
| Null measurement values | 103 | 716 |
| Incorrect quality/value pairs | 0 | 0 |
| Main SQLite file bytes | 1,417,216 | 10,219,520 |
| WAL file bytes | 4,148,872 | 4,161,232 |
| Shared-memory file bytes | 32,768 | 32,768 |
| Logical allocated pages (4,096 B/page) | 364 | 2,502 |
| Free-list pages | 0 | 0 |
| Logical allocated bytes (page count × size) | 1,490,944 | 10,248,192 |
| Cumulative elapsed time inside append calls, seconds | 0.177 | 1.207 |

All rows remained present with the expected status/quality counts and mode. SQLite page count describes logical allocated database space including indexes, not a sum of measurement payload bytes. Main and WAL are the observed physical file sizes while the writer was open; WAL can contain overlapping/new versions of logical pages and its size is not multiplied by 365. The timing is a single rapid cloud temporary-filesystem run, not sustained throughput or an SD-card benchmark.

## Bounded history and actual query timings

The existing history parser with auto buckets and `Storage.history` retrieved all three metric series over each exact day-1/day-7 window. Every returned bucket's boundaries/count/min/max/mean and complete summary matched independently accumulated input values (including exclusion of invalid/unavailable readings; means checked with relative tolerance 1e-12). The automatic query chose 500 buckets **per sensor series** in both windows, with 173,000 ms/day-1 and 1,210,000 ms/day-7 widths; the last bucket was clipped to the selected interval. Pressure had only BME280. Timings below are actual one-off elapsed milliseconds for the storage call, not HTTP end-to-end times.

| Query | Valid count at day 1 (DHT22 / BME280) | Day 1 ms | Valid count at day 7 (DHT22 / BME280) | Day 7 ms |
|---|---:|---:|---:|---:|
| Temperature | 1,425 / 1,427 | 7.112 | 9,976 / 9,990 | 35.919 |
| Relative humidity | 1,409 / 1,427 | 6.397 | 9,864 / 9,990 | 34.819 |
| Pressure | n/a / 1,409 | 3.692 | n/a / 9,864 | 17.605 |

The prior 365-attempt sparse year-range check remains useful separately. These six queries test continuous **seven synthetic days**, not 365 days of continuous data or full-year performance.

## Online backup and isolated restore

1. Synthetic settings were changed using `Storage.patch_settings`: temperature yellow threshold 25 °C at revision 1, then humidity yellow threshold 61% at revision 2 after the day-7 measurements. The source writer remained open, WAL mode was confirmed, and WAL size immediately before the backup was 4,161,232 B. The fixture did not run concurrent writer activity during backup.
2. With a separate read-only SQLite connection to the open source, use SQLite's supported `Connection.backup()` to produce a separate temporary database (never copy only a running database's main file). Observed backup time 6.554 ms; destination main database size 10,248,192 B. Source and destination `PRAGMA integrity_check` returned `ok`; `PRAGMA foreign_key_check` returned no violations; both schema user versions were 1.
3. Before opening the destination with application storage, compare counts and a canonical SHA-256 covering ordered schema, schema version, all sample rows with source/mode/time/status/error, all measurement rows, and settings. Both hashes were identical: `97cd71f70a5b826993753d3425ba6fe27beb30218634839b92f52e2fdc0dd3b0`. This is a logical content hash, not a claim that SQLite main/WAL file bytes are identical.
4. Reopen the backup with the production `Storage` class. Confirmed the entire settings object and revision 2 match the source (including both non-default thresholds). Append one subsequent valid DHT22 event; the restored database now contains 20,161 attempts and 50,402 metric rows with the same 716 nulls; `latest_samples("mock")` returned the newly appended sample. Its logical hash changed as expected; integrity and foreign-key checks passed again.
5. Re-compare the still-open original source with its earlier logical hash, exact counts, integrity and settings; they remained unchanged. No existing data was overwritten or replaced.

**Result:** simulated online backup and independent reopening/continuation passed. Not an actual Pi backup, concurrent-writer stress test, crash/power-loss test, service rollout or recovery-time guarantee.

## Sizing rationale and operational recommendation

At two attempts and five expected metric rows per 60 seconds, continuous operation over 365 days would generate 1,051,200 attempts and 2,628,000 metric rows, including fault rows. From the two measured logical allocations:

```
day-1-to-day-7 slope = (10,248,192 − 1,490,944) / 6 = 1,459,541.3 B/day
365-day projection   = 10,248,192 + (365 − 7) × slope = 532,763,989 B
                     ≈ 0.533 GB decimal (508 MiB)
```

This is a linear extrapolation from the actual fixture's SQLite page allocation, for only the two required sensors, unchanged schema/indexes, 60-second interval, similar data/ID and failure patterns, and no raw-row pruning. It is not measured year-long disk growth or Pi performance, and WAL growth under stalled readers, optional sensors, schema changes, other workloads, and backup retention could change the budget. The main database is expected to consume roughly half a decimal GB per nominal year under these assumptions. One full backup would require approximately another such allocation; a provisional 2 GB dedicated data-and-one-backup budget per planned year gives margin over that estimate, but must be checked against actual SD free space, real growth and backup destination capacity before relying on it. It is not a storage guarantee or a decision to delete records.

The current implementation retains all attempts without automatic deletion; that preserves classroom history and failures for transparent analysis. Keep that policy for the MVP. Before a live long-term deployment, review actual disk free space and measured growth, establish a periodic check/alert and a reviewed retention/export policy if needed, and retain a consistent private backup in an owner-approved location. Make and verify a timestamped backup before significant service/update changes; restore to a separate path and validate before any authorized data replacement. Space monitoring, backup schedule and real deployed capacity are future operational decisions, not implemented or observed here. Follow the [controlled update/rollback guidance](../../deploy/README.md).

## Handoff and limits

Kiwi independently reran the same script using the already installed locked `.venv/bin/python` interpreter (Python 3.12.16/SQLite 3.55.0). All assertions passed again: 20,160 attempts, 50,400 metric rows, 716 nulls, the same projected 532,763,989 logical bytes/year and identical source/backup logical SHA; both integrity checks passed, restored copy appended and source remained unchanged. Elapsed backup time varied (37.044 ms on this run), underscoring that timing is an isolated cloud observation, not a Pi benchmark.


From Ritsu → Kiwi, Shigure, Koyori; status accepted by Kiwi for the isolated synthetic evidence only; real-hardware and final release gates remain pending. This closes the isolated synthetic test portion of DATA-04 and demonstrates backup/restore for the isolated recovery portion of SYS-04. Actual on-device long-duration sensor samples, disk growth, capacity monitoring and retention policy approval; real Pi backup/recovery; headless reboot and service update/rollback remain unverified. No runtime, schema, live hardware, OS, external connectivity, or production-data changes were made.
