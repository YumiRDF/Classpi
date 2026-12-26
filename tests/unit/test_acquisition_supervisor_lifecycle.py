"""Actual opt-in in-process app lifecycle, cooperative fake adapters only."""

from __future__ import annotations

import asyncio
import sqlite3
import threading
import time
from dataclasses import replace

import httpx
import pytest
from fake_acquisition_adapters import (
    CooperativeFakeAdapter,
    FakeOwnershipLedger,
    FakePlan,
    successful_sample,
)

from smart_classroom.acquisition_contract import AcquisitionRelease, AcquisitionResult
from smart_classroom.acquisition_supervisor import FakeSupervisorPolicy
from smart_classroom.app import create_app
from smart_classroom.collector import Backend, NullIntegrations
from smart_classroom.integrations.mqtt import map_sample
from smart_classroom.settings import AppConfig

START = 1_798_218_000_000
FAST = FakePlan(successful_sample, True)
HELD = FakePlan()


class Clock:
    def __init__(self):
        self.wall = START
        self.mono = 10_000

    def utc(self):
        return self.wall

    def monotonic(self):
        return self.mono

    def advance(self, span):
        self.wall += span
        self.mono += span


class Recording(NullIntegrations):
    def __init__(self):
        super().__init__()
        self.offers = []

    def enqueue_sample(self, event, *, expected_epoch=None):
        self.offers.append((event, expected_epoch))
        assert event["mode"] == "mock" and map_sample(event, "fixture", "04") == ()


async def until(check, timeout=1.5):
    deadline = asyncio.get_running_loop().time() + timeout
    while not check():
        assert asyncio.get_running_loop().time() < deadline, (
            "fake scheduler did not reach expected state"
        )
        await asyncio.sleep(0.005)


def fixture(path, *, dht_plans=(), dht_default=HELD, ledger=None, clock=None):
    ledger = ledger or FakeOwnershipLedger()
    clock = clock or Clock()
    dht = CooperativeFakeAdapter("dht22", ledger=ledger, plans=dht_plans, default_plan=dht_default)
    bme = CooperativeFakeAdapter("bme280", ledger=ledger, default_plan=FAST)
    sink = Recording()
    app = create_app(
        AppConfig(mode="mock", state_dir=path, sample_interval_s=1, stale_after_s=2),
        clock_ms=clock.utc,
        monotonic_clock_ms=clock.monotonic,
        integrations_factory=lambda: sink,
        fake_acquisition_adapters=(dht, bme),
        fake_supervisor_policy=FakeSupervisorPolicy(poll_ms=5, tick_ms=100, stop_grace_ms=60),
    )
    return clock, ledger, dht, bme, sink, app


def rows(runtime, source=None):
    with runtime.store.lock:
        if source is None:
            return [
                tuple(r)
                for r in runtime.store.conn.execute(
                    "SELECT sample_id,sensor_id,captured_at_ms,status,error_code FROM samples ORDER BY seq"
                )
            ]
        return [
            tuple(r)
            for r in runtime.store.conn.execute(
                "SELECT sample_id,sensor_id,captured_at_ms,status,error_code FROM samples WHERE sensor_id=? ORDER BY seq",
                (source,),
            )
        ]


def context(runtime, sid):
    with runtime.store.lock:
        row = runtime.store.conn.execute(
            "SELECT epoch,trusted,pending FROM sample_context WHERE sample_id=?", (sid,)
        ).fetchone()
        return tuple(row) if row is not None else None


def db_state(path):
    with sqlite3.connect(path / "measurements.sqlite3") as conn:
        clean = conn.execute("SELECT clean FROM collector_run WHERE mode='mock'").fetchone()[0]
        raw = tuple(conn.execute("SELECT * FROM samples ORDER BY seq"))
        metrics = tuple(conn.execute("SELECT * FROM measurements ORDER BY sample_id,ordinal"))
        return clean, raw, metrics


def test_actual_startup_independent_bme_held_dht_timeout_and_closed_routing(tmp_path):
    async def scenario():
        clock, ledger, dht, bme, sink, app = fixture(tmp_path)
        start = time.monotonic()
        async with app.router.lifespan_context(app):
            assert time.monotonic() - start < 0.6  # startup cannot await held result/release
            runtime = app.state.runtime
            await until(lambda: dht.start_count == 1 and len(rows(runtime, "bme280")) == 1)
            lease = dht.latest.lease
            assert not dht.latest.result.done() and not dht.latest.released.done()
            assert rows(runtime, "dht22") == []
            assert runtime.snapshot()["ventilation"]["desired_level"] == "yellow"
            async with httpx.AsyncClient(
                transport=httpx.ASGITransport(app=app), base_url="http://fixture.invalid"
            ) as client:
                response = await client.get("/api/v1/status")
                assert response.status_code == 200 and response.json()["mode"] == "mock"
                assert [sample["sensor_id"] for sample in response.json()["sensors"]] == ["bme280"]
            for i in range(1, 3):
                clock.advance(1000)
                await until(lambda: len(rows(runtime, "bme280")) == i + 1 and bme.latest.terminal)
            clock.advance(500)  # exactly original DHT deadline
            await until(lambda: len(rows(runtime, "dht22")) == 1 and dht.latest.terminal)
            clock.advance(500)
            await until(lambda: len(rows(runtime, "bme280")) == 4 and bme.latest.terminal)
            clock.advance(1000)
            await until(lambda: len(rows(runtime, "bme280")) == 5 and bme.latest.terminal)
            assert dht.start_count == 1
            timeout = rows(runtime, "dht22")[0]
            assert timeout[0] == lease.sample_id and timeout[3:] == ("error", "timeout")
            assert timeout[2] == lease.started_utc_ms + 2500
            assert context(runtime, lease.sample_id) == (lease.epoch, 1, 0)
            assert dht.latest.cancel_requests and dht.latest.terminal
            assert not dht.latest.released.done() and ledger.held_leases() == (lease,)
            assert not dht.latest.submit_result(lease, successful_sample(lease))
            assert [
                e["sample_id"] for e, ep in sink.offers if e["sample"]["sensor_id"] == "dht22"
            ] == [lease.sample_id]
            shutdown_start = time.monotonic()
        assert time.monotonic() - shutdown_start < 0.6
        assert time.monotonic() - start < 2.5
        report = runtime.fake_supervisor.stop_report
        assert report.routing_closed and report.application_drained and not report.clean
        assert report.held_leases == (lease,) and runtime.store.conn is None
        assert not runtime.finish_run()
        before = db_state(tmp_path)
        assert runtime.complete_fake_attempt(lease, successful_sample(lease)) == "rejected"
        assert runtime.reject_fake_attempt(lease) == "rejected"
        assert runtime.admit_fake_attempt("dht22", 2500) is None
        assert before[0] == 0
        assert dht.latest.acknowledge_release(lease)
        assert ledger.held_leases() == ()
        await asyncio.sleep(0.03)
        assert db_state(tmp_path) == before

    asyncio.run(scenario())


def test_actual_tick_stale_yellow_dht_spacing_recovery_and_no_catchup(tmp_path):
    async def scenario():
        clock, ledger, dht, bme, sink, app = fixture(
            tmp_path, dht_plans=[FAST, HELD], dht_default=FAST
        )
        async with app.router.lifespan_context(app):
            runtime = app.state.runtime
            await until(lambda: len(rows(runtime)) == 2)
            assert runtime.snapshot()["ventilation"]["desired_level"] == "green"
            clock.advance(1000)
            await until(lambda: len(rows(runtime, "bme280")) == 2)
            assert dht.start_count == 1
            clock.advance(1000)
            await until(lambda: dht.start_count == 2 and len(rows(runtime, "bme280")) == 3)
            held = dht.latest
            clock.advance(101)
            # Actual tick must dispatch caution without a status GET causing it.
            await until(lambda: runtime.led_adapter.history[-1]["desired_level"] == "yellow")
            assert runtime.snapshot()["ventilation"]["desired_level"] == "yellow"
            clock.advance(10_000)
            await until(
                lambda: len(rows(runtime, "dht22")) == 2 and len(rows(runtime, "bme280")) == 4
            )
            await asyncio.sleep(0.035)
            assert len(rows(runtime, "bme280")) == 4 and dht.start_count == 2
            assert rows(runtime, "dht22")[-1][0] == held.lease.sample_id
            assert held.acknowledge_release(held.lease)
            clock.advance(1000)
            await until(
                lambda: (
                    dht.start_count == 3
                    and len(rows(runtime, "dht22")) == 3
                    and len(rows(runtime, "bme280")) == 5
                )
            )
            await until(lambda: dht.latest.terminal and bme.latest.terminal)
            assert runtime.snapshot()["ventilation"]["desired_level"] == "green"
            starts = [h.lease.started_mono_ms for h in dht.handles]
            assert all(b - a >= 2000 for a, b in zip(starts, starts[1:]))
        assert runtime.fake_supervisor.stop_report.clean and db_state(tmp_path)[0] == 1
        assert (
            runtime.fake_supervisor.run_succeeded and not runtime.fake_supervisor.application_failed
        )
        assert runtime.acquisition_clean_eligible

    asyncio.run(scenario())


def test_actual_terminal_result_held_release_and_explicit_release_before_result(
    tmp_path, monkeypatch
):
    # A committed row is observable before the executor returns and the
    # event-loop supervisor marks the adapter's logical terminal outcome.
    # Expose that legitimate gap deterministically, without changing the backend.
    original_complete = Backend.complete_fake_attempt
    first_committed = threading.Event()
    allow_completion = threading.Event()

    def hold_first_dht_completion(backend, lease, sample, *, timeout=False):
        result = original_complete(backend, lease, sample, timeout=timeout)
        if lease.source_id == "dht22" and not first_committed.is_set():
            first_committed.set()
            assert allow_completion.wait(5), "test must release actual completion worker"
        return result

    monkeypatch.setattr(Backend, "complete_fake_attempt", hold_first_dht_completion)

    async def scenario():
        clock, ledger, dht, bme, sink, app = fixture(
            tmp_path,
            dht_plans=[FakePlan(successful_sample, False), FakePlan(None, True)],
            dht_default=FAST,
        )
        async with app.router.lifespan_context(app):
            runtime = app.state.runtime
            try:
                await until(lambda: first_committed.is_set() and len(rows(runtime, "dht22")) == 1)
                first = dht.latest
                assert not first.terminal and not first.explicitly_released
                assert first.lease in ledger.held_leases()
            finally:
                allow_completion.set()
            await until(lambda: first.terminal)
            assert first.terminal and not first.explicitly_released
            clock.advance(2000)
            await until(lambda: len(rows(runtime, "bme280")) == 2)
            assert dht.start_count == 1
            assert first.acknowledge_release(first.lease)
            await until(lambda: dht.start_count == 2)
            second = dht.latest
            assert second.explicitly_released and not second.terminal
            clock.advance(2000)
            await until(lambda: len(rows(runtime, "bme280")) == 3)
            assert dht.start_count == 2 and len(rows(runtime, "dht22")) == 1
            assert second.submit_result(second.lease, successful_sample(second.lease))
            await until(lambda: len(rows(runtime, "dht22")) == 3 and dht.start_count == 3)
            assert second.terminal and second.lease not in ledger.held_leases()
        assert runtime.fake_supervisor.stop_report.clean

    asyncio.run(scenario())


def test_actual_mismatch_result_and_wrong_release_are_not_capture_or_release(tmp_path):
    async def scenario():
        clock, ledger, dht, bme, sink, app = fixture(tmp_path)
        async with app.router.lifespan_context(app):
            runtime = app.state.runtime
            await until(lambda: dht.latest is not None and len(rows(runtime, "bme280")) == 1)
            handle = dht.latest
            wrong = replace(handle.lease, sample_id="wrong")
            assert not handle.submit_result(wrong, successful_sample(wrong))
            assert not handle.acknowledge_release(wrong)
            # Deliberately bypass cooperative method to challenge receiver.
            handle.result.set_result(AcquisitionResult(wrong, successful_sample(wrong)))
            handle.released.set_result(AcquisitionRelease(wrong))
            await until(lambda: handle.terminal)
            assert rows(runtime, "dht22") == []
            assert not any(e["sample"]["sensor_id"] == "dht22" for e, ep in sink.offers)
            clock.advance(4000)
            await until(lambda: len(rows(runtime, "bme280")) == 2)
            assert dht.start_count == 1
        report = runtime.fake_supervisor.stop_report
        assert (
            not report.clean
            and report.held_leases == (handle.lease,)
            and report.uncertain_sources == ("dht22",)
        )
        assert db_state(tmp_path)[0] == 0

    asyncio.run(scenario())


def test_actual_old_epoch_result_quarantined_preserves_original_capture_no_sink(tmp_path):
    async def scenario():
        clock, ledger, dht, bme, sink, app = fixture(tmp_path)
        async with app.router.lifespan_context(app):
            runtime = app.state.runtime
            await until(lambda: dht.latest is not None and len(rows(runtime, "bme280")) == 1)
            held = dht.latest
            before = successful_sample(held.lease)
            clock.wall += 10_000  # fake UTC-only discontinuity, no physical clock change
            await until(lambda: runtime.store.clock_status("mock") == (1, True))
            assert held.submit_result(held.lease, before)
            assert held.acknowledge_release(held.lease)
            await until(lambda: len(rows(runtime, "dht22")) == 1)
            observed = rows(runtime, "dht22")[0]
            assert observed[0] == held.lease.sample_id and observed[2] == before["captured_at_ms"]
            assert context(runtime, held.lease.sample_id) == (0, 0, 0)
            assert not any(e["sample_id"] == held.lease.sample_id for e, ep in sink.offers)
            assert runtime.snapshot()["ventilation"]["desired_level"] != "green"
        assert db_state(tmp_path)[0] == 0

    asyncio.run(scenario())


def test_actual_invalid_utc_deadline_abandons_without_fabricated_timeout(tmp_path):
    async def scenario():
        clock, ledger, dht, bme, sink, app = fixture(tmp_path)
        async with app.router.lifespan_context(app):
            runtime = app.state.runtime
            await until(lambda: dht.latest is not None and len(rows(runtime, "bme280")) == 1)
            handle = dht.latest
            old = clock.wall
            clock.wall = None
            clock.mono += 3000
            await until(lambda: handle.terminal)
            assert handle.cancel_requests and rows(runtime, "dht22") == []
            assert not handle.submit_result(handle.lease, successful_sample(handle.lease))
            clock.wall = old + 3000
            assert handle.acknowledge_release(handle.lease)
        assert not any(row[3] == "dht22" for row in db_state(tmp_path)[1])

    asyncio.run(scenario())


def test_actual_fake_restart_shared_ledger_old_owner_blocks_new_attempt(tmp_path):
    async def scenario():
        clock, ledger, dht, bme, sink, app = fixture(tmp_path)
        async with app.router.lifespan_context(app):
            runtime = app.state.runtime
            await until(lambda: dht.latest is not None and len(rows(runtime, "bme280")) == 1)
            old = dht.latest
        assert runtime.fake_supervisor.stop_report.held_leases == (old.lease,)
        before = db_state(tmp_path)
        assert before[0] == 0 and not old.submit_result(old.lease, successful_sample(old.lease))
        clock.advance(2000)
        _, _, new_dht, new_bme, _, new_app = fixture(
            tmp_path, ledger=ledger, clock=clock, dht_default=FAST
        )
        async with new_app.router.lifespan_context(new_app):
            new = new_app.state.runtime
            await until(lambda: new_bme.start_count == 1 and len(rows(new, "bme280")) == 2)
            assert new_dht.start_count == 0
            clock.advance(2000)
            await until(lambda: new_bme.start_count >= 2 and len(rows(new, "bme280")) >= 3)
            assert new_dht.start_count == 0
            assert old.acknowledge_release(old.lease)
            clock.advance(2000)
            await until(
                lambda: (
                    new_dht.start_count == 1
                    and len(rows(new, "dht22")) == 1
                    and new_dht.latest.terminal
                )
            )
            assert new_dht.latest.lease.sample_id != old.lease.sample_id
            assert new_dht.latest.lease.started_mono_ms - old.lease.started_mono_ms >= 2000
            assert all(row[0] != old.lease.sample_id for row in rows(new))
        assert all(row[1] != old.lease.sample_id for row in db_state(tmp_path)[1])

    asyncio.run(scenario())


def test_actual_malformed_or_exceptional_fake_result_keeps_bme_independent(tmp_path):
    async def scenario():
        def fail(_lease):
            raise ValueError("synthetic adapter result failure")

        clock, ledger, dht, bme, sink, app = fixture(
            tmp_path,
            dht_plans=[FakePlan(lambda _: {"bad": "raw"}, True), FakePlan(fail, False)],
            dht_default=FAST,
        )
        async with app.router.lifespan_context(app):
            runtime = app.state.runtime
            await until(
                lambda: (
                    dht.latest is not None
                    and dht.latest.terminal
                    and len(rows(runtime, "bme280")) == 1
                )
            )
            assert rows(runtime, "dht22") == []
            clock.advance(2000)
            await until(
                lambda: (
                    dht.start_count == 2
                    and dht.latest.terminal
                    and len(rows(runtime, "bme280")) == 2
                )
            )
            assert rows(runtime, "dht22") == [] and dht.latest.cancel_requests
            assert not dht.latest.explicitly_released
            assert dht.latest.acknowledge_release(dht.latest.lease)
            clock.advance(2000)
            await until(
                lambda: (
                    dht.start_count == 3
                    and dht.latest.terminal
                    and len(rows(runtime, "dht22")) == 1
                )
            )
        assert runtime.fake_supervisor.stop_report.clean

    asyncio.run(scenario())


def test_fake_route_requires_explicit_mock_adapters_and_never_uses_default_sensor_reads(tmp_path):
    from smart_classroom.sensors import MockLed

    with pytest.raises(ValueError):
        create_app(
            AppConfig(state_dir=tmp_path / "rejected"),
            fake_supervisor_policy=FakeSupervisorPolicy(),
        )
    assert not (tmp_path / "rejected").exists()

    async def scenario():
        clock = Clock()
        ledger = FakeOwnershipLedger()
        calls = []
        dht = CooperativeFakeAdapter("dht22", ledger=ledger, default_plan=FAST)
        bme = CooperativeFakeAdapter("bme280", ledger=ledger, default_plan=FAST)

        class UnusedSensor:
            def __init__(self, sid):
                self.sensor_id = sid

            def read(self):
                calls.append(self.sensor_id)
                raise AssertionError("default mock path must not run with explicit fake supervisor")

        app = create_app(
            AppConfig(state_dir=tmp_path / "optin", sample_interval_s=1, stale_after_s=2),
            clock_ms=clock.utc,
            monotonic_clock_ms=clock.monotonic,
            sensors_factory=lambda: [UnusedSensor("dht22"), UnusedSensor("bme280")],
            led_factory=lambda: MockLed(clock_ms=clock.utc),
            fake_acquisition_adapters=(dht, bme),
            fake_supervisor_policy=FakeSupervisorPolicy(poll_ms=5),
        )
        async with app.router.lifespan_context(app):
            runtime = app.state.runtime
            await until(lambda: len(rows(runtime)) == 2)
            with pytest.raises(RuntimeError):
                await runtime.collect_round()
            assert calls == []
        assert calls == []

    asyncio.run(scenario())


def test_actual_cancelled_result_and_release_futures_never_retire_owner(tmp_path):
    async def scenario():
        clock, ledger, dht, bme, sink, app = fixture(tmp_path)
        async with app.router.lifespan_context(app):
            runtime = app.state.runtime
            await until(lambda: dht.latest is not None and len(rows(runtime, "bme280")) == 1)
            handle = dht.latest
            handle.result.cancel()
            handle.released.cancel()
            await until(lambda: handle.terminal)
            assert rows(runtime, "dht22") == [] and handle.lease in ledger.held_leases()
            clock.advance(4000)
            await until(lambda: len(rows(runtime, "bme280")) == 2)
            assert dht.start_count == 1 and not handle.explicitly_released
        report = runtime.fake_supervisor.stop_report
        assert not report.clean and handle.lease in report.held_leases
        assert db_state(tmp_path)[0] == 0

    asyncio.run(scenario())


@pytest.mark.parametrize("hold_backend_lock", [False, True])
def test_actual_double_cancel_lifespan_retains_state_lease_until_worker_drains(
    tmp_path, hold_backend_lock
):
    import threading
    from contextlib import nullcontext

    async def scenario():
        clock, ledger, dht, bme, sink, app = fixture(tmp_path)
        context_manager = app.router.lifespan_context(app)
        await context_manager.__aenter__()
        runtime = app.state.runtime
        await until(
            lambda: dht.latest is not None and bme.latest is not None and bme.latest.terminal
        )
        held = dht.latest
        started = threading.Event()
        release = threading.Event()
        finished = threading.Event()
        original = runtime.complete_fake_attempt
        outcomes = []

        def hold_actual_completion(lease, sample, **kwargs):
            if lease.source_id == "dht22":
                with runtime.lock if hold_backend_lock else nullcontext():
                    started.set()
                    try:
                        assert release.wait(5)
                        outcome = original(lease, sample, **kwargs)
                        outcomes.append(outcome)
                        return outcome
                    finally:
                        finished.set()
            return original(lease, sample, **kwargs)

        runtime.complete_fake_attempt = hold_actual_completion
        assert held.submit_result(held.lease, successful_sample(held.lease))
        await until(started.is_set)
        waiter = asyncio.create_task(context_manager.__aexit__(None, None, None))
        try:
            await until(lambda: runtime.stop_event.is_set())
            assert runtime._fake_routing_closed
            assert not runtime.acquisition_application_drained and runtime.store.conn is not None
            if not hold_backend_lock:
                assert runtime.admit_fake_attempt("dht22", 2500) is None
            # Two external cancellations, while actual admitted application
            # work remains blocked before entering original receiver ingress.
            waiter.cancel()
            await asyncio.sleep(0.01)
            waiter.cancel()
            await asyncio.sleep(0.10)  # longer than fake release grace, not actual writer bound
            assert not waiter.done() and not finished.is_set()
            assert app.state.runtime is runtime and runtime.store.conn is not None
            _, _, new_dht, new_bme, _, successor = fixture(
                tmp_path, ledger=ledger, clock=clock, dht_default=FAST
            )
            with pytest.raises(RuntimeError, match="active collector"):
                async with successor.router.lifespan_context(successor):
                    pytest.fail("successor acquired live old state directory")
            assert new_dht.start_count == new_bme.start_count == 0
            if not hold_backend_lock:
                assert not any(row[0] == held.lease.sample_id for row in rows(runtime))
        finally:
            release.set()
            with pytest.raises(asyncio.CancelledError):
                await asyncio.wait_for(asyncio.shield(waiter), timeout=1.5)
        assert finished.is_set() and outcomes == ["rejected"]
        assert app.state.runtime is None and runtime.store.conn is None
        report = runtime.fake_supervisor.stop_report
        assert report.routing_closed and runtime._fake_routing_closed and report.application_drained
        assert not report.clean and report.held_leases == (held.lease,)
        assert db_state(tmp_path)[0] == 0
        assert not any(event["sample_id"] == held.lease.sample_id for event, _ in sink.offers)
        assert held.acknowledge_release(held.lease)
        clock.advance(2000)
        _, _, new_dht, new_bme, _, successor = fixture(
            tmp_path, ledger=ledger, clock=clock, dht_default=FAST
        )
        async with successor.router.lifespan_context(successor):
            new = successor.state.runtime
            await until(lambda: new_dht.start_count > 0 and new_bme.start_count > 0)
            await until(lambda: new_dht.latest.terminal and new_bme.latest.terminal)
            assert all(row[0] != held.lease.sample_id for row in rows(new))

    asyncio.run(scenario())


def test_direct_double_cancel_collector_retains_worker_and_terminal_route(tmp_path):
    import threading

    async def scenario():
        _, _, dht, bme, _, app = fixture(tmp_path)
        async with app.router.lifespan_context(app):
            runtime = app.state.runtime
            await until(
                lambda: dht.latest is not None and bme.latest is not None and bme.latest.terminal
            )
            held = dht.latest
            started = threading.Event()
            release = threading.Event()
            original = runtime.complete_fake_attempt

            def hold_actual_completion(lease, sample, **kwargs):
                if lease.source_id == "dht22":
                    started.set()
                    assert release.wait(5)
                return original(lease, sample, **kwargs)

            runtime.complete_fake_attempt = hold_actual_completion
            assert held.submit_result(held.lease, successful_sample(held.lease))
            await until(started.is_set)
            collector = next(
                task
                for task in asyncio.all_tasks()
                if task.get_name() == "smart-classroom-collector"
            )
            try:
                collector.cancel()
                await until(lambda: runtime._fake_routing_closed)
                collector.cancel()
                await asyncio.sleep(0.10)
                assert not collector.done() and not runtime.acquisition_application_drained
            finally:
                release.set()
            with pytest.raises(asyncio.CancelledError):
                await asyncio.wait_for(asyncio.shield(collector), timeout=1.5)
            assert runtime.fake_supervisor.stop_report.routing_closed
            assert runtime.fake_supervisor.stop_report.application_drained
            assert not runtime.fake_supervisor.stop_report.clean
            assert not any(row[0] == held.lease.sample_id for row in rows(runtime))
        assert runtime.store.conn is None and db_state(tmp_path)[0] == 0

    asyncio.run(scenario())


def test_cancelled_fake_startup_retains_state_lease_through_actual_start(tmp_path):
    import threading

    async def scenario():
        clock, ledger = Clock(), FakeOwnershipLedger()
        dht = CooperativeFakeAdapter("dht22", ledger=ledger, default_plan=FAST)
        bme = CooperativeFakeAdapter("bme280", ledger=ledger, default_plan=FAST)
        started, release, completed = threading.Event(), threading.Event(), threading.Event()
        operations = []

        class HeldStartup(Recording):
            def start(self):
                started.set()
                assert release.wait(5)
                operations.append("start")
                completed.set()

            def stop(self):
                operations.append("stop")

        app = create_app(
            AppConfig(state_dir=tmp_path, sample_interval_s=1, stale_after_s=2),
            clock_ms=clock.utc,
            monotonic_clock_ms=clock.monotonic,
            integrations_factory=HeldStartup,
            fake_acquisition_adapters=(dht, bme),
        )
        context_manager = app.router.lifespan_context(app)
        entering = asyncio.create_task(context_manager.__aenter__())
        try:
            await until(started.is_set)
            entering.cancel()
            await asyncio.sleep(0.01)
            entering.cancel()
            await asyncio.sleep(0.10)
            assert not entering.done() and not completed.is_set()
            _, _, _, _, _, successor = fixture(tmp_path, ledger=ledger, clock=clock)
            with pytest.raises(RuntimeError, match="active collector"):
                async with successor.router.lifespan_context(successor):
                    pytest.fail("successor entered before actual startup operation drained")
        finally:
            release.set()
            with pytest.raises(asyncio.CancelledError):
                await asyncio.wait_for(asyncio.shield(entering), timeout=1.5)
        assert completed.is_set() and operations == ["start", "stop"]
        assert dht.start_count == bme.start_count == 0
        _, _, _, _, _, successor = fixture(tmp_path, ledger=ledger, clock=clock)
        async with successor.router.lifespan_context(successor):
            assert successor.state.runtime is not None

    asyncio.run(scenario())


@pytest.mark.parametrize("stage", ["quiesce_publisher", "integration_stop", "finish_run"])
def test_cancelled_fake_cleanup_retains_state_lease_through_actual_finalization(tmp_path, stage):
    import threading

    async def scenario():
        clock, ledger, dht, bme, sink, app = fixture(tmp_path, dht_default=FAST)
        context_manager = app.router.lifespan_context(app)
        await context_manager.__aenter__()
        runtime = app.state.runtime
        await until(
            lambda: (
                dht.latest is not None
                and dht.latest.terminal
                and bme.latest is not None
                and bme.latest.terminal
            )
        )
        started, release, completed = threading.Event(), threading.Event(), threading.Event()
        owner, method = (sink, "stop") if stage == "integration_stop" else (runtime, stage)
        original = getattr(owner, method)

        def held_finalization():
            started.set()
            try:
                assert release.wait(5)
                return original()
            finally:
                completed.set()

        setattr(owner, method, held_finalization)
        waiter = asyncio.create_task(context_manager.__aexit__(None, None, None))
        try:
            await until(started.is_set)
            waiter.cancel()
            await asyncio.sleep(0.01)
            waiter.cancel()
            await asyncio.sleep(0.10)
            assert not waiter.done() and not completed.is_set()
            assert runtime._fake_routing_closed and runtime.store.conn is not None
            assert app.state.runtime is runtime
            _, _, _, _, _, successor = fixture(tmp_path, ledger=ledger, clock=clock)
            with pytest.raises(RuntimeError, match="active collector"):
                async with successor.router.lifespan_context(successor):
                    pytest.fail("successor entered before finalization drained")
        finally:
            release.set()
            with pytest.raises(asyncio.CancelledError):
                await asyncio.wait_for(asyncio.shield(waiter), timeout=1.5)
        assert completed.is_set() and runtime.store.conn is None
        assert app.state.runtime is None and runtime.fake_supervisor.stop_report.clean
        assert db_state(tmp_path)[0] == 1

    asyncio.run(scenario())


@pytest.mark.parametrize("cancel_count", [0, 1, 2])
def test_failed_owned_startup_preserves_cancelled_intent_or_ordinary_fallback(
    tmp_path, cancel_count, caplog
):
    import threading

    async def scenario():
        clock, ledger = Clock(), FakeOwnershipLedger()
        dht = CooperativeFakeAdapter("dht22", ledger=ledger, default_plan=FAST)
        bme = CooperativeFakeAdapter("bme280", ledger=ledger, default_plan=FAST)
        started, release, completed = threading.Event(), threading.Event(), threading.Event()
        operations = []

        class FailingStartup(Recording):
            def start(self):
                started.set()
                assert release.wait(5)
                operations.append("start_failed")
                completed.set()
                raise RuntimeError("controlled fake startup failure")

            def stop(self):
                operations.append("stop")

        app = create_app(
            AppConfig(state_dir=tmp_path, sample_interval_s=1, stale_after_s=2),
            clock_ms=clock.utc,
            monotonic_clock_ms=clock.monotonic,
            integrations_factory=FailingStartup,
            fake_acquisition_adapters=(dht, bme),
        )
        context_manager = app.router.lifespan_context(app)
        entering = asyncio.create_task(context_manager.__aenter__())
        try:
            await until(started.is_set)
            for _ in range(cancel_count):
                entering.cancel()
                await asyncio.sleep(0.01)
            await asyncio.sleep(0.03)
            assert not entering.done() and not completed.is_set()
            _, _, _, _, _, successor = fixture(tmp_path, ledger=ledger, clock=clock)
            with pytest.raises(RuntimeError, match="active collector"):
                async with successor.router.lifespan_context(successor):
                    pytest.fail("successor acquired active state directory")
        finally:
            release.set()
        if cancel_count:
            with pytest.raises(asyncio.CancelledError):
                await asyncio.wait_for(asyncio.shield(entering), timeout=1.5)
            assert completed.is_set() and operations == ["start_failed", "stop"]
            assert not getattr(app.state, "runtime", None)
            assert dht.start_count == bme.start_count == 0 and not ledger.starts
            with sqlite3.connect(tmp_path / "measurements.sqlite3") as connection:
                assert connection.execute("SELECT COUNT(*) FROM samples").fetchone()[0] == 0
            assert "Owned fake operation failed during cancellation (RuntimeError)." in caplog.text
            assert "Integration startup failed; local monitoring continues." not in caplog.text
        else:
            await asyncio.wait_for(asyncio.shield(entering), timeout=1.5)
            runtime = app.state.runtime
            await until(
                lambda: (
                    dht.latest is not None
                    and dht.latest.terminal
                    and bme.latest is not None
                    and bme.latest.terminal
                )
            )
            assert completed.is_set() and operations == ["start_failed", "stop"]
            assert (
                isinstance(runtime.integrations, NullIntegrations) and runtime.integrations.failure
            )
            assert len(rows(runtime)) == 2
            await context_manager.__aexit__(None, None, None)
            assert "Integration startup failed; local monitoring continues." in caplog.text

    asyncio.run(scenario())


@pytest.mark.parametrize("cancel_count", [1, 2])
def test_failed_actual_receiver_drain_preserves_direct_collector_cancellation(
    tmp_path, cancel_count, caplog
):
    import threading

    async def scenario():
        _, _, dht, bme, _, app = fixture(tmp_path)
        async with app.router.lifespan_context(app):
            runtime = app.state.runtime
            await until(
                lambda: dht.latest is not None and bme.latest is not None and bme.latest.terminal
            )
            held = dht.latest
            started, release, completed = threading.Event(), threading.Event(), threading.Event()
            original = runtime.complete_fake_attempt

            def held_failure(lease, sample, **kwargs):
                if lease.source_id == "dht22":
                    started.set()
                    assert release.wait(5)
                    completed.set()
                    raise RuntimeError("controlled actual receiver failure")
                return original(lease, sample, **kwargs)

            runtime.complete_fake_attempt = held_failure
            assert held.submit_result(held.lease, successful_sample(held.lease))
            await until(started.is_set)
            collector = next(
                task
                for task in asyncio.all_tasks()
                if task.get_name() == "smart-classroom-collector"
            )
            try:
                for _ in range(cancel_count):
                    collector.cancel()
                    await asyncio.sleep(0.01)
                await until(lambda: runtime._fake_routing_closed)
                assert (
                    not collector.done()
                    and not runtime.acquisition_application_drained
                    and not completed.is_set()
                )
            finally:
                release.set()
            with pytest.raises(asyncio.CancelledError):
                await asyncio.wait_for(asyncio.shield(collector), timeout=1.5)
            assert completed.is_set() and runtime.fake_supervisor.stop_report.routing_closed
            assert runtime.fake_supervisor.stop_report.application_drained
            assert not runtime.fake_supervisor.stop_report.clean
            assert not any(row[0] == held.lease.sample_id for row in rows(runtime))
            assert "Owned fake operation failed during cancellation (RuntimeError)." in caplog.text
        assert runtime.store.conn is None and db_state(tmp_path)[0] == 0

    asyncio.run(scenario())


@pytest.mark.parametrize("cancel_count", [0, 1, 2])
def test_failed_actual_finalization_drain_preserves_cancellation_or_error(
    tmp_path, cancel_count, caplog
):
    import threading

    async def scenario():
        clock, ledger, dht, bme, _, app = fixture(tmp_path, dht_default=FAST)
        context_manager = app.router.lifespan_context(app)
        await context_manager.__aenter__()
        runtime = app.state.runtime
        await until(
            lambda: (
                dht.latest is not None
                and dht.latest.terminal
                and bme.latest is not None
                and bme.latest.terminal
            )
        )
        started, release, completed = threading.Event(), threading.Event(), threading.Event()

        def failed_finish():
            started.set()
            assert release.wait(5)
            completed.set()
            raise RuntimeError("controlled actual finalization failure")

        runtime.finish_run = failed_finish
        waiter = asyncio.create_task(context_manager.__aexit__(None, None, None))
        try:
            await until(started.is_set)
            for _ in range(cancel_count):
                waiter.cancel()
                await asyncio.sleep(0.01)
            await asyncio.sleep(0.03)
            assert not waiter.done() and not completed.is_set()
            assert runtime._fake_routing_closed and runtime.store.conn is not None
            _, _, _, _, _, successor = fixture(tmp_path, ledger=ledger, clock=clock)
            with pytest.raises(RuntimeError, match="active collector"):
                async with successor.router.lifespan_context(successor):
                    pytest.fail("successor entered before actual failed finalization drained")
        finally:
            release.set()
        with pytest.raises(asyncio.CancelledError if cancel_count else RuntimeError):
            await asyncio.wait_for(asyncio.shield(waiter), timeout=1.5)
        assert completed.is_set() and runtime.store.conn is None and app.state.runtime is None
        assert runtime.fake_supervisor.stop_report.clean and db_state(tmp_path)[0] == 0
        if cancel_count:
            assert "Owned fake operation failed during cancellation (RuntimeError)." in caplog.text
        _, _, _, _, _, successor = fixture(tmp_path, ledger=ledger, clock=clock)
        async with successor.router.lifespan_context(successor):
            assert successor.state.runtime is not None

    asyncio.run(scenario())


def test_cancelled_fake_startup_led_immediately_seals_backend_while_worker_held(tmp_path):
    import threading

    from smart_classroom.sensors import MockLed

    async def scenario():
        clock, ledger = Clock(), FakeOwnershipLedger()
        dht = CooperativeFakeAdapter("dht22", ledger=ledger, default_plan=FAST)
        bme = CooperativeFakeAdapter("bme280", ledger=ledger, default_plan=FAST)
        started, release, completed = threading.Event(), threading.Event(), threading.Event()

        class HeldLed(MockLed):
            def write(self, decision):
                if not started.is_set():
                    started.set()
                    assert release.wait(5)
                    completed.set()
                return super().write(decision)

        app = create_app(
            AppConfig(state_dir=tmp_path, sample_interval_s=1, stale_after_s=2),
            clock_ms=clock.utc,
            monotonic_clock_ms=clock.monotonic,
            integrations_factory=Recording,
            led_factory=lambda: HeldLed(clock_ms=clock.utc),
            fake_acquisition_adapters=(dht, bme),
        )
        context_manager = app.router.lifespan_context(app)
        entering = asyncio.create_task(context_manager.__aenter__())
        try:
            await until(started.is_set)
            runtime = app.state.runtime
            entering.cancel()
            await until(lambda: runtime._fake_routing_closed)
            entering.cancel()
            await asyncio.sleep(0.10)
            assert not entering.done() and not completed.is_set()
            assert runtime.stop_event.is_set() and runtime.store.conn is not None
            assert dht.start_count == bme.start_count == 0
            assert runtime.admit_fake_attempt("dht22", 2500) is None
            _, _, _, _, _, successor = fixture(tmp_path, ledger=ledger, clock=clock)
            with pytest.raises(RuntimeError, match="active collector"):
                async with successor.router.lifespan_context(successor):
                    pytest.fail("successor acquired active startup state directory")
        finally:
            release.set()
            with pytest.raises(asyncio.CancelledError):
                await asyncio.wait_for(asyncio.shield(entering), timeout=1.5)
        assert completed.is_set() and runtime.store.conn is None
        assert runtime._fake_routing_closed and runtime.fake_supervisor.stop_report.routing_closed
        assert app.state.runtime is None and dht.start_count == bme.start_count == 0
        with sqlite3.connect(tmp_path / "measurements.sqlite3") as connection:
            assert connection.execute("SELECT COUNT(*) FROM samples").fetchone()[0] == 0

    asyncio.run(scenario())


def run_marker(path):
    with sqlite3.connect(path / "measurements.sqlite3") as connection:
        return connection.execute(
            "SELECT clean,safe_seq FROM collector_run WHERE mode='mock'"
        ).fetchone()


@pytest.mark.parametrize("cancel_count", [0, 1, 2])
def test_failed_released_actual_confirmation_preserves_interrupted_run_and_raw(
    tmp_path, cancel_count
):
    import threading

    async def scenario():
        clock, ledger, dht, bme, sink, app = fixture(tmp_path)
        cm = app.router.lifespan_context(app)
        await cm.__aenter__()
        runtime = app.state.runtime
        await until(
            lambda: dht.latest is not None and bme.latest is not None and bme.latest.terminal
        )
        held = dht.latest
        prior_marker = run_marker(tmp_path)
        original = runtime.store.confirm_local_event
        started, release = threading.Event(), threading.Event()

        def fail_confirm(event, *args, **kwargs):
            if event["sample_id"] == held.lease.sample_id:
                started.set()
                assert release.wait(5)
                raise RuntimeError("controlled actual application failure after raw staging")
            return original(event, *args, **kwargs)

        runtime.store.confirm_local_event = fail_confirm
        assert held.submit_result(held.lease, successful_sample(held.lease))
        assert held.acknowledge_release(held.lease)
        collector = next(
            task for task in asyncio.all_tasks() if task.get_name() == "smart-classroom-collector"
        )
        try:
            await until(started.is_set)
            with sqlite3.connect(tmp_path / "measurements.sqlite3") as connection:
                raw = tuple(
                    connection.execute(
                        "SELECT * FROM samples WHERE sample_id=?", (held.lease.sample_id,)
                    ).fetchone()
                )
                assert raw[0] > prior_marker[1]
                assert connection.execute(
                    "SELECT epoch,trusted,pending FROM sample_context WHERE sample_id=?",
                    (held.lease.sample_id,),
                ).fetchone() == (held.lease.epoch, 0, 1)
            for _ in range(cancel_count):
                collector.cancel()
                await asyncio.sleep(0.01)
            if cancel_count:
                assert runtime._fake_routing_closed and not collector.done()
        finally:
            release.set()
        with pytest.raises(asyncio.CancelledError if cancel_count else RuntimeError):
            await asyncio.wait_for(asyncio.shield(collector), timeout=1.5)
        assert runtime.fake_supervisor.application_failed
        assert not runtime.fake_supervisor.run_succeeded and not runtime.acquisition_clean_eligible
        assert runtime.fake_supervisor.stop_report.clean and not ledger.held_leases()
        assert context(runtime, held.lease.sample_id) == (held.lease.epoch, 0, 1)
        assert not runtime.finish_run()  # direct finalizer cannot bypass failed run
        assert not any(event["sample_id"] == held.lease.sample_id for event, _ in sink.offers)
        if cancel_count:
            await cm.__aexit__(None, None, None)
        else:
            with pytest.raises(RuntimeError, match="after raw staging"):
                await cm.__aexit__(None, None, None)
        assert runtime.store.conn is None and run_marker(tmp_path) == prior_marker
        with sqlite3.connect(tmp_path / "measurements.sqlite3") as connection:
            assert (
                connection.execute(
                    "SELECT * FROM samples WHERE sample_id=?", (held.lease.sample_id,)
                ).fetchone()
                == raw
            )
        clock.advance(2000)
        *_, successor = fixture(tmp_path, ledger=ledger, clock=clock)
        async with successor.router.lifespan_context(successor):
            replacement = successor.state.runtime
            assert replacement.store.clock_status("mock") == (held.lease.epoch + 1, True)
            assert context(replacement, held.lease.sample_id) == (held.lease.epoch, 0, 0)
            with replacement.store.lock:
                assert (
                    tuple(
                        replacement.store.conn.execute(
                            "SELECT * FROM samples WHERE sample_id=?", (held.lease.sample_id,)
                        ).fetchone()
                    )
                    == raw
                )
            assert replacement.snapshot()["ventilation"]["desired_level"] != "green"

    asyncio.run(scenario())


def test_caught_staging_failure_blocks_fake_periodic_and_final_checkpoint(tmp_path):
    from smart_classroom.storage import StorageError

    async def scenario():
        clock, ledger, dht, bme, sink, app = fixture(tmp_path)
        async with app.router.lifespan_context(app):
            runtime = app.state.runtime
            await until(
                lambda: dht.latest is not None and bme.latest is not None and bme.latest.terminal
            )
            held = dht.latest
            prior_marker = run_marker(tmp_path)
            original_confirm = runtime.store.confirm_local_event
            original_checkpoint = runtime.store.checkpoint_collector_run
            attempts = []

            def fail_confirm(event, *args, **kwargs):
                if event["sample_id"] == held.lease.sample_id:
                    raise StorageError("controlled caught staged confirmation failure")
                return original_confirm(event, *args, **kwargs)

            def checkpoint(*args, **kwargs):
                result = original_checkpoint(*args, **kwargs)
                attempts.append((kwargs, result))
                return result

            runtime.store.confirm_local_event = fail_confirm
            runtime.store.checkpoint_collector_run = checkpoint
            assert held.submit_result(held.lease, successful_sample(held.lease))
            assert held.acknowledge_release(held.lease)
            await until(lambda: held.terminal)
            assert context(runtime, held.lease.sample_id) == (held.lease.epoch, 0, 1)
            assert not any(event["sample_id"] == held.lease.sample_id for event, _ in sink.offers)
            clock.advance(2000)
            await until(
                lambda: any(
                    kw.get("require_resolved") and not kw.get("clean") and not result
                    for kw, result in attempts
                )
            )
            assert run_marker(tmp_path) == prior_marker
            assert (
                not runtime.fake_supervisor.application_failed
            )  # handled StorageError is not failed task
        assert runtime.fake_supervisor.run_succeeded and runtime.fake_supervisor.stop_report.clean
        assert any(
            kw.get("require_resolved") and kw.get("clean") and not result for kw, result in attempts
        )
        assert run_marker(tmp_path) == prior_marker
        with sqlite3.connect(tmp_path / "measurements.sqlite3") as connection:
            assert connection.execute(
                "SELECT epoch,trusted,pending FROM sample_context WHERE sample_id=?",
                (held.lease.sample_id,),
            ).fetchone() == (held.lease.epoch, 0, 1)
        clock.advance(2000)
        *_, successor = fixture(tmp_path, ledger=ledger, clock=clock)
        async with successor.router.lifespan_context(successor):
            replacement = successor.state.runtime
            assert replacement.store.clock_status("mock") == (held.lease.epoch + 1, True)
            assert context(replacement, held.lease.sample_id) == (held.lease.epoch, 0, 0)

    asyncio.run(scenario())
