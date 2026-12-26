"""Regression fixtures for local clock trust and rejected-attempt presentation.

No real drivers, clocks, network, OS changes, or physical data.
"""

from __future__ import annotations

import asyncio
import sqlite3
import threading

import pytest

from smart_classroom.collector import Backend, NullIntegrations
from smart_classroom.models import make_event, parse_history_query
from smart_classroom.sensors import MockLed, MockSensor
from smart_classroom.settings import AppConfig
from smart_classroom.storage import Storage, StorageError

EPOCH = 1_798_218_000_000
DHT = {"temperature_c": 21.4, "humidity_pct": 48.0}
BME = {"temperature_c": 21.5, "humidity_pct": 49.0, "pressure_hpa": 1013.0}


class Clock:
    def __init__(self):
        self.wall = EPOCH
        self.mono = 0

    def utc(self):
        return self.wall

    def monotonic(self):
        return self.mono

    def advance(self, wall_ms, mono_ms=None):
        self.wall += wall_ms
        self.mono += wall_ms if mono_ms is None else mono_ms


class Sink(NullIntegrations):
    def __init__(self):
        super().__init__()
        self.events = []

    def enqueue_sample(self, event, *, expected_epoch=None):
        self.events.append(event)


class Script:
    sensor_id = "dht22"

    def __init__(self, clock, steps):
        self.clock = clock
        self.steps = iter(steps)

    def read(self):
        step = next(self.steps)
        if step == "malformed":
            return {"sensor_id": self.sensor_id, "fake": True}
        return MockSensor("dht22", [step], clock_ms=self.clock.utc).read()


def runtime(path, clock, *, use_mono=True, dht_steps=None, sink=None):
    store = Storage(path / "measurements.sqlite3")
    sink = sink or Sink()
    backend = Backend(
        AppConfig(mode="mock", state_dir=path),
        store,
        [
            Script(clock, dht_steps or [DHT] * 10),
            MockSensor("bme280", [BME] * 10, clock_ms=clock.utc),
        ],
        MockLed(clock_ms=clock.utc),
        sink,
        clock_ms=clock.utc,
        monotonic_clock_ms=clock.monotonic if use_mono else None,
    )
    return store, backend, sink


def collect(backend):
    asyncio.run(backend.collect_round())
    return backend.snapshot()


def source(status, sid="dht22"):
    return next(s for s in status["health"]["sensors"] if s["sensor_id"] == sid)


def raw_rows(store):
    return tuple(tuple(r) for r in store.conn.execute("SELECT * FROM samples ORDER BY seq"))


def event(clock, sample_id, value=21):
    return make_event(
        MockSensor(
            "dht22", [{"temperature_c": value, "humidity_pct": 48}], clock_ms=clock.utc
        ).read(),
        "mock",
        sample_id,
    )


def test_known_rollback_quarantines_future_rows_recovers_after_restart(tmp_path):
    clock = Clock()
    store, backend, sink = runtime(tmp_path, clock)
    try:
        assert collect(backend)["ventilation"]["desired_level"] == "green"
        clock.advance(3_600_000)
        assert collect(backend)["ventilation"]["desired_level"] == "green"
        original = raw_rows(store)
        assert len(original) == 4 and len(sink.events) == 4
        clock.advance(-3_480_000, 60_000)
        corrected = collect(backend)
        assert corrected["ventilation"]["desired_level"] != "green"
        assert source(corrected)["current"]["fault_code"] == "clock_uncertain"
        assert source(corrected)["current"]["checked_at_ms"] == EPOCH + 120_000
        assert raw_rows(store)[:4] == original
        assert len(sink.events) == 4  # untrusted corrected-time round retained raw only
        assert (
            store.conn.execute("SELECT COUNT(*) FROM sample_context WHERE trusted=0").fetchone()[0]
            == 4
        )
    finally:
        store.close()
    store, backend, sink = runtime(tmp_path, clock)
    try:
        same_time_restart = collect(backend)
        assert same_time_restart["ventilation"]["desired_level"] != "green"
        assert len(sink.events) == 0
        clock.advance(60_000)
        recovered = collect(backend)
        assert recovered["ventilation"]["desired_level"] == "green"
        assert source(recovered)["current"] == {
            "usable": True,
            "fault_code": None,
            "checked_at_ms": EPOCH + 180_000,
        }
        assert [s["captured_at_ms"] for s in recovered["sensors"]] == [EPOCH + 180_000] * 2
        assert len(sink.events) == 2
        assert raw_rows(store)[:4] == original
        query = parse_history_query(
            {
                "metric": "temperature_c",
                "from_ms": str(EPOCH),
                "to_ms": str(EPOCH + 7_200_000),
                "bucket_ms": "60000",
            },
            60,
        )
        history = store.history("mock", query)
        for series, metadata in zip(
            history["series"], history["time_quality"]["series"], strict=True
        ):
            assert series["summary"]["count"] == 2
            assert metadata["quarantined_count"] == 3
            assert metadata["quarantined_per_bucket"][60] == 1
            assert series["points"][60]["count"] == 0
        assert len(raw_rows(store)) == 10
    finally:
        store.close()


def test_monotonic_discontinuity_never_offers_suspect_round(tmp_path):
    clock = Clock()
    store, backend, sink = runtime(tmp_path, clock, use_mono=True)
    try:
        assert collect(backend)["ventilation"]["desired_level"] == "green"
        clock.advance(3_600_000, 60_000)
        suspect = collect(backend)
        assert suspect["ventilation"]["desired_level"] != "green"
        assert len(sink.events) == 2
        clock.advance(-3_480_000, 60_000)
        assert collect(backend)["ventilation"]["desired_level"] != "green"
        assert len(sink.events) == 2
        clock.advance(60_000, 60_000)
        assert collect(backend)["ventilation"]["desired_level"] == "green"
        assert [e["sample"]["captured_at_ms"] for e in sink.events] == [EPOCH] * 2 + [
            EPOCH + 180_000
        ] * 2
    finally:
        store.close()


def test_clock_latch_no_get_db_write_and_no_catchup_green(tmp_path):
    clock = Clock()
    store, backend, sink = runtime(tmp_path, clock, use_mono=True)
    try:
        assert collect(backend)["ventilation"]["desired_level"] == "green"
        rows = raw_rows(store)
        baseline = tuple(store.conn.execute("SELECT * FROM clock_state"))
        clock.advance(-1_000, 1000)
        first = backend.snapshot()
        assert first["ventilation"]["desired_level"] != "green"
        assert source(first)["current"]["fault_code"] == "clock_uncertain"
        clock.advance(2_000, 1000)
        caught_up = backend.snapshot()
        assert caught_up["ventilation"]["desired_level"] != "green"
        assert raw_rows(store) == rows
        assert tuple(store.conn.execute("SELECT * FROM clock_state")) == baseline
        assert len(sink.events) == 2
        backend.tick()
        assert backend.snapshot()["ventilation"]["desired_level"] != "green"
        assert (
            store.conn.execute("SELECT COUNT(*) FROM sample_context WHERE trusted=0").fetchone()[0]
            == 2
        )
    finally:
        store.close()


def test_malformed_after_good_stays_distinct_from_historical_raw_and_recovers(tmp_path):
    clock = Clock()
    store, backend, sink = runtime(tmp_path, clock, dht_steps=[DHT, "malformed", DHT])
    try:
        good = collect(backend)
        first = good["sensors"][0]
        clock.advance(60_000)
        bad = collect(backend)
        assert bad["sensors"][0] == first
        dht_health = source(bad)
        assert dht_health["freshness"] == "fresh" and dht_health["age_ms"] == 60_000
        assert dht_health["last_attempt_at_ms"] == EPOCH
        assert dht_health["current"] == {
            "usable": False,
            "fault_code": "invalid_sample",
            "checked_at_ms": EPOCH + 60_000,
        }
        assert source(bad, "bme280")["current"]["usable"] is True
        assert bad["ventilation"]["desired_level"] == "yellow"
        assert len(raw_rows(store)) == len(sink.events) == 3  # only actual normalized events
        original = raw_rows(store)
        clock.advance(60_000)
        recovered = collect(backend)
        assert recovered["ventilation"]["desired_level"] == "green"
        assert source(recovered)["current"]["fault_code"] is None
        assert raw_rows(store)[:3] == original
    finally:
        store.close()


def test_source_fault_survives_restart_and_storage_failure_is_not_masked(tmp_path, monkeypatch):
    clock = Clock()
    store, backend, sink = runtime(tmp_path, clock, dht_steps=[DHT, "malformed"])
    try:
        collect(backend)
        clock.advance(60_000)
        assert source(collect(backend))["current"]["fault_code"] == "invalid_sample"
        assert backend.finish_run()  # explicitly orderly shutdown in this case
    finally:
        store.close()
    store, backend, sink = runtime(tmp_path, clock, dht_steps=["malformed", DHT])
    try:
        assert source(backend.snapshot())["current"]["fault_code"] == "invalid_sample"

        def fail(*args):
            raise StorageError("fixture")

        monkeypatch.setattr(store, "record_source_fault", fail)
        clock.advance(60_000)
        assert source(collect(backend))["current"]["usable"] is False
        assert backend.snapshot()["ventilation"]["desired_level"] == "yellow"
        clock.advance(60_000)
        assert collect(backend)["ventilation"]["desired_level"] == "green"
    finally:
        store.close()


def test_archive_replay_equal_timestamps_and_conflict_do_not_advance_local_head(tmp_path):
    clock = Clock()
    store, backend, sink = runtime(
        tmp_path, clock, dht_steps=[DHT, {"temperature_c": 22.0, "humidity_pct": 48}]
    )
    try:
        first = collect(backend)
        assert len(sink.events) == 2
        old_event = sink.events[0]
        assert backend.ingest_event(old_event)
        later = event(clock, "unverified-newer", value=40)
        later["sample"]["captured_at_ms"] += 10_000_000
        assert backend.ingest_event(later)
        assert backend.ingest_event(later)
        conflict = event(clock, later["sample_id"])
        assert not backend.ingest_event(conflict)
        assert backend.snapshot()["sensors"] == first["sensors"]
        assert len(sink.events) == 2
        repeated = collect(backend)
        assert repeated["sensors"][0]["captured_at_ms"] == EPOCH
        assert repeated["sensors"][0]["measurements"][0]["value"] == 22.0
        assert len(sink.events) == 4
        assert len(raw_rows(store)) == 5
    finally:
        store.close()


def test_v1_migration_preserves_exact_raw_and_settings_backup_and_never_uses_legacy_as_current(
    tmp_path,
):
    clock = Clock()
    path = tmp_path / "measurements.sqlite3"
    store = Storage(path)
    try:
        store.append_event(event(clock, "legacy-raw"))
        original = raw_rows(store)
        expected = store.patch_settings(0, {"temperature_yellow_c": 25})
    finally:
        store.close()
    # Reconstruct the prior schema using only a disposable database. Raw tables
    # are precisely the unchanged v1 definitions; remove only candidate metadata.
    with sqlite3.connect(path) as db:
        db.executescript(
            "DROP TABLE sample_context; DROP TABLE source_state; DROP TABLE clock_state;"
            "DROP INDEX samples_source_sequence_idx; PRAGMA user_version=1;"
        )
        with sqlite3.connect(tmp_path / "pre-migration-v1.sqlite3") as backup:
            db.backup(backup)
    store, backend, sink = runtime(tmp_path, clock)
    try:
        before = backend.snapshot()
        assert source(before)["current"]["usable"] is False
        assert before["ventilation"]["desired_level"] != "green"
        assert raw_rows(store) == original
        assert store.get_settings() == expected
        assert store.conn.execute("PRAGMA user_version").fetchone()[0] == 2
        assert collect(backend)["ventilation"]["desired_level"] == "green"
        assert raw_rows(store)[:1] == original
    finally:
        store.close()
    store = Storage(path)
    try:
        assert store.get_settings() == expected
        assert raw_rows(store)[:1] == original
        assert store.conn.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
    finally:
        store.close()
    with sqlite3.connect(tmp_path / "pre-migration-v1.sqlite3") as backup:
        assert backup.execute("PRAGMA user_version").fetchone()[0] == 1
        assert tuple(backup.execute("SELECT * FROM samples ORDER BY seq")) == original


def test_large_catchup_before_tick_does_not_skip_recovery_interval(tmp_path):
    clock = Clock()
    store, backend, sink = runtime(tmp_path, clock, use_mono=True)
    try:
        assert collect(backend)["ventilation"]["desired_level"] == "green"
        clock.advance(-1000, 1000)
        assert backend.snapshot()["ventilation"]["desired_level"] != "green"
        clock.advance(3_600_000, 1000)
        assert backend.snapshot()["ventilation"]["desired_level"] != "green"
        backend.tick()
        assert collect(backend)["ventilation"]["desired_level"] != "green"
        assert len(sink.events) == 2
        clock.advance(60_000)
        assert collect(backend)["ventilation"]["desired_level"] == "green"
    finally:
        store.close()


def test_single_adapter_outside_acquisition_window_is_not_global_clock_fault(tmp_path):
    clock = Clock()

    class OldTimestamp:
        sensor_id = "dht22"

        def read(self):
            value = MockSensor("dht22", [DHT], clock_ms=clock.utc).read()
            value["captured_at_ms"] -= 60_000
            return value

    store = Storage(tmp_path / "measurements.sqlite3")
    sink = Sink()
    try:
        backend = Backend(
            AppConfig(state_dir=tmp_path),
            store,
            [OldTimestamp(), MockSensor("bme280", [BME], clock_ms=clock.utc)],
            MockLed(clock_ms=clock.utc),
            sink,
            clock_ms=clock.utc,
            monotonic_clock_ms=clock.monotonic,
        )
        result = collect(backend)
        assert source(result)["current"]["fault_code"] == "invalid_sample"
        assert source(result, "bme280")["current"]["usable"] is True
        assert result["ventilation"]["desired_level"] == "yellow"
        assert len(sink.events) == 1 and sink.events[0]["sample"]["sensor_id"] == "bme280"
        assert (
            store.conn.execute("SELECT COUNT(*) FROM sample_context WHERE trusted=0").fetchone()[0]
            == 1
        )
        assert len(raw_rows(store)) == 2
    finally:
        store.close()


@pytest.mark.parametrize("when", ["before_raw", "after_raw", "after_confirmation", "before_offer"])
def test_returned_commit_boundary_wall_jump_quarantines_exact_row_before_any_offer_or_green(
    tmp_path, monkeypatch, when
):
    clock = Clock()
    store, backend, sink = runtime(tmp_path, clock, use_mono=True)
    try:
        assert collect(backend)["ventilation"]["desired_level"] == "green"
        clock.advance(60_000)
        epoch, ready = backend._prepare_local_round()
        assert ready
        sample = event(clock, "returned-race", value=22)
        checked = clock.utc()
        baseline = len(sink.events)
        if when == "before_raw":
            clock.advance(10_000, 0)
        elif when == "after_raw":
            original = store.append_local_event

            def wrapped(*args, **kwargs):
                result = original(*args, **kwargs)
                row = store.conn.execute(
                    "SELECT trusted,pending FROM sample_context WHERE sample_id='returned-race'"
                ).fetchone()
                assert tuple(row) == (0, 1)
                clock.advance(10_000, 0)
                return result

            monkeypatch.setattr(store, "append_local_event", wrapped)
        elif when == "after_confirmation":
            original = store.confirm_local_event

            def wrapped(*args, **kwargs):
                result = original(*args, **kwargs)
                assert result
                clock.advance(10_000, 0)
                return result

            monkeypatch.setattr(store, "confirm_local_event", wrapped)
        else:
            original = backend._evaluate_locked
            injected = [False]

            def wrapped(now):
                original(now)
                if not injected[0]:
                    injected[0] = True
                    clock.advance(10_000, 0)

            monkeypatch.setattr(backend, "_evaluate_locked", wrapped)
        accepted = backend._ingest_local_event(
            sample,
            source_id="dht22",
            epoch=epoch,
            ready=ready,
            checked_at=checked,
            clock_fault=False,
            timestamp_untrusted=False,
        )
        assert accepted is False
        assert len(sink.events) == baseline
        # These checks do not call snapshot/GET to catch the clock jump late.
        assert backend.decision["desired_level"] != "green"
        assert backend.led_result["decision_id"] == backend.decision["decision_id"]
        row = store.conn.execute(
            "SELECT trusted,pending FROM sample_context WHERE sample_id='returned-race'"
        ).fetchone()
        assert tuple(row) == (0, 0)
        raw = store.conn.execute(
            "SELECT captured_at_ms FROM samples WHERE sample_id='returned-race'"
        ).fetchone()
        assert raw[0] == checked
        status = backend.snapshot()
        assert source(status)["current"]["fault_code"] == "clock_uncertain"
        assert source(status, "bme280")["current"]["fault_code"] == "clock_uncertain"
    finally:
        store.close()


def test_global_clock_uncertainty_dominates_single_source_timestamp_fault(tmp_path):
    clock = Clock()
    store, backend, sink = runtime(tmp_path, clock, use_mono=True)
    try:
        collect(backend)
        clock.advance(-1_000, 1_000)
        epoch, ready = backend._prepare_local_round()
        assert not ready
        bad = event(clock, "uncertain-bad")
        bad["sample"]["captured_at_ms"] -= 500
        assert (
            backend._ingest_local_event(
                bad,
                source_id="dht22",
                epoch=epoch,
                ready=ready,
                checked_at=clock.utc(),
                clock_fault=False,
                timestamp_untrusted=True,
            )
            is False
        )
        assert (
            store.conn.execute(
                "SELECT fault_code FROM source_state WHERE sensor_id='dht22'"
            ).fetchone()[0]
            == "clock_uncertain"
        )
        state = backend.snapshot()
        assert source(state)["current"]["fault_code"] == "clock_uncertain"
        assert source(state, "bme280")["current"]["fault_code"] == "clock_uncertain"
        assert state["health"]["collector"]["last_error_code"] == "clock_uncertain"
        assert state["ventilation"]["desired_level"] == "yellow"
        assert len(sink.events) == 2
    finally:
        store.close()


def test_restart_pending_alarm_cannot_use_unobserved_wall_elapsed_downtime(tmp_path):
    clock = Clock()
    store, backend, _ = runtime(tmp_path, clock, use_mono=True)
    try:
        collect(backend)
        clock.advance(-1_000, 1_000)
        backend.tick()
        assert store.clock_status("mock")[1] is True
    finally:
        store.close()
    clock.advance(3_600_000, 1_000)
    store, backend, sink = runtime(tmp_path, clock, use_mono=True)
    try:
        resumed = collect(backend)
        assert resumed["ventilation"]["desired_level"] != "green"
        assert len(sink.events) == 0
        assert store.clock_status("mock")[1] is True
        clock.advance(59_999)
        assert collect(backend)["ventilation"]["desired_level"] != "green"
        assert len(sink.events) == 0
        clock.advance(1)
        assert collect(backend)["ventilation"]["desired_level"] == "green"
        assert len(sink.events) == 2
        assert store.clock_status("mock")[1] is False
    finally:
        store.close()


def test_crash_after_raw_stage_never_promotes_or_retimes_event(tmp_path):
    clock = Clock()
    store, backend, _ = runtime(tmp_path, clock, use_mono=True)
    try:
        collect(backend)
        clock.advance(60_000)
        epoch, ready = backend._prepare_local_round()
        staged = event(clock, "orphan-stage")
        inserted, eligible = store.append_local_event(
            staged,
            "mock",
            epoch=epoch,
            ready=ready,
            checked_at=clock.utc(),
            clock_fault=False,
            timestamp_untrusted=False,
        )
        assert inserted and eligible
        row = store.conn.execute(
            "SELECT trusted,pending FROM sample_context WHERE sample_id='orphan-stage'"
        ).fetchone()
        assert tuple(row) == (0, 1)
        raw = raw_rows(store)
    finally:
        store.close()
    store, restarted, _ = runtime(tmp_path, clock, use_mono=True)
    try:
        assert raw_rows(store) == raw
        assert not store.confirm_local_event(staged, "mock", epoch=epoch, checked_at=clock.utc())
        row = store.conn.execute(
            "SELECT trusted,pending FROM sample_context WHERE sample_id='orphan-stage'"
        ).fetchone()
        assert tuple(row) == (0, 0)
        assert restarted.decision["desired_level"] != "green"
    finally:
        store.close()


def test_transient_quarantine_write_failure_retries_exact_confirmed_row(tmp_path, monkeypatch):
    clock = Clock()
    store, backend, sink = runtime(tmp_path, clock, use_mono=True)
    try:
        collect(backend)
        clock.advance(60_000)
        epoch, ready = backend._prepare_local_round()
        sample = event(clock, "confirmation-db-failure")
        baseline = len(sink.events)
        confirm = store.confirm_local_event
        flag = store.flag_clock_uncertain
        failed = [0]

        def jumped(*args, **kwargs):
            result = confirm(*args, **kwargs)
            clock.advance(10_000, 0)
            return result

        def fail_once(*args, **kwargs):
            if failed[0] < 2:
                failed[0] += 1
                raise StorageError("fixture_quarantine_write_failed")
            return flag(*args, **kwargs)

        monkeypatch.setattr(store, "confirm_local_event", jumped)
        monkeypatch.setattr(store, "flag_clock_uncertain", fail_once)
        assert not backend._ingest_local_event(
            sample,
            source_id="dht22",
            epoch=epoch,
            ready=ready,
            checked_at=sample["sample"]["captured_at_ms"],
            clock_fault=False,
            timestamp_untrusted=False,
        )
        assert len(sink.events) == baseline and backend.decision["desired_level"] != "green"
        assert backend._clock_pending
        assert "confirmation-db-failure" in backend._clock_alarm_samples
        backend.tick()
        assert tuple(
            store.conn.execute(
                "SELECT trusted,pending FROM sample_context WHERE sample_id='confirmation-db-failure'"
            ).fetchone()
        ) == (0, 0)
        assert not backend._clock_alarm_samples
        assert backend.decision["desired_level"] != "green"
    finally:
        store.close()


def test_returned_durable_uncertainty_after_quarantine_io_failure_and_crash(tmp_path, monkeypatch):
    clock = Clock()
    store, backend, sink = runtime(tmp_path, clock, use_mono=True)
    try:
        assert collect(backend)["ventilation"]["desired_level"] == "green"
        clock.advance(60_000)
        epoch, ready = backend._prepare_local_round()
        assert ready
        baseline = len(sink.events)
        sample = event(clock, "returned-confirm-crash")
        original = store.confirm_local_event

        def jumped(*args, **kwargs):
            result = original(*args, **kwargs)
            clock.advance(10_000, 0)
            return result

        def fail(*args, **kwargs):
            raise StorageError("returned_quarantine_io_failure")

        monkeypatch.setattr(store, "confirm_local_event", jumped)
        monkeypatch.setattr(store, "flag_clock_uncertain", fail)
        assert not backend._ingest_local_event(
            sample,
            source_id="dht22",
            epoch=epoch,
            ready=ready,
            checked_at=sample["sample"]["captured_at_ms"],
            clock_fault=False,
            timestamp_untrusted=False,
        )
        assert len(sink.events) == baseline and backend.decision["desired_level"] != "green"
        assert tuple(
            store.conn.execute(
                "SELECT trusted,pending FROM sample_context WHERE sample_id='returned-confirm-crash'"
            ).fetchone()
        ) == (1, 0)  # quarantine write really failed; no durable success claimed
        assert (
            store.conn.execute("SELECT clean FROM collector_run WHERE mode='mock'").fetchone()[0]
            == 0
        )
        query = parse_history_query(
            {
                "metric": "temperature_c",
                "sensor_ids": "dht22",
                "from_ms": str(EPOCH),
                "to_ms": str(EPOCH + 180000),
                "bucket_ms": "60000",
            },
            60,
        )
        with pytest.raises(StorageError, match="clock_state_unavailable"):
            backend.history(query)
        raw = raw_rows(store)
    finally:
        store.close()  # no orderly finish: simulated process loss
    store, backend, sink = runtime(tmp_path, clock, use_mono=True)
    try:
        assert raw_rows(store) == raw
        assert tuple(
            store.conn.execute(
                "SELECT trusted,pending FROM sample_context WHERE sample_id='returned-confirm-crash'"
            ).fetchone()
        ) == (0, 0)
        query = parse_history_query(
            {
                "metric": "temperature_c",
                "sensor_ids": "dht22",
                "from_ms": str(EPOCH),
                "to_ms": str(EPOCH + 180000),
                "bucket_ms": "60000",
            },
            60,
        )
        history = store.history("mock", query)
        assert history["series"][0]["summary"]["count"] == 1
        assert history["time_quality"]["series"][0]["quarantined_count"] == 1
        assert collect(backend)["ventilation"]["desired_level"] != "green"
        assert len(sink.events) == 0
        clock.advance(60_000)
        assert collect(backend)["ventilation"]["desired_level"] == "green"
    finally:
        store.close()


def test_returned_led_lock_wait_reobserves_clock_before_actual_new_command(tmp_path, monkeypatch):
    clock = Clock()
    store, backend, sink = runtime(tmp_path, clock, use_mono=True)
    offered = threading.Event()
    outcome = []
    try:
        assert collect(backend)["ventilation"]["desired_level"] == "green"
        clock.advance(60_000)
        epoch, ready = backend._prepare_local_round()
        sample = event(clock, "returned-led-lock")
        original = sink.enqueue_sample

        def offer(e, *, expected_epoch=None):
            original(e, expected_epoch=expected_epoch)
            offered.set()

        monkeypatch.setattr(sink, "enqueue_sample", offer)
        start_commands = len(backend.led_adapter.history)
        backend.led_lock.acquire()
        try:
            t = threading.Thread(
                target=lambda: outcome.append(
                    backend._ingest_local_event(
                        sample,
                        source_id="dht22",
                        epoch=epoch,
                        ready=ready,
                        checked_at=clock.utc(),
                        clock_fault=False,
                        timestamp_untrusted=False,
                    )
                )
            )
            t.start()
            assert offered.wait(1)
            assert len(backend.led_adapter.history) == start_commands
            clock.advance(10_000, 0)
        finally:
            backend.led_lock.release()
        t.join(2)
        assert not t.is_alive() and outcome
        new = backend.led_adapter.history[start_commands:]
        assert new and all(x["desired_level"] != "green" for x in new)
        assert new[-1]["led"]["last_write_at_ms"] == EPOCH + 70_000
        assert backend.decision["desired_level"] != "green"  # not relying on GET
        assert len(sink.events) == 3  # actual offer before jump cannot be recalled
    finally:
        store.close()


def test_gracefully_finished_run_preserves_latest_context_and_history(tmp_path):
    clock = Clock()
    store, backend, sink = runtime(tmp_path, clock, use_mono=True)
    try:
        collect(backend)
        assert backend.finish_run()
        raw = raw_rows(store)
        assert (
            store.conn.execute("SELECT clean FROM collector_run WHERE mode='mock'").fetchone()[0]
            == 1
        )
    finally:
        store.close()
    clock.advance(60_000)
    store, backend, sink = runtime(tmp_path, clock, use_mono=True)
    try:
        assert raw_rows(store) == raw
        assert (
            store.conn.execute("SELECT COUNT(*) FROM sample_context WHERE trusted=1").fetchone()[0]
            == 2
        )
        assert collect(backend)["ventilation"]["desired_level"] == "green"
        assert len(sink.events) == 2
    finally:
        store.close()
