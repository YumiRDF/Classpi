"""Small exact checkpoint sequence edge cases; only disposable SQLite."""

from __future__ import annotations

import json
import runpy
import sqlite3
import tempfile
from contextlib import closing
from pathlib import Path

from smart_classroom.models import SampleContractError
from smart_classroom.storage import Storage

STUDY = runpy.run_path(str(Path(__file__).with_name("study-checkpoint-lookup.py")))
fixture = STUDY["fixture"]
compare = STUDY["compare_queries"]
raw_hash = STUDY["raw_hash"]
START = STUDY["START_MS"]
MINUTE = STUDY["MINUTE_MS"]


def main():
    if not __debug__:
        raise RuntimeError("Run without Python optimization.")
    with tempfile.TemporaryDirectory(prefix="classpi-sequence-edges-") as directory:
        path = Path(directory) / "edge.sqlite3"
        backup = Path(directory) / "edge-copy.sqlite3"
        store = Storage(path)
        findings = {}
        try:
            assert compare(store.conn, "mock")["original"]["seq"] == 0
            assert not store.begin_collector_run("mock", "synthetic-edges", START)
            epoch, ready = store.prepare_local_round(
                "mock", START, discontinuity=False, recovery_ms=MINUTE
            )
            assert ready
            first = fixture(0, "dht22")
            inserted, eligible = store.append_local_event(
                first,
                "mock",
                epoch=epoch,
                ready=ready,
                checked_at=START,
                clock_fault=False,
                timestamp_untrusted=False,
            )
            assert inserted and eligible
            assert store.confirm_local_event(first, "mock", epoch=epoch, checked_at=START)
            base = compare(store.conn, "mock")["original"]["seq"]
            # Future-timestamp archive never advances local checkpoint.
            archived = fixture(5, "dht22")
            archived["sample"]["captured_at_ms"] += 1_000_000_000
            assert store.append_event(archived, "mock")
            assert compare(store.conn, "mock")["original"]["seq"] == base
            # A local normalized record whose timestamp fails provenance is
            # quarantined, but its raw local sequence is still part of the
            # checkpoint window and must be included by every contender.
            rejected = fixture(1, "bme280")
            rejected["sample"]["captured_at_ms"] = START - MINUTE
            inserted, eligible = store.append_local_event(
                rejected,
                "mock",
                epoch=epoch,
                ready=ready,
                checked_at=START,
                clock_fault=False,
                timestamp_untrusted=True,
            )
            assert inserted and not eligible
            rejected_seq = compare(store.conn, "mock")["original"]["seq"]
            assert rejected_seq > base
            assert tuple(
                store.conn.execute(
                    "SELECT trusted,pending FROM sample_context WHERE sample_id=?",
                    (rejected["sample_id"],),
                ).fetchone()
            ) == (0, 0)
            # The next local record remains staged/pending; sequence is not
            # filtered on trust, though no current decision may use it.
            pending = fixture(2, "dht22")
            inserted, eligible = store.append_local_event(
                pending,
                "mock",
                epoch=epoch,
                ready=ready,
                checked_at=pending["sample"]["captured_at_ms"],
                clock_fault=False,
                timestamp_untrusted=False,
            )
            assert inserted and eligible
            pending_seq = compare(store.conn, "mock")["original"]["seq"]
            assert pending_seq > rejected_seq
            assert tuple(
                store.conn.execute(
                    "SELECT trusted,pending FROM sample_context WHERE sample_id=?",
                    (pending["sample_id"],),
                ).fetchone()
            ) == (0, 1)
            assert not store.append_event(first, "mock")  # exact duplicate remains no-op
            unknown = fixture(3, "dht22")
            unknown["sample"]["sensor_id"] = "unregistered"
            try:
                store.append_local_event(
                    unknown,
                    "mock",
                    epoch=epoch,
                    ready=ready,
                    checked_at=START,
                    clock_fault=False,
                    timestamp_untrusted=False,
                )
            except SampleContractError:
                pass
            else:
                raise AssertionError("unregistered local source accepted")
            assert compare(store.conn, "mock")["original"]["seq"] == pending_seq
            with store._transaction():
                store.conn.execute("CREATE INDEX checkpoint_trial_mode_seq ON samples(mode,seq)")
            assert compare(store.conn, "mock", index=True)["original"]["seq"] == pending_seq
            assert compare(store.conn, "live", index=True)["original"]["seq"] == 0
            original_raw = raw_hash(store.conn)
            with closing(sqlite3.connect(backup)) as target:
                store.conn.backup(target)
            with closing(sqlite3.connect(backup)) as copied:
                assert raw_hash(copied) == original_raw
                assert copied.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
                assert compare(copied, "mock", index=True)["original"]["seq"] == pending_seq
            findings = {
                "trusted_local_seq": base,
                "quarantined_local_seq": rejected_seq,
                "pending_local_seq": pending_seq,
                "archive_never_advances": True,
                "unknown_local_source_rejected": True,
                "all_query_results_equal": True,
                "backup_raw_hash": original_raw,
            }
        finally:
            store.close()
        restored = Storage(backup)
        try:
            assert raw_hash(restored.conn) == findings["backup_raw_hash"]
            assert tuple(
                restored.conn.execute(
                    "SELECT trusted,pending FROM sample_context WHERE sample_id=?",
                    (pending["sample_id"],),
                ).fetchone()
            ) == (0, 0)
            assert (
                compare(restored.conn, "mock", index=True)["original"]["seq"]
                == findings["pending_local_seq"]
            )
            findings["restored_orphan_quarantined_but_seq_unchanged"] = True
        finally:
            restored.close()
        print(json.dumps(findings, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
