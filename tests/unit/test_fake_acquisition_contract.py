"""HW-SUG-006 contract/fake ownership unit tests; no actual scheduler or hardware."""

from __future__ import annotations

import asyncio
from dataclasses import FrozenInstanceError, replace

import pytest
from fake_acquisition_adapters import (
    DHT_MIN_START_SPACING_MS,
    CooperativeFakeAdapter,
    FakeOwnershipLedger,
    FakePlan,
    successful_sample,
)

from smart_classroom.acquisition_contract import (
    ACQUISITION_CONTRACT_VERSION,
    AcquisitionLease,
    AcquisitionRelease,
    AcquisitionResult,
)
from smart_classroom.models import MAX_SAFE_INT, validate_sample

EPOCH = 1_798_218_000_000


def lease(
    source: str = "dht22",
    sample_id: str = "attempt-a",
    *,
    mono_ms: int = 0,
    utc_ms: int | None = None,
    epoch: int = 0,
    ready: bool = True,
    budget_ms: int = 3000,
) -> AcquisitionLease:
    return AcquisitionLease(
        source,
        sample_id,
        epoch,
        ready,
        EPOCH + mono_ms if utc_ms is None else utc_ms,
        mono_ms,
        mono_ms + budget_ms,
    )


def immediate_plan() -> FakePlan:
    return FakePlan(successful_sample, True)


@pytest.mark.parametrize(
    "updates",
    [
        {"source_id": "unknown"},
        {"source_id": False},
        {"sample_id": ""},
        {"sample_id": "x" * 129},
        {"sample_id": 9},
        {"epoch": -1},
        {"epoch": False},
        {"epoch": 0.0},
        {"epoch": MAX_SAFE_INT + 1},
        {"ready": 1},
        {"started_utc_ms": -1},
        {"started_utc_ms": True},
        {"started_utc_ms": 1.0},
        {"started_mono_ms": -1},
        {"started_mono_ms": False},
        {"started_mono_ms": 0.0},
        {"started_mono_ms": MAX_SAFE_INT + 1},
        {"deadline_mono_ms": 0},
        {"deadline_mono_ms": -1},
        {"deadline_mono_ms": False},
        {"deadline_mono_ms": 3000.0},
        {"deadline_mono_ms": MAX_SAFE_INT + 1},
    ],
)
def test_lease_rejects_malformed_identity_clock_and_deadline(updates):
    with pytest.raises(ValueError):
        replace(lease(), **updates)


def test_lease_result_release_wrappers_frozen_and_lease_retains_original_context():
    original = lease(epoch=5, ready=False, mono_ms=2500, utc_ms=EPOCH + 9999)
    response = AcquisitionResult(original, {"raw": "untrusted sample shape"})
    release = AcquisitionRelease(original)
    assert ACQUISITION_CONTRACT_VERSION == "0.1.0"
    assert response.lease is release.lease is original
    assert original.epoch == 5 and not original.ready
    assert original.started_utc_ms == EPOCH + 9999
    assert original.started_mono_ms == 2500 and original.deadline_mono_ms == 5500
    for item, field, value in (
        (original, "epoch", 6),
        (response, "lease", lease()),
        (release, "lease", lease()),
    ):
        with pytest.raises(FrozenInstanceError):
            setattr(item, field, value)


def test_result_is_not_release_and_submit_copies_original_capture():
    async def exercise():
        ledger = FakeOwnershipLedger()
        dht = CooperativeFakeAdapter("dht22", ledger=ledger)
        current = lease()
        handle = dht.start(current)
        assert handle is not None and ledger.held_leases() == (current,)
        raw = successful_sample(current, humidity_pct=51.0)
        assert handle.submit_result(current, raw)
        raw["measurements"][1]["value"] = 99.0
        reply = handle.result.result()
        assert reply.lease == current and reply.sample["measurements"][1]["value"] == 51.0
        assert reply.sample["captured_at_ms"] == current.started_utc_ms
        assert not handle.released.done() and not handle.explicitly_released
        assert not handle.submit_result(current, raw)
        handle.request_cancel()
        handle.mark_terminal()
        assert handle.cancel_requests == 1 and handle.terminal
        assert not handle.released.done() and ledger.held_leases() == (current,)
        assert dht.start(lease(sample_id="blocked-b", mono_ms=2000)) is None
        assert not handle.acknowledge_release(replace(current, epoch=1))
        assert handle.acknowledge_release(current)
        assert handle.released.result() == AcquisitionRelease(current)
        assert ledger.held_leases() == () and ledger.retired == [current]
        assert dht.start(lease(sample_id="new-b", mono_ms=2000)) is not None
        assert not handle.acknowledge_release(current)  # stale owner signal
        assert not handle.submit_result(current, successful_sample(current))

    asyncio.run(exercise())


def test_release_first_blocks_successor_until_logical_terminal():
    async def exercise():
        ledger = FakeOwnershipLedger()
        dht = CooperativeFakeAdapter("dht22", ledger=ledger, plans=[FakePlan(None, True)])
        current = lease()
        handle = dht.start(current)
        assert handle is not None and handle.explicitly_released
        assert handle.released.result() == AcquisitionRelease(current)
        assert not handle.result.done() and not handle.terminal
        later = CooperativeFakeAdapter("dht22", ledger=ledger)
        assert later.start(lease(sample_id="new-b", mono_ms=3000)) is None
        assert handle.submit_result(current, successful_sample(current))
        assert handle.result.done() and ledger.held_leases() == (current,)
        handle.mark_terminal()
        handle.mark_terminal()  # idempotent terminal disposition
        assert ledger.retired == [current]
        assert later.start(lease(sample_id="new-b", mono_ms=3000)) is not None

    asyncio.run(exercise())


def test_timeout_or_abandonment_plus_cancel_does_not_return_underlying_owner():
    async def exercise():
        ledger = FakeOwnershipLedger()
        first = CooperativeFakeAdapter("dht22", ledger=ledger)
        old = lease(epoch=7)
        handle = first.start(old)
        assert handle is not None
        # Receiver has timed out/closed the logical route but fake owner remains held.
        handle.request_cancel()
        handle.mark_terminal()
        assert not handle.result.done() and not handle.released.done()
        assert not handle.submit_result(old, successful_sample(old, humidity_pct=99.0))
        restarted = CooperativeFakeAdapter("dht22", ledger=ledger)
        new = lease(sample_id="restart-b", epoch=8, mono_ms=3500)
        assert restarted.start(new) is None and restarted.start_count == 0
        assert not handle.acknowledge_release(new)
        assert handle.acknowledge_release(old)
        assert ledger.held_leases() == ()
        new_handle = restarted.start(new)
        assert new_handle is not None and new_handle.lease.epoch == 8
        assert not handle.submit_result(old, successful_sample(old))
        assert not handle.acknowledge_release(old) and ledger.held_leases() == (new,)
        assert ledger.starts == [old, new]

    asyncio.run(exercise())


def test_dht_start_spacing_persists_across_shared_fake_restart():
    async def exercise():
        ledger = FakeOwnershipLedger()
        first = CooperativeFakeAdapter("dht22", ledger=ledger, default_plan=immediate_plan())
        first_lease = lease(mono_ms=1000)
        handle = first.start(first_lease)
        assert handle is not None and handle.result.done() and handle.released.done()
        handle.mark_terminal()
        second = CooperativeFakeAdapter("dht22", ledger=ledger, default_plan=immediate_plan())
        assert DHT_MIN_START_SPACING_MS == 2000
        for early in (999, 1000, 1001, 2999):
            assert second.start(lease(sample_id=f"early-{early}", mono_ms=early)) is None
        assert second.start_count == 0
        next_lease = lease(sample_id="next-dht", mono_ms=3000)
        later = second.start(next_lease)
        assert later is not None and ledger.starts == [first_lease, next_lease]
        assert later.lease.started_mono_ms - first_lease.started_mono_ms == 2000
        later.mark_terminal()
        assert ledger.held_leases() == ()

    asyncio.run(exercise())


def test_wrong_source_duplicate_id_and_monotonic_regression_do_not_start():
    async def exercise():
        ledger = FakeOwnershipLedger()
        dht = CooperativeFakeAdapter("dht22", ledger=ledger, default_plan=immediate_plan())
        bme = CooperativeFakeAdapter("bme280", ledger=ledger, default_plan=immediate_plan())
        d_id = lease(mono_ms=1000)
        assert bme.start(d_id) is None
        d = dht.start(d_id)
        assert d is not None
        d.mark_terminal()
        # Same sample ID globally rejected, even a different source/new epoch.
        assert bme.start(lease("bme280", d_id.sample_id, mono_ms=1000, epoch=8)) is None
        b_id = lease("bme280", "b-first", mono_ms=1000)
        b = bme.start(b_id)
        assert b is not None
        b.mark_terminal()
        assert bme.start(lease("bme280", "b-regression", mono_ms=999)) is None
        assert ledger.starts == [d_id, b_id]
        assert bme.start_count == 1 and dht.start_count == 1

    asyncio.run(exercise())


def test_independent_bme_cooperative_starts_continue_with_held_dht_no_hidden_tasks():
    async def exercise():
        ledger = FakeOwnershipLedger()
        dht = CooperativeFakeAdapter("dht22", ledger=ledger)
        bme = CooperativeFakeAdapter("bme280", ledger=ledger, default_plan=immediate_plan())
        before_tasks = asyncio.all_tasks()
        d_id = lease()
        d = dht.start(d_id)
        assert d is not None
        b_leases = []
        for now in (0, 1000, 2000, 3000, 4000, 5000):
            current = lease("bme280", f"b-{now}", mono_ms=now, budget_ms=500)
            b = bme.start(current)
            assert b is not None and b.result.done() and b.released.done()
            sample = b.result.result().sample
            validate_sample(sample)
            assert sample["captured_at_ms"] == EPOCH + now
            assert sample["sensor_id"] == "bme280"
            assert ledger.held_leases() == (current, d_id)  # sorted by source
            b.mark_terminal()
            b_leases.append(current)
            assert ledger.held_leases() == (d_id,)
        assert asyncio.all_tasks() == before_tasks
        assert not d.result.done() and not d.released.done()
        assert ledger.retired == b_leases and len(ledger.starts) == 7
        assert dht.start_count == 1 and bme.start_count == 6

    asyncio.run(exercise())


def test_future_cancellation_or_done_state_is_not_explicit_release():
    async def exercise():
        ledger = FakeOwnershipLedger()
        dht = CooperativeFakeAdapter("dht22", ledger=ledger)
        current = lease()
        handle = dht.start(current)
        assert handle is not None
        # Deliberately adversarial waiter cancellation. Actual receiver must never do this.
        handle.result.cancel()
        handle.released.cancel()
        handle.request_cancel()
        handle.mark_terminal()
        assert handle.result.done() and handle.released.done()
        assert not handle.explicitly_released and ledger.held_leases() == (current,)
        assert not handle.acknowledge_release(current)
        assert dht.start(lease(sample_id="blocked-after-cancel", mono_ms=6000)) is None

    asyncio.run(exercise())


def test_mismatched_metadata_signal_and_adversarial_release_future_never_retires():
    async def exercise():
        ledger = FakeOwnershipLedger()
        dht = CooperativeFakeAdapter("dht22", ledger=ledger)
        current = lease()
        handle = dht.start(current)
        assert handle is not None
        altered = replace(current, started_utc_ms=current.started_utc_ms + 1)
        assert not handle.submit_result(altered, successful_sample(current))
        assert not handle.acknowledge_release(altered)
        # The exposed protocol futures allow adversarial receiver tests to inject
        # a false acknowledgement, but the explicit fake ledger does not trust it.
        handle.released.set_result(AcquisitionRelease(altered))
        handle.mark_terminal()
        assert handle.released.done() and not handle.explicitly_released
        assert ledger.held_leases() == (current,)
        assert not handle.acknowledge_release(current)
        assert dht.start(lease(sample_id="no-successor", mono_ms=6000)) is None

    asyncio.run(exercise())


def test_fake_exception_requires_separate_release_and_does_not_get_normalized_here():
    def failure(_):
        raise RuntimeError("synthetic fixture error")

    async def exercise():
        ledger = FakeOwnershipLedger()
        dht = CooperativeFakeAdapter("dht22", ledger=ledger, plans=[FakePlan(failure, False)])
        current = lease()
        handle = dht.start(current)
        assert handle is not None
        with pytest.raises(RuntimeError, match="synthetic fixture error"):
            handle.result.result()
        assert not handle.released.done()
        handle.mark_terminal()
        assert ledger.held_leases() == (current,)
        assert handle.acknowledge_release(current)
        assert ledger.held_leases() == ()

    asyncio.run(exercise())


def test_malformed_sample_and_raw_capture_timestamp_remain_receiver_responsibility():
    async def exercise():
        dht = CooperativeFakeAdapter("dht22")
        current = lease(epoch=1, ready=False)
        handle = dht.start(current)
        assert handle is not None
        bogus = {"sensor_id": "bme280", "captured_at_ms": EPOCH + 999_999, "not_sample": True}
        assert handle.submit_result(current, bogus)
        reply = handle.result.result()
        assert reply.lease is current and reply.sample == bogus
        assert reply.lease.epoch == 1 and not reply.lease.ready
        assert not handle.released.done()
        handle.mark_terminal()
        assert handle.acknowledge_release(current)

    asyncio.run(exercise())


def test_rejected_admission_does_not_consume_next_scripted_plan():
    async def exercise():
        dht = CooperativeFakeAdapter("dht22", plans=[FakePlan(), immediate_plan()])
        first = lease()
        held = dht.start(first)
        assert held is not None and not held.result.done()
        assert dht.start(lease(sample_id="rejected", mono_ms=2000)) is None
        held.mark_terminal()
        assert held.acknowledge_release(first)
        assert dht.start(lease(sample_id="too-soon", mono_ms=1999)) is None
        current = lease(sample_id="second", mono_ms=2000)
        second = dht.start(current)
        assert second is not None and second.result.done() and second.released.done()
        assert dht.start_count == 2 and second.result.result().lease == current
        second.mark_terminal()
        assert dht.ledger.retired == [first, current]

    asyncio.run(exercise())


def test_uncopyable_scripted_result_keeps_admitted_handle_and_requires_release():
    class Uncopyable:
        def __deepcopy__(self, _):
            raise ValueError("synthetic uncopyable payload")

    async def exercise():
        ledger = FakeOwnershipLedger()
        dht = CooperativeFakeAdapter(
            "dht22", ledger=ledger, plans=[FakePlan(lambda _: {"value": Uncopyable()})]
        )
        current = lease()
        handle = dht.start(current)
        assert handle is not None and dht.latest is handle and dht.start_count == 1
        with pytest.raises(ValueError, match="synthetic uncopyable payload"):
            handle.result.result()
        assert ledger.held_leases() == (current,) and not handle.released.done()
        handle.mark_terminal()
        assert ledger.held_leases() == (current,)
        assert handle.acknowledge_release(current) and ledger.held_leases() == ()

    asyncio.run(exercise())
