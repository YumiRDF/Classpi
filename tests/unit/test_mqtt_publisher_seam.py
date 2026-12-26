"""Private epoch admission and immutable feedback; all transport is fabricated."""

from __future__ import annotations

import dataclasses
import threading
from dataclasses import replace

import pytest
from test_mqtt_epoch_ttl import (
    CONFIG,
    Clock,
    FakeTransport,
    block_callback,
    event,
    expected,
    finish,
    make,
    run_blocked,
)

from smart_classroom.integrations import mqtt as mqtt_module
from smart_classroom.integrations.mqtt import PublisherClockView, map_sample, mqtt_status


def test_exact_immutable_feedback_initial_release_revocation_and_new_epoch():
    clock, fake = Clock(), FakeTransport()
    pub = make(clock, fake, epoch=None)
    initial = pub.local_clock_state()
    assert initial == PublisherClockView(True, False, None, False, False, 0)
    with pytest.raises(dataclasses.FrozenInstanceError):
        initial.epoch = 7
    assert not hasattr(initial, "__dict__")
    assert pub.offer(event(), expected_epoch=7) == 0  # unknown epoch cannot confer authority
    assert pub.local_clock_state() == initial
    assert pub.status()["skipped_count"] == 2
    assert pub.status()["last_error_code"] is None
    pub.set_local_clock_state(7, False)
    unreleased = pub.local_clock_state()
    assert (unreleased.epoch, unreleased.trusted, unreleased.release_consumed) == (7, False, False)
    assert unreleased.generation > initial.generation
    assert pub.offer(event(), expected_epoch=7) == 0
    assert pub.status()["last_error_code"] == "sample_expired"
    pub.set_local_clock_state(7, True)
    released = pub.local_clock_state()
    assert (released.epoch, released.trusted, released.release_consumed) == (7, True, True)
    assert released.generation > unreleased.generation
    pub.set_local_clock_state(7, True)
    assert pub.local_clock_state() == released
    assert pub.offer(event(), expected_epoch=7) == 2
    clock.advance(1001, 0)  # worker alone observes the clock fault
    pub.step()
    revoked = pub.local_clock_state()
    assert (revoked.epoch, revoked.trusted, revoked.release_consumed) == (7, False, True)
    assert revoked.generation > released.generation
    assert fake.published == []
    pub.set_local_clock_state(7, True)
    pub.set_local_clock_state(6, False)
    assert pub.local_clock_state() == revoked
    assert released.trusted and initial.epoch is None  # old value objects immutable
    pub.set_local_clock_state(8, False)
    assert pub.local_clock_state().epoch == 8 and not pub.local_clock_state().release_consumed
    pub.set_local_clock_state(8, True)
    assert pub.local_clock_state().trusted
    assert pub.offer(event(clock.utc, temp=24.75), expected_epoch=8) == 2
    pub.step()
    pub.step()
    assert fake.published == expected(b"24.75")
    pub.close()
    closed = pub.local_clock_state()
    assert closed.active and closed.closed and closed.epoch == 8
    assert pub.offer(event(clock.utc), expected_epoch=8) == 0
    assert pub.status().keys() == mqtt_status().keys()


@pytest.mark.parametrize("authority", [None, True, 1.0, "1", -1, 2**53, 0, 2])
def test_wrong_or_missing_authority_counts_skip_but_never_reads_clock_or_mutates_trust(authority):
    clock, fake = Clock(), FakeTransport()
    pub = make(clock, fake, epoch=1)
    assert pub.offer(event(), expected_epoch=1) == 2
    pub.step()
    before_state = pub.local_clock_state()
    before_status = pub.status()
    before_published = list(fake.published)

    def forbidden(*_args, **_kwargs):
        pytest.fail("rejected authority or feedback unexpectedly did I/O/clock read")

    clock.utc_read = forbidden
    pub._monotonic = forbidden
    fake.before_connected = forbidden
    fake.before_ack = forbidden
    assert pub.offer(event(), expected_epoch=authority) == 0
    assert pub.local_clock_state() == before_state
    new_status = pub.status()
    assert new_status == {**before_status, "skipped_count": before_status["skipped_count"] + 2}
    assert fake.published == before_published
    # A default call is never an implicit current-generation credential.
    assert pub.offer(event()) == 0
    assert pub.local_clock_state() == before_state
    assert pub.status()["skipped_count"] == before_status["skipped_count"] + 4
    clock.utc_read = None
    pub._monotonic = clock.monotonic
    fake.before_connected = None
    fake.before_ack = None
    pub.step()  # the independently legitimate pending metric was not evicted
    assert fake.published == expected()
    assert pub.local_clock_state() == before_state
    pub.close()


def test_malformed_mock_and_unsupported_raw_do_not_count_as_transport_skips_even_without_epoch():
    clock, fake = Clock(), FakeTransport()
    pub = make(clock, fake)
    assert pub.offer(event(mode="mock")) == 0
    assert pub.offer({"not": "a-source-event"}) == 0
    assert pub.offer({}, expected_epoch=7) == 0
    assert pub.status()["skipped_count"] == 0
    assert pub.local_clock_state().trusted
    pub.close()


def test_old_valid_looking_raw_event_cannot_be_admitted_under_newer_publisher_epoch():
    """Independent producer study negative, now fail closed even if preflight bypassed."""
    clock, fake = Clock(), FakeTransport()
    pub = make(clock, fake)
    old = event(sample_id="old-local-token", temp=30.25)
    raw_before = map_sample(old, "ETV2628", "04")
    assert pub.offer(old, expected_epoch=7) == 2
    pub.set_local_clock_state(8, True)
    after_advance = pub.local_clock_state()
    assert pub.offer(old, expected_epoch=7) == 0  # current-looking UTC not authorization
    assert pub.offer(old) == 0
    assert pub.local_clock_state() == after_advance
    assert map_sample(old, "ETV2628", "04") == raw_before
    pub.step()
    assert fake.published == []
    fresh = event(sample_id="new-local-token", temp=24.75, rh=49.25)
    assert pub.offer(fresh, expected_epoch=8) == 2
    pub.step()
    pub.step()
    assert fake.published == expected(b"24.75", b"49.25")
    assert pub.status()["skipped_count"] == 6  # old queued + old token + absent token
    assert "expected_epoch" not in fresh and "epoch" not in fresh
    assert pub.status().keys() == mqtt_status().keys()
    pub.close()


def test_rejected_authority_cannot_latch_clock_but_independent_worker_still_revokes():
    clock, fake = Clock(), FakeTransport()
    pub = make(clock, fake)
    assert pub.offer(event(), expected_epoch=7) == 2
    before = pub.local_clock_state()
    clock.advance(-1, 1)
    assert pub.offer(event(clock.utc), expected_epoch=6) == 0
    assert pub.local_clock_state() == before  # suppressed event did not observe clock
    pub.step()
    revoked = pub.local_clock_state()
    assert revoked.epoch == before.epoch and revoked.release_consumed and not revoked.trusted
    assert revoked.generation > before.generation
    assert fake.published == []
    pub.close()


@pytest.mark.parametrize(
    "transition", ["wrong_becomes_current", "current_becomes_old", "first_release"]
)
def test_mapping_overlap_cannot_acquire_authority_after_initial_generation(monkeypatch, transition):
    clock, fake = Clock(), FakeTransport()
    pub = make(clock, fake, epoch=None if transition == "first_release" else 7)
    if transition == "first_release":
        pub.set_local_clock_state(7, False)
    token_epoch = 8 if transition == "wrong_becomes_current" else 7
    blocker, entered, release = block_callback()
    original_map = mqtt_module.map_sample

    def blocked_map(*args):
        result = original_map(*args)
        blocker()
        return result

    monkeypatch.setattr(mqtt_module, "map_sample", blocked_map)
    reads = []
    clock.utc_read = lambda: reads.append(True)
    offered = []
    thread, errors = run_blocked(
        lambda: offered.append(pub.offer(event(), expected_epoch=token_epoch)), entered
    )
    try:
        pub.set_local_clock_state(7 if transition == "first_release" else 8, True)
    finally:
        finish(thread, errors, release)
    assert offered == [0] and reads == []
    assert pub.status()["skipped_count"] == 2
    assert fake.published == []
    monkeypatch.setattr(mqtt_module, "map_sample", original_map)
    actual_epoch = 7 if transition == "first_release" else 8
    assert (
        pub.offer(event(sample_id="newly-admitted", temp=23.75), expected_epoch=actual_epoch) == 2
    )
    pub.step()
    assert fake.published == expected(b"23.75")[:1]
    pub.close()


def test_clock_observation_overlap_checks_expected_epoch_again_at_final_append():
    clock, fake = Clock(), FakeTransport()
    pub = make(clock, fake)
    blocker, entered, release = block_callback()
    clock.utc_read = blocker
    offered = []
    thread, errors = run_blocked(
        lambda: offered.append(pub.offer(event(), expected_epoch=7)), entered
    )
    try:
        previous = pub.local_clock_state()
        pub.set_local_clock_state(8, True)
        current = pub.local_clock_state()
        assert current.epoch == 8 and current.generation > previous.generation
        assert not release.is_set()
    finally:
        clock.utc_read = None
        finish(thread, errors, release)
    assert offered == [0]
    assert pub.local_clock_state() == current  # no stale observation mutates newer epoch
    assert pub.offer(event(sample_id="new-local", temp=23.75), expected_epoch=8) == 2
    pub.step()
    pub.step()
    assert fake.published == expected(b"23.75")
    pub.close()


def test_transport_only_outage_retry_and_ack_do_not_look_like_clock_revocation():
    clock, first, second = Clock(), FakeTransport(), FakeTransport()
    clients = iter([first, second])
    pub = make(clock, first, factory=lambda _: next(clients))
    view = pub.local_clock_state()
    assert pub.offer(event(), expected_epoch=7) == 2
    pub.step()
    prior_ack = pub.status()["last_ack_at_ms"]
    first.connected = False
    clock.advance(10)
    pub.step()
    assert pub.status()["status"] == "disconnected"
    assert pub.local_clock_state() == view
    assert pub.status()["last_ack_at_ms"] == prior_ack
    clock.advance(1000)
    pub.step()
    assert second.connect_count == 1 and second.published == []
    assert pub.local_clock_state() == view
    assert pub.offer(event(clock.utc, temp=24.75), expected_epoch=7) == 2
    pub.step()
    pub.step()
    assert second.published == expected(b"24.75")
    assert pub.local_clock_state() == view
    pub.close()


def test_read_only_feedback_returns_during_inflight_transport_and_old_ack_uncertainty():
    clock, fake = Clock(), FakeTransport()
    pub = make(clock, fake)
    assert pub.offer(event(), expected_epoch=7) == 2
    blocker, entered, release = block_callback()
    fake.before_ack = blocker
    thread, errors = run_blocked(pub.step, entered)
    results = []
    done = threading.Event()
    reader = threading.Thread(target=lambda: (results.append(pub.local_clock_state()), done.set()))
    try:
        reader.start()
        assert done.wait(2), "feedback waited on transport"
        assert results[0].trusted and results[0].epoch == 7
        pub.set_local_clock_state(8, False)
        assert pub.local_clock_state().epoch == 8 and not pub.local_clock_state().trusted
        assert results[0].trusted and results[0].epoch == 7
    finally:
        fake.before_ack = None
        finish(thread, errors, release)
        reader.join(2)
    assert pub.status()["last_ack_at_ms"] is None
    assert pub.status()["skipped_count"] == 2
    assert len(fake.published) == 1  # already claimed, cannot recall
    pub.close()


def test_inactive_mock_closed_feedback_is_not_a_revoked_active_epoch():
    clock, fake = Clock(), FakeTransport()

    def forbidden(*_args):
        pytest.fail("inactive publisher used external callback")

    for config, mode in [(CONFIG, "mock"), (replace(CONFIG, enabled=False), "live")]:
        pub = make(clock, fake, config=config, mode=mode, factory=forbidden)
        pub.set_local_clock_state(9, True)
        assert pub.local_clock_state() == PublisherClockView(False, False, None, False, False, 0)
        assert pub.offer(event(), expected_epoch=9) == 0
        assert pub.status() == mqtt_status()
        pub.close()
        assert pub.local_clock_state() == PublisherClockView(False, True, None, False, False, 0)


def test_feedback_does_not_revalidate_configuration_or_execute_any_callback(monkeypatch):
    clock, fake = Clock(), FakeTransport()
    pub = make(clock, fake)
    original = pub.local_clock_state()

    def forbidden(*_args, **_kwargs):
        pytest.fail("feedback must only copy fixed-lifespan and local state fields")

    with monkeypatch.context() as patch:
        patch.setattr(type(pub.config), "error", forbidden)
        patch.setattr(pub, "_clock", forbidden)
        patch.setattr(pub, "_monotonic", forbidden)
        patch.setattr(pub, "_factory", forbidden)
        assert pub.local_clock_state() == original
    pub.close()


@pytest.mark.parametrize("offset,eligible", [(1000, True), (1001, False)])
def test_publisher_consumes_shared_inclusive_clock_guard_at_exact_boundary(offset, eligible):
    clock, fake = Clock(), FakeTransport()
    pub = make(clock, fake)
    assert pub.offer(event(), expected_epoch=7) == 2
    clock.advance(offset, 0)
    pub.step()
    assert pub.local_clock_state().trusted is eligible
    assert fake.published == (expected()[:1] if eligible else [])
    pub.close()


def test_eligible_offer_with_throwing_clock_callback_revokes_without_fallback():
    clock, fake = Clock(), FakeTransport()
    pub = make(clock, fake)
    assert pub.offer(event(), expected_epoch=7) == 2
    prior = pub.local_clock_state()

    def broken_clock():
        raise RuntimeError("synthetic clock read failure")

    pub._monotonic = broken_clock
    assert pub.offer(event(), expected_epoch=7) == 0
    revoked = pub.local_clock_state()
    assert revoked.epoch == prior.epoch and revoked.release_consumed and not revoked.trusted
    assert revoked.generation > prior.generation
    assert pub.status()["skipped_count"] == 4  # old queue and affected offer
    assert pub.status()["last_ack_at_ms"] is None and fake.published == []
    pub._monotonic = clock.monotonic
    pub.set_local_clock_state(7, True)
    assert pub.local_clock_state() == revoked
    pub.set_local_clock_state(8, True)
    assert pub.offer(event(), expected_epoch=8) == 2
    pub.step()
    assert fake.published == expected()[:1]
    pub.close()
