"""Checkpoint sequence optimized-query regressions on disposable SQLite only."""

from __future__ import annotations

import sqlite3
from contextlib import closing

import pytest

from smart_classroom.models import SampleContractError, make_event
from smart_classroom.sensors import MockSensor
from smart_classroom.storage import Storage, StorageError

START = 1_798_218_000_000
INTERVAL = 60_000
OLD_SQL = """SELECT COALESCE(MAX(s.seq),0) FROM samples s
             JOIN sample_context c USING(sample_id) WHERE s.mode=?"""
DHT = {"temperature_c": 21.5, "humidity_pct": 48.2}
BME = {"temperature_c": 21.7, "humidity_pct": 47.9, "pressure_hpa": 1013.2}


def event(sample_id, mode="mock", sensor="dht22", timestamp=START):
    sample = MockSensor(
        sensor, [DHT if sensor == "dht22" else BME], clock_ms=lambda: timestamp
    ).read()
    return make_event(sample, mode, sample_id)


def parity(store, mode):
    with store._transaction():
        expected = int(store.conn.execute(OLD_SQL, (mode,)).fetchone()[0])
        assert store._last_local_seq_unlocked(mode) == expected
        return expected


def seq_of(store, sample_id):
    return store.conn.execute("SELECT seq FROM samples WHERE sample_id=?", (sample_id,)).fetchone()[
        0
    ]


def safe_seq(store, mode="mock"):
    return store.conn.execute(
        "SELECT safe_seq FROM collector_run WHERE mode=?", (mode,)
    ).fetchone()[0]


def context(store, sample_id):
    return tuple(
        store.conn.execute(
            "SELECT epoch,trusted,pending FROM sample_context WHERE sample_id=?", (sample_id,)
        ).fetchone()
    )


def prepare(store, mode, now=START):
    epoch, ready = store.prepare_local_round(mode, now, discontinuity=False, recovery_ms=INTERVAL)
    assert ready
    return epoch


def stage(store, sample, epoch, *, untrusted=False, confirm=True):
    inserted, eligible = store.append_local_event(
        sample,
        sample["mode"],
        epoch=epoch,
        ready=True,
        checked_at=sample["sample"]["captured_at_ms"],
        clock_fault=False,
        timestamp_untrusted=untrusted,
    )
    assert inserted and eligible is not untrusted
    if confirm and eligible:
        assert store.confirm_local_event(
            sample, sample["mode"], epoch=epoch, checked_at=sample["sample"]["captured_at_ms"]
        )
    return seq_of(store, sample["sample_id"])


def raw_rows(connection):
    return tuple(
        tuple(tuple(row) for row in connection.execute(sql))
        for sql in (
            "SELECT * FROM samples ORDER BY seq",
            "SELECT * FROM measurements ORDER BY sample_id,ordinal,metric",
        )
    )


def all_rows(connection):
    return tuple(connection.iterdump())


def hypothetical_historical(store, sample_id, mode, source, *, local=True, trusted=1, pending=0):
    """Test-only historical DB row, not a way to accept unknown sensor events."""
    with store._transaction():
        store.conn.execute(
            "INSERT INTO samples(sample_id,mode,sensor_id,captured_at_ms,status,error_code) "
            "VALUES(?,?,?,?,?,NULL)",
            (sample_id, mode, source, START, "ok"),
        )
        store.conn.execute(
            "INSERT INTO measurements VALUES(?,?,?,?,?,?)",
            (sample_id, 0, "temperature_c", 21.5, "°C", "valid"),
        )
        if local:
            store.conn.execute(
                "INSERT INTO sample_context VALUES(?,?,?,?)", (sample_id, 0, trusted, pending)
            )
    return seq_of(store, sample_id)


def test_exact_modes_archives_trust_pending_and_checkpoint(tmp_path):
    store = Storage(tmp_path / "sequence.sqlite3")
    try:
        assert parity(store, "mock") == parity(store, "live") == 0
        assert store.append_event(event("archive-only", timestamp=START + 10**8))
        assert parity(store, "mock") == 0
        assert not store.begin_collector_run("mock", "first", START)
        assert safe_seq(store) == 0
        epoch = prepare(store, "mock")
        confirmed = event("local-confirmed")
        first = stage(store, confirmed, epoch)
        assert parity(store, "mock") == first
        assert store.append_event(event("future-archive", timestamp=START + 10**9))
        assert parity(store, "mock") == first
        assert not store.begin_collector_run("live", "other", START)
        live_epoch = prepare(store, "live")
        live_seq = stage(store, event("other-mode-local", "live", "bme280"), live_epoch)
        assert parity(store, "live") == live_seq and parity(store, "mock") == first
        rejected = stage(
            store, event("quarantined", timestamp=START - INTERVAL), epoch, untrusted=True
        )
        assert rejected > first and context(store, "quarantined") == (epoch, 0, 0)
        assert parity(store, "mock") == rejected
        pending = stage(store, event("pending"), epoch, confirm=False)
        assert pending > rejected and context(store, "pending") == (epoch, 0, 1)
        assert parity(store, "mock") == pending
        assert not store.append_event(confirmed)  # exact duplicate, no new local sequence
        unknown = event("unregistered")
        unknown["sample"]["sensor_id"] = "retired"
        with pytest.raises(SampleContractError):
            store.append_local_event(
                unknown,
                "mock",
                epoch=epoch,
                ready=True,
                checked_at=START,
                clock_fault=False,
                timestamp_untrusted=False,
            )
        assert parity(store, "mock") == pending
        assert store.checkpoint_collector_run("mock", "first", epoch=epoch)
        assert safe_seq(store) == pending
        assert safe_seq(store, "live") == 0  # its checkpoint wasn't advanced by mock
        assert parity(store, "live") == live_seq
    finally:
        store.close()


def test_actual_historical_sources_recovery_and_online_backup(tmp_path):
    path, copied = tmp_path / "historical.sqlite3", tmp_path / "backup.sqlite3"
    store = Storage(path)
    try:
        # Hypothetical older IDs are present in historical records, not in
        # current sensor registry. The exact old MAX includes all context.
        first = hypothetical_historical(store, "retired-first", "mock", "a-retired")
        late = hypothetical_historical(store, "retired-last", "mock", "z-retired")
        other = hypothetical_historical(store, "other-historical", "live", "ä-older")
        hypothetical_historical(store, "archive-other", "mock", "archive-only", local=False)
        assert parity(store, "mock") == late > first
        assert parity(store, "live") == other
        assert not store.begin_collector_run("mock", "active", START)
        assert safe_seq(store) == late
        epoch = prepare(store, "mock")
        current = stage(store, event("current"), epoch)
        assert store.checkpoint_collector_run("mock", "active", epoch=epoch)
        assert safe_seq(store) == current
        suffix = hypothetical_historical(
            store, "retired-suffix", "mock", "b-retired", pending=1, trusted=0
        )
        terminal = hypothetical_historical(
            store, "retired-terminal", "mock", "z-retired", trusted=1
        )
        assert terminal > suffix > current
        assert parity(store, "mock") == terminal
        pre_recovery = raw_rows(store.conn)
        assert store.begin_collector_run("mock", "replacement", START + INTERVAL)
        assert safe_seq(store) == terminal
        assert context(store, "retired-suffix") == (0, 0, 0)
        assert context(store, "retired-terminal") == (0, 0, 0)
        assert context(store, "retired-last") == (0, 1, 0)
        assert context(store, "other-historical") == (0, 1, 0)
        assert raw_rows(store.conn) == pre_recovery
        assert parity(store, "mock") == terminal and parity(store, "live") == other
        # Online backup from same source, including metadata and schema.
        original = all_rows(store.conn)
        with closing(sqlite3.connect(copied)) as target:
            store.conn.backup(target)
        with closing(sqlite3.connect(copied)) as target:
            assert all_rows(target) == original
            assert target.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
            assert target.execute("PRAGMA user_version").fetchone()[0] == 2
        restored = Storage(copied)
        try:
            assert parity(restored, "mock") == terminal
            assert parity(restored, "live") == other
            assert restored.append_event(event("copy-only", timestamp=START + 2 * INTERVAL))
            assert parity(restored, "mock") == terminal and raw_rows(restored.conn) != pre_recovery
        finally:
            restored.close()
        assert all_rows(store.conn) == original and raw_rows(store.conn) == pre_recovery
    finally:
        store.close()


def test_real_transaction_rolls_back_if_one_local_source_lookup_fails(tmp_path):
    class FailingSourceLookup(Storage):
        fail_lookup = False

        def _last_local_seq_unlocked(self, mode):
            assert self.conn.in_transaction  # both production callers' pre-existing transaction
            if not self.fail_lookup:
                return super()._last_local_seq_unlocked(mode)

            def deny_local_sequence_read(action, table, column, database, trigger):
                # First source seek reads mode/sensor_id; the next lookup
                # reads seq. SQLite authorizer may not report the implicit
                # USING(sample_id) read as sample_context.
                if action == sqlite3.SQLITE_READ and table == "samples" and column == "seq":
                    return sqlite3.SQLITE_DENY
                return sqlite3.SQLITE_OK

            self.conn.set_authorizer(deny_local_sequence_read)
            try:
                return super()._last_local_seq_unlocked(mode)
            finally:
                self.conn.set_authorizer(None)

    store = FailingSourceLookup(tmp_path / "rollback.sqlite3")
    try:
        assert not store.begin_collector_run("mock", "owned", START)
        epoch = prepare(store, "mock")
        stage(store, event("old-local"), epoch)
        assert store.checkpoint_collector_run("mock", "owned", epoch=epoch)
        stage(store, event("uncheckpointed"), epoch)
        before = all_rows(store.conn)
        store.fail_lookup = True
        with pytest.raises(StorageError, match="collector_run_failed"):
            store.begin_collector_run("mock", "failed-replacement", START + INTERVAL)
        assert all_rows(store.conn) == before
        with pytest.raises(StorageError, match="collector_checkpoint_failed"):
            store.checkpoint_collector_run("mock", "owned", epoch=epoch)
        assert all_rows(store.conn) == before
        store.fail_lookup = False
        assert store.begin_collector_run("mock", "replacement", START + 2 * INTERVAL)
        assert context(store, "uncheckpointed") == (epoch, 0, 0)
        assert context(store, "old-local") == (epoch, 1, 0)
        assert safe_seq(store) == seq_of(store, "uncheckpointed")
    finally:
        store.close()


def test_long_mixed_archive_tail_and_actual_index_no_schema_change(tmp_path):
    store = Storage(tmp_path / "tail.sqlite3")
    try:
        schema_before = tuple(
            tuple(r)
            for r in store.conn.execute("SELECT type,name,sql FROM sqlite_master ORDER BY name")
        )
        with store._transaction():
            # Synthetic mixed history incl retired actual IDs, then large
            # archive suffix. No direct insert method is part of production.
            rows = [
                (
                    f"hist-{i}",
                    "mock" if i % 2 == 0 else "live",
                    ("dht22", "bme280", "retired")[i % 3],
                    START + i,
                    "ok",
                    None,
                )
                for i in range(6000)
            ]
            store.conn.executemany(
                "INSERT INTO samples(sample_id,mode,sensor_id,captured_at_ms,status,error_code) VALUES(?,?,?,?,?,?)",
                rows,
            )
            store.conn.executemany(
                "INSERT INTO sample_context VALUES(?,?,?,?)",
                [(f"hist-{i}", 0, int(i % 5 != 0), 0) for i in range(6000)],
            )
            callbacks = 0

            def progress():
                nonlocal callbacks
                callbacks += 1
                return 0

            store.conn.set_progress_handler(progress, 100)
            try:
                original = store.conn.execute(OLD_SQL, ("mock",)).fetchone()[0]
                baseline_visits = callbacks
                callbacks = 0
                assert store._last_local_seq_unlocked("mock") == original
                actual_visits = callbacks
            finally:
                store.conn.set_progress_handler(None, 0)
            # Normal newest-local history uses existing index range seek;
            # progress callbacks are deterministic SQLite VM work not timings.
            assert baseline_visits > 0 and actual_visits < baseline_visits
            assert store._last_local_seq_unlocked("mock") == 5999
            assert store._last_local_seq_unlocked("live") == 6000
            tail = [
                (
                    f"archive-{i}",
                    "mock" if i % 2 == 0 else "live",
                    ("dht22", "bme280", "retired", "archive-only")[i % 4],
                    START + (10**9 if i % 2 else -(10**9)),
                    "ok",
                    None,
                )
                for i in range(12_000)
            ]
            store.conn.executemany(
                "INSERT INTO samples(sample_id,mode,sensor_id,captured_at_ms,status,error_code) VALUES(?,?,?,?,?,?)",
                tail,
            )
        before = all_rows(store.conn)
        assert parity(store, "mock") == 5999 and parity(store, "live") == 6000
        assert before == all_rows(store.conn)
        assert (
            tuple(
                tuple(r)
                for r in store.conn.execute("SELECT type,name,sql FROM sqlite_master ORDER BY name")
            )
            == schema_before
        )
        assert store.conn.execute("PRAGMA user_version").fetchone()[0] == 2
        assert store.conn.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
    finally:
        store.close()


def test_lookup_preserves_sql_max_semantics_even_for_nonstandard_historical_sequences(tmp_path):
    store = Storage(tmp_path / "historical-seq.sqlite3")
    try:
        # Hypothetical imported explicit negative sequences are not produced
        # by supported ingestion and cannot be valid collector safe_seq. The
        # lookup nevertheless preserves exact old COALESCE(MAX(...),0), rather
        # than silently changing the value to zero in the optimized method.
        with store._transaction():
            for seq, sensor in ((-10, "old-a"), (-2, "old-z")):
                sample_id = f"import{seq}"
                store.conn.execute(
                    "INSERT INTO samples VALUES(?,?,?,?,?,?,NULL)",
                    (seq, sample_id, "mock", sensor, START, "ok"),
                )
                store.conn.execute(
                    "INSERT INTO sample_context VALUES(?,?,?,?)", (sample_id, 0, 0, 0)
                )
        assert parity(store, "mock") == -2
        assert parity(store, "live") == 0
    finally:
        store.close()
