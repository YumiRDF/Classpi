"""Isolated MQTT clock-generation and queue-age checks: no sockets or provider I/O."""

from __future__ import annotations

import threading
from dataclasses import replace

import pytest

from smart_classroom.integrations.mqtt import MQTTConfig, MQTTPublisher, map_sample, mqtt_status

UTC = 1_800_000_000_000
MONO = 10_000
LIMIT = 60_000
CONFIG = MQTTConfig(
    enabled=True,
    school_config_confirmed=True,
    host="fixture.invalid",
    port=12345,
    group_id="04",
    max_sample_age_s=LIMIT // 1000,
)


class Clock:
    def __init__(self):
        self.utc = UTC
        self.mono = MONO
        self.utc_read = None

    def wall(self):
        if self.utc_read is not None:
            self.utc_read()
        return self.utc

    def monotonic(self):
        return self.mono

    def advance(self, utc_ms, mono_ms=None):
        self.utc += utc_ms
        self.mono += utc_ms if mono_ms is None else mono_ms


class FakeTransport:
    def __init__(self):
        self.connected = False
        self.connect_count = 0
        self.disconnect_count = 0
        self.published = []
        self.before_connected = None
        self.before_ack = None
        self.ack = True

    def connect(self):
        self.connect_count += 1
        self.connected = True
        return True

    def is_connected(self):
        if self.before_connected is not None:
            self.before_connected()
        return self.connected

    def publish(self, topic, payload, *, qos, retain, timeout_s):
        self.published.append((topic, payload, qos, retain))
        if self.before_ack is not None:
            self.before_ack()
        return self.ack

    def disconnect(self):
        self.connected = False
        self.disconnect_count += 1


def event(captured_at_ms=UTC, *, sample_id="raw-a", mode="live", temp=21.5, rh=48.2):
    return {
        "event_type": "sensor.sample.v1",
        "sample_id": sample_id,
        "mode": mode,
        "sample": {
            "sensor_id": "dht22",
            "captured_at_ms": captured_at_ms,
            "status": "ok",
            "measurements": [
                {"metric": "temperature_c", "value": temp, "unit": "°C", "quality": "valid"},
                {"metric": "humidity_pct", "value": rh, "unit": "%", "quality": "valid"},
            ],
            "error_code": None,
        },
    }


def make(clock, fake, *, epoch=7, config=CONFIG, mode="live", factory=None):
    pub = MQTTPublisher(
        config,
        mode=mode,
        client_factory=factory or (lambda _: fake),
        clock=clock.wall,
        monotonic=clock.monotonic,
        jitter_s=lambda _: 0,
    )
    if epoch is not None:
        pub.set_local_clock_state(epoch, False)
        pub.set_local_clock_state(epoch, True)
    pub.step()
    return pub


def expected(temp=b"21.5", rh=b"48.2"):
    return [
        ("ETV2628/04/dht22/temperatur", temp, 1, False),
        ("ETV2628/04/dht22/luftfeuchte", rh, 1, False),
    ]


def block_callback():
    entered, release = threading.Event(), threading.Event()

    def block():
        entered.set()
        assert release.wait(5), "isolated fake never released"

    return block, entered, release


def run_blocked(func, entered):
    errors = []

    def wrapped():
        try:
            func()
        except BaseException as exc:
            errors.append(exc)

    thread = threading.Thread(target=wrapped, daemon=True)
    thread.start()
    assert entered.wait(2), "did not enter fake callback"
    return thread, errors


def finish(thread, errors, release):
    release.set()
    thread.join(3)
    assert not thread.is_alive()
    assert errors == []


def test_initial_untrusted_only_explicit_release_allows_raw_offer():
    clock, fake = Clock(), FakeTransport()
    pub = make(clock, fake, epoch=None)
    assert pub.status()["status"] == "connected"  # transport != delivery permission
    assert pub.offer(event(), expected_epoch=7) == 0
    pub.step()
    pub.set_local_clock_state(7, False)
    assert pub.offer(event(), expected_epoch=7) == 0
    assert fake.published == []
    assert pub.status()["skipped_count"] == 4
    assert pub.status()["last_ack_at_ms"] is None
    assert pub.status().keys() == mqtt_status().keys()
    pub.set_local_clock_state(7, True)
    sample = event()
    original = map_sample(sample, "ETV2628", "04")
    assert pub.offer(sample, expected_epoch=7) == 2
    # Public event and raw mapping are identical: no epoch or retimestamping.
    assert map_sample(sample, "ETV2628", "04") == original
    assert [(m.sample_id, m.captured_at_ms) for m in original] == [("raw-a", UTC)] * 2
    pub.step()
    pub.step()
    assert fake.published == expected()
    assert pub.status()["last_ack_at_ms"] == UTC
    assert pub.status()["last_error_code"] is None
    pub.close()


def test_elapsed_remaining_age_bounded_at_exact_limit_not_reset_by_enqueue():
    clock, fake = Clock(), FakeTransport()
    pub = make(clock, fake)
    assert pub.offer(event(UTC - 59_000), expected_epoch=7) == 2  # only 1000 ms remaining
    clock.advance(999, 1000)  # small drift is below discontinuity tolerance
    pub.step()  # exact monotonic remaining-age boundary: eligible
    assert fake.published == expected()[:1]
    clock.advance(0, 1)  # UTC still says 59,999 ms, monotonic says 60,001
    pub.step()
    assert fake.published == expected()[:1]
    assert pub.status()["skipped_count"] == 1
    assert pub.status()["last_error_code"] == "sample_expired"
    pub.close()


def test_utc_age_bound_still_applies_when_monotonic_remaining_age_is_valid():
    clock, fake = Clock(), FakeTransport()
    pub = make(clock, fake)
    assert pub.offer(event(UTC - 59_000), expected_epoch=7) == 2
    clock.advance(1001, 1000)
    pub.step()
    pub.step()
    assert fake.published == []
    assert pub.status()["skipped_count"] == 2
    assert pub.status()["last_error_code"] == "sample_expired"
    pub.close()


def test_original_wall_1000_mono_120000_reproducer_and_new_epoch_recovery():
    clock, fake = Clock(), FakeTransport()
    pub = make(clock, fake)
    assert pub.offer(event(), expected_epoch=7) == 2
    clock.advance(1000, 120_000)
    pub.step()
    assert fake.published == []
    assert pub.status()["last_attempt_at_ms"] is None
    assert pub.status()["skipped_count"] == 2
    assert pub.status()["last_error_code"] == "worker_error"
    # A duplicate old release is not a new local-clock observation/epoch.
    pub.set_local_clock_state(7, True)
    assert pub.offer(event(clock.utc, sample_id="old-trust"), expected_epoch=7) == 0
    assert pub.status()["skipped_count"] == 4
    pub.set_local_clock_state(8, False)
    pub.set_local_clock_state(7, True)
    assert pub.offer(event(clock.utc, sample_id="untrusted-8"), expected_epoch=8) == 0
    pub.set_local_clock_state(8, True)
    assert (
        pub.offer(event(clock.utc, sample_id="fresh-8", temp=31.25, rh=57.75), expected_epoch=8)
        == 2
    )
    pub.step()
    pub.step()
    assert fake.published == expected(b"31.25", b"57.75")
    assert pub.status()["last_ack_at_ms"] == clock.utc
    pub.close()


@pytest.mark.parametrize(
    "fault", ["wall_back", "mono_back", "wall_forward", "invalid_utc", "invalid_mono"]
)
def test_local_invalid_or_discontinuous_clock_fails_closed_even_before_backend_ticks(fault):
    clock, fake = Clock(), FakeTransport()
    pub = make(clock, fake)
    assert pub.offer(event(), expected_epoch=7) == 2
    if fault == "wall_back":
        clock.advance(-1, 1)
    elif fault == "mono_back":
        clock.advance(1, -1)
    elif fault == "wall_forward":
        clock.advance(1002, 1)
    elif fault == "invalid_utc":
        clock.utc = False
    else:
        clock.mono = -1
    pub.step()
    assert fake.published == []
    assert pub.status()["skipped_count"] == 2
    clock.utc = UTC + 2000
    clock.mono = MONO + 2000
    pub.set_local_clock_state(7, True)
    assert pub.offer(event(clock.utc), expected_epoch=7) == 0  # same epoch cannot rejuvenate
    pub.set_local_clock_state(8, True)
    assert pub.offer(event(clock.utc), expected_epoch=8) == 2
    pub.step()
    assert fake.published == expected()[:1]
    pub.close()


def test_new_epoch_drops_pending_once_does_not_clear_prior_certain_ack():
    clock, fake = Clock(), FakeTransport()
    pub = make(clock, fake)
    assert pub.offer(event(), expected_epoch=7) == 2
    pub.step()
    ack = pub.status()["last_ack_at_ms"]
    assert ack == UTC
    pub.set_local_clock_state(8, False)
    assert pub.status()["skipped_count"] == 1
    pub.set_local_clock_state(8, False)
    pub.set_local_clock_state(7, True)
    assert pub.status()["skipped_count"] == 1
    assert pub.status()["last_ack_at_ms"] == ack
    assert pub.offer(event(), expected_epoch=8) == 0
    pub.step()
    assert fake.published == expected()[:1]
    pub.set_local_clock_state(8, True)
    pub.set_local_clock_state(8, True)
    clock.advance(55)
    assert pub.offer(event(clock.utc, temp=23.5, rh=50.5), expected_epoch=8) == 2
    pub.step()
    pub.step()
    assert fake.published == expected()[:1] + expected(b"23.5", b"50.5")
    assert pub.status()["last_ack_at_ms"] == UTC + 55
    pub.close()


def test_same_epoch_revocation_cannot_be_reopened_by_duplicate_release():
    clock, fake = Clock(), FakeTransport()
    pub = make(clock, fake)
    assert pub.offer(event(), expected_epoch=7) == 2
    pub.set_local_clock_state(7, False)
    pub.set_local_clock_state(7, True)
    assert pub.offer(event(), expected_epoch=7) == 0
    pub.step()
    assert fake.published == []
    assert pub.status()["skipped_count"] == 4
    pub.set_local_clock_state(8, False)
    pub.set_local_clock_state(8, True)
    assert pub.offer(event(), expected_epoch=8) == 2
    pub.step()
    assert fake.published == expected()[:1]
    pub.close()


@pytest.mark.parametrize("epoch,trusted", [(True, True), (7, 1), (-1, True), (2**53, True)])
def test_malformed_signal_fails_closed_without_new_public_status_field(epoch, trusted):
    clock, fake = Clock(), FakeTransport()
    pub = make(clock, fake)
    assert pub.offer(event(), expected_epoch=7) == 2
    pub.set_local_clock_state(epoch, trusted)
    pub.set_local_clock_state(7, True)
    assert pub.offer(event(), expected_epoch=7) == 0
    pub.step()
    assert fake.published == []
    assert pub.status()["skipped_count"] == 4
    assert pub.status()["last_error_code"] == "worker_error"
    assert pub.status().keys() == mqtt_status().keys()
    pub.close()


def test_future_or_expired_event_rejected_without_poisoning_valid_epoch():
    clock, fake = Clock(), FakeTransport()
    pub = make(clock, fake)
    assert pub.offer(event(UTC + 1), expected_epoch=7) == 0
    assert pub.offer(event(UTC - LIMIT - 1), expected_epoch=7) == 0
    assert pub.offer(event(), expected_epoch=7) == 2
    pub.step()
    pub.step()
    assert fake.published == expected()
    pub.close()


def test_offer_straddling_signal_is_rejected_without_blocking_signal_or_poisoning_new_epoch():
    clock, fake = Clock(), FakeTransport()
    pub = make(clock, fake)
    blocker, entered, release = block_callback()
    clock.utc_read = blocker
    offered = []
    thread, errors = run_blocked(
        lambda: offered.append(pub.offer(event(), expected_epoch=7)), entered
    )
    try:
        # These return while the clock callback remains blocked; no transport/clock lock.
        pub.set_local_clock_state(8, False)
        pub.set_local_clock_state(8, True)
        assert not release.is_set()
    finally:
        clock.utc_read = None
        finish(thread, errors, release)
    assert offered == [0]
    assert pub.offer(event(sample_id="fresh-8", temp=22.5), expected_epoch=8) == 2
    pub.step()
    assert fake.published == expected(b"22.5")[:1]
    pub.close()


def test_obsolete_observation_due_to_concurrency_does_not_poison_current_generation():
    clock, fake = Clock(), FakeTransport()
    pub = make(clock, fake)
    blocker, entered, release = block_callback()
    clock.utc_read = blocker
    offered = []
    thread, errors = run_blocked(
        lambda: offered.append(pub.offer(event(), expected_epoch=7)), entered
    )
    try:
        clock.utc_read = None
        clock.advance(10)
        assert pub.offer(event(clock.utc, temp=22.5), expected_epoch=7) == 2
    finally:
        finish(thread, errors, release)
    assert offered == [0]
    pub.step()
    pub.step()
    assert fake.published == expected(b"22.5")
    pub.close()


def test_alarm_during_transport_connectivity_check_prevents_unclaimed_publish():
    clock, fake = Clock(), FakeTransport()
    pub = make(clock, fake)
    assert pub.offer(event(), expected_epoch=7) == 2
    blocker, entered, release = block_callback()
    fake.before_connected = blocker
    thread, errors = run_blocked(pub.step, entered)
    try:
        pub.set_local_clock_state(8, False)
        assert pub.status()["skipped_count"] == 2
        assert pub.status()["last_attempt_at_ms"] is None
    finally:
        fake.before_connected = None
        finish(thread, errors, release)
    assert fake.published == []
    pub.close()


def test_clock_age_rechecked_after_potentially_slow_connection_check():
    clock, fake = Clock(), FakeTransport()
    pub = make(clock, fake)
    assert pub.offer(event(UTC - 59000), expected_epoch=7) == 2
    blocker, entered, release = block_callback()
    fake.before_connected = blocker
    thread, errors = run_blocked(pub.step, entered)
    try:
        clock.advance(999, 1001)  # no clock alarm, but remaining age expired
    finally:
        fake.before_connected = None
        finish(thread, errors, release)
    assert fake.published == []
    assert pub.status()["skipped_count"] == 1
    pub.step()
    assert pub.status()["skipped_count"] == 2
    pub.close()


def test_inflight_ack_crossing_alarm_and_recovery_is_uncertain_not_recalled():
    clock, fake = Clock(), FakeTransport()
    pub = make(clock, fake)
    assert pub.offer(event(), expected_epoch=7) == 2
    pub.step()
    assert pub.status()["last_ack_at_ms"] == UTC
    clock.advance(5)
    # Queue first sample's second metric + two more old-generation metrics.
    assert pub.offer(event(clock.utc, sample_id="old-b", temp=30.5), expected_epoch=7) == 2
    blocker, entered, release = block_callback()
    fake.before_ack = blocker
    thread, errors = run_blocked(pub.step, entered)
    try:
        assert fake.published == expected()  # the claimed old send reached fake transport
        pub.set_local_clock_state(8, False)
        assert pub.status()["skipped_count"] == 2  # only unsent old-b at this point
        pub.set_local_clock_state(8, True)
        clock.advance(5)
        assert (
            pub.offer(event(clock.utc, sample_id="fresh-8", temp=22.75, rh=49.25), expected_epoch=8)
            == 2
        )
        assert pub.status()["last_ack_at_ms"] == UTC
    finally:
        fake.before_ack = None
        finish(thread, errors, release)
    assert pub.status()["last_ack_at_ms"] == UTC  # prior certified ACK retained
    assert pub.status()["last_attempt_at_ms"] == UTC + 5
    assert pub.status()["skipped_count"] == 3  # old ACK occurrence uncertain, not no delivery
    assert pub.status()["last_error_code"] == "worker_error"
    pub.step()
    pub.step()
    assert fake.published == expected() + expected(b"22.75", b"49.25")
    assert pub.status()["last_ack_at_ms"] == UTC + 10
    pub.close()


def test_inflight_local_rollback_without_explicit_alarm_invalidates_pending_and_ack():
    clock, fake = Clock(), FakeTransport()
    pub = make(clock, fake)
    assert pub.offer(event(), expected_epoch=7) == 2
    blocker, entered, release = block_callback()
    fake.before_ack = blocker
    thread, errors = run_blocked(pub.step, entered)
    try:
        clock.advance(-1, 1)
    finally:
        fake.before_ack = None
        finish(thread, errors, release)
    assert fake.published == expected()[:1]  # transport happened, not recalled
    assert pub.status()["last_ack_at_ms"] is None
    assert pub.status()["skipped_count"] == 2  # one unsent + one uncertain ACK
    assert pub.status()["last_error_code"] == "worker_error"
    pub.set_local_clock_state(7, True)
    assert pub.offer(event(clock.utc), expected_epoch=7) == 0
    pub.close()


def test_ack_after_ttl_is_certified_when_send_was_fresh_and_completion_clock_is_valid():
    clock, fake = Clock(), FakeTransport()
    pub = make(clock, fake)
    assert pub.offer(event(UTC - LIMIT), expected_epoch=7) == 2  # exact allowed age at send
    blocker, entered, release = block_callback()
    fake.before_ack = blocker
    thread, errors = run_blocked(pub.step, entered)
    try:
        clock.advance(2000)
    finally:
        fake.before_ack = None
        finish(thread, errors, release)
    assert pub.status()["last_attempt_at_ms"] == UTC
    assert pub.status()["last_ack_at_ms"] == UTC + 2000
    pub.step()  # the other queued metric is now over TTL, no send
    assert fake.published == expected()[:1]
    assert pub.status()["skipped_count"] == 1
    pub.close()


def test_disconnect_and_retry_cannot_replay_old_epoch_or_rejuvenate_old_queue():
    clock, first, second = Clock(), FakeTransport(), FakeTransport()
    clients = iter([first, second])
    pub = make(clock, first, factory=lambda _: next(clients))
    assert pub.offer(event(), expected_epoch=7) == 2
    pub.step()
    first.connected = False
    clock.advance(2)
    pub.set_local_clock_state(8, False)
    pub.step()
    assert pub.status()["skipped_count"] == 1  # no double counting on disconnect
    assert first.disconnect_count == 1
    assert pub.status()["last_ack_at_ms"] == UTC
    clock.advance(1000)
    pub.step()
    assert pub.status()["status"] == "connected"
    assert second.published == []
    assert pub.offer(event(clock.utc), expected_epoch=8) == 0  # new connection is not clock release
    pub.set_local_clock_state(8, True)
    assert pub.offer(event(clock.utc, temp=24.75), expected_epoch=8) == 2
    pub.step()
    pub.step()
    assert first.published == expected()[:1]
    assert second.published == expected(b"24.75")
    pub.close()


def test_mock_and_disabled_never_call_transport_even_if_clock_state_released():
    clock, fake = Clock(), FakeTransport()

    def forbidden(_):
        pytest.fail("mock/disabled factory invoked")

    for config, mode in [(CONFIG, "mock"), (replace(CONFIG, enabled=False), "live")]:
        pub = make(clock, fake, config=config, mode=mode, factory=forbidden)
        pub.set_local_clock_state(999, True)
        assert pub.offer(event(), expected_epoch=999) == 0
        assert pub.offer(event(mode="mock"), expected_epoch=999) == 0
        pub.step()
        assert pub.status() == mqtt_status()
        pub.close()


def test_explicit_utc_still_uses_injected_independent_monotonic_if_not_overridden():
    clock, fake = Clock(), FakeTransport()
    pub = make(clock, fake)
    assert pub.offer(event(UTC - 59_000), now_ms=UTC, expected_epoch=7) == 2
    clock.advance(999, 1001)
    pub.step(now_ms=clock.utc)
    assert fake.published == []
    assert pub.status()["last_error_code"] == "sample_expired"
    pub.close()


def test_close_during_claim_accounts_once_and_late_ack_cannot_certify():
    clock, fake = Clock(), FakeTransport()
    pub = make(clock, fake)
    assert pub.offer(event(), expected_epoch=7) == 2
    blocker, entered, release = block_callback()
    fake.before_ack = blocker
    thread, errors = run_blocked(pub.step, entered)
    try:
        pub.close()
        assert pub.status()["status"] == "disconnected"
        assert pub.status()["skipped_count"] == 2
        assert pub.status()["last_ack_at_ms"] is None
        assert pub.status()["last_error_code"] == "worker_error"
    finally:
        fake.before_ack = None
        finish(thread, errors, release)
    assert pub.status()["skipped_count"] == 2
    assert pub.status()["last_ack_at_ms"] is None
    assert fake.published == expected()[:1]


def test_idle_connection_check_observes_clock_fault_even_before_next_offer():
    clock, fake = Clock(), FakeTransport()
    pub = make(clock, fake)
    blocker, entered, release = block_callback()
    fake.before_connected = blocker
    thread, errors = run_blocked(pub.step, entered)
    try:
        clock.advance(-1, 1)
    finally:
        fake.before_connected = None
        finish(thread, errors, release)
    assert pub.status()["last_error_code"] == "worker_error"
    clock.utc = UTC + 1
    pub.set_local_clock_state(7, True)
    assert pub.offer(event(clock.utc), expected_epoch=7) == 0
    assert fake.published == []
    pub.close()


def test_direct_newer_trusted_signal_invalidates_old_queue_and_ignores_older_alarm():
    clock, fake = Clock(), FakeTransport()
    pub = make(clock, fake)
    assert pub.offer(event(), expected_epoch=7) == 2
    pub.set_local_clock_state(8, True)
    assert pub.status()["skipped_count"] == 2
    pub.set_local_clock_state(7, False)
    clock.advance(10)
    assert pub.offer(event(clock.utc, temp=25.75), expected_epoch=8) == 2
    pub.step()
    pub.step()
    assert fake.published == expected(b"25.75")
    pub.close()


def test_late_failed_ack_after_epoch_release_discards_queue_on_failed_client_no_replay():
    clock, first, second = Clock(), FakeTransport(), FakeTransport()
    clients = iter([first, second])
    pub = make(clock, first, factory=lambda _: next(clients))
    assert pub.offer(event(), expected_epoch=7) == 2
    blocker, entered, release = block_callback()
    first.before_ack = blocker
    first.ack = False
    thread, errors = run_blocked(pub.step, entered)
    try:
        pub.set_local_clock_state(8, False)
        assert pub.status()["skipped_count"] == 1
        pub.set_local_clock_state(8, True)
        clock.advance(10)
        assert pub.offer(event(clock.utc, temp=22.75), expected_epoch=8) == 2
    finally:
        first.before_ack = None
        finish(thread, errors, release)
    assert pub.status()["skipped_count"] == 4  # old unsent, uncertain, two new on failed transport
    assert pub.status()["last_ack_at_ms"] is None
    assert pub.status()["last_error_code"] == "ack_timeout"
    assert pub.status()["status"] == "disconnected"
    assert first.published == expected()[:1]
    clock.advance(1000)
    pub.step()
    assert pub.status()["status"] == "connected"
    assert pub.status()["last_error_code"] == "ack_timeout"  # connected != ACK
    pub.step()
    assert second.published == []
    assert pub.offer(event(clock.utc, temp=24.75), expected_epoch=8) == 2
    pub.step()
    pub.step()
    assert second.published == expected(b"24.75")
    assert pub.status()["last_ack_at_ms"] == clock.utc
    pub.close()


def test_retry_deadline_rebases_on_observed_lower_monotonic_domain_after_disconnect():
    """Independent v0.1.0 return: 110000→101 must not wait for old deadline 111000."""
    clock, first, second = Clock(), FakeTransport(), FakeTransport()
    clients = iter([first, second])
    pub = make(clock, first, factory=lambda _: next(clients))
    assert pub.offer(event(), expected_epoch=7) == 2
    pub.step()
    previous_ack = pub.status()["last_ack_at_ms"]
    assert previous_ack == UTC
    clock.advance(100_000)
    first.connected = False
    pub.step()
    assert pub.status()["status"] == "disconnected"
    assert pub.status()["skipped_count"] == 1
    assert pub._next_connect_ms == 111_000
    clock.mono = 100
    clock.advance(1, 1)
    pub.step()  # actual observation of lower domain, also revokes old trust
    assert pub._next_connect_ms == 1101
    assert pub.status()["last_error_code"] == "worker_error"
    assert pub.status()["last_ack_at_ms"] == previous_ack
    assert pub.status()["skipped_count"] == 1
    assert second.connect_count == 0
    pub.set_local_clock_state(7, True)
    assert pub.offer(event(clock.utc, temp=23.75), expected_epoch=7) == 0
    pub.set_local_clock_state(8, False)
    pub.set_local_clock_state(8, True)
    clock.advance(999)
    pub.step()
    assert second.connect_count == 0
    clock.advance(1)
    pub.step()
    assert pub.status()["status"] == "connected"
    assert second.connect_count == 1
    assert second.published == []
    assert pub.status()["last_ack_at_ms"] == previous_ack
    sample = event(clock.utc, sample_id="fresh-new-domain", temp=24.75, rh=49.25)
    exact_raw = map_sample(sample, "ETV2628", "04")
    assert pub.offer(sample, expected_epoch=8) == 2
    assert map_sample(sample, "ETV2628", "04") == exact_raw
    pub.step()
    pub.step()
    assert second.published == expected(b"24.75", b"49.25")
    assert first.published == expected()[:1]
    assert pub.status()["last_ack_at_ms"] == clock.utc
    pub.close()


def test_new_trusted_epoch_before_first_lower_domain_read_preserves_release():
    clock, first, second = Clock(), FakeTransport(), FakeTransport()
    clients = iter([first, second])
    pub = make(clock, first, factory=lambda _: next(clients))
    clock.advance(100_000)
    first.connected = False
    pub.step()
    assert pub._next_connect_ms == 111_000
    clock.mono = 100
    # The backend has already observed/recovered in its new epoch, but the
    # publisher has not yet observed the new monotonic domain.
    pub.set_local_clock_state(8, False)
    pub.set_local_clock_state(8, True)
    pub.step()
    assert pub._next_connect_ms == 1100
    assert second.connect_count == 0
    clock.advance(1000)
    pub.step()
    assert second.connect_count == 1
    assert (
        pub.offer(event(clock.utc, temp=24.75), expected_epoch=8) == 2
    )  # no second release required
    pub.step()
    assert second.published == expected(b"24.75")[:1]
    pub.close()


def test_retry_rebase_preserves_selected_exponential_delay_not_old_absolute_deadline():
    class Refused(FakeTransport):
        def connect(self):
            self.connect_count += 1
            return False

    clock, first, second, third = Clock(), Refused(), Refused(), FakeTransport()
    clients = iter([first, second, third])
    pub = make(clock, first, factory=lambda _: next(clients))
    assert first.connect_count == 1
    clock.advance(1000)
    pub.step()
    assert second.connect_count == 1
    assert pub._next_connect_ms == MONO + 3000
    clock.mono = 10
    pub.step()
    assert pub._next_connect_ms == 2010  # keep selected 2 s delay, not reset to 1 s
    pub.set_local_clock_state(8, True)
    clock.advance(1999)
    pub.step()
    assert third.connect_count == 0
    clock.advance(1)
    pub.step()
    assert third.connect_count == 1
    assert pub.offer(event(clock.utc), expected_epoch=8) == 2
    pub.step()
    assert third.published == expected()[:1]
    pub.close()


def test_lower_domain_observed_during_failed_ack_is_used_for_new_retry_deadline():
    clock, first, second = Clock(), FakeTransport(), FakeTransport()
    clients = iter([first, second])
    pub = make(clock, first, factory=lambda _: next(clients))
    assert pub.offer(event(), expected_epoch=7) == 2
    pub.step()
    old_ack = pub.status()["last_ack_at_ms"]
    clock.advance(20)
    blocker, entered, release = block_callback()
    first.before_ack = blocker
    first.ack = False
    thread, errors = run_blocked(pub.step, entered)
    try:
        clock.mono = 100
        clock.utc += 1
    finally:
        first.before_ack = None
        finish(thread, errors, release)
    assert pub.status()["status"] == "disconnected"
    assert pub.status()["last_ack_at_ms"] == old_ack
    assert pub.status()["skipped_count"] == 1
    assert pub._next_connect_ms == 1100  # completion read saw lower domain
    pub.set_local_clock_state(8, True)
    clock.advance(999)
    pub.step()
    assert second.connect_count == 0
    clock.advance(1)
    pub.step()
    assert second.connect_count == 1
    assert second.published == []
    assert pub.offer(event(clock.utc, temp=25.75), expected_epoch=8) == 2
    pub.step()
    assert second.published == expected(b"25.75")[:1]
    pub.close()


def test_invalid_mono_does_not_rebase_or_grant_early_retry():
    clock, first, second = Clock(), FakeTransport(), FakeTransport()
    clients = iter([first, second])
    pub = make(clock, first, factory=lambda _: next(clients))
    clock.advance(100_000)
    first.connected = False
    pub.step()
    original_deadline = pub._next_connect_ms
    clock.mono = -1
    pub.step()
    assert pub._next_connect_ms == original_deadline
    assert second.connect_count == 0
    clock.mono = 100
    pub.step()  # independently observed valid lower-domain reading, even untrusted
    assert pub._next_connect_ms == 1100
    pub.set_local_clock_state(8, True)
    clock.advance(1000)
    pub.step()
    assert second.connect_count == 1
    assert pub.offer(event(clock.utc), expected_epoch=8) == 2
    pub.step()
    assert second.published == expected()[:1]
    pub.close()


def test_retry_failure_anchors_latest_lower_domain_observed_while_jitter_is_blocked():
    clock, first, second = Clock(), FakeTransport(), FakeTransport()
    clients = iter([first, second])
    blocker, entered, release = block_callback()

    def jitter(_):
        blocker()
        return 0

    pub = MQTTPublisher(
        CONFIG,
        mode="live",
        client_factory=lambda _: next(clients),
        clock=clock.wall,
        monotonic=clock.monotonic,
        jitter_s=jitter,
    )
    pub.set_local_clock_state(7, True)
    pub.step()
    assert pub.offer(event(), expected_epoch=7) == 2
    pub.step()
    old_ack = pub.status()["last_ack_at_ms"]
    clock.advance(100_000)
    first.connected = False
    thread, errors = run_blocked(pub.step, entered)
    try:
        clock.mono = 100
        clock.utc += 1
        assert (
            pub.offer(event(clock.utc), expected_epoch=7) == 0
        )  # observes rollback, drops old unsent
        pub.set_local_clock_state(8, True)
        clock.advance(1)
        # Failure has not yet retired the old client. These current-gen offers
        # are discarded by the failed transport, never replayed to the successor.
        assert pub.offer(event(clock.utc, temp=26.5), expected_epoch=8) == 2
    finally:
        finish(thread, errors, release)
    assert pub._next_connect_ms == 1101
    assert pub.status()["skipped_count"] == 5
    assert pub.status()["last_ack_at_ms"] == old_ack
    clock.advance(999)
    pub.step()
    assert second.connect_count == 0
    clock.advance(1)
    pub.step()
    assert second.connect_count == 1
    assert second.published == []
    assert pub.offer(event(clock.utc, temp=24.5), expected_epoch=8) == 2
    pub.step()
    assert second.published == expected(b"24.5")[:1]
    pub.close()


def test_obsolete_overlapping_read_does_not_rebase_newer_retry_observation():
    clock, first, second = Clock(), FakeTransport(), FakeTransport()
    clients = iter([first, second])
    pub = make(clock, first, factory=lambda _: next(clients))
    clock.advance(100_000)
    first.connected = False
    pub.step()
    assert pub._next_connect_ms == 111_000
    blocker, entered, release = block_callback()
    clock.utc_read = blocker
    offered = []
    thread, errors = run_blocked(
        lambda: offered.append(pub.offer(event(clock.utc), expected_epoch=7)), entered
    )
    try:
        clock.utc_read = None
        clock.advance(500)
        pub.step()  # newer observation accepted in current domain
        assert second.connect_count == 0
        clock.mono = 100  # obsolete ticket returns this lower sample
    finally:
        finish(thread, errors, release)
    assert offered == [0]
    assert pub._next_connect_ms == 111_000  # obsolete ticket cannot rebase or revoke
    clock.mono = 110_500
    clock.advance(500)
    pub.step()
    assert second.connect_count == 1
    assert pub.offer(event(clock.utc), expected_epoch=7) == 2
    pub.step()
    assert second.published == expected()[:1]
    pub.close()
