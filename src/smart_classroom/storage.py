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
        if version not in (0, 1, 2):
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
            """CREATE INDEX IF NOT EXISTS samples_source_sequence_idx
                ON samples(mode,sensor_id,seq)""",
            """CREATE TABLE IF NOT EXISTS sample_context (
                sample_id TEXT PRIMARY KEY REFERENCES samples(sample_id),
                epoch INTEGER NOT NULL,
                trusted INTEGER NOT NULL CHECK(trusted IN (0,1)),
                pending INTEGER NOT NULL CHECK(pending IN (0,1)),
                CHECK(trusted+pending<=1)
            )""",
            """CREATE TABLE IF NOT EXISTS clock_state (
                mode TEXT PRIMARY KEY CHECK(mode IN ('mock','live')),
                epoch INTEGER NOT NULL,
                observed_wall_ms INTEGER NOT NULL,
                confirm_since_ms INTEGER
            )""",
            """CREATE TABLE IF NOT EXISTS collector_run (
                mode TEXT PRIMARY KEY CHECK(mode IN ('mock','live')),
                token TEXT NOT NULL,
                clean INTEGER NOT NULL CHECK(clean IN (0,1)),
                safe_seq INTEGER NOT NULL CHECK(safe_seq>=0)
            )""",
            """CREATE TABLE IF NOT EXISTS source_state (
                mode TEXT NOT NULL CHECK(mode IN ('mock','live')),
                sensor_id TEXT NOT NULL,
                checked_at_ms INTEGER NOT NULL,
                fault_code TEXT,
                PRIMARY KEY(mode,sensor_id)
            )""",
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
            # A staged-but-unconfirmed acquisition after process death is
            # never promoted by a restart; raw evidence stays quarantined.
            self.conn.execute("UPDATE sample_context SET pending=0 WHERE pending=1")
            self.conn.execute("PRAGMA user_version=2")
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

    def _insert_raw_unlocked(self, event: dict) -> bool:
        sample = event["sample"]
        existing = self.conn.execute(
            "SELECT * FROM samples WHERE sample_id=?", (event["sample_id"],)
        ).fetchone()
        if existing is not None:
            if existing["mode"] == event["mode"] and self._sample_unlocked(existing) == sample:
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
                (event["sample_id"], ordinal, m["metric"], m["value"], m["unit"], m["quality"])
                for ordinal, m in enumerate(sample["measurements"])
            ],
        )
        return True

    def append_event(self, event: dict, expected_mode: str | None = None) -> bool:
        """Store an unverified/imported event, never advance trusted local current state."""
        validate_event(event, expected_mode)
        try:
            with self._transaction():
                return self._insert_raw_unlocked(event)
        except sqlite3.Error:
            raise StorageError("sample_write_failed") from None

    def _source_state_unlocked(self, mode: str, sensor_id: str, now: int, code: str | None):
        self.conn.execute(
            """INSERT INTO source_state VALUES(?,?,?,?)
               ON CONFLICT(mode,sensor_id) DO UPDATE SET checked_at_ms=excluded.checked_at_ms,
               fault_code=excluded.fault_code""",
            (mode, sensor_id, now, code),
        )

    def _invalidate_clock_unlocked(
        self,
        mode: str,
        now: int,
        epoch: int,
        *,
        quarantine_after: int | None = None,
        quarantine_sample_ids: tuple[str, ...] = (),
    ) -> None:
        # Raw rows/IDs/UTC never change. Known future local rows cannot be trusted
        # for time-based analysis/current recovery after a backward correction.
        self.conn.execute(
            """UPDATE sample_context SET trusted=0,pending=0 WHERE sample_id IN
               (SELECT sample_id FROM samples WHERE mode=? AND captured_at_ms>?)""",
            (mode, now if quarantine_after is None else quarantine_after),
        )
        active = self.conn.execute(
            "SELECT safe_seq FROM collector_run WHERE mode=? AND clean=0", (mode,)
        ).fetchone()
        if active is not None:
            self.conn.execute(
                """UPDATE sample_context SET trusted=0,pending=0 WHERE sample_id IN
                   (SELECT sample_id FROM samples WHERE mode=? AND seq>?)""",
                (mode, active["safe_seq"]),
            )
        if quarantine_sample_ids:
            self.conn.executemany(
                """UPDATE sample_context SET trusted=0,pending=0 WHERE sample_id=? AND sample_id IN
                   (SELECT sample_id FROM samples WHERE mode=?)""",
                [(sample_id, mode) for sample_id in quarantine_sample_ids],
            )
        # An alarm invalidates all unconfirmed acquisitions in the old epoch,
        # not just those with a numerical future timestamp.
        self.conn.execute(
            """UPDATE sample_context SET pending=0 WHERE pending=1 AND sample_id IN
               (SELECT sample_id FROM samples WHERE mode=?)""",
            (mode,),
        )
        self.conn.execute(
            """INSERT INTO clock_state VALUES(?,?,?,?)
               ON CONFLICT(mode) DO UPDATE SET epoch=excluded.epoch,
               observed_wall_ms=excluded.observed_wall_ms, confirm_since_ms=excluded.confirm_since_ms""",
            (mode, epoch, now, now),
        )
        for sid in SENSOR_REGISTRY:
            self._source_state_unlocked(mode, sid, now, "clock_uncertain")

    def prepare_local_round(
        self,
        mode: str,
        now: int,
        *,
        discontinuity: bool,
        recovery_ms: int,
        recovery_observed_ms: int = 0,
    ) -> tuple[int, bool]:
        """Persistent local clock epoch; acquisition, not GET, advances this state."""
        try:
            with self._transaction():
                row = self.conn.execute(
                    "SELECT * FROM clock_state WHERE mode=?", (mode,)
                ).fetchone()
                if row is None:
                    if discontinuity:
                        self._invalidate_clock_unlocked(mode, now, 0)
                        return 0, False
                    self.conn.execute("INSERT INTO clock_state VALUES(?,?,?,NULL)", (mode, 0, now))
                    return 0, True
                epoch, previous, since = (
                    row["epoch"],
                    row["observed_wall_ms"],
                    row["confirm_since_ms"],
                )
                if discontinuity or now < previous:
                    self._invalidate_clock_unlocked(mode, now, epoch + 1)
                    return epoch + 1, False
                # One normally scheduled interval of stable local time before
                # new acquisitions become usable. This is not NTP verification.
                # The collector must attest actual observation in the current
                # process. Wall-only elapsed downtime never clears an alarm.
                if since is not None and recovery_observed_ms >= recovery_ms:
                    since = None
                self.conn.execute(
                    "UPDATE clock_state SET observed_wall_ms=?,confirm_since_ms=? WHERE mode=?",
                    (now, since, mode),
                )
                return epoch, since is None
        except sqlite3.Error:
            raise StorageError("clock_state_failed") from None

    def flag_clock_uncertain(
        self,
        mode: str,
        now: int,
        *,
        quarantine_after: int | None = None,
        quarantine_sample_ids: tuple[str, ...] = (),
    ) -> None:
        """Watchdog noticed a discontinuity; persist only from collector code."""
        try:
            with self._transaction():
                row = self.conn.execute(
                    "SELECT epoch FROM clock_state WHERE mode=?", (mode,)
                ).fetchone()
                self._invalidate_clock_unlocked(
                    mode,
                    now,
                    row["epoch"] + 1 if row else 0,
                    quarantine_after=quarantine_after,
                    quarantine_sample_ids=quarantine_sample_ids,
                )
        except sqlite3.Error:
            raise StorageError("clock_state_failed") from None

    def clock_status(self, mode: str) -> tuple[int, bool] | None:
        """Internal epoch and persisted alarm state only."""
        try:
            with self.lock:
                row = self.conn.execute(
                    "SELECT * FROM clock_state WHERE mode=?", (mode,)
                ).fetchone()
                return (row["epoch"], row["confirm_since_ms"] is not None) if row else None
        except sqlite3.Error:
            raise StorageError("clock_state_failed") from None

    def _last_local_seq_unlocked(self, mode: str) -> int:
        """Last local-context sequence in the caller's existing transaction.

        Enumerate actual historical sources with the existing
        (mode,sensor_id,seq) index, then seek their newest context row. A
        registered-source list would omit retired IDs. Archive-only rows have
        no context and never advance the checkpoint; trust and pending flags
        intentionally do not filter the local sequence. A long archive suffix
        can still require scanning, but normal local history avoids a full MAX.
        """
        greatest: int | None = None
        source = self.conn.execute(
            "SELECT sensor_id FROM samples WHERE mode=? ORDER BY sensor_id LIMIT 1", (mode,)
        ).fetchone()
        while source is not None:
            sensor_id = source[0]
            local = self.conn.execute(
                """SELECT s.seq FROM samples s JOIN sample_context c USING(sample_id)
                   WHERE s.mode=? AND s.sensor_id=? ORDER BY s.seq DESC LIMIT 1""",
                (mode, sensor_id),
            ).fetchone()
            if local is not None:
                seq = int(local[0])
                greatest = seq if greatest is None else max(greatest, seq)
            source = self.conn.execute(
                """SELECT sensor_id FROM samples WHERE mode=? AND sensor_id>?
                   ORDER BY sensor_id LIMIT 1""",
                (mode, sensor_id),
            ).fetchone()
        return 0 if greatest is None else greatest

    def begin_collector_run(self, mode: str, token: str, now: int) -> bool:
        """Durable active-run marker; recover an unclosed prior uncertainty window."""
        try:
            with self._transaction():
                prior = self.conn.execute(
                    "SELECT * FROM collector_run WHERE mode=?", (mode,)
                ).fetchone()
                interrupted = prior is not None and not prior["clean"]
                if interrupted:
                    # Only the interval since the last durable stable
                    # checkpoint is conservatively quarantined, not all prior
                    # history from the run. Raw sample rows stay unchanged.
                    self.conn.execute(
                        """UPDATE sample_context SET trusted=0,pending=0 WHERE sample_id IN
                           (SELECT sample_id FROM samples WHERE mode=? AND seq>?)""",
                        (mode, prior["safe_seq"]),
                    )
                    clock = self.conn.execute(
                        "SELECT epoch FROM clock_state WHERE mode=?", (mode,)
                    ).fetchone()
                    self._invalidate_clock_unlocked(mode, now, clock["epoch"] + 1 if clock else 0)
                self.conn.execute(
                    """INSERT INTO collector_run VALUES(?,?,0,?)
                       ON CONFLICT(mode) DO UPDATE SET token=excluded.token,clean=0,safe_seq=excluded.safe_seq""",
                    (mode, token, self._last_local_seq_unlocked(mode)),
                )
                return interrupted
        except sqlite3.Error:
            raise StorageError("collector_run_failed") from None

    def checkpoint_collector_run(
        self,
        mode: str,
        token: str,
        *,
        epoch: int,
        clean: bool = False,
        require_resolved: bool = False,
    ) -> bool:
        """Advance active trusted run; explicit fake supervisor also requires resolved context."""
        try:
            with self._transaction():
                clock = self.conn.execute(
                    "SELECT * FROM clock_state WHERE mode=?", (mode,)
                ).fetchone()
                if (
                    clock is None
                    or clock["epoch"] != epoch
                    or clock["confirm_since_ms"] is not None
                ):
                    return False
                # Opt-in only: evaluate staged context in the SAME writer
                # transaction as safe-sequence advancement, scoped to this mode.
                if (
                    require_resolved
                    and self.conn.execute(
                        """SELECT 1 FROM sample_context c JOIN samples s USING(sample_id)
                       WHERE s.mode=? AND c.pending=1 LIMIT 1""",
                        (mode,),
                    ).fetchone()
                    is not None
                ):
                    return False
                return (
                    self.conn.execute(
                        """UPDATE collector_run SET safe_seq=?,clean=? WHERE mode=? AND token=? AND clean=0""",
                        (self._last_local_seq_unlocked(mode), int(clean), mode, token),
                    ).rowcount
                    == 1
                )
        except sqlite3.Error:
            raise StorageError("collector_checkpoint_failed") from None

    def record_source_fault(self, mode: str, sensor_id: str, now: int, code: str) -> None:
        """A known attempted read failed validation/storage; do not fabricate an event."""
        try:
            with self._transaction():
                self._source_state_unlocked(mode, sensor_id, now, code)
        except sqlite3.Error:
            raise StorageError("source_state_failed") from None

    def append_local_event(
        self,
        event: dict,
        mode: str,
        *,
        epoch: int,
        ready: bool,
        checked_at: int,
        clock_fault: bool,
        timestamp_untrusted: bool,
    ) -> tuple[bool, bool]:
        """Stage raw+provenance atomically. No current head is trusted before confirmation."""
        validate_event(event, mode)
        sample = event["sample"]
        try:
            with self._transaction():
                row = self.conn.execute(
                    "SELECT * FROM clock_state WHERE mode=?", (mode,)
                ).fetchone()
                if row is None:
                    raise StorageError("clock_state_missing")
                if not self._insert_raw_unlocked(event):
                    return False, False
                if clock_fault and row["epoch"] == epoch:
                    self._invalidate_clock_unlocked(mode, checked_at, epoch + 1)
                global_uncertain = (
                    not ready
                    or clock_fault
                    or row["epoch"] != epoch
                    or row["confirm_since_ms"] is not None
                )
                eligible = not global_uncertain and not timestamp_untrusted
                self.conn.execute(
                    "INSERT INTO sample_context VALUES(?,?,0,?)",
                    (event["sample_id"], epoch, int(eligible)),
                )
                self._source_state_unlocked(
                    mode,
                    sample["sensor_id"],
                    checked_at,
                    "invalid_sample"
                    if timestamp_untrusted and not global_uncertain
                    else "clock_uncertain",
                )
                # Eligible staging remains quarantined until the backend
                # separately observes the clock after this actual DB commit.
                return True, eligible
        except sqlite3.Error:
            raise StorageError("sample_write_failed") from None

    def confirm_local_event(self, event: dict, mode: str, *, epoch: int, checked_at: int) -> bool:
        """Promote this exact staged acquisition only under its still-trusted epoch."""
        validate_event(event, mode)
        try:
            with self._transaction():
                row = self.conn.execute(
                    "SELECT * FROM clock_state WHERE mode=?", (mode,)
                ).fetchone()
                if row is None or row["epoch"] != epoch or row["confirm_since_ms"] is not None:
                    return False
                existing = self.conn.execute(
                    "SELECT * FROM samples WHERE sample_id=?", (event["sample_id"],)
                ).fetchone()
                if existing is None:
                    return False
                if existing["mode"] != mode or self._sample_unlocked(existing) != event["sample"]:
                    raise SampleConflict("sample_id_conflict")
                changed = self.conn.execute(
                    """UPDATE sample_context SET trusted=1,pending=0
                       WHERE sample_id=? AND epoch=? AND pending=1 AND trusted=0
                       AND sample_id IN (SELECT sample_id FROM samples WHERE mode=? AND sensor_id=?)""",
                    (event["sample_id"], epoch, mode, event["sample"]["sensor_id"]),
                ).rowcount
                if changed != 1:
                    return False
                self.conn.execute(
                    "UPDATE clock_state SET observed_wall_ms=MAX(observed_wall_ms,?) WHERE mode=?",
                    (checked_at, mode),
                )
                self._source_state_unlocked(mode, event["sample"]["sensor_id"], checked_at, None)
                return True
        except sqlite3.Error:
            raise StorageError("sample_confirm_failed") from None

    def current_view(self, mode: str) -> tuple[dict, dict, dict]:
        """Known trusted local acquisition heads; legacy raw fallback is display only."""
        latest, last_valid, states = {}, {}, {}
        try:
            with self.lock:
                for sid, metrics in SENSOR_REGISTRY.items():
                    trusted = self.conn.execute(
                        """SELECT s.* FROM samples s JOIN sample_context c USING(sample_id)
                           WHERE s.mode=? AND s.sensor_id=? AND c.trusted=1
                           ORDER BY s.seq DESC LIMIT 1""",
                        (mode, sid),
                    ).fetchone()
                    raw = trusted
                    if raw is None:
                        raw = self.conn.execute(
                            """SELECT s.* FROM samples s LEFT JOIN sample_context c USING(sample_id)
                               WHERE s.mode=? AND s.sensor_id=? AND c.sample_id IS NULL
                               ORDER BY s.captured_at_ms DESC,s.seq DESC LIMIT 1""",
                            (mode, sid),
                        ).fetchone()
                    if raw is not None:
                        latest[sid] = self._sample_unlocked(raw)
                    for metric in metrics:
                        relation = "c.trusted=1" if trusted is not None else "c.sample_id IS NULL"
                        order = (
                            "s.seq DESC"
                            if trusted is not None
                            else "s.captured_at_ms DESC,s.seq DESC"
                        )
                        row = self.conn.execute(
                            f"""SELECT s.captured_at_ms FROM samples s
                               JOIN measurements m USING(sample_id)
                               LEFT JOIN sample_context c USING(sample_id)
                               WHERE s.mode=? AND s.sensor_id=? AND m.metric=? AND m.quality='valid'
                               AND {relation} ORDER BY {order} LIMIT 1""",
                            (mode, sid, metric),
                        ).fetchone()
                        if row is not None:
                            last_valid[sid, metric] = row["captured_at_ms"]
                    state = self.conn.execute(
                        "SELECT * FROM source_state WHERE mode=? AND sensor_id=?", (mode, sid)
                    ).fetchone()
                    last_attempt = self.conn.execute(
                        """SELECT s.captured_at_ms FROM samples s JOIN sample_context c USING(sample_id)
                           WHERE s.mode=? AND s.sensor_id=? ORDER BY s.seq DESC LIMIT 1""",
                        (mode, sid),
                    ).fetchone()
                    states[sid] = {
                        "last_attempt_at_ms": last_attempt["captured_at_ms"]
                        if last_attempt
                        else (raw["captured_at_ms"] if raw else None),
                        "checked_at_ms": state["checked_at_ms"] if state else None,
                        "fault_code": state["fault_code"]
                        if state and state["fault_code"]
                        else (None if trusted is not None else "clock_uncertain"),
                        "trusted": trusted is not None,
                    }
            return latest, last_valid, states
        except sqlite3.Error:
            raise StorageError("current_state_failed") from None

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
            "time_quality": {"policy": "local-time-v2", "series": []},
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
                                  SUM(CASE WHEN c.trusted=0 THEN 0 ELSE 1 END) AS n,
                                  MIN(CASE WHEN c.trusted=0 THEN NULL ELSE m.value END) AS low,
                                  MAX(CASE WHEN c.trusted=0 THEN NULL ELSE m.value END) AS high,
                                  TOTAL(CASE WHEN c.trusted=0 THEN NULL ELSE m.value END) AS total,
                                  SUM(CASE WHEN c.trusted=0 THEN 1 ELSE 0 END) AS quarantined,
                                  SUM(CASE WHEN c.sample_id IS NULL THEN 1 ELSE 0 END) AS unverified
                           FROM samples s JOIN measurements m ON m.sample_id=s.sample_id
                           LEFT JOIN sample_context c ON c.sample_id=s.sample_id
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
                                "mean": row["total"] / row["n"]
                                if row is not None and row["n"]
                                else None,
                            }
                        )
                    count = sum(r["n"] for r in rows)
                    summary = {
                        "count": count,
                        "min": min((r["low"] for r in rows if r["n"]), default=None),
                        "max": max((r["high"] for r in rows if r["n"]), default=None),
                        "mean": math.fsum(r["total"] for r in rows) / count if count else None,
                    }
                    result["series"].append(
                        {"sensor_id": sensor_id, "summary": summary, "points": points}
                    )
                    result["time_quality"]["series"].append(
                        {
                            "sensor_id": sensor_id,
                            "quarantined_count": sum(r["quarantined"] for r in rows),
                            "legacy_or_imported_count": sum(r["unverified"] for r in rows),
                            "quarantined_per_bucket": [
                                aggregate[i]["quarantined"] if i in aggregate else 0
                                for i in range(query.bucket_count)
                            ],
                            "legacy_or_imported_per_bucket": [
                                aggregate[i]["unverified"] if i in aggregate else 0
                                for i in range(query.bucket_count)
                            ],
                        }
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
