"""Comparable seven-day local-provenance schema-v2 storage and backup check.

Synthetic deterministic fixtures only; no runtime service, device, external
provider, or existing data is accessed. Uses exact accepted storage methods.

Run with reviewed locked environment: PYTHONPATH=src python scripts/verify-storage-v2.py
"""

from __future__ import annotations

import hashlib
import json
import platform
import runpy
import sqlite3
import tempfile
from collections import Counter, defaultdict
from contextlib import closing
from pathlib import Path
from time import perf_counter

from smart_classroom.models import SENSOR_REGISTRY, parse_history_query
from smart_classroom.storage import Storage

OLD = runpy.run_path(str(Path(__file__).with_name("verify-storage.py")))
fixture = OLD["fixture"]
read_connection = OLD["read_connection"]
size_snapshot = OLD["size_snapshot"]
verify_history = OLD["verify_history"]
START_MS = OLD["START_MS"]
MINUTE_MS = OLD["MINUTE_MS"]
DAY_MINUTES = OLD["DAY_MINUTES"]
DAYS = OLD["DAYS"]
SINGLE_QUARANTINE = 3600
GLOBAL_QUARANTINE = 7200


def logical_hash(connection: sqlite3.Connection) -> str:
    sha = hashlib.sha256()
    for sql in (
        "PRAGMA user_version",
        "SELECT type,name,tbl_name,sql FROM sqlite_schema ORDER BY type,name",
        "SELECT * FROM samples ORDER BY seq",
        "SELECT * FROM measurements ORDER BY sample_id,ordinal,metric",
        "SELECT * FROM settings ORDER BY singleton",
        "SELECT * FROM sample_context ORDER BY sample_id",
        "SELECT * FROM source_state ORDER BY mode,sensor_id",
        "SELECT * FROM clock_state ORDER BY mode",
        "SELECT * FROM collector_run ORDER BY mode",
    ):
        sha.update((sql + "\n").encode())
        for row in connection.execute(sql):
            sha.update(
                (
                    json.dumps(list(row), ensure_ascii=True, allow_nan=False) + "\n"
                ).encode()
            )
    return sha.hexdigest()


def raw_hash(connection: sqlite3.Connection) -> str:
    sha = hashlib.sha256()
    for sql in (
        "SELECT * FROM samples ORDER BY seq",
        "SELECT * FROM measurements ORDER BY sample_id,ordinal,metric",
        "SELECT * FROM settings ORDER BY singleton",
    ):
        for row in connection.execute(sql):
            sha.update(
                (
                    json.dumps(list(row), ensure_ascii=True, allow_nan=False) + "\n"
                ).encode()
            )
    return sha.hexdigest()


def states(connection: sqlite3.Connection) -> dict:
    assert connection.execute("PRAGMA integrity_check").fetchall() == [("ok",)]
    assert not connection.execute("PRAGMA foreign_key_check").fetchall()
    assert connection.execute("PRAGMA user_version").fetchone()[0] == 2
    return {
        "context": dict(
            connection.execute(
                "SELECT trusted,COUNT(*) FROM sample_context GROUP BY trusted"
            )
        ),
        "pending": connection.execute(
            "SELECT COUNT(*) FROM sample_context WHERE pending=1"
        ).fetchone()[0],
        "clock_rows": connection.execute("SELECT COUNT(*) FROM clock_state").fetchone()[
            0
        ],
        "source_rows": connection.execute(
            "SELECT COUNT(*) FROM source_state"
        ).fetchone()[0],
        "run_rows": connection.execute("SELECT COUNT(*) FROM collector_run").fetchone()[
            0
        ],
        "samples": connection.execute("SELECT COUNT(*) FROM samples").fetchone()[0],
        "measurements": connection.execute(
            "SELECT COUNT(*) FROM measurements"
        ).fetchone()[0],
        "null_values": connection.execute(
            "SELECT COUNT(*) FROM measurements WHERE value IS NULL"
        ).fetchone()[0],
    }


def verify_quarantine(store: Storage, minutes: int, expected: dict) -> list:
    metadata = []
    for metric in ("temperature_c", "humidity_pct", "pressure_hpa"):
        query = parse_history_query(
            {
                "metric": metric,
                "from_ms": str(START_MS),
                "to_ms": str(START_MS + minutes * MINUTE_MS),
            },
            60,
        )
        result = store.history("mock", query)
        quality = result["time_quality"]
        assert quality["policy"] == "local-time-v2"
        for series in quality["series"]:
            timestamps = [
                t
                for t in expected[(series["sensor_id"], metric)]
                if query.from_ms <= t < query.to_ms
            ]
            counts = Counter((t - query.from_ms) // query.bucket_ms for t in timestamps)
            assert series["quarantined_count"] == len(timestamps)
            assert series["quarantined_per_bucket"] == [
                counts[i] for i in range(query.bucket_count)
            ]
            assert series["legacy_or_imported_count"] == 0
            assert not any(series["legacy_or_imported_per_bucket"])
            metadata.append(
                {
                    "sensor_id": series["sensor_id"],
                    "metric": metric,
                    "quarantined_count": len(timestamps),
                }
            )
    return metadata


def local_stage(store, event, epoch, ready, *, bad_timestamp=False):
    captured = event["sample"]["captured_at_ms"]
    inserted, eligible = store.append_local_event(
        event,
        "mock",
        epoch=epoch,
        ready=ready,
        checked_at=captured,
        clock_fault=False,
        timestamp_untrusted=bad_timestamp,
    )
    assert inserted
    assert eligible == (ready and not bad_timestamp)
    if eligible:
        assert store.confirm_local_event(
            event, "mock", epoch=epoch, checked_at=captured
        )
    return eligible


def main():
    if not __debug__:
        raise RuntimeError("Run without Python optimization.")
    with tempfile.TemporaryDirectory(prefix="classpi-v2-storage-fixture-") as directory:
        root = Path(directory)
        path, restored_path = root / "source.sqlite3", root / "restored.sqlite3"
        source = Storage(path)
        report = {
            "fixture_days": DAYS,
            "python": platform.python_version(),
            "sqlite": sqlite3.sqlite_version,
            "schema": 2,
            "sample_interval_s": 60,
        }
        values, quarantined = defaultdict(list), defaultdict(list)
        try:
            settings = source.patch_settings(0, {"temperature_yellow_c": 25})
            assert not source.begin_collector_run("mock", "synthetic-run", START_MS)
            elapsed = 0.0
            epoch = 0
            for minute in range(DAYS * DAY_MINUTES):
                now = START_MS + minute * MINUTE_MS
                started = perf_counter()
                epoch, ready = source.prepare_local_round(
                    "mock",
                    now,
                    discontinuity=False,
                    recovery_ms=MINUTE_MS,
                    recovery_observed_ms=MINUTE_MS if minute else 0,
                )
                assert ready
                if minute:
                    assert source.checkpoint_collector_run(
                        "mock", "synthetic-run", epoch=epoch
                    )
                if minute == GLOBAL_QUARANTINE:
                    source.flag_clock_uncertain("mock", now)
                    epoch, ready = source.prepare_local_round(
                        "mock", now, discontinuity=False, recovery_ms=MINUTE_MS
                    )
                    assert not ready
                for sid in SENSOR_REGISTRY:
                    event = fixture(minute, sid)
                    accepted = local_stage(
                        source,
                        event,
                        epoch,
                        ready,
                        bad_timestamp=minute == SINGLE_QUARANTINE and sid == "dht22",
                    )
                    for metric in event["sample"]["measurements"]:
                        if metric["quality"] == "valid":
                            key = sid, metric["metric"]
                            if accepted:
                                values[key].append((now, metric["value"]))
                            else:
                                quarantined[key].append(now)
                elapsed += perf_counter() - started
                if minute + 1 in (DAY_MINUTES, DAYS * DAY_MINUTES):
                    days = (minute + 1) // DAY_MINUTES
                    result = size_snapshot(path)
                    with closing(read_connection(path)) as read:
                        result["metadata"] = states(read)
                    assert result["metadata"]["samples"] == days * DAY_MINUTES * 2
                    assert result["metadata"]["measurements"] == days * DAY_MINUTES * 5
                    assert result["metadata"]["pending"] == 0
                    result["history"] = verify_history(source, minute + 1, values)
                    result["time_quality"] = verify_quarantine(
                        source, minute + 1, quarantined
                    )
                    result["storage_path_elapsed_seconds"] = round(elapsed, 3)
                    report[f"day_{days}"] = result
            settings = source.patch_settings(settings[0], {"humidity_yellow_pct": 61})
            assert source.checkpoint_collector_run(
                "mock", "synthetic-run", epoch=epoch, clean=True
            )
            with closing(read_connection(path)) as reader:
                original = logical_hash(reader)
                original_raw = raw_hash(reader)
                original_state = states(reader)
                assert path.with_name(path.name + "-wal").stat().st_size > 0
                start = perf_counter()
                with closing(sqlite3.connect(restored_path)) as backup:
                    reader.backup(backup)
                backup_ms = (perf_counter() - start) * 1000
            with closing(read_connection(restored_path)) as reader:
                assert logical_hash(reader) == original
                assert raw_hash(reader) == original_raw
                assert states(reader) == original_state
            restored = Storage(restored_path)
            try:
                assert restored.get_settings() == settings
                after_minute = DAYS * DAY_MINUTES
                after = START_MS + after_minute * MINUTE_MS
                assert not restored.begin_collector_run(
                    "mock", "synthetic-restored", after
                )
                new_epoch, ready = restored.prepare_local_round(
                    "mock", after, discontinuity=False, recovery_ms=MINUTE_MS
                )
                assert ready and local_stage(
                    restored, fixture(after_minute, "dht22"), new_epoch, ready
                )
                with closing(read_connection(restored_path)) as reader:
                    after_state = states(reader)
                    assert after_state["samples"] == original_state["samples"] + 1
                    assert (
                        after_state["measurements"]
                        == original_state["measurements"] + 2
                    )
                    assert logical_hash(reader) != original
            finally:
                restored.close()
            with closing(read_connection(path)) as reader:
                assert (
                    logical_hash(reader) == original
                    and raw_hash(reader) == original_raw
                )
                assert states(reader) == original_state
            report["backup"] = {
                "source_and_backup_full_logical_sha256": original,
                "source_and_backup_raw_sha256": original_raw,
                "verified_state": original_state,
                "backup_elapsed_ms": round(backup_ms, 3),
                "source_unchanged_after_copy_append": True,
            }
            one, seven = (report[f"day_{n}"]["logical_allocated_bytes"] for n in (1, 7))
            growth = (seven - one) / 6
            annual = round(seven + (365 - 7) * growth)
            old_annual = 532_763_989
            report["projection"] = {
                "logical_bytes_per_day_from_day1_to_day7": round(growth, 1),
                "annual_logical_bytes": annual,
                "historical_v1_annual_estimate_bytes": old_annual,
                "percentage_difference_from_historical_v1": round(
                    100 * (annual / old_annual - 1), 1
                ),
            }
        finally:
            source.close()
        print(json.dumps(report, indent=2, sort_keys=True, allow_nan=False))


if __name__ == "__main__":
    main()
