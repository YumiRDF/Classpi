"""HW-SUG-004 isolated scheduling/ownership model; no real acquisition."""

from copy import deepcopy
from dataclasses import replace

from sensor_supervisor_fixture import FakeClock, FakeOwnership, FakeReply, FakeSupervisor

from smart_classroom.collector import CLOCK_JUMP_TOLERANCE_MS, Backend, NullIntegrations
from smart_classroom.integrations.mqtt import map_sample
from smart_classroom.models import failed_sample, validate_event
from smart_classroom.sensors import MockLed, MockSensor
from smart_classroom.settings import AppConfig
from smart_classroom.storage import Storage


class Sink(NullIntegrations):
    def __init__(self):
        super().__init__()
        self.events = []

    def enqueue_sample(self, event, *, expected_epoch=None):
        self.events.append(deepcopy(event))


class TrustedMockIngress:
    """Use ONLY accepted v0.1.2 backend's private local acquisition path.

    Preserve the admission round's actual epoch/ready token per lease. A generic
    archive ingest or a new epoch created on result receipt is not a trusted read.
    No public ingress extension; this is a fixture bridge, never production code.
    """

    def __init__(self, backend, clock):
        self.backend = backend
        self.clock = clock
        self.context = {}
        self.offered = []

    def register(self, leases):
        epoch, ready = self.backend._prepare_local_round()
        for lease in leases:
            assert lease.sample_id not in self.context
            assert (lease.start_ms, lease.start_utc_ms) == (self.clock.mono_ms, self.clock.utc_ms())
            self.context[lease.sample_id] = (lease, epoch, ready)

    def emit(self, event):
        lease, epoch, ready = self.context[event["sample_id"]]
        checked = self.clock.utc_ms()
        elapsed_mono = self.clock.mono_ms - lease.start_ms
        elapsed_wall = checked - lease.start_utc_ms
        clock_fault = (
            elapsed_wall < 0
            or elapsed_mono < 0
            or abs(elapsed_wall - elapsed_mono) > CLOCK_JUMP_TOLERANCE_MS
        )
        timestamp_untrusted = not lease.start_utc_ms <= event["sample"]["captured_at_ms"] <= checked
        self.offered.append((lease, epoch, ready, checked, clock_fault, timestamp_untrusted))
        return self.backend._ingest_local_event(
            event,
            source_id=lease.source,
            epoch=epoch,
            ready=ready,
            checked_at=checked,
            clock_fault=clock_fault,
            timestamp_untrusted=timestamp_untrusted,
        )


def current_reply(clock, lease, *, humidity=48.0):
    values = {"temperature_c": 21.0, "humidity_pct": humidity}
    if lease.source == "bme280":
        values["pressure_hpa"] = 1013.0
    sample = MockSensor(lease.source, [values], clock_ms=clock.utc_ms).read()
    return FakeReply(lease, clock.mono_ms, clock.utc_ms(), sample)


def success(clock, supervisor, lease):
    reply = current_reply(clock, lease)
    assert supervisor.submit(reply)
    assert supervisor.acknowledge_release(lease)
    return reply


def simple_fixture(clock=None, ownership=None, *, budgets=None):
    clock = clock or FakeClock()
    ownership = ownership or FakeOwnership()
    events, ticks = [], []

    def emit(event):
        validate_event(event, "mock")
        events.append(deepcopy(event))
        return True

    sup = FakeSupervisor(
        clock, ownership, emit, lambda: ticks.append(clock.mono_ms), budgets=budgets
    )
    return clock, ownership, sup, events, ticks


def leases_by_source(sup):
    return {lease.source: lease for lease in sup.poll()}


def select_sensor(backend, source):
    return next(s for s in backend.snapshot()["sensors"] if s["sensor_id"] == source)


def trusted_fixture(tmp_path):
    clock, ownership = FakeClock(), FakeOwnership()
    store = Storage(tmp_path / "supervisor.sqlite3")
    integration = Sink()
    backend = Backend(
        AppConfig(mode="mock", state_dir=tmp_path, sample_interval_s=1, stale_after_s=2),
        store,
        [
            MockSensor("dht22", [{"temperature_c": 21.0, "humidity_pct": 48.0}]),
            MockSensor(
                "bme280", [{"temperature_c": 21.0, "humidity_pct": 48.0, "pressure_hpa": 1013.0}]
            ),
        ],
        MockLed(clock_ms=clock.utc_ms),
        integration,
        clock_ms=clock.utc_ms,
        monotonic_clock_ms=lambda: clock.mono_ms,
    )
    ingress = TrustedMockIngress(backend, clock)
    sup = FakeSupervisor(
        clock, ownership, ingress.emit, backend.tick, register_starts=ingress.register
    )
    return clock, ownership, store, integration, backend, ingress, sup


def test_actual_backend_persists_bme_while_dht_held_and_caution_ticks(tmp_path):
    clock, ownership, store, integration, backend, ingress, sup = trusted_fixture(tmp_path)
    origin = clock.utc_ms()
    try:
        initial = leases_by_source(sup)
        for lease in initial.values():
            success(clock, sup, lease)
        assert backend.snapshot()["ventilation"]["desired_level"] == "green"
        clock.advance(1000)
        second = leases_by_source(sup)
        held = second["dht22"]
        success(clock, sup, second["bme280"])
        clock.advance(1000)
        third = leases_by_source(sup)
        assert set(third) == {"bme280"}
        success(clock, sup, third["bme280"])
        # Cross DHT staleness before its deadline, by tick alone (no GET-driven LED claim).
        clock.advance(1)
        assert sup.poll() == ()
        assert backend.decision["desired_level"] == "yellow"
        assert backend.led_result["write_status"] == "simulated"
        assert backend.led_result["decision_id"] == backend.decision["decision_id"]
        assert select_sensor(backend, "dht22")["captured_at_ms"] == origin
        clock.advance(999)
        fourth = leases_by_source(sup)
        assert set(fourth) == {"bme280"}
        success(clock, sup, fourth["bme280"])
        clock.advance(501)  # First observed timeout is 1 ms after applied deadline.
        assert sup.poll() == ()
        timeout = select_sensor(backend, "dht22")
        assert timeout == failed_sample("dht22", origin + 3501, "timeout")
        assert backend.snapshot()["ventilation"]["desired_level"] == "yellow"
        assert store.latest_valid_times("mock")[("dht22", "temperature_c")] == origin
        assert ownership.held["dht22"] == held
        assert ownership.starts.count(held) == 1
        # Even a normalized, alarming late sample cannot become history, MQTT offer or LED input.
        late = current_reply(clock, held, humidity=95.0)
        offered = len(integration.events)
        assert not sup.submit(late)
        assert len(integration.events) == offered and select_sensor(backend, "dht22") == timeout
        clock.advance(499)
        fifth = leases_by_source(sup)
        assert set(fifth) == {"bme280"}
        success(clock, sup, fifth["bme280"])
        clock.advance(1000)
        sixth = leases_by_source(sup)
        assert set(sixth) == {"bme280"}
        success(clock, sup, sixth["bme280"])
        # Query actual persisted raw attempts and separate receiver offers.
        rows = store.conn.execute(
            "SELECT sample_id,sensor_id,captured_at_ms,status,error_code FROM samples ORDER BY seq"
        ).fetchall()
        bme_rows = [r for r in rows if r["sensor_id"] == "bme280"]
        assert [r["captured_at_ms"] - origin for r in bme_rows] == [0, 1000, 2000, 3000, 4000, 5000]
        dht_rows = [r for r in rows if r["sensor_id"] == "dht22"]
        assert len(dht_rows) == 2 and dht_rows[-1]["sample_id"] == held.sample_id
        assert (
            dht_rows[-1]["error_code"] == "timeout"
            and dht_rows[-1]["captured_at_ms"] == origin + 3501
        )
        assert len({r["sample_id"] for r in rows}) == len(rows) == len(integration.events)
        contexts = store.conn.execute(
            "SELECT sample_id,epoch,trusted,pending FROM sample_context"
        ).fetchall()
        assert len(contexts) == len(rows)
        assert all(
            r["epoch"] == ingress.context[r["sample_id"]][1]
            and r["trusted"] == 1
            and r["pending"] == 0
            for r in contexts
        )
        assert all(
            ready and not clock_fault and not timestamp_untrusted
            for _, _, ready, _, clock_fault, timestamp_untrusted in ingress.offered
        )
        metrics = store.conn.execute(
            "SELECT metric,value,unit,quality FROM measurements WHERE sample_id=? ORDER BY ordinal",
            (held.sample_id,),
        ).fetchall()
        assert [tuple(r) for r in metrics] == [
            ("temperature_c", None, "°C", "unavailable"),
            ("humidity_pct", None, "%", "unavailable"),
        ]
        assert all(e["mode"] == "mock" for e in integration.events)
        assert all(map_sample(e, "fixture", "04") == () for e in integration.events)
        assert [
            e["sample"]["error_code"]
            for e in integration.events
            if e["sample_id"] == held.sample_id
        ] == ["timeout"]
        assert backend.snapshot()["ventilation"]["desired_level"] == "yellow"
        assert len([r for r in ownership.starts if r.source == "dht22"]) == 2
        # Result/UI cancellation did not release; only exact explicit mock ack permits future start.
        assert sup.acknowledge_release(held)
        clock.advance(1000)
        recovered = leases_by_source(sup)
        assert set(recovered) == {"dht22", "bme280"}
        assert recovered["dht22"].sample_id != held.sample_id
        for lease in recovered.values():
            success(clock, sup, lease)
        assert backend.snapshot()["ventilation"]["desired_level"] == "green"
        assert sup.request_stop(0).state == "released"
        assert backend.finish_run()  # only after explicit fake ownership release
    finally:
        store.close()


def test_stop_budget_reports_blocked_not_released_and_rejects_late():
    c, ownership, sup, events, ticks = simple_fixture()
    first = leases_by_source(sup)
    held = first["dht22"]
    success(c, sup, first["bme280"])
    c.advance(100)
    assert sup.request_stop(300).state == "draining"
    assert sup.request_stop(9000).deadline_ms == 400  # Cannot extend budget.
    c.advance(300)
    report = sup.stop_report()
    assert report.state == "blocked" and report.held_sources == ("dht22",)
    assert report.unfinished_sources == ()
    assert events[-1]["sample"] == failed_sample("dht22", c.utc_ms(), "timeout")
    assert events[-1]["sample_id"] == held.sample_id
    assert not sup.submit(current_reply(c, held)) and ownership.held["dht22"] == held
    c.advance(5000)
    assert sup.poll() == () and sup.stop_report().state == "blocked"
    assert len(ownership.starts) == 2 and len(events) == 2 and len(ticks) >= 3
    assert sup.acknowledge_release(held)
    assert sup.stop_report().state == "released" and sup.poll() == ()


def test_result_is_not_release_and_wrong_or_stale_ack_does_not_clear_new_owner():
    c, ownership, sup, events, _ = simple_fixture()
    first = leases_by_source(sup)
    dht = first["dht22"]
    reply = current_reply(c, dht)
    assert sup.submit(reply) and not sup.submit(reply)
    assert ownership.held["dht22"] == dht
    success(c, sup, first["bme280"])
    c.advance(1000)
    assert set(leases_by_source(sup)) == {"bme280"}
    assert not sup.acknowledge_release(replace(dht, sample_id="wrong"))
    assert ownership.held["dht22"] == dht
    assert sup.acknowledge_release(dht)
    c.advance(1000)
    new = leases_by_source(sup)["dht22"]
    assert new.sample_id != dht.sample_id
    assert not sup.acknowledge_release(dht) and ownership.held["dht22"] == new
    assert not sup.submit(reply)
    assert len([e for e in events if e["sample_id"] == dht.sample_id]) == 1


def test_release_before_reply_does_not_create_overlap_or_fabricate_result():
    c, ownership, sup, events, _ = simple_fixture()
    first = leases_by_source(sup)
    dht = first["dht22"]
    assert sup.acknowledge_release(dht)
    success(c, sup, first["bme280"])
    c.advance(1000)
    assert set(leases_by_source(sup)) == {"bme280"}
    assert dht not in ownership.held.values()
    assert all(e["sample_id"] != dht.sample_id for e in events)
    c.advance(1500)
    at_deadline = leases_by_source(sup)
    assert [e["sample"]["error_code"] for e in events if e["sample_id"] == dht.sample_id] == [
        "timeout"
    ]
    assert at_deadline["dht22"].sample_id != dht.sample_id


def test_restart_cannot_take_unreleased_old_ownership_or_reuse_ids():
    c, ownership, old, _, _ = simple_fixture()
    first = leases_by_source(old)
    held = first["dht22"]
    success(c, old, first["bme280"])
    assert old.request_stop(0).state == "blocked"
    _, _, new, fresh_events, _ = simple_fixture(c, ownership)
    new_first = leases_by_source(new)
    assert set(new_first) == {"bme280"}
    success(c, new, new_first["bme280"])
    assert ownership.held["dht22"] == held and not new.submit(current_reply(c, held))
    assert new.acknowledge_release(held)  # explicit fake ack for exact old lease
    c.advance(1000)
    new_dht = leases_by_source(new)["dht22"]
    assert new_dht.sample_id != held.sample_id
    assert not old.acknowledge_release(held)
    assert ownership.held["dht22"] == new_dht
    assert [e["sample"]["sensor_id"] for e in fresh_events] == ["bme280"]


def test_deadline_wins_callback_order_and_utc_jump_does_not_retime_attempt():
    c, _, sup, events, _ = simple_fixture()
    dht = leases_by_source(sup)["dht22"]
    reply = current_reply(c, dht)
    c.utc_origin_ms -= 100_000  # The fixture does not own real UTC/epoch trust.
    c.advance(2500)
    assert not sup.submit(reply)  # exactly at deadline; no intervening poll
    actual = [e for e in events if e["sample_id"] == dht.sample_id]
    assert len(actual) == 1 and actual[0]["sample"] == failed_sample("dht22", c.utc_ms(), "timeout")
    assert (
        not sup.submit(reply) and len([e for e in events if e["sample_id"] == dht.sample_id]) == 1
    )


def test_source_lease_timestamp_and_shape_validation_use_exact_observed_values():
    c, _, sup, events, _ = simple_fixture()
    first = leases_by_source(sup)
    dht, bme = first["dht22"], first["bme280"]
    c.advance(50)
    valid = current_reply(c, dht)
    assert not sup.submit(replace(valid, lease=bme))
    assert not sup.submit(replace(valid, captured_mono_ms=-1))
    assert not sup.submit(replace(valid, captured_mono_ms=51))
    assert not sup.submit(replace(valid, captured_utc_ms=valid.captured_utc_ms + 1))
    assert not sup.submit(replace(valid, sample={"sensor_id": "dht22"}))
    c.advance(100)
    assert sup.submit(valid)  # Actual acquisition time is preserved, not receipt time.
    assert events[0]["sample_id"] == dht.sample_id and events[0]["sample"] == valid.sample
    assert sup.rejected == 5


def test_missed_intervals_do_not_catch_up_and_no_start_after_release_stop():
    c, ownership, sup, events, _ = simple_fixture()
    c.advance(10_000)
    first = leases_by_source(sup)
    assert len(first) == 2
    for lease in first.values():
        success(c, sup, lease)
    assert sup.poll() == ()
    assert len(ownership.starts) == len(events) == 2
    assert sup.request_stop(100).state == "released"
    c.advance(10_000)
    assert sup.poll() == () and len(ownership.starts) == 2


def test_successful_result_does_not_certify_stop_or_emit_second_timeout():
    c, ownership, sup, events, _ = simple_fixture()
    first = leases_by_source(sup)
    held = first["dht22"]
    assert sup.submit(current_reply(c, held))
    success(c, sup, first["bme280"])
    assert sup.request_stop(100).state == "draining"
    c.advance(100)
    report = sup.stop_report()
    assert report.state == "blocked" and report.held_sources == ("dht22",)
    assert report.unfinished_sources == ()
    assert ownership.held["dht22"] == held
    assert len([e for e in events if e["sample_id"] == held.sample_id]) == 1
    assert sup.acknowledge_release(held) and sup.stop_report().state == "released"


def test_sink_rejection_is_not_success_or_release_or_retry():
    c, ownership = FakeClock(), FakeOwnership()
    rejected_offers = []

    def reject(event):
        rejected_offers.append(event)
        return False

    sup = FakeSupervisor(c, ownership, reject, lambda: None)
    first = leases_by_source(sup)
    dht = first["dht22"]
    reply = current_reply(c, dht)
    assert not sup.submit(reply) and not sup.submit(reply)
    assert sup.outcomes == [(dht.sample_id, False)]
    assert ownership.held["dht22"] == dht
    assert len(rejected_offers) == 1
    c.advance(1000)
    assert "dht22" not in leases_by_source(sup)
    assert sup.acknowledge_release(dht)
    c.advance(1000)
    assert leases_by_source(sup)["dht22"].sample_id != dht.sample_id


def test_held_lease_uses_original_epoch_after_clock_fault_and_stop_stays_unclean(tmp_path):
    clock, ownership, store, integration, backend, ingress, sup = trusted_fixture(tmp_path)
    try:
        for lease in leases_by_source(sup).values():
            success(clock, sup, lease)
        clock.advance(1000)
        second = leases_by_source(sup)
        held = second["dht22"]
        old_epoch = ingress.context[held.sample_id][1]
        success(clock, sup, second["bme280"])
        clock.advance(500)
        clock.utc_origin_ms -= 100_000
        assert sup.poll() == ()  # actual tick immediately observes clock fault
        assert backend.decision["desired_level"] == "yellow"
        clock.advance(500)
        new_bme = leases_by_source(sup)["bme280"]
        _, new_epoch, ready = ingress.context[new_bme.sample_id]
        assert new_epoch != old_epoch and not ready
        assert not sup.submit(current_reply(clock, new_bme))
        assert sup.acknowledge_release(new_bme)
        clock.advance(1000)
        another_bme = leases_by_source(sup)["bme280"]
        assert ingress.context[another_bme.sample_id][1] == new_epoch
        assert (
            sup.submit(current_reply(clock, another_bme))
            == ingress.context[another_bme.sample_id][2]
        )
        assert sup.acknowledge_release(another_bme)
        clock.advance(501)
        assert sup.poll() == ()
        observation = next(row for row in ingress.offered if row[0] == held)
        assert observation[1] == old_epoch and observation[3] == clock.utc_ms()
        assert observation[4] and observation[5]  # held source crosses rollback
        row = store.conn.execute(
            "SELECT epoch,trusted,pending FROM sample_context WHERE sample_id=?", (held.sample_id,)
        ).fetchone()
        assert tuple(row) == (old_epoch, 0, 0)  # raw preserved, not re-epoch'd
        raw = store.conn.execute(
            "SELECT captured_at_ms,error_code FROM samples WHERE sample_id=?", (held.sample_id,)
        ).fetchone()
        assert tuple(raw) == (clock.utc_ms(), "timeout")
        assert all(e["sample_id"] != held.sample_id for e in integration.events)
        assert not sup.submit(current_reply(clock, held)) and ownership.held["dht22"] == held
        assert backend.decision["desired_level"] == "yellow"
        assert sup.request_stop(0).state == "blocked"
        assert (
            store.conn.execute("SELECT clean FROM collector_run WHERE mode='mock'").fetchone()[0]
            == 0
        )
        # Do not call finish_run() while release/clock remains unresolved.
    finally:
        store.close()


def test_known_high_bme_remains_red_with_dht_held_even_after_timeout(tmp_path):
    clock, ownership, store, _, backend, _, sup = trusted_fixture(tmp_path)
    try:
        for lease in leases_by_source(sup).values():
            success(clock, sup, lease)
        clock.advance(1000)
        first = leases_by_source(sup)
        held = first["dht22"]
        bme = first["bme280"]
        for next_round in range(3):
            assert sup.submit(current_reply(clock, bme, humidity=95.0))
            assert sup.acknowledge_release(bme)
            assert backend.decision["desired_level"] == "red"
            if next_round < 2:
                clock.advance(1000)
                bme = leases_by_source(sup)["bme280"]
        clock.advance(501)
        assert sup.poll() == () and ownership.held["dht22"] == held
        assert select_sensor(backend, "dht22")["error_code"] == "timeout"
        assert backend.decision["desired_level"] == "red"
        assert backend.led_result["write_status"] == "simulated"
        assert backend.led_result["decision_id"] == backend.decision["decision_id"]
        assert sup.acknowledge_release(held)
        assert sup.request_stop(0).state == "released"
        assert backend.finish_run()
    finally:
        store.close()
