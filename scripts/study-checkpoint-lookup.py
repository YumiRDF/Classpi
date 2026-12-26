"""Isolated study of local checkpoint sequence lookup (not a runtime change).

Uses the reviewed seven-day synthetic fixture. Trial index exists only in
disposable SQLite databases; source classes are unchanged. 'live' rows in the
mixed-mode stress are synthetic storage records only, never actual acquisition
or broker events. Run with the reviewed locked environment.
"""

from __future__ import annotations

import hashlib
import json
import platform
import runpy
import sqlite3
import statistics
import sys
import tempfile
from collections import defaultdict
from contextlib import closing
from pathlib import Path
from time import perf_counter, perf_counter_ns
from uuid import NAMESPACE_URL, uuid5

from smart_classroom.models import SENSOR_REGISTRY
from smart_classroom.storage import Storage

FIXTURE = runpy.run_path(str(Path(__file__).with_name("verify-storage-v2.py")))
fixture = FIXTURE["fixture"]
read_connection = FIXTURE["read_connection"]
size_snapshot = FIXTURE["size_snapshot"]
verify_history = FIXTURE["verify_history"]
verify_quarantine = FIXTURE["verify_quarantine"]
local_stage = FIXTURE["local_stage"]
logical_hash = FIXTURE["logical_hash"]
raw_hash = FIXTURE["raw_hash"]
states = FIXTURE["states"]
START_MS = FIXTURE["START_MS"]
MINUTE_MS = FIXTURE["MINUTE_MS"]
DAY_MINUTES = FIXTURE["DAY_MINUTES"]
DAYS = FIXTURE["DAYS"]
SINGLE_QUARANTINE = FIXTURE["SINGLE_QUARANTINE"]
GLOBAL_QUARANTINE = FIXTURE["GLOBAL_QUARANTINE"]

BASE = """SELECT COALESCE(MAX(s.seq),0) FROM samples s
          JOIN sample_context c USING(sample_id) WHERE s.mode=?"""
REVERSE = """SELECT s.seq FROM samples s JOIN sample_context c USING(sample_id)
             WHERE s.mode=? ORDER BY s.seq DESC LIMIT 1"""
BY_SOURCE = """SELECT s.seq FROM samples s JOIN sample_context c USING(sample_id)
               WHERE s.mode=? AND s.sensor_id=? ORDER BY s.seq DESC LIMIT 1"""
FIRST_SOURCE = "SELECT sensor_id FROM samples WHERE mode=? ORDER BY sensor_id LIMIT 1"
NEXT_SOURCE = (
    "SELECT sensor_id FROM samples WHERE mode=? AND sensor_id>? ORDER BY sensor_id LIMIT 1"
)
TRIAL_INDEX = "checkpoint_trial_mode_seq"
ARCHIVE_BEFORE = 10_000
ARCHIVE_TAIL = 60_000
VM_QUANTUM = 100


def baseline(connection, mode):
    return int(connection.execute(BASE, (mode,)).fetchone()[0])


def reverse(connection, mode):
    row = connection.execute(REVERSE, (mode,)).fetchone()
    return int(row[0]) if row is not None else 0


def by_source(connection, mode):
    # The accepted append-local-event contract validates every source against
    # SENSOR_REGISTRY; archived records never get sample_context rows.
    rows = [connection.execute(BY_SOURCE, (mode, sid)).fetchone() for sid in SENSOR_REGISTRY]
    return max((int(row[0]) for row in rows if row is not None), default=0)


def seek_sources(connection, mode):
    """Enumerate actual sensor IDs by index range seeks, not a DISTINCT full scan."""
    greatest = 0
    row = connection.execute(FIRST_SOURCE, (mode,)).fetchone()
    while row is not None:
        sensor_id = row[0]
        found = connection.execute(BY_SOURCE, (mode, sensor_id)).fetchone()
        if found is not None:
            greatest = max(greatest, int(found[0]))
        row = connection.execute(NEXT_SOURCE, (mode, sensor_id)).fetchone()
    return greatest


class TrialSeekSources(Storage):
    """Isolated zero-index query using actual historical sensor IDs."""

    def _last_local_seq_unlocked(self, mode):
        return seek_sources(self.conn, mode)


class TrialModeIndex(Storage):
    """Temporary index and trial checkpoint lookup; never production source."""

    def __init__(self, path):
        super().__init__(path)
        with self._transaction():
            self.conn.execute(f"CREATE INDEX {TRIAL_INDEX} ON samples(mode,seq)")

    def _last_local_seq_unlocked(self, mode):
        return reverse(self.conn, mode)


class TrialExistingIndex(Storage):
    """Trial per-registered-source reverse lookup; no added index/schema."""

    def _last_local_seq_unlocked(self, mode):
        return by_source(self.conn, mode)


def state_hash(connection):
    """Canonical row and metadata hash, excluding intentionally differing index DDL."""
    sha = hashlib.sha256()
    for sql in (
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
            sha.update((json.dumps(list(row), ensure_ascii=True, allow_nan=False) + "\n").encode())
    return sha.hexdigest()


def measure(connection, function, mode, *, repeats=11):
    calls = [0]

    def progress():
        calls[0] += 1
        return 0

    connection.set_progress_handler(progress, VM_QUANTUM)
    try:
        result = function(connection, mode)
    finally:
        connection.set_progress_handler(None, 0)
    timings = []
    for _ in range(repeats):
        start = perf_counter_ns()
        assert function(connection, mode) == result
        timings.append((perf_counter_ns() - start) / 1_000_000)
    return {
        "seq": result,
        "vm_progress_callbacks": calls[0],
        "instructions_per_callback": VM_QUANTUM,
        "median_ms": round(statistics.median(timings), 6),
        "max_ms": round(max(timings), 6),
    }


def plan(connection, sql, args):
    return [row[3] for row in connection.execute("EXPLAIN QUERY PLAN " + sql, args)]


def compare_queries(connection, mode, *, index=False):
    results = {
        "original": measure(connection, baseline, mode),
        "existing_index_per_source": measure(connection, by_source, mode),
        "seek_actual_sources": measure(connection, seek_sources, mode),
        "seek_first_plan": plan(connection, FIRST_SOURCE, (mode,)),
        "seek_next_plan": plan(connection, NEXT_SOURCE, (mode, "dht22")),
        "original_plan": plan(connection, BASE, (mode,)),
        "existing_index_plan": plan(connection, BY_SOURCE, (mode, "dht22")),
    }
    assert results["original"]["seq"] == results["existing_index_per_source"]["seq"]
    assert results["original"]["seq"] == results["seek_actual_sources"]["seq"]
    if index:
        results["trial_mode_sequence"] = measure(connection, reverse, mode)
        results["trial_mode_sequence_plan"] = plan(connection, REVERSE, (mode,))
        assert results["trial_mode_sequence"]["seq"] == results["original"]["seq"]
    return results


def seven_days(root, name, cls):
    path = root / f"{name}.sqlite3"
    backup_path = root / f"{name}-backup.sqlite3"
    storage = cls(path)
    values, quarantine = defaultdict(list), defaultdict(list)
    result = {}
    elapsed = 0.0
    try:
        settings = storage.patch_settings(0, {"temperature_yellow_c": 25})
        assert not storage.begin_collector_run("mock", "synthetic-run", START_MS)
        for minute in range(DAYS * DAY_MINUTES):
            now = START_MS + minute * MINUTE_MS
            start = perf_counter()
            epoch, ready = storage.prepare_local_round(
                "mock",
                now,
                discontinuity=False,
                recovery_ms=MINUTE_MS,
                recovery_observed_ms=MINUTE_MS if minute else 0,
            )
            assert ready
            if minute:
                assert storage.checkpoint_collector_run("mock", "synthetic-run", epoch=epoch)
            if minute == GLOBAL_QUARANTINE:
                storage.flag_clock_uncertain("mock", now)
                epoch, ready = storage.prepare_local_round(
                    "mock",
                    now,
                    discontinuity=False,
                    recovery_ms=MINUTE_MS,
                )
                assert not ready
            for sid in SENSOR_REGISTRY:
                event = fixture(minute, sid)
                accepted = local_stage(
                    storage,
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
                            quarantine[key].append(now)
            elapsed += perf_counter() - start
            if minute + 1 in (DAY_MINUTES, DAYS * DAY_MINUTES):
                day = (minute + 1) // DAY_MINUTES
                snapshot = size_snapshot(path)
                with closing(read_connection(path)) as read:
                    metadata = states(read)
                assert metadata["samples"] == day * DAY_MINUTES * 2
                assert metadata["measurements"] == day * DAY_MINUTES * 5
                assert metadata["pending"] == 0
                snapshot["provenance"] = metadata
                snapshot["storage_path_seconds"] = round(elapsed, 3)
                snapshot["history"] = verify_history(storage, minute + 1, values)
                snapshot["time_quality"] = verify_quarantine(storage, minute + 1, quarantine)
                result[f"day_{day}"] = snapshot
        settings = storage.patch_settings(settings[0], {"humidity_yellow_pct": 61})
        assert storage.checkpoint_collector_run("mock", "synthetic-run", epoch=epoch, clean=True)
        with closing(read_connection(path)) as reader:
            metadata = states(reader)
            assert metadata["context"] == {0: 3, 1: 20157}
            canonical = state_hash(reader)
            raw = raw_hash(reader)
            exact = logical_hash(reader)
            result["checkpoint_queries"] = compare_queries(
                reader, "mock", index=cls is TrialModeIndex
            )
            for measurement in result["checkpoint_queries"].values():
                if isinstance(measurement, dict) and "seq" in measurement:
                    assert measurement["seq"] == DAYS * DAY_MINUTES * 2
            with closing(sqlite3.connect(backup_path)) as backup:
                reader.backup(backup)
        with closing(read_connection(backup_path)) as backup:
            assert (
                logical_hash(backup) == exact
                and state_hash(backup) == canonical
                and raw_hash(backup) == raw
            )
            assert states(backup) == metadata
        # Independently append only to restored copy via the unchanged Storage
        # class, proving trial metadata/index does not alter event semantics.
        copy = Storage(backup_path)
        try:
            assert copy.get_settings() == settings
            after = START_MS + DAYS * DAY_MINUTES * MINUTE_MS
            assert not copy.begin_collector_run("mock", "synthetic-restored", after)
            ep, ready = copy.prepare_local_round(
                "mock", after, discontinuity=False, recovery_ms=MINUTE_MS
            )
            assert ready and local_stage(copy, fixture(DAYS * DAY_MINUTES, "dht22"), ep, ready)
            with closing(read_connection(backup_path)) as read:
                after_state = states(read)
                assert after_state["samples"] == metadata["samples"] + 1
                assert after_state["measurements"] == metadata["measurements"] + 2
                assert state_hash(read) != canonical
        finally:
            copy.close()
        with closing(read_connection(path)) as read:
            assert (
                logical_hash(read) == exact
                and state_hash(read) == canonical
                and raw_hash(read) == raw
            )
        result["integrity_backup"] = {
            "raw_hash": raw,
            "row_and_metadata_hash": canonical,
            "source_and_original_backup_full_hash": exact,
            "copy_append_source_unchanged": True,
        }
        return path, result
    finally:
        storage.close()


def archive_event(index, mode):
    sid = "dht22" if (index // 2) % 2 == 0 else "bme280"
    result = fixture(index % (DAYS * DAY_MINUTES), sid)
    result["mode"] = mode
    result["sample_id"] = str(uuid5(NAMESPACE_URL, f"checkpoint-study-archive/{index}/{mode}"))
    return result


def mixed_archive_stress(root, seven_day_path):
    mixed = root / "mixed.sqlite3"
    with (
        closing(read_connection(seven_day_path)) as original,
        closing(sqlite3.connect(mixed)) as target,
    ):
        original.backup(target)
    storage = Storage(mixed)
    report = {}
    try:
        # Valid archive-only live-shaped mode has no local sequence yet.
        for i in range(ARCHIVE_BEFORE):
            assert storage.append_event(archive_event(i, "live"), "live")
        report["archive_only_live"] = compare_queries(storage.conn, "live")
        assert report["archive_only_live"]["original"]["seq"] == 0
        # Two synthetic local live-shaped storage acquisitions (not live app).
        stamp = START_MS + DAYS * DAY_MINUTES * MINUTE_MS
        assert not storage.begin_collector_run("live", "synthetic-live-storage", stamp)
        epoch, ready = storage.prepare_local_round(
            "live", stamp, discontinuity=False, recovery_ms=MINUTE_MS
        )
        assert ready
        for sid in SENSOR_REGISTRY:
            evt = fixture(DAYS * DAY_MINUTES, sid)
            evt["mode"] = "live"
            evt["sample_id"] = str(uuid5(NAMESPACE_URL, f"checkpoint-study-local/{sid}"))
            inserted, eligible = storage.append_local_event(
                evt,
                "live",
                epoch=epoch,
                ready=ready,
                checked_at=stamp,
                clock_fault=False,
                timestamp_untrusted=False,
            )
            assert (
                inserted
                and eligible
                and storage.confirm_local_event(evt, "live", epoch=epoch, checked_at=stamp)
            )
        assert storage.checkpoint_collector_run(
            "live", "synthetic-live-storage", epoch=epoch, clean=True
        )
        last = {mode: baseline(storage.conn, mode) for mode in ("mock", "live")}
        assert (
            last["mock"] == DAYS * DAY_MINUTES * 2
            and last["live"] == DAYS * DAY_MINUTES * 2 + ARCHIVE_BEFORE + 2
        )

        # Large interleaved archive tail, deliberately timestamped both earlier
        # and later than latest local; archive must never advance local seq.
        for i in range(ARCHIVE_BEFORE, ARCHIVE_BEFORE + ARCHIVE_TAIL):
            mode = "mock" if i % 2 == 0 else "live"
            archived = archive_event(i, mode)
            if i % 5 == 0:
                archived["sample"]["captured_at_ms"] += 100 * 24 * 60 * 60 * 1000
            assert storage.append_event(archived, mode)
        report["before_trial_index"] = {mode: compare_queries(storage.conn, mode) for mode in last}
        for mode, expected in last.items():
            assert report["before_trial_index"][mode]["original"]["seq"] == expected
        canonical = state_hash(storage.conn)
        logical_size_before = size_snapshot(mixed)["logical_allocated_bytes"]
        with storage._transaction():
            storage.conn.execute(f"CREATE INDEX {TRIAL_INDEX} ON samples(mode,seq)")
        report["after_trial_index"] = {
            mode: compare_queries(storage.conn, mode, index=True) for mode in last
        }
        for mode, expected in last.items():
            assert report["after_trial_index"][mode]["trial_mode_sequence"]["seq"] == expected
        assert state_hash(storage.conn) == canonical
        report["trial_index_extra_logical_bytes"] = (
            size_snapshot(mixed)["logical_allocated_bytes"] - logical_size_before
        )
        with closing(read_connection(mixed)) as read:
            report["mixed_storage_counts"] = states(read)
        report["archive_before"] = ARCHIVE_BEFORE
        report["archive_tail"] = ARCHIVE_TAIL
        report["local_seq_expected"] = last
        return report
    finally:
        storage.close()


def main():
    if not __debug__:
        raise RuntimeError("Run without Python optimization.")
    with tempfile.TemporaryDirectory(prefix="classpi-checkpoint-study-") as directory:
        root = Path(directory)
        old, base = seven_days(root, "original", Storage)

        def progress(name, report):
            print(
                name,
                json.dumps(
                    {
                        "day7_bytes": report["day_7"]["logical_allocated_bytes"],
                        "elapsed_s": report["day_7"]["storage_path_seconds"],
                        "checkpoint": report["checkpoint_queries"],
                        "data_hash": report["integrity_backup"]["row_and_metadata_hash"],
                    },
                    sort_keys=True,
                ),
                file=sys.stderr,
                flush=True,
            )

        progress("original", base)
        _, existing = seven_days(root, "existing-index", TrialExistingIndex)
        progress("existing-index", existing)
        _, indexed = seven_days(root, "additional-index", TrialModeIndex)
        progress("mode-sequence-index", indexed)
        _, seeked = seven_days(root, "seek-source", TrialSeekSources)
        progress("actual-source-seek", seeked)
        for trial in (existing, indexed, seeked):
            assert trial["integrity_backup"]["raw_hash"] == base["integrity_backup"]["raw_hash"]
            assert (
                trial["integrity_backup"]["row_and_metadata_hash"]
                == base["integrity_backup"]["row_and_metadata_hash"]
            )
        for day in ("day_1", "day_7"):
            assert existing[day]["logical_allocated_bytes"] == base[day]["logical_allocated_bytes"]
        data = {
            "python": platform.python_version(),
            "sqlite": sqlite3.sqlite_version,
            "fixture_days": DAYS,
            "original": base,
            "existing_index": existing,
            "trial_mode_sequence": indexed,
            "seek_actual_sources": seeked,
            "mixed_archive": mixed_archive_stress(root, old),
        }
        data["index_extra_day7_bytes"] = (
            indexed["day_7"]["logical_allocated_bytes"] - base["day_7"]["logical_allocated_bytes"]
        )
        print(json.dumps(data, indent=2, sort_keys=True, allow_nan=False))


if __name__ == "__main__":
    main()
