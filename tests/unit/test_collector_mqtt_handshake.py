"""Actual collector/runtime/publisher handoff with synthetic live shapes and fake transport only.

No Paho, broker, network sockets, hardware, real clocks or production mode enable.
"""

from __future__ import annotations

import asyncio
import copy
import inspect
import threading
import time

import pytest

from smart_classroom.collector import Backend
from smart_classroom.integrations.mqtt import MQTTConfig
from smart_classroom.integrations.runtime import IntegrationRuntime
from smart_classroom.models import make_event
from smart_classroom.sensors import FixtureRead, MockSensor
from smart_classroom.settings import AppConfig
from smart_classroom.storage import Storage, StorageError

START = 1_798_218_000_000
INTERVAL = 60_000
DHT = {"temperature_c": 21.5, "humidity_pct": 48.2}
BME = {"temperature_c": 21.7, "humidity_pct": 47.9, "pressure_hpa": 1013.2}
EXPECTED = {
    ("ETV2628/04/dht22/temperatur", b"21.5", 1, False),
    ("ETV2628/04/dht22/luftfeuchte", b"48.2", 1, False),
    ("ETV2628/04/bme280/temperatur", b"21.7", 1, False),
    ("ETV2628/04/bme280/luftfeuchte", b"47.9", 1, False),
    ("ETV2628/04/bme280/luftdruck", b"1013.2", 1, False),
}


class Clock:
    def __init__(self):
        self.wall = START
        self.mono = 10_000
        self.mono_cb = None

    def utc(self):
        return self.wall

    def monotonic(self):
        return self.mono_cb() if self.mono_cb else self.mono

    def advance(self, wall_ms, mono_ms=None):
        self.wall += wall_ms
        self.mono += wall_ms if mono_ms is None else mono_ms


class Client:
    def __init__(self, trace):
        self.trace = trace
        self.connected = False
        self.published = []
        self.before_ack = None
        self.connect_count = 0

    def connect(self):
        self.connected = True
        self.connect_count += 1
        self.trace.append(("fake_connect",))
        return True

    def is_connected(self):
        return self.connected

    def publish(self, topic, payload, *, qos, retain, timeout_s):
        row = (topic, payload, qos, retain)
        self.published.append(row)
        self.trace.append(("fake_publish", *row))
        if self.before_ack:
            self.before_ack()
        return True

    def disconnect(self):
        self.connected = False
        self.trace.append(("fake_disconnect",))


class TraceStore(Storage):
    def __init__(self, path, trace):
        super().__init__(path)
        self.trace = trace
        self.fail_alarm = False
        self.before_alarm = None
        self.after_confirm = None
        self.fail_readback = False
        self._fail_next_status = False

    def prepare_local_round(self, mode, now, **kwargs):
        result = super().prepare_local_round(mode, now, **kwargs)
        self.trace.append(("prepare_committed", *result))
        return result

    def flag_clock_uncertain(self, mode, now, **kwargs):
        self.trace.append(("alarm_write_start", self.clock_status(mode)))
        if self.before_alarm:
            self.before_alarm()
        if self.fail_alarm:
            raise StorageError("fixture_alarm_write_failed")
        super().flag_clock_uncertain(mode, now, **kwargs)
        self.trace.append(("alarm_committed", self.clock_status(mode)))
        if self.fail_readback:
            self._fail_next_status = True
            self.fail_readback = False

    def clock_status(self, mode):
        if self._fail_next_status:
            self._fail_next_status = False
            raise StorageError("fixture_clock_readback_failed")
        return super().clock_status(mode)

    def confirm_local_event(self, event, mode, *, epoch, checked_at):
        result = super().confirm_local_event(event, mode, epoch=epoch, checked_at=checked_at)
        self.trace.append(("confirm_committed", event["sample_id"], epoch, result))
        if self.after_confirm:
            self.after_confirm()
        return result


class TraceRuntime(IntegrationRuntime):
    """Trace exact methods then call the ordinary runtime and publisher."""

    def __init__(self, path, clock, trace):
        self.trace = trace
        self.client = Client(trace)
        self.offered = []
        super().__init__(
            "live",
            path,
            mqtt_config=MQTTConfig(
                enabled=True,
                school_config_confirmed=True,
                host="fixture.invalid",
                port=12345,
                group_id="04",
            ),
            mqtt_client_factory=lambda _: self.client,
            clock=clock.utc,
            monotonic=clock.monotonic,
        )

    def set_local_clock_state(self, epoch, trusted):
        admitted = super().set_local_clock_state(epoch, trusted)
        self.trace.append(("signal" if admitted else "signal_rejected", epoch, trusted))
        return admitted

    def enqueue_sample(self, event, *, expected_epoch=None):
        n = super().enqueue_sample(event, expected_epoch=expected_epoch)
        self.trace.append(("offer", event["sample_id"], expected_epoch, n))
        self.offered.append((copy.deepcopy(event), expected_epoch, n))
        return n

    def drain(self, n=10):
        for _ in range(n):
            self.mqtt.step()


def fixture(path, *, clock=None, start_worker=False):
    clock = clock or Clock()
    trace = []
    store = TraceStore(path / "fixture.sqlite3", trace)
    runtime = TraceRuntime(path, clock, trace)
    if start_worker:
        runtime.start()
        deadline = time.monotonic() + 2
        while runtime.get_mqtt_status()["status"] != "connected" and time.monotonic() < deadline:
            time.sleep(0.005)
        assert runtime.get_mqtt_status()["status"] == "connected"
    else:
        runtime.mqtt.step()
    backend = Backend(
        AppConfig(mode="live", state_dir=path),
        store,
        [
            MockSensor("dht22", [DHT] * 30, clock_ms=clock.utc),
            MockSensor("bme280", [BME] * 30, clock_ms=clock.utc),
        ],
        None,
        runtime,
        clock_ms=clock.utc,
        monotonic_clock_ms=clock.monotonic,
    )
    return clock, trace, store, backend, runtime


def close(store, runtime):
    assert runtime.stop()
    store.close()


def collect(backend):
    asyncio.run(backend.collect_round())


def ready_round(clock, backend):
    collect(backend)
    clock.advance(INTERVAL)
    collect(backend)


def raw(store):
    return tuple(tuple(r) for r in store.conn.execute("SELECT * FROM samples ORDER BY seq"))


def context(store, sid):
    return tuple(
        store.conn.execute(
            "SELECT epoch,trusted,pending FROM sample_context WHERE sample_id=?", (sid,)
        ).fetchone()
    )


def local_event(clock, sample_id, *, captured_at=None):
    sample = MockSensor("dht22", [DHT], clock_ms=clock.utc).read()
    if captured_at is not None:
        sample["captured_at_ms"] = captured_at
    return make_event(sample, "live", sample_id)


def trusted(runtime):
    return runtime.local_clock_state().trusted


def test_actual_startup_and_retained_epoch_before_each_fresh_local_offer(tmp_path):
    clock, trace, store, backend, runtime = fixture(tmp_path)
    try:
        collect(backend)
        assert backend.snapshot()["ventilation"]["desired_level"] == "green"
        assert runtime.offered == [] and not trusted(runtime)
        assert ("signal", 0, False) in trace
        first = raw(store)
        clock.advance(INTERVAL - 1)
        collect(backend)
        assert runtime.offered == []
        clock.advance(1)
        collect(backend)
        assert len(runtime.offered) == 2 and trusted(runtime)
        for event, epoch, n in runtime.offered:
            sid = event["sample_id"]
            assert epoch == 0 and n in (2, 3) and context(store, sid) == (0, 1, 0)
            assert event["sample"]["captured_at_ms"] == clock.wall
            assert trace.index(("signal", 0, True)) < trace.index(("offer", sid, 0, n))
            assert trace.index(("confirm_committed", sid, 0, True)) < trace.index(
                ("offer", sid, 0, n)
            )
        runtime.drain()
        assert set(runtime.client.published) == EXPECTED and raw(store)[:2] == first
        archived = local_event(clock, "archive-lookalike")
        assert backend.ingest_event(archived) and backend.ingest_event(copy.deepcopy(archived))
        assert backend.ingest_event(copy.deepcopy(runtime.offered[0][0]))
        assert len(runtime.offered) == 2
        assert runtime.enqueue_sample(archived) == 0  # no private expected epoch
        runtime.drain()
        assert len(runtime.client.published) == 5
    finally:
        close(store, runtime)


def test_actual_failed_alarm_and_readback_exact_epoch_and_new_observation(tmp_path):
    clock, trace, store, backend, runtime = fixture(tmp_path)
    try:
        ready_round(clock, backend)
        before = raw(store)
        clock.advance(10_000, 0)
        store.fail_alarm = True
        backend.tick()
        assert store.clock_status("live") == (0, False) and not trusted(runtime)
        pos = trace.index(("alarm_write_start", (0, False)))
        assert trace[pos - 1] == ("signal", 0, False)
        assert (
            not runtime.mqtt._queue
            and backend.snapshot()["ventilation"]["desired_level"] != "green"
        )
        runtime.drain()
        assert runtime.client.published == [] and raw(store) == before
        store.fail_alarm = False
        store.fail_readback = True
        backend.tick()
        assert store.clock_status("live") == (1, True)
        assert runtime.local_clock_state().epoch == 0 and not trusted(runtime)
        collect(backend)
        assert runtime.local_clock_state().epoch == 1 and not trusted(runtime)
        assert len(runtime.offered) == 2
        clock.advance(INTERVAL - 1)
        collect(backend)
        assert not trusted(runtime)
        clock.advance(1)
        collect(backend)
        assert trusted(runtime) and len(runtime.offered) == 4
        runtime.drain()
        assert len(runtime.client.published) == 5 and raw(store)[:4] == before
    finally:
        close(store, runtime)


def test_actual_get_memory_revoke_worker_only_feedback_and_no_database_write(tmp_path):
    clock, trace, store, backend, runtime = fixture(tmp_path)
    try:
        ready_round(clock, backend)
        before = store.conn.total_changes
        clock.advance(1001, 0)
        runtime.mqtt.step()  # worker alone observes transient pair, discards queue
        assert not trusted(runtime)
        clock.advance(-1001, 0)
        mark = len(trace)
        assert backend.snapshot()["ventilation"]["desired_level"] != "green"
        assert trace[mark:] == [("signal", 0, False)]
        assert store.conn.total_changes == before and store.clock_status("live") == (0, False)
        runtime.drain()
        assert runtime.client.published == []
        backend.tick()
        assert store.clock_status("live") == (1, True)
        clock.advance(INTERVAL)
        collect(backend)
        assert trusted(runtime)
        runtime.drain()
        assert set(runtime.client.published) == EXPECTED
    finally:
        close(store, runtime)


def test_actual_late_old_epoch_and_partial_failure_independent_bme(tmp_path):
    clock, trace, store, backend, runtime = fixture(tmp_path)
    try:
        ready_round(clock, backend)
        old, old_ready = backend._prepare_local_round()
        clock.advance(10_000, 0)
        backend.tick()
        clock.advance(INTERVAL)
        collect(backend)
        assert runtime.local_clock_state().epoch == 1 and trusted(runtime)
        late = local_event(clock, "old-epoch-late")
        assert not backend._ingest_local_event(
            late,
            source_id="dht22",
            epoch=old,
            ready=old_ready,
            checked_at=clock.wall,
            clock_fault=False,
            timestamp_untrusted=False,
        )
        assert context(store, late["sample_id"]) == (0, 0, 0)
        assert len(runtime.offered) == 4
        runtime.drain()
        assert len(runtime.client.published) == 5
        clock.advance(INTERVAL)
        backend.sensors[0] = MockSensor("dht22", [{"temperature_c": 21.5}], clock_ms=clock.utc)
        collect(backend)
        runtime.drain()
        assert set(runtime.client.published[5:]) == EXPECTED - {
            ("ETV2628/04/dht22/luftfeuchte", b"48.2", 1, False)
        }
        clock.advance(INTERVAL)
        backend.sensors[0] = MockSensor(
            "dht22", [FixtureRead(error_codes=("timeout",))], clock_ms=clock.utc
        )
        collect(backend)
        runtime.drain()
        assert len(runtime.client.published) == 12 and all(
            "/bme280/" in p[0] for p in runtime.client.published[9:]
        )
        state = {s["sensor_id"]: s["current"] for s in backend.snapshot()["health"]["sensors"]}
        assert not state["dht22"]["usable"] and state["bme280"]["usable"]
    finally:
        close(store, runtime)


def test_actual_mid_confirmation_fault_durable_run_crash_and_no_published_replay(tmp_path):
    clock, trace, store, backend, runtime = fixture(tmp_path)
    ready_round(clock, backend)
    clock.advance(INTERVAL)
    epoch, ready = backend._prepare_local_round()
    sample = local_event(clock, "jumped-confirm")
    store.after_confirm = lambda: clock.advance(10_000, 0)
    store.fail_alarm = True
    assert not backend._ingest_local_event(
        sample,
        source_id="dht22",
        epoch=epoch,
        ready=ready,
        checked_at=clock.wall,
        clock_fault=False,
        timestamp_untrusted=False,
    )
    assert context(store, "jumped-confirm") == (
        0,
        1,
        0,
    )  # real confirmation committed, alarm failed
    assert not trusted(runtime) and len(runtime.offered) == 2
    runtime.drain()
    assert runtime.client.published == []
    before = raw(store)
    close(store, runtime)  # no finish_run, simulates interrupted local run
    clock, trace, store, backend, runtime = fixture(tmp_path, clock=clock)
    try:
        assert context(store, "jumped-confirm") == (0, 0, 0)
        assert raw(store) == before and store.clock_status("live") == (1, True)
        collect(backend)
        assert runtime.offered == []
        clock.advance(INTERVAL)
        collect(backend)
        assert len(runtime.offered) == 2 and all(
            e["sample_id"] != "jumped-confirm" for e, _, _ in runtime.offered
        )
    finally:
        close(store, runtime)


def test_actual_invalid_wall_no_fallback_no_status_timestamp_or_new_capture(tmp_path):
    clock, trace, store, backend, runtime = fixture(tmp_path)
    try:
        ready_round(clock, backend)
        before = raw(store)
        old = clock.wall
        clock.wall = None
        with pytest.raises(StorageError):
            backend.snapshot()
        assert not trusted(runtime) and not runtime.mqtt._queue
        assert store.clock_status("live") == (0, False)
        collect(backend)
        assert raw(store) == before
        runtime.drain()
        assert runtime.client.published == []
        clock.wall = old + INTERVAL
        clock.mono += INTERVAL
        collect(backend)
        assert store.clock_status("live")[1] and not trusted(runtime)
        clock.advance(INTERVAL)
        collect(backend)
        assert trusted(runtime) and len(runtime.offered) == 4
        assert raw(store)[:4] == before
    finally:
        close(store, runtime)


def test_actual_interior_one_shot_missing_monotonic_aborts_recovery(tmp_path):
    clock, trace, store, backend, runtime = fixture(tmp_path)
    try:
        collect(backend)
        clock.advance(10_000, 0)
        backend.tick()
        collect(backend)
        assert store.clock_status("live") == (1, True)
        before = raw(store)
        clock.advance(INTERVAL)
        calls = []

        def one_shot():
            calls.append(tuple(frame.function for frame in inspect.stack(context=0)[1:10]))
            return None if len(calls) == 2 else clock.mono

        clock.mono_cb = one_shot
        with pytest.raises(StorageError):
            backend._prepare_local_round()
        assert "_require_pair_locked" in calls[1]
        assert store.clock_status("live") == (2, True) and not trusted(runtime)
        assert runtime.offered == [] and raw(store) == before
        clock.mono_cb = None
        collect(backend)
        assert not trusted(runtime)
        clock.advance(INTERVAL)
        collect(backend)
        assert trusted(runtime) and len(runtime.offered) == 2
    finally:
        close(store, runtime)


def test_actual_acquisition_window_common_threshold_despite_incremental_observers(tmp_path):
    clock, trace, store, backend, runtime = fixture(tmp_path)
    try:
        ready_round(clock, backend)
        runtime.drain()
        clock.advance(INTERVAL)
        epoch, ready = backend._prepare_local_round()
        runtime.mqtt.step()

        class DriftSensor:
            sensor_id = "dht22"

            def read(self):
                for _ in range(2):
                    clock.advance(1000, 0)
                    backend.snapshot()
                    runtime.mqtt.step()
                return MockSensor("dht22", [DHT], clock_ms=clock.utc).read()

        assert not asyncio.run(backend._read_one(DriftSensor(), epoch, ready))
        assert store.clock_status("live") == (1, True) and len(runtime.offered) == 2
        assert not trusted(runtime)
    finally:
        close(store, runtime)


def test_real_runtime_worker_lifecycle_fake_client_not_released_before_actual_observation(tmp_path):
    clock, trace, store, backend, runtime = fixture(tmp_path, start_worker=True)
    try:
        collect(backend)
        assert runtime.client.published == [] and runtime.offered == []
        clock.advance(INTERVAL)
        collect(backend)
        deadline = time.monotonic() + 3
        while len(runtime.client.published) < 5 and time.monotonic() < deadline:
            time.sleep(0.005)
        assert set(runtime.client.published) == EXPECTED
        assert runtime.stop() and runtime.local_clock_state().closed
        assert backend.finish_run()  # actual drained local marker, no fabricated physical proof
        assert runtime.client.connect_count == 1 and not runtime.client.connected
    finally:
        close(store, runtime)


@pytest.mark.parametrize(
    "phase,position",
    [("startup", n) for n in range(1, 6)]
    + [("recovery", n) for n in range(1, 5)]
    + [("checkpoint", n) for n in range(1, 5)],
)
@pytest.mark.parametrize("throws", [False, True])
def test_actual_each_one_shot_prepare_clock_observation_refuses_that_window(
    tmp_path, phase, position, throws
):
    clock, trace, store, backend, runtime = fixture(tmp_path)
    try:
        collect(backend)
        if phase == "recovery":
            clock.advance(10_000, 0)
            backend.tick()
            collect(backend)
        if phase == "checkpoint":
            clock.advance(INTERVAL)
            collect(backend)
            runtime.drain()
        clock.advance(INTERVAL)
        initial_epoch = store.clock_status("live")[0]
        previous_offered = len(runtime.offered)
        previous_sent = len(runtime.client.published)
        before = raw(store)
        mark = len(trace)
        count = 0

        def one_shot():
            nonlocal count
            count += 1
            if count == position:
                if throws:
                    raise ValueError("synthetic single invalid observation")
                return None
            return clock.mono

        clock.mono_cb = one_shot
        with pytest.raises(StorageError):
            backend._prepare_local_round()
        assert count >= position
        assert not trusted(runtime)
        assert not any(row[0] == "signal" and row[2] is True for row in trace[mark:])
        assert store.clock_status("live")[0] > initial_epoch and store.clock_status("live")[1]
        assert raw(store) == before and len(runtime.offered) == previous_offered
        runtime.drain()
        assert len(runtime.client.published) == previous_sent
        clock.mono_cb = None
        collect(backend)
        assert not trusted(runtime) and len(runtime.offered) == previous_offered
        clock.advance(INTERVAL - 1)
        collect(backend)
        assert not trusted(runtime)
        clock.advance(1)
        collect(backend)
        assert trusted(runtime) and len(runtime.offered) == previous_offered + 2
        assert raw(store)[: len(before)] == before
    finally:
        close(store, runtime)


@pytest.mark.parametrize("invalid", [True, -1, 2**53, 12.5, "invalid"])
def test_actual_mid_recovery_invalid_mono_types_not_inferred(tmp_path, invalid):
    clock, trace, store, backend, runtime = fixture(tmp_path)
    try:
        collect(backend)
        clock.advance(10_000, 0)
        backend.tick()
        collect(backend)
        clock.advance(INTERVAL)
        count = 0

        def one_shot():
            nonlocal count
            count += 1
            return invalid if count == 2 else clock.mono

        clock.mono_cb = one_shot
        with pytest.raises(StorageError):
            backend._prepare_local_round()
        assert store.clock_status("live") == (2, True)
        assert not trusted(runtime) and runtime.offered == []
    finally:
        close(store, runtime)


def test_actual_pending_alarm_write_does_not_block_worker_revocation(tmp_path):
    clock, trace, store, backend, runtime = fixture(tmp_path)
    entered, release = threading.Event(), threading.Event()
    thread = None
    errors = []
    try:
        ready_round(clock, backend)
        clock.advance(10_000, 0)

        def hold_db():
            entered.set()
            assert release.wait(5)

        def tick():
            try:
                backend.tick()
            except BaseException as exc:
                errors.append(exc)

        store.before_alarm = hold_db
        thread = threading.Thread(target=tick, daemon=True)
        thread.start()
        assert entered.wait(2)
        assert trace[-2:] == [("signal", 0, False), ("alarm_write_start", (0, False))]
        runtime.drain()
        assert runtime.client.published == [] and not runtime.mqtt._queue
        release.set()
        thread.join(3)
        assert not thread.is_alive() and not errors
    finally:
        release.set()
        if thread:
            thread.join(3)
        close(store, runtime)


def test_actual_inflight_claim_cannot_be_recalled_but_ack_not_certified(tmp_path):
    clock, trace, store, backend, runtime = fixture(tmp_path)
    try:
        ready_round(clock, backend)

        def jump():
            clock.advance(10_000, 0)
            backend.snapshot()

        runtime.client.before_ack = jump
        runtime.mqtt.step()
        assert len(runtime.client.published) == 1
        assert runtime.mqtt.status()["last_ack_at_ms"] is None
        runtime.drain()
        assert len(runtime.client.published) == 1 and not trusted(runtime)
        assert store.clock_status("live") == (0, False)  # memory-only status observation
    finally:
        close(store, runtime)


@pytest.mark.parametrize("offset", [999, 1000, 1001, 5000])
def test_actual_common_tolerance_boundary_without_worker_observation(tmp_path, offset):
    clock, trace, store, backend, runtime = fixture(tmp_path)
    try:
        ready_round(clock, backend)
        clock.advance(offset, 0)
        backend.tick()
        if offset <= 1000:
            assert store.clock_status("live") == (0, False) and trusted(runtime)
            runtime.drain()
            assert set(runtime.client.published) == EXPECTED
        else:
            assert store.clock_status("live") == (1, True) and not trusted(runtime)
            runtime.drain()
            assert runtime.client.published == []
    finally:
        close(store, runtime)


def test_actual_unknown_publisher_epoch_cannot_be_authority_or_local_clock_alarm(tmp_path):
    clock, trace, store, backend, runtime = fixture(tmp_path)
    try:
        ready_round(clock, backend)
        runtime.drain()
        # Deliberately unsupported second authority (no actual network).
        runtime.mqtt.set_local_clock_state(1, False)
        runtime.mqtt.set_local_clock_state(1, True)
        clock.advance(INTERVAL)
        collect(backend)
        assert store.clock_status("live") == (0, False)
        assert backend.snapshot()["ventilation"]["desired_level"] == "green"
        assert len(runtime.offered) == 2
        runtime.drain()
        assert len(runtime.client.published) == 5
    finally:
        close(store, runtime)


def test_actual_stop_revokes_unsent_before_timeout_on_claimed_fake_ack(tmp_path):
    clock, trace, store, backend, runtime = fixture(tmp_path, start_worker=True)
    entered, release = threading.Event(), threading.Event()
    try:
        collect(backend)

        def hold_ack():
            entered.set()
            assert release.wait(5)

        runtime.client.before_ack = hold_ack
        clock.advance(INTERVAL)
        collect(backend)
        assert entered.wait(2)
        backend.quiesce_publisher()  # actual normal lifespan order after collector drain
        assert not runtime.stop(timeout_s=0.01)
        assert not trusted(runtime) and not runtime.mqtt._queue
        assert store.clock_status("live") == (0, False)  # lifecycle revoke is not a UTC alarm
        assert backend.finish_run()  # local drained marker independent of claimed send
        assert store.clock_status("live") == (0, False)
        assert len(runtime.client.published) == 1
        release.set()
        assert runtime.stop(timeout_s=3) and runtime.local_clock_state().closed
        assert runtime.mqtt.status()["last_ack_at_ms"] is None
        assert len(runtime.client.published) == 1
    finally:
        release.set()
        close(store, runtime)


def test_mock_led_invalid_utc_does_not_forge_command_and_valid_wall_yellow_returns(tmp_path):
    from smart_classroom.collector import NullIntegrations
    from smart_classroom.sensors import MockLed

    clock = Clock()
    store = TraceStore(tmp_path / "mock-led.sqlite3", [])
    led = MockLed(clock_ms=clock.utc)
    backend = Backend(
        AppConfig(mode="mock", state_dir=tmp_path),
        store,
        [
            MockSensor("dht22", [DHT], clock_ms=clock.utc),
            MockSensor("bme280", [BME], clock_ms=clock.utc),
        ],
        led,
        NullIntegrations(),
        clock_ms=clock.utc,
        monotonic_clock_ms=clock.monotonic,
    )
    try:
        collect(backend)
        assert backend.snapshot()["ventilation"]["desired_level"] == "green"
        count = len(led.history)
        old_wall = clock.wall
        clock.wall = None
        backend.tick()
        assert len(led.history) == count
        with pytest.raises(StorageError):
            backend.snapshot()
        clock.wall = old_wall + INTERVAL
        clock.mono = None
        backend.tick()
        status = backend.snapshot()
        assert status["ventilation"]["desired_level"] != "green"
        assert len(led.history) > count
        assert all(row["desired_level"] != "green" for row in led.history[count:])
    finally:
        store.close()


def test_actual_get_transient_jump_revokes_before_worker_ever_observes_it(tmp_path):
    clock, trace, store, backend, runtime = fixture(tmp_path)
    try:
        ready_round(clock, backend)
        before = store.conn.total_changes
        clock.advance(10_000, 0)
        mark = len(trace)
        assert backend.snapshot()["ventilation"]["desired_level"] != "green"
        assert trace[mark:] == [("signal", 0, False)]
        assert store.conn.total_changes == before
        clock.advance(-10_000, 0)
        runtime.drain()
        assert runtime.client.published == []
        backend.tick()
        assert store.clock_status("live") == (1, True)
    finally:
        close(store, runtime)


def test_actual_local_capture_past_publisher_ttl_keeps_raw_timestamp(tmp_path):
    clock, trace, store, backend, runtime = fixture(tmp_path)
    try:
        ready_round(clock, backend)
        runtime.drain()
        event = local_event(clock, "long-attempt")
        clock.advance(INTERVAL + 1)
        epoch, ready = backend._prepare_local_round()
        assert backend._ingest_local_event(
            event,
            source_id="dht22",
            epoch=epoch,
            ready=ready,
            checked_at=clock.wall,
            clock_fault=False,
            timestamp_untrusted=False,
        )
        assert runtime.offered[-1] == (event, 0, 0)
        assert context(store, "long-attempt") == (0, 1, 0)
        assert (
            store.conn.execute(
                "SELECT captured_at_ms FROM samples WHERE sample_id='long-attempt'"
            ).fetchone()[0]
            == event["sample"]["captured_at_ms"]
        )
        runtime.drain()
        assert len(runtime.client.published) == 5
    finally:
        close(store, runtime)


def test_actual_clean_restart_publisher_requires_new_observed_interval(tmp_path):
    clock, trace, store, backend, runtime = fixture(tmp_path)
    ready_round(clock, backend)
    assert backend.finish_run()
    before = raw(store)
    close(store, runtime)
    clock.advance(3_600_000)
    clock, trace, store, backend, runtime = fixture(tmp_path, clock=clock)
    try:
        assert store.clock_status("live") == (0, False)
        collect(backend)
        assert backend.snapshot()["ventilation"]["desired_level"] == "green"
        assert not trusted(runtime) and runtime.offered == []
        clock.advance(INTERVAL)
        collect(backend)
        assert trusted(runtime) and len(runtime.offered) == 2 and raw(store)[:4] == before
    finally:
        close(store, runtime)


def test_actual_one_shot_missing_mono_after_real_confirm_quarantines_exact_id(tmp_path):
    clock, trace, store, backend, runtime = fixture(tmp_path)
    try:
        ready_round(clock, backend)
        clock.advance(INTERVAL)
        epoch, ready = backend._prepare_local_round()
        event = local_event(clock, "confirmed-missing-mono")

        def install_missing():
            def once():
                clock.mono_cb = None
                return None

            clock.mono_cb = once

        store.after_confirm = install_missing
        assert not backend._ingest_local_event(
            event,
            source_id="dht22",
            epoch=epoch,
            ready=ready,
            checked_at=clock.wall,
            clock_fault=False,
            timestamp_untrusted=False,
        )
        assert context(store, "confirmed-missing-mono") == (0, 0, 0)
        assert store.clock_status("live") == (1, True) and not trusted(runtime)
        assert len(runtime.offered) == 2
        runtime.drain()
        assert runtime.client.published == []
    finally:
        close(store, runtime)


def test_actual_concurrent_stop_closes_admission_before_slow_teardown(tmp_path, monkeypatch):
    """Kazane's unsupported concurrent capture must not reopen stopping runtime."""
    clock, trace, store, backend, runtime = fixture(tmp_path)
    thread = None
    entered, release = threading.Event(), threading.Event()
    outcome = []
    try:
        ready_round(clock, backend)
        assert len(runtime.mqtt._queue) == 5
        previous_count = len(runtime.offered)
        prior_weather_close = runtime.weather.close

        def hold_teardown():
            entered.set()
            assert release.wait(5)
            prior_weather_close()

        monkeypatch.setattr(runtime.weather, "close", hold_teardown)
        thread = threading.Thread(target=lambda: outcome.append(runtime.stop()), daemon=True)
        thread.start()
        assert entered.wait(2)
        # Runtime stopping, actual publisher transport not closed yet. The
        # old gap is now a closed admission boundary; no gate over teardown.
        assert runtime._stopped and runtime._stop.is_set()
        assert runtime.local_clock_state().closed
        assert not runtime.mqtt.local_clock_state().closed
        prior = runtime.closure_clock_state()
        assert prior is not None and prior.trusted and prior.epoch == 0
        assert not runtime.mqtt._queue
        backend.tick()
        clock.advance(INTERVAL)
        collect(backend)  # intentionally violate ordinary app drain order
        assert store.clock_status("live") == (0, False)  # intentional stop is not UTC alarm
        assert backend.snapshot()["ventilation"]["desired_level"] == "green"
        assert len(runtime.offered) == previous_count
        runtime.set_local_clock_state(1, True)
        attempted = local_event(clock, "concurrent-stop-attempt")
        assert runtime.enqueue_sample(attempted, expected_epoch=1) == 0
        # Even direct publisher bypass cannot reopen its terminal local latch.
        runtime.mqtt.set_local_clock_state(1, True)
        assert runtime.mqtt.offer(attempted, expected_epoch=1) == 0
        runtime.drain()
        assert runtime.client.published == []
        assert runtime.closure_clock_state() == prior
        release.set()
        thread.join(3)
        assert not thread.is_alive() and outcome == [True]
        assert runtime.mqtt.local_clock_state().closed
    finally:
        release.set()
        if thread:
            thread.join(3)
        close(store, runtime)


def test_atomic_shutdown_causal_view_detects_worker_revocation_between_read_and_close(
    tmp_path, monkeypatch
):
    """Kazane's normal drain-first read→false race: capture real PRE view."""
    clock, trace, store, backend, runtime = fixture(tmp_path)
    try:
        ready_round(clock, backend)
        runtime.drain()
        before_ack = runtime.get_mqtt_status()["last_ack_at_ms"]
        before = raw(store)
        assert before_ack is not None
        original = runtime.local_clock_state
        triggered = False

        def stale_trusted_read():
            nonlocal triggered
            view = original()
            if not triggered and view.trusted:
                triggered = True
                # Worker genuinely observes a transient anomaly after getter
                # took its trusted snapshot but before actual atomic closure.
                clock.advance(1001, 0)
                runtime.mqtt.step()
                assert not runtime.mqtt.local_clock_state().trusted
                clock.advance(-1001, 0)
            return view

        monkeypatch.setattr(runtime, "local_clock_state", stale_trusted_read)
        backend.quiesce_publisher()
        assert triggered
        prior = runtime.closure_clock_state()
        assert prior is not None and prior.active and not prior.closed
        assert prior.epoch == 0 and prior.release_consumed and not prior.trusted
        assert backend._clock_pending
        assert not backend.finish_run()
        assert store.clock_status("live") == (1, True)
        assert (
            store.conn.execute("SELECT clean FROM collector_run WHERE mode='live'").fetchone()[0]
            == 0
        )
        assert runtime.get_mqtt_status()["last_ack_at_ms"] == before_ack
        assert raw(store) == before and len(runtime.client.published) == 5
    finally:
        close(store, runtime)


def test_actual_closure_prior_is_first_view_idempotent_and_intentional_clean(tmp_path):
    clock, trace, store, backend, runtime = fixture(tmp_path)
    try:
        ready_round(clock, backend)
        runtime.drain()
        expected = runtime.mqtt.local_clock_state()
        before_ack = runtime.get_mqtt_status()["last_ack_at_ms"]
        assert expected.trusted and expected.release_consumed
        backend.quiesce_publisher()
        after = runtime.mqtt.local_clock_state()
        assert runtime.local_clock_state().closed and not after.closed and not after.trusted
        assert after.generation == expected.generation + 1
        status = runtime.get_mqtt_status()
        assert runtime.quiesce_local_clock() == expected
        runtime.set_local_clock_state(expected.epoch + 1, True)
        runtime.mqtt.set_local_clock_state(expected.epoch + 1, True)
        assert runtime.mqtt.local_clock_state() == after
        assert runtime.get_mqtt_status() == status
        assert runtime.get_mqtt_status()["last_ack_at_ms"] == before_ack
        assert backend.finish_run() and store.clock_status("live") == (0, False)
        assert (
            store.conn.execute("SELECT clean FROM collector_run WHERE mode='live'").fetchone()[0]
            == 1
        )
    finally:
        close(store, runtime)


@pytest.mark.parametrize("lost", [True, False])
def test_actual_unknown_or_mismatched_closure_prior_never_certifies_clean(
    tmp_path, monkeypatch, lost
):
    from dataclasses import replace

    clock, trace, store, backend, runtime = fixture(tmp_path)
    try:
        ready_round(clock, backend)
        raw_before = raw(store)
        original = runtime.mqtt.revoke_local_clock_for_shutdown

        def unsafe_response():
            prior = original()  # actual terminal revoke still happens
            return None if lost else replace(prior, epoch=prior.epoch + 10)

        monkeypatch.setattr(runtime.mqtt, "revoke_local_clock_for_shutdown", unsafe_response)
        backend.quiesce_publisher()
        assert backend._publisher_shutdown_uncertain
        assert not backend.finish_run()
        # Unknown publisher causality isn't fabricated UTC error; local run
        # remains unclean until another process handles the evidence.
        assert store.clock_status("live") == (0, False)
        assert (
            store.conn.execute("SELECT clean FROM collector_run WHERE mode='live'").fetchone()[0]
            == 0
        )
        assert raw(store) == raw_before
        runtime.drain()
        assert runtime.client.published == []
    finally:
        close(store, runtime)


def test_actual_offer_clock_callback_cannot_block_runtime_stop_or_reopen(tmp_path, monkeypatch):
    clock, trace, store, backend, runtime = fixture(tmp_path)
    entered, release = threading.Event(), threading.Event()
    thread = None
    result = []
    try:
        ready_round(clock, backend)
        runtime.drain()
        prior_ack = runtime.get_mqtt_status()["last_ack_at_ms"]
        original_clock = runtime.mqtt._clock

        def blocking_clock():
            entered.set()
            assert release.wait(5)
            return original_clock()

        monkeypatch.setattr(runtime.mqtt, "_clock", blocking_clock)
        e = local_event(clock, "already-admitted-race")
        thread = threading.Thread(
            target=lambda: result.append(runtime.enqueue_sample(e, expected_epoch=0)), daemon=True
        )
        thread.start()
        assert entered.wait(2)
        # Stop must not wait on admission's clock callback (actual transport
        # never called while gate held). Terminal publisher latch wins race.
        assert runtime.stop(timeout_s=0.1)
        assert runtime.local_clock_state().closed and not runtime.mqtt._queue
        release.set()
        thread.join(3)
        assert not thread.is_alive() and result == [0]
        assert runtime.get_mqtt_status()["last_ack_at_ms"] == prior_ack
        assert len(runtime.client.published) == 5
    finally:
        release.set()
        if thread:
            thread.join(3)
        close(store, runtime)


def test_runtime_quiesce_before_start_is_terminal_without_worker_or_callback(tmp_path):
    clock, trace = Clock(), []
    runtime = TraceRuntime(tmp_path, clock, trace)
    try:
        initial = runtime.quiesce_local_clock()
        assert initial.active and not initial.closed and initial.epoch is None
        assert not initial.trusted and not initial.release_consumed
        assert runtime.local_clock_state().closed
        runtime.start()
        runtime.set_local_clock_state(0, False)
        runtime.set_local_clock_state(0, True)
        assert runtime.enqueue_sample(local_event(clock, "prestart-closed"), expected_epoch=0) == 0
        assert runtime._threads == [] and runtime.client.connect_count == 0
        assert runtime.quiesce_local_clock() == initial
    finally:
        assert runtime.stop()


def test_unexpected_runtime_stop_retains_prior_independent_alarm_for_collector(tmp_path):
    clock, trace, store, backend, runtime = fixture(tmp_path)
    try:
        ready_round(clock, backend)
        runtime.drain()
        clock.advance(1001, 0)
        runtime.mqtt.step()
        clock.advance(-1001, 0)
        assert not runtime.mqtt.local_clock_state().trusted
        # No collector quiesce first: retain actual independent revocation
        # as causal prior even when transport is already physically closed.
        assert runtime.stop()
        prior = runtime.closure_clock_state()
        assert prior is not None and prior.release_consumed and not prior.trusted
        backend.tick()
        assert store.clock_status("live") == (1, True)
        assert backend.snapshot()["ventilation"]["desired_level"] != "green"
        assert not backend.finish_run()
    finally:
        close(store, runtime)


def test_release_attempt_after_atomic_closure_is_not_false_release_receipt(tmp_path, monkeypatch):
    clock, trace, store, backend, runtime = fixture(tmp_path)
    try:
        collect(backend)
        assert not trusted(runtime) and not backend._publisher_released
        clock.advance(INTERVAL)
        original = runtime.set_local_clock_state

        def stop_before_release(epoch, requested_trust):
            if requested_trust:
                # Actual closure wins the admission lock after the collector's
                # earlier open view but before the true notification enters.
                prior = runtime.quiesce_local_clock()
                assert prior.epoch == epoch and not prior.release_consumed
            return original(epoch, requested_trust)

        monkeypatch.setattr(runtime, "set_local_clock_state", stop_before_release)
        collect(backend)
        assert runtime.local_clock_state().closed and not trusted(runtime)
        assert not backend._publisher_released and runtime.offered == []
        # Prior exact state proves no release occurred, not an unknown or
        # independently revoked release. Local clean proof is still valid.
        assert backend.finish_run() and not backend._publisher_shutdown_uncertain
        assert store.clock_status("live") == (0, False)
        assert (
            store.conn.execute("SELECT clean FROM collector_run WHERE mode='live'").fetchone()[0]
            == 1
        )
    finally:
        close(store, runtime)
