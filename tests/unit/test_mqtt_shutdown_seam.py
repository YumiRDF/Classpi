"""Atomic lifecycle prior-view/revoke, fake transport and clocks only."""

from __future__ import annotations

import threading
from dataclasses import replace

import pytest
from test_mqtt_epoch_ttl import (
    CONFIG,
    UTC,
    Clock,
    FakeTransport,
    block_callback,
    event,
    expected,
    finish,
    make,
    run_blocked,
)

from smart_classroom.integrations.mqtt import MQTTPublisher, PublisherClockView, mqtt_status


def was_independently_revoked(view, *, known_epoch, producer_released):
    """The future sole producer's narrow prior-view interpretation, not runtime wiring."""
    return (
        producer_released
        and view.active
        and not view.closed
        and view.epoch == known_epoch
        and view.release_consumed
        and not view.trusted
    )


def test_normal_lifecycle_returns_exact_trusted_pre_view_and_revokes_unsent_once():
    clock, fake = Clock(), FakeTransport()
    pub = make(clock, fake)
    assert pub.offer(event(), expected_epoch=7) == 2
    pub.step()
    before_state = pub.local_clock_state()
    before_status = pub.status()
    assert before_state.trusted and before_status["last_ack_at_ms"] == UTC
    prior = pub.revoke_local_clock_for_shutdown()
    assert prior == before_state and prior.trusted
    assert not was_independently_revoked(prior, known_epoch=7, producer_released=True)
    after = pub.local_clock_state()
    assert after == PublisherClockView(True, False, 7, False, True, prior.generation + 1)
    status = pub.status()
    assert status == {
        **before_status,
        "last_error_code": "sample_expired",
        "skipped_count": before_status["skipped_count"] + 1,
    }
    assert not pub._queue
    assert pub.revoke_local_clock_for_shutdown() == after  # runtime retains first prior separately
    assert pub.local_clock_state() == after and pub.status() == status
    pub.set_local_clock_state(7, True)
    pub.set_local_clock_state(8, True)
    assert pub.offer(event(), expected_epoch=7) == 0
    assert pub.offer(event(), expected_epoch=8) == 0
    pub.step()
    assert pub.local_clock_state() == after and pub.status() == status
    assert fake.published == expected()[:1]
    pub.close()
    assert pub.local_clock_state().closed and fake.disconnect_count == 1
    assert pub.status()["last_ack_at_ms"] == UTC


def test_observed_transient_between_old_snapshot_and_shutdown_preserves_independent_origin():
    """Receiver's actual read-then-revoke race, reproduced at publisher boundary."""
    clock, fake = Clock(), FakeTransport()
    pub = make(clock, fake)
    assert pub.offer(event(), expected_epoch=7) == 2
    pub.step()
    prior_ack = pub.status()["last_ack_at_ms"]
    old_snapshot = pub.local_clock_state()
    assert old_snapshot.trusted
    # The worker independently detects a transient while the lifecycle caller
    # holds its preceding (now stale) trusted view; wall returns before caller.
    clock.advance(1001, 0)
    pub.step()
    clock.advance(-1001, 0)
    independent = pub.local_clock_state()
    assert independent.epoch == old_snapshot.epoch
    assert independent.release_consumed and not independent.trusted
    before_status = pub.status()
    prior = pub.revoke_local_clock_for_shutdown()
    assert prior == independent and prior != old_snapshot
    assert was_independently_revoked(prior, known_epoch=7, producer_released=True)
    assert pub.local_clock_state() == independent  # no second generation change
    assert pub.status() == before_status
    assert before_status["last_ack_at_ms"] == prior_ack == UTC
    assert before_status["last_error_code"] == "worker_error"
    assert before_status["skipped_count"] == 1
    pub.set_local_clock_state(8, True)
    assert pub.offer(event(clock.utc), expected_epoch=8) == 0
    pub.step()
    assert fake.published == expected()[:1]
    assert pub.local_clock_state() == independent and pub.status() == before_status
    pub.close()


@pytest.mark.parametrize("state", ["unknown", "known_unreleased", "producer_revoked"])
def test_already_untrusted_preserves_exact_pre_view_and_no_additional_generation_or_error(state):
    clock, fake = Clock(), FakeTransport()
    pub = make(clock, fake, epoch=None if state != "producer_revoked" else 7)
    if state == "known_unreleased":
        pub.set_local_clock_state(7, False)
    elif state == "producer_revoked":
        pub.set_local_clock_state(7, False)
    before = pub.local_clock_state()
    before_status = pub.status()
    assert not before.trusted
    assert pub.revoke_local_clock_for_shutdown() == before
    assert pub.local_clock_state() == before and pub.status() == before_status
    assert not was_independently_revoked(before, known_epoch=7, producer_released=False)
    pub.set_local_clock_state(7, True)
    pub.set_local_clock_state(8, False)
    pub.set_local_clock_state(8, True)
    assert pub.offer(event(), expected_epoch=7) == 0
    assert pub.offer(event(), expected_epoch=8) == 0
    assert pub.local_clock_state() == before and pub.status() == before_status
    pub.step()
    assert fake.published == []
    pub.close()


def test_atomic_shutdown_does_not_invoke_config_clock_transport_callbacks(monkeypatch):
    clock, fake = Clock(), FakeTransport()
    pub = make(clock, fake)
    assert pub.offer(event(), expected_epoch=7) == 2
    before = pub.local_clock_state()

    def forbidden(*_args, **_kwargs):
        pytest.fail("shutdown revoke must not invoke any callback")

    with monkeypatch.context() as patch:
        patch.setattr(type(pub.config), "error", forbidden)
        patch.setattr(pub, "_clock", forbidden)
        patch.setattr(pub, "_monotonic", forbidden)
        patch.setattr(pub, "_factory", forbidden)
        patch.setattr(fake, "is_connected", forbidden)
        patch.setattr(fake, "publish", forbidden)
        patch.setattr(fake, "disconnect", forbidden)
        assert pub.revoke_local_clock_for_shutdown() == before
        after = pub.local_clock_state()
        assert not after.closed and not after.trusted
        assert pub.status()["skipped_count"] == 2
        assert pub.revoke_local_clock_for_shutdown() == after
    # A subsequent worker tick after terminal local shutdown has no clock or
    # transport operation; actual close remains a separate worker action.
    with monkeypatch.context() as patch:
        patch.setattr(pub, "_clock", forbidden)
        patch.setattr(pub, "_monotonic", forbidden)
        patch.setattr(fake, "is_connected", forbidden)
        patch.setattr(fake, "publish", forbidden)
        pub.step()
    pub.close()


def test_shutdown_during_claim_retains_prior_ack_and_marks_late_ack_uncertain_once():
    clock, fake = Clock(), FakeTransport()
    pub = make(clock, fake)
    assert pub.offer(event(), expected_epoch=7) == 2
    pub.step()
    prior_ack = pub.status()["last_ack_at_ms"]
    clock.advance(5)
    assert pub.offer(event(clock.utc, temp=31.25), expected_epoch=7) == 2
    blocker, entered, release = block_callback()
    fake.before_ack = blocker
    thread, errors = run_blocked(pub.step, entered)
    try:
        old = pub.local_clock_state()
        assert pub.revoke_local_clock_for_shutdown() == old  # no wait on held ACK
        after = pub.local_clock_state()
        assert not after.closed and not after.trusted
        assert pub.status()["skipped_count"] == 2  # unsent second sample
        assert pub.status()["last_ack_at_ms"] == prior_ack
        assert pub.status()["last_attempt_at_ms"] == UTC + 5
        pub.set_local_clock_state(8, True)
        assert pub.offer(event(clock.utc, temp=22.75), expected_epoch=8) == 0
        assert pub.local_clock_state() == after
    finally:
        fake.before_ack = None
        finish(thread, errors, release)
    assert pub.status()["last_ack_at_ms"] == prior_ack == UTC
    assert pub.status()["skipped_count"] == 3  # held ACK uncertain + two unsent exactly once
    assert pub.status()["last_error_code"] == "worker_error"
    assert fake.published == expected()  # already claimed old second metric cannot be recalled
    pub.close()
    assert pub.status()["skipped_count"] == 3 and pub.local_clock_state().closed


def test_shutdown_before_actual_close_during_claim_accounts_once_when_close_wins_ack_race():
    clock, fake = Clock(), FakeTransport()
    pub = make(clock, fake)
    assert pub.offer(event(), expected_epoch=7) == 2
    blocker, entered, release = block_callback()
    fake.before_ack = blocker
    thread, errors = run_blocked(pub.step, entered)
    try:
        before = pub.revoke_local_clock_for_shutdown()
        assert before.trusted and not before.closed
        assert pub.status()["skipped_count"] == 1
        pub.close()
        assert pub.status()["skipped_count"] == 2
        assert pub.revoke_local_clock_for_shutdown().closed
    finally:
        fake.before_ack = None
        finish(thread, errors, release)
    assert pub.status()["skipped_count"] == 2
    assert pub.status()["last_ack_at_ms"] is None
    assert fake.published == expected()[:1]


def test_shutdown_while_offer_clock_callback_blocked_suppresses_unclaimed_offer():
    clock, fake = Clock(), FakeTransport()
    pub = make(clock, fake)
    blocker, entered, release = block_callback()
    clock.utc_read = blocker
    offered = []
    thread, errors = run_blocked(
        lambda: offered.append(pub.offer(event(), expected_epoch=7)), entered
    )
    try:
        before = pub.revoke_local_clock_for_shutdown()
        after = pub.local_clock_state()
        assert before.trusted and not after.trusted
        assert not release.is_set()
        pub.set_local_clock_state(8, True)
    finally:
        clock.utc_read = None
        finish(thread, errors, release)
    assert offered == [0] and pub.local_clock_state() == after
    assert pub.offer(event(), expected_epoch=8) == 0
    pub.step()
    assert fake.published == []
    pub.close()


def test_shutdown_while_worker_clock_callback_blocked_prior_origin_remains_intentional():
    clock, fake = Clock(), FakeTransport()
    pub = make(clock, fake)
    assert pub.offer(event(), expected_epoch=7) == 2
    blocker, entered, release = block_callback()
    clock.utc_read = blocker
    thread, errors = run_blocked(pub.step, entered)
    try:
        before = pub.revoke_local_clock_for_shutdown()
        after = pub.local_clock_state()
        assert before.trusted and not was_independently_revoked(
            before, known_epoch=7, producer_released=True
        )
        # Worker observation had not yet committed under the lock when shutdown
        # won; it cannot retroactively turn intentional closure into prior fault.
        clock.advance(1001, 0)
    finally:
        clock.utc_read = None
        finish(thread, errors, release)
    assert pub.local_clock_state() == after
    assert pub.status()["last_error_code"] == "sample_expired"
    assert pub.status()["skipped_count"] == 2 and fake.published == []
    pub.close()


def test_shutdown_while_connectivity_check_inflight_prevents_unclaimed_publish():
    clock, fake = Clock(), FakeTransport()
    pub = make(clock, fake)
    assert pub.offer(event(), expected_epoch=7) == 2
    blocker, entered, release = block_callback()
    fake.before_connected = blocker
    thread, errors = run_blocked(pub.step, entered)
    try:
        before = pub.revoke_local_clock_for_shutdown()
        assert before.trusted and pub.status()["last_attempt_at_ms"] is None
        assert pub.status()["skipped_count"] == 2
    finally:
        fake.before_connected = None
        finish(thread, errors, release)
    assert fake.published == []
    pub.close()


def test_shutdown_while_connect_is_inflight_does_not_retain_late_client_or_reconnect():
    clock = Clock()
    blocker, entered, release = block_callback()

    class HeldConnect(FakeTransport):
        def connect(self):
            result = super().connect()
            blocker()
            return result

    fake = HeldConnect()
    pub = MQTTPublisher(
        CONFIG,
        mode="live",
        client_factory=lambda _: fake,
        clock=clock.wall,
        monotonic=clock.monotonic,
    )
    pub.set_local_clock_state(7, False)
    thread, errors = run_blocked(pub.step, entered)
    try:
        before = pub.local_clock_state()
        assert not before.trusted and not before.release_consumed
        assert pub.revoke_local_clock_for_shutdown() == before
        pub.set_local_clock_state(7, True)
        assert pub.local_clock_state() == before
    finally:
        finish(thread, errors, release)
    assert fake.connect_count == 1 and fake.disconnect_count == 1
    assert pub._client is None and not pub.local_clock_state().closed
    pub.step()
    assert fake.connect_count == 1 and fake.published == []
    pub.close()
    assert pub.local_clock_state().closed


def test_two_concurrent_shutdown_calls_have_one_intentional_pre_view_and_one_post_view():
    clock, fake = Clock(), FakeTransport()
    pub = make(clock, fake)
    assert pub.offer(event(), expected_epoch=7) == 2
    initial = pub.local_clock_state()
    results = []
    start = threading.Barrier(3)

    def shutdown():
        start.wait()
        results.append(pub.revoke_local_clock_for_shutdown())

    threads = [threading.Thread(target=shutdown, daemon=True) for _ in range(2)]
    for t in threads:
        t.start()
    start.wait()
    for t in threads:
        t.join(2)
        assert not t.is_alive()
    final = pub.local_clock_state()
    assert results.count(initial) == 1 and results.count(final) == 1
    assert final.generation == initial.generation + 1
    assert pub.status()["skipped_count"] == 2
    assert not final.trusted and not final.closed
    pub.close()


def test_inactive_and_actual_closed_revoke_is_exact_noop():
    clock, fake = Clock(), FakeTransport()

    def forbidden(*_args):
        pytest.fail("inactive or closed publisher performed I/O")

    for config, mode in [(CONFIG, "mock"), (replace(CONFIG, enabled=False), "live")]:
        pub = make(clock, fake, config=config, mode=mode, factory=forbidden)
        before = pub.local_clock_state()
        assert pub.revoke_local_clock_for_shutdown() == before
        assert pub.local_clock_state() == before and pub.status() == mqtt_status()
        pub.close()
        closed = pub.local_clock_state()
        assert pub.revoke_local_clock_for_shutdown() == closed and pub.status() == mqtt_status()
    pub = make(clock, fake)
    pub.close()
    closed, status = pub.local_clock_state(), pub.status()
    assert pub.revoke_local_clock_for_shutdown() == closed
    assert pub.local_clock_state() == closed and pub.status() == status


def test_shutdown_while_fake_ack_failure_pending_never_reconnects_or_double_counts():
    clock, fake = Clock(), FakeTransport()
    pub = make(clock, fake)
    assert pub.offer(event(), expected_epoch=7) == 2
    blocker, entered, release = block_callback()
    fake.before_ack = blocker
    fake.ack = False
    thread, errors = run_blocked(pub.step, entered)
    try:
        prior = pub.revoke_local_clock_for_shutdown()
        assert prior.trusted and pub.status()["skipped_count"] == 1
    finally:
        fake.before_ack = None
        finish(thread, errors, release)
    assert pub.status()["last_ack_at_ms"] is None
    assert pub.status()["last_error_code"] == "ack_timeout"
    assert pub.status()["skipped_count"] == 2
    assert pub.status()["status"] == "disconnected"
    assert fake.published == expected()[:1] and fake.disconnect_count == 1
    clock.advance(60_000)
    pub.set_local_clock_state(8, True)
    assert pub.offer(event(clock.utc), expected_epoch=8) == 0
    pub.step()
    assert fake.connect_count == 1 and pub.status()["skipped_count"] == 2
    pub.close()
    assert pub.status()["skipped_count"] == 2


def test_shutdown_returns_actual_current_epoch_not_an_inferred_producer_epoch():
    clock, fake = Clock(), FakeTransport()
    pub = make(clock, fake)
    # Unsupported second authority: publisher epoch is deliberately not the
    # producer's known epoch. Exact prior view must preserve that mismatch.
    pub.set_local_clock_state(8, True)
    pub.step()  # establish a valid current-epoch clock pair
    clock.advance(1001, 0)
    pub.step()  # independently revoke actual epoch 8
    before = pub.local_clock_state()
    assert before.epoch == 8 and before.release_consumed and not before.trusted
    status = pub.status()
    prior = pub.revoke_local_clock_for_shutdown()
    assert prior == before and not was_independently_revoked(
        prior, known_epoch=7, producer_released=True
    )
    assert pub.local_clock_state() == before and pub.status() == status
    pub.set_local_clock_state(9, True)
    assert pub.local_clock_state() == before
    pub.close()
