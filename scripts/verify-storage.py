"""SC-004 / DATA-04 / SYS-04: isolated seven-day synthetic storage and recovery check.

Run with the locked ClassPi environment: uv run --locked python scripts/verify-storage.py.
No device, app state directory, external service, or hardware is accessed.
"""

from __future__ import annotations

import hashlib
import json
import math
import platform
import sqlite3
import tempfile
from collections import Counter, defaultdict
from contextlib import closing
from pathlib import Path
from time import perf_counter
from uuid import NAMESPACE_URL, uuid5

from smart_classroom.models import SENSOR_REGISTRY, make_event, parse_history_query
from smart_classroom.storage import Storage

START_MS = 1_767_225_600_000  # 2026-01-01 00:00 UTC; synthetic, not current time.
MINUTE_MS = 60_000
DAY_MINUTES = 1_440
DAYS = 7


def fixture(minute: int, sensor_id: str) -> dict:
    """Deterministic independent faults and bounded varying, sensor-specific values."""
    dht = sensor_id == "dht22"
    values = {
        "temperature_c": 20.0 + (minute % 31) / 10 + (0.0 if dht else 0.3),
        "humidity_pct": 40.0 + (minute % 37) / 10 + (0.0 if dht else 1.0),
        "pressure_hpa": 1000.0 + (minute % 91) / 10,
    }
    full_fault = minute % (97 if dht else 113) == 0
    partial_fault = minute % (89 if dht else 79) == 0
    invalid_metric = "humidity_pct" if dht else "pressure_hpa"
    measurements = []
    for metric, (unit, _, _) in SENSOR_REGISTRY[sensor_id].items():
        quality = (
            "unavailable"
            if full_fault
            else "invalid"
            if partial_fault and metric == invalid_metric
            else "valid"
        )
        measurements.append(
            {
                "metric": metric,
                "value": values[metric] if quality == "valid" else None,
                "unit": unit,
                "quality": quality,
            }
        )
    status = "error" if full_fault else "partial" if partial_fault else "ok"
    return make_event(
        {
            "sensor_id": sensor_id,
            "captured_at_ms": START_MS + minute * MINUTE_MS,
            "status": status,
            "measurements": measurements,
            "error_code": ("timeout" if full_fault else "invalid_value" if partial_fault else None),
        },
        "mock",
        str(uuid5(NAMESPACE_URL, f"classpi-storage-fixture/{sensor_id}/{minute}")),
    )


def read_connection(path: Path) -> sqlite3.Connection:
    connection = sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True)
    connection.execute("PRAGMA query_only=ON")
    return connection


def count_rows(connection: sqlite3.Connection) -> dict:
    return {
        "samples": connection.execute("SELECT COUNT(*) FROM samples").fetchone()[0],
        "measurements": connection.execute("SELECT COUNT(*) FROM measurements").fetchone()[0],
        "statuses": dict(
            connection.execute("SELECT status, COUNT(*) FROM samples GROUP BY status")
        ),
        "qualities": dict(
            connection.execute("SELECT quality, COUNT(*) FROM measurements GROUP BY quality")
        ),
        "null_values": connection.execute(
            "SELECT COUNT(*) FROM measurements WHERE value IS NULL"
        ).fetchone()[0],
        "mode_counts": dict(connection.execute("SELECT mode,COUNT(*) FROM samples GROUP BY mode")),
        "invalid_quality_values": connection.execute(
            """SELECT COUNT(*) FROM measurements WHERE
               (quality='valid' AND value IS NULL) OR
               (quality!='valid' AND value IS NOT NULL)"""
        ).fetchone()[0],
    }


def logical_hash(connection: sqlite3.Connection) -> str:
    """Hash canonical ordered schema and all rows, not unstable physical DB bytes."""
    digest = hashlib.sha256()
    for sql in (
        "PRAGMA user_version",
        "SELECT type,name,tbl_name,sql FROM sqlite_schema ORDER BY type,name",
        "SELECT * FROM samples ORDER BY seq",
        "SELECT * FROM measurements ORDER BY sample_id,ordinal,metric",
        "SELECT * FROM settings ORDER BY singleton",
    ):
        digest.update((sql + "\n").encode())
        for row in connection.execute(sql):
            digest.update(
                (json.dumps(list(row), ensure_ascii=True, allow_nan=False) + "\n").encode()
            )
    return digest.hexdigest()


def check_integrity(connection: sqlite3.Connection) -> dict:
    integrity = list(connection.execute("PRAGMA integrity_check"))
    foreign_key_violations = list(connection.execute("PRAGMA foreign_key_check"))
    schema_version = connection.execute("PRAGMA user_version").fetchone()[0]
    assert integrity == [("ok",)]
    assert not foreign_key_violations
    assert schema_version == 1
    return {"integrity_check": "ok", "foreign_key_violations": 0, "schema_version": schema_version}


def size_snapshot(path: Path) -> dict:
    def file_bytes(suffix: str) -> int:
        file = Path(str(path) + suffix)
        return file.stat().st_size if file.exists() else 0

    with closing(read_connection(path)) as read:
        page_size = read.execute("PRAGMA page_size").fetchone()[0]
        page_count = read.execute("PRAGMA page_count").fetchone()[0]
        freelist_count = read.execute("PRAGMA freelist_count").fetchone()[0]
        return {
            "main_file_bytes": file_bytes(""),
            "wal_file_bytes": file_bytes("-wal"),
            "shm_file_bytes": file_bytes("-shm"),
            "page_size_bytes": page_size,
            "page_count": page_count,
            "freelist_count": freelist_count,
            "logical_allocated_bytes": page_size * page_count,
            "logical_non_freelist_bytes": page_size * (page_count - freelist_count),
            "counts": count_rows(read),
        }


def verify_history(store: Storage, minutes: int, values: dict) -> list[dict]:
    """Compare all auto-bucket statistics to independently accumulated fixture values."""
    results = []
    for metric in ("temperature_c", "humidity_pct", "pressure_hpa"):
        query = parse_history_query(
            {
                "metric": metric,
                "from_ms": str(START_MS),
                "to_ms": str(START_MS + minutes * MINUTE_MS),
            },
            60,
        )
        started = perf_counter()
        history = store.history("mock", query)
        elapsed = perf_counter() - started
        assert 0 < query.bucket_count <= 500
        assert [series["sensor_id"] for series in history["series"]] == list(query.sensor_ids)
        series_summaries = {}
        for series in history["series"]:
            sensor_id = series["sensor_id"]
            expected_buckets = defaultdict(list)
            all_values = []
            for timestamp, value in values[(sensor_id, metric)]:
                if query.from_ms <= timestamp < query.to_ms:
                    all_values.append(value)
                    expected_buckets[(timestamp - query.from_ms) // query.bucket_ms].append(value)
            assert len(series["points"]) == query.bucket_count
            for i, point in enumerate(series["points"]):
                start = query.from_ms + i * query.bucket_ms
                assert point["start_ms"] == start
                assert point["end_ms"] == min(start + query.bucket_ms, query.to_ms)
                verify_stats(point, expected_buckets[i])
            verify_stats(series["summary"], all_values)
            series_summaries[sensor_id] = series["summary"]
        results.append(
            {
                "metric": metric,
                "bucket_ms": query.bucket_ms,
                "buckets_per_series": query.bucket_count,
                "elapsed_ms": round(elapsed * 1000, 3),
                "series_summaries": series_summaries,
            }
        )
    return results


def verify_stats(actual: dict, expected: list[float]) -> None:
    assert actual["count"] == len(expected)
    if not expected:
        assert actual["min"] is actual["max"] is actual["mean"] is None
    else:
        assert actual["min"] == min(expected)
        assert actual["max"] == max(expected)
        assert math.isclose(actual["mean"], math.fsum(expected) / len(expected), rel_tol=1e-12)


def main() -> None:
    if not __debug__:
        raise RuntimeError("Run without Python optimization so all verification checks execute.")
    # No user-selectable path: only newly created synthetic private temporary state.
    with tempfile.TemporaryDirectory(prefix="classpi-storage-check-") as temporary:
        root = Path(temporary)
        source_path = root / "source.sqlite3"
        restored_path = root / "restored.sqlite3"
        report = {
            "fixture_days": DAYS,
            "sample_interval_s": 60,
            "python": platform.python_version(),
            "architecture": platform.machine(),
            "sqlite": sqlite3.sqlite_version,
        }
        source = Storage(source_path)
        try:
            # Non-default synthetic settings prove actual value/revision recovery.
            settings = source.patch_settings(0, {"temperature_yellow_c": 25})
            statuses, qualities = Counter(), Counter()
            values = defaultdict(list)
            inserted = 0
            insertion_seconds = 0.0
            for minute in range(DAYS * DAY_MINUTES):
                for sensor_id in SENSOR_REGISTRY:
                    event = fixture(minute, sensor_id)
                    started = perf_counter()
                    assert source.append_event(event, expected_mode="mock")
                    insertion_seconds += perf_counter() - started
                    inserted += 1
                    sample = event["sample"]
                    statuses[sample["status"]] += 1
                    for measurement in sample["measurements"]:
                        qualities[measurement["quality"]] += 1
                        if measurement["quality"] == "valid":
                            values[(sensor_id, measurement["metric"])].append(
                                (sample["captured_at_ms"], measurement["value"])
                            )
                if minute + 1 in (DAY_MINUTES, DAYS * DAY_MINUTES):
                    days = (minute + 1) // DAY_MINUTES
                    snapshot = size_snapshot(source_path)
                    assert snapshot["counts"] == {
                        "samples": days * DAY_MINUTES * 2,
                        "measurements": days * DAY_MINUTES * 5,
                        "statuses": dict(statuses),
                        "qualities": dict(qualities),
                        "null_values": qualities["unavailable"] + qualities["invalid"],
                        "mode_counts": {"mock": inserted},
                        "invalid_quality_values": 0,
                    }
                    snapshot["insertion_seconds_cumulative"] = round(insertion_seconds, 3)
                    snapshot["history"] = verify_history(source, minute + 1, values)
                    report[f"day_{days}"] = snapshot

            # A committed final settings change is included in the live-open WAL backup.
            settings = source.patch_settings(settings[0], {"humidity_yellow_pct": 61})
            assert settings[0] == 2
            with closing(read_connection(source_path)) as read:
                assert read.execute("PRAGMA journal_mode").fetchone()[0] == "wal"
                source_wal_bytes = Path(str(source_path) + "-wal").stat().st_size
                assert source_wal_bytes > 0
                source_integrity = check_integrity(read)
                source_hash = logical_hash(read)
                source_counts = count_rows(read)
                # Supported SQLite online backup, not a file copy. Source writer is open.
                with closing(sqlite3.connect(restored_path)) as destination:
                    started = perf_counter()
                    read.backup(destination)
                    backup_seconds = perf_counter() - started

            backup_main_file_bytes = restored_path.stat().st_size
            with closing(read_connection(restored_path)) as read:
                backup_integrity = check_integrity(read)
                backup_hash = logical_hash(read)
                assert backup_hash == source_hash
                assert count_rows(read) == source_counts

            restored = Storage(restored_path)
            try:
                assert restored.get_settings() == settings
                after = fixture(DAYS * DAY_MINUTES, "dht22")
                assert restored.append_event(after, expected_mode="mock")
                assert restored.latest_samples("mock")["dht22"] == after["sample"]
                with closing(read_connection(restored_path)) as read:
                    restored_counts = count_rows(read)
                    assert restored_counts["samples"] == source_counts["samples"] + 1
                    assert restored_counts["measurements"] == source_counts["measurements"] + 2
                    assert logical_hash(read) != source_hash
                    check_integrity(read)
            finally:
                restored.close()

            # The source stayed open; appending to its restored copy changed no source data.
            with closing(read_connection(source_path)) as read:
                assert logical_hash(read) == source_hash
                assert count_rows(read) == source_counts
                check_integrity(read)
            assert source.get_settings() == settings
            report["backup_restore"] = {
                "source_integrity": source_integrity,
                "backup_integrity": backup_integrity,
                "backup_elapsed_ms": round(backup_seconds * 1000, 3),
                "source_wal_bytes_at_backup": source_wal_bytes,
                "backup_main_file_bytes": backup_main_file_bytes,
                "source_logical_sha256": source_hash,
                "backup_logical_sha256": backup_hash,
                "settings_revision": settings[0],
                "settings_values": settings[1],
                "copy_reopened_and_appended": True,
                "copy_counts_after_append": restored_counts,
                "source_counts_and_hash_unchanged": True,
            }
            day1 = report["day_1"]["logical_allocated_bytes"]
            day7 = report["day_7"]["logical_allocated_bytes"]
            daily_growth = (day7 - day1) / 6
            report["linear_projection"] = {
                "day_1_to_7_bytes_per_day": round(daily_growth, 1),
                "estimated_365_day_logical_bytes": round(day7 + (365 - DAYS) * daily_growth),
                "annual_samples_at_60s": 365 * DAY_MINUTES * 2,
                "annual_measurements_at_60s": 365 * DAY_MINUTES * 5,
            }
        finally:
            source.close()
        print(json.dumps(report, indent=2, sort_keys=True, allow_nan=False))


if __name__ == "__main__":
    main()
