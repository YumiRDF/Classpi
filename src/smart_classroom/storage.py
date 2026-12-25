"""SQLite WAL storage, raw measurement retention, bounded aggregate history."""

from __future__ import annotations

import json
import math
import sqlite3
import threading
from contextlib import closing, contextmanager
from pathlib import Path
from typing import Iterator

from .models import (
    MAX_BUCKETS,
    MAX_HISTORY_MS,
    MODES,
    SENSOR_REGISTRY,
    ApiError,
    HistoryQuery,
    SampleContractError,
    validate_event,
)
from .settings import DEFAULT_VENTILATION, validate_ventilation


class StorageError(RuntimeError):
    """Sanitized persistence error."""


class SampleConflict(SampleContractError):
    """An ID was reused for different source data."""


class Storage:
    """One local writer connection, serialized with a reentrant lock."""

    def __init__(self, path: Path) -> None:
        self.lock = threading.RLock()
        self.path = Path(path).resolve()
        self.conn = None
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            self.conn = sqlite3.connect(
                self.path, timeout=5.0, check_same_thread=False, isolation_level=None
            )
            self.conn.row_factory = sqlite3.Row
            self.conn.execute("PRAGMA busy_timeout=5000")
            self.conn.execute("PRAGMA foreign_keys=ON")
            self.conn.execute("PRAGMA journal_mode=WAL")
            self.conn.execute("PRAGMA synchronous=FULL")
            self._initialize_schema()
        except (sqlite3.Error, OSError, StorageError, ApiError):
            if self.conn is not None:
                self.conn.close()
            raise StorageError("storage_initialize_failed") from None

    @contextmanager
    def _transaction(self) -> Iterator[None]:
        with self.lock:
            self.conn.execute("BEGIN IMMEDIATE")
            try:
                yield
                self.conn.commit()
            except BaseException:
                self.conn.rollback()
                raise

    def _initialize_schema(self) -> None:
        version = self.conn.execute("PRAGMA user_version").fetchone()[0]
        if version not in (0, 1):
            raise StorageError("unsupported_schema_version")
        stmts = (
            """CREATE TABLE IF NOT EXISTS samples (
                seq INTEGER PRIMARY KEY,
                sample_id TEXT NOT NULL UNIQUE,
                mode TEXT NOT NULL CHECK(mode IN ('mock','live')),
                sensor_id TEXT NOT NULL,
                captured_at_ms INTEGER NOT NULL,
                status TEXT NOT NULL CHECK(status IN ('ok','partial','error')),
                error_code TEXT
            )""",
            """CREATE TABLE IF NOT EXISTS measurements (
                sample_id TEXT NOT NULL REFERENCES samples(sample_id),
                ordinal INTEGER NOT NULL,
                metric TEXT NOT NULL,
                value REAL,
                unit TEXT NOT NULL,
                quality TEXT NOT NULL CHECK(quality IN ('valid','invalid','unavailable')),
                CHECK((quality='valid' AND value IS NOT NULL) OR
                      (quality!='valid' AND value IS NULL)),
                PRIMARY KEY(sample_id,metric)
            )""",
            """CREATE INDEX IF NOT EXISTS samples_mode_time_idx
                ON samples(mode,sensor_id,captured_at_ms,seq)""",
            """CREATE TABLE IF NOT EXISTS settings (
                singleton INTEGER PRIMARY KEY CHECK(singleton=1),
                revision INTEGER NOT NULL CHECK(revision>=0),
                ventilation_json TEXT NOT NULL
            )""",
        )
        with self._transaction():
            for sql in stmts:
                self.conn.execute(sql)
            self.conn.execute(
                "INSERT OR IGNORE INTO settings VALUES (1,0,?)",
                (json.dumps(DEFAULT_VENTILATION, allow_nan=False),),
            )
            self.conn.execute("PRAGMA user_version=1")
            # Refuse corrupted persisted settings instead of silently resetting them.
            self._settings_unlocked()

    def close(self) -> None:
        with self.lock:
            if self.conn is not None:
                self.conn.close()
                self.conn = None

    def _sample_unlocked(self, row: sqlite3.Row) -> dict:
        measurements = [
            {
                "metric": item["metric"],
                "value": item["value"],
                "unit": item["unit"],
                "quality": item["quality"],
            }
            for item in self.conn.execute(
                """SELECT metric,value,unit,quality FROM measurements
                   WHERE sample_id=? ORDER BY ordinal""",
                (row["sample_id"],),
            )
        ]
        return {
            "sensor_id": row["sensor_id"],
            "captured_at_ms": row["captured_at_ms"],
            "status": row["status"],
            "measurements": measurements,
            "error_code": row["error_code"],
        }

    def append_event(self, event: dict, expected_mode: str | None = None) -> bool:
        """Atomically persist one attempt and all its metric rows; no raw deletion."""
        validate_event(event, expected_mode)
        sample = event["sample"]
        try:
            with self._transaction():
                existing = self.conn.execute(
                    "SELECT * FROM samples WHERE sample_id=?", (event["sample_id"],)
                ).fetchone()
                if existing is not None:
                    if (
                        existing["mode"] == event["mode"]
                        and self._sample_unlocked(existing) == sample
                    ):
                        return False
                    raise SampleConflict("sample_id_conflict")
                self.conn.execute(
                    """INSERT INTO samples(sample_id,mode,sensor_id,captured_at_ms,status,error_code)
                       VALUES (?,?,?,?,?,?)""",
                    (
                        event["sample_id"],
                        event["mode"],
                        sample["sensor_id"],
                        sample["captured_at_ms"],
                        sample["status"],
                        sample["error_code"],
                    ),
                )
                self.conn.executemany(
                    """INSERT INTO measurements(sample_id,ordinal,metric,value,unit,quality)
                       VALUES (?,?,?,?,?,?)""",
                    [
                        (
                            event["sample_id"],
                            ordinal,
                            m["metric"],
                            m["value"],
                            m["unit"],
                            m["quality"],
                        )
                        for ordinal, m in enumerate(sample["measurements"])
                    ],
                )
            return True
        except sqlite3.Error:
            raise StorageError("sample_write_failed") from None

    def latest_samples(self, mode: str) -> dict[str, dict]:
        try:
            with self.lock:
                result = {}
                for sensor_id in SENSOR_REGISTRY:
                    row = self.conn.execute(
                        """SELECT * FROM samples WHERE mode=? AND sensor_id=?
                           ORDER BY captured_at_ms DESC,seq DESC LIMIT 1""",
                        (mode, sensor_id),
                    ).fetchone()
                    if row is not None:
                        result[sensor_id] = self._sample_unlocked(row)
                return result
        except sqlite3.Error:
            raise StorageError("latest_read_failed") from None

    def latest_valid_times(self, mode: str) -> dict[tuple[str, str], int]:
        try:
            with self.lock:
                result = {}
                # Index-backed reverse lookup per registered metric, avoiding a
                # full raw-history aggregation each time the Pi restarts.
                for sensor_id, metrics in SENSOR_REGISTRY.items():
                    for metric in metrics:
                        row = self.conn.execute(
                            """SELECT s.captured_at_ms
                               FROM samples s JOIN measurements m ON m.sample_id=s.sample_id
                               WHERE s.mode=? AND s.sensor_id=? AND m.metric=? AND m.quality='valid'
                               ORDER BY s.captured_at_ms DESC,s.seq DESC LIMIT 1""",
                            (mode, sensor_id, metric),
                        ).fetchone()
                        if row is not None:
                            result[(sensor_id, metric)] = row["captured_at_ms"]
                return result
        except sqlite3.Error:
            raise StorageError("freshness_read_failed") from None

    def history(self, mode: str, query: HistoryQuery) -> dict:
        supported = set(SENSOR_REGISTRY)
        if (
            mode not in MODES
            or query.bucket_ms < 1000
            or not 0 <= query.from_ms < query.to_ms <= (1 << 53) - 1
            or query.to_ms - query.from_ms > MAX_HISTORY_MS
            or query.bucket_count > MAX_BUCKETS
            or not query.sensor_ids
            or not set(query.sensor_ids) <= supported
            or len(set(query.sensor_ids)) != len(query.sensor_ids)
            or any(query.metric not in SENSOR_REGISTRY[s] for s in query.sensor_ids)
        ):
            raise ValueError("Invalid history query")
        unit = SENSOR_REGISTRY[query.sensor_ids[0]][query.metric][0]
        result = {
            "mode": mode,
            "metric": query.metric,
            "unit": unit,
            "from_ms": query.from_ms,
            "to_ms": query.to_ms,
            "bucket_ms": query.bucket_ms,
            "series": [],
        }
        try:
            # One read-only WAL snapshot per bounded history query. A long
            # chart aggregation does not hold the collector's writer lock.
            with closing(
                sqlite3.connect(
                    self.path.as_uri() + "?mode=ro", uri=True, timeout=5.0, isolation_level=None
                )
            ) as reader:
                reader.row_factory = sqlite3.Row
                reader.execute("PRAGMA query_only=ON")
                reader.execute("BEGIN")
                for sensor_id in query.sensor_ids:
                    rows = reader.execute(
                        """SELECT CAST((s.captured_at_ms-?)/? AS INTEGER) AS bucket,
                                  COUNT(*) AS n, MIN(m.value) AS low, MAX(m.value) AS high,
                                  SUM(m.value) AS total
                           FROM samples s JOIN measurements m ON m.sample_id=s.sample_id
                           WHERE s.mode=? AND s.sensor_id=? AND m.metric=?
                             AND s.captured_at_ms>=? AND s.captured_at_ms<?
                             AND m.quality='valid'
                           GROUP BY bucket ORDER BY bucket""",
                        (
                            query.from_ms,
                            query.bucket_ms,
                            mode,
                            sensor_id,
                            query.metric,
                            query.from_ms,
                            query.to_ms,
                        ),
                    ).fetchall()
                    aggregate = {int(r["bucket"]): r for r in rows}
                    points = []
                    for i in range(query.bucket_count):
                        start = query.from_ms + i * query.bucket_ms
                        row = aggregate.get(i)
                        points.append(
                            {
                                "start_ms": start,
                                "end_ms": min(start + query.bucket_ms, query.to_ms),
                                "count": row["n"] if row is not None else 0,
                                "min": row["low"] if row is not None else None,
                                "max": row["high"] if row is not None else None,
                                "mean": row["total"] / row["n"] if row is not None else None,
                            }
                        )
                    count = sum(r["n"] for r in rows)
                    summary = {
                        "count": count,
                        "min": min((r["low"] for r in rows), default=None),
                        "max": max((r["high"] for r in rows), default=None),
                        "mean": math.fsum(r["total"] for r in rows) / count if count else None,
                    }
                    result["series"].append(
                        {"sensor_id": sensor_id, "summary": summary, "points": points}
                    )
            return result
        except sqlite3.Error:
            raise StorageError("history_read_failed") from None

    def _settings_unlocked(self) -> tuple[int, dict]:
        row = self.conn.execute(
            "SELECT revision,ventilation_json FROM settings WHERE singleton=1"
        ).fetchone()
        if row is None:
            raise StorageError("settings_missing")
        try:
            values = json.loads(row["ventilation_json"])
            validate_ventilation(values)
        except (ValueError, ApiError):
            raise StorageError("settings_invalid") from None
        return row["revision"], values

    def get_settings(self) -> tuple[int, dict]:
        try:
            with self.lock:
                return self._settings_unlocked()
        except sqlite3.Error:
            raise StorageError("settings_read_failed") from None

    def patch_settings(self, revision: int, changes: dict) -> tuple[int, dict]:
        try:
            with self._transaction():
                current_revision, current = self._settings_unlocked()
                if revision != current_revision:
                    raise ApiError(
                        409,
                        "revision_conflict",
                        "Settings changed. Reload before applying an update.",
                        current_revision=current_revision,
                    )
                candidate = {**current, **changes}
                validate_ventilation(candidate)
                new_revision = current_revision + 1
                self.conn.execute(
                    "UPDATE settings SET revision=?,ventilation_json=? WHERE singleton=1",
                    (new_revision, json.dumps(candidate, allow_nan=False)),
                )
            return new_revision, candidate
        except sqlite3.Error:
            raise StorageError("settings_write_failed") from None
