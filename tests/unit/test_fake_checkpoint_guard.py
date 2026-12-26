"""Opt-in pending-context checkpoint guard; disposable SQLite only."""

from test_checkpoint_lookup import START, context, event, prepare, raw_rows, safe_seq, stage

from smart_classroom.storage import Storage


def test_opt_in_pending_guard_is_atomic_mode_scoped_and_preserves_default(tmp_path):
    store = Storage(tmp_path / "pending.sqlite3")
    try:
        assert not store.begin_collector_run("mock", "mock-run", START)
        assert not store.begin_collector_run("live", "other-mode", START)
        mock_epoch, other_epoch = prepare(store, "mock"), prepare(store, "live")
        confirmed = stage(store, event("confirmed-local"), mock_epoch)
        other_pending = stage(
            store, event("other-mode-pending", "live"), other_epoch, confirm=False
        )
        assert context(store, "other-mode-pending") == (other_epoch, 0, 1)
        assert store.checkpoint_collector_run(
            "mock", "mock-run", epoch=mock_epoch, require_resolved=True
        )
        assert safe_seq(store, "mock") == confirmed and safe_seq(store, "live") == 0
        pending_event = event("actual-pending")
        pending = stage(store, pending_event, mock_epoch, confirm=False)
        raw = raw_rows(store.conn)
        for clean in (False, True):
            assert not store.checkpoint_collector_run(
                "mock", "mock-run", epoch=mock_epoch, clean=clean, require_resolved=True
            )
            assert safe_seq(store, "mock") == confirmed
            assert (
                store.conn.execute("SELECT clean FROM collector_run WHERE mode='mock'").fetchone()[
                    0
                ]
                == 0
            )
            assert context(store, "actual-pending") == (mock_epoch, 0, 1)
        assert raw_rows(store.conn) == raw
        assert not store.checkpoint_collector_run(
            "live", "other-mode", epoch=other_epoch, require_resolved=True
        )
        assert safe_seq(store, "live") == 0
        assert store.confirm_local_event(pending_event, "mock", epoch=mock_epoch, checked_at=START)
        assert store.checkpoint_collector_run(
            "mock", "mock-run", epoch=mock_epoch, clean=True, require_resolved=True
        )
        assert safe_seq(store, "mock") == pending
        assert (
            store.conn.execute("SELECT clean FROM collector_run WHERE mode='mock'").fetchone()[0]
            == 1
        )
        assert raw_rows(store.conn) == raw
        # Explicit opt-in only: existing baseline default deliberately uses all
        # local context sequence, including pending, as prior query study did.
        assert store.checkpoint_collector_run("live", "other-mode", epoch=other_epoch)
        assert safe_seq(store, "live") == other_pending
        assert context(store, "other-mode-pending") == (other_epoch, 0, 1)
    finally:
        store.close()
