"""HW-SUG-001: pure timing/previous-frame and collector regressions, mock only."""

from __future__ import annotations

import asyncio

import pytest
from am2302_freshness_fixture import (
    BUDGET_MS,
    EPOCH_MS,
    MAX_STARTS,
    MIN_SPACING_MS,
    POWERUP_SETTLE_MS,
    FakeClock,
    FakePreviousConversionTransport,
    FreshCaptureFixture,
    Step,
)

from smart_classroom.collector import Backend, NullIntegrations
from smart_classroom.integrations.mqtt import map_sample
from smart_classroom.models import make_event, parse_history_query, validate_sample
from smart_classroom.sensors import MockLed, MockSensor
from smart_classroom.settings import AppConfig
from smart_classroom.storage import Storage


def values(sample):
    return [m["value"] for m in sample["measurements"]]


def make_fixture(steps, *, old_values=(8.0, 15.0), clock=None):
    clock = clock or FakeClock()
    transport = FakePreviousConversionTransport(clock, steps, old_values=old_values)
    return clock, transport, FreshCaptureFixture(clock, transport)


def check_bounds(trace, start, end):
    assert 1 <= len(trace) <= MAX_STARTS
    assert end - start <= BUDGET_MS
    assert all(
        b.start_ms - a.start_ms >= MIN_SPACING_MS and b.start_ms - a.end_ms >= MIN_SPACING_MS
        for a, b in zip(trace, trace[1:])
    )


def test_powerup_and_long_idle_discard_previous_conversion_then_return_current():
    clock, device, sensor = make_fixture(
        [
            Step((21.1, 49.0)),
            Step((5.0, 10.0)),  # new valid, then old-for-next-round
            Step((22.2, 48.0)),
            Step((40.0, 90.0)),  # after long idle: must prime again
        ]
    )
    first = sensor.read()
    assert values(first) == [21.1, 49.0]
    assert first["captured_at_ms"] == clock.utc_ms()
    assert device.trace[0].start_ms >= POWERUP_SETTLE_MS
    assert device.trace[0].returned_generation == 0
    assert device.trace[1].returned_generation == device.trace[0].triggered_generation
    check_bounds(device.trace, 0, clock.monotonic_ms)

    clock.advance(180_001)
    start = clock.monotonic_ms
    second = sensor.read()
    assert values(second) == [22.2, 48.0]
    assert second["captured_at_ms"] == clock.utc_ms() > first["captured_at_ms"]
    assert device.trace[2].returned_generation == device.trace[1].triggered_generation
    assert device.trace[3].returned_generation == device.trace[2].triggered_generation
    check_bounds(device.trace[2:], start, clock.monotonic_ms)


def test_process_restart_with_stored_conversion_re_primes_even_when_power_already_on():
    clock, device, sensor = make_fixture(
        [
            Step((21.1, 49.0)),
            Step((5.0, 10.0)),
            Step((22.2, 48.0)),
            Step((40.0, 90.0)),
        ]
    )
    old = sensor.read()
    clock.advance(180_001)
    start = clock.monotonic_ms
    # New adapter state after restart; transport still has an old stored value.
    restarted = FreshCaptureFixture(clock, device, power_on_ms=0)
    current = restarted.read()
    assert values(old) == [21.1, 49.0]
    assert values(current) == [22.2, 48.0]
    assert current["captured_at_ms"] > old["captured_at_ms"]
    assert device.trace[2].returned_generation == device.trace[1].triggered_generation
    assert device.trace[3].returned_generation == device.trace[2].triggered_generation
    check_bounds(device.trace[2:], start, clock.monotonic_ms)


@pytest.mark.parametrize("restart_delay_ms", [0, 1000])
def test_new_adapter_on_already_powered_bus_waits_after_unknown_previous_transaction(
    restart_delay_ms,
):
    clock, device, sensor = make_fixture(
        [
            Step((21.1, 49.0)),
            Step((5.0, 10.0)),  # stale memory after old successful attempt
            Step((22.2, 48.0)),
            Step((40.0, 90.0)),
        ]
    )
    old = sensor.read()
    old_end = device.trace[-1].end_ms
    assert old_end == 4051  # exact returned v0.1.0 timing counterexample
    clock.advance(restart_delay_ms)
    start = clock.monotonic_ms
    # Prior instance is stopped. New instance cannot trust its transaction time.
    restarted = FreshCaptureFixture(clock, device, power_on_ms=0)
    current = restarted.read()
    assert device.trace[2].start_ms - old_end >= MIN_SPACING_MS
    assert device.trace[2].start_ms - start >= MIN_SPACING_MS
    assert values(old) == [21.1, 49.0]
    assert values(current) == [22.2, 48.0]
    assert device.trace[2].returned_generation == device.trace[1].triggered_generation
    assert device.trace[3].returned_generation == device.trace[2].triggered_generation
    check_bounds(device.trace[2:], start, clock.monotonic_ms)


def test_rapid_restart_after_timed_out_transaction_re_primes_with_quiet_gap():
    clock, device, sensor = make_fixture(
        [
            Step(duration_ms=10_000),  # uncertain outcome and elapsed deadline
            Step((22.2, 48.0)),
            Step((40.0, 90.0)),
        ]
    )
    prior = sensor.read()
    old_end = device.trace[-1].end_ms
    assert prior["error_code"] == "timeout"
    assert values(prior) == [None, None]
    restarted = FreshCaptureFixture(clock, device, power_on_ms=0)
    current = restarted.read()
    assert device.trace[1].start_ms - old_end >= MIN_SPACING_MS
    assert values(current) == [22.2, 48.0]
    assert device.trace[2].returned_generation == device.trace[1].triggered_generation
    check_bounds(device.trace[1:], old_end, clock.monotonic_ms)


def test_second_exchange_not_started_when_spacing_would_exceed_budget():
    clock, device, sensor = make_fixture([Step(duration_ms=4_999)])
    result = sensor.read()
    assert result["error_code"] == "timeout"
    assert values(result) == [None, None]
    assert len(device.trace) == 1
    assert device.trace[0].end_ms == 7_000
    assert clock.monotonic_ms == BUDGET_MS


def test_same_numeric_value_can_be_fresh_but_cached_exchange_cannot_be():
    clock, device, sensor = make_fixture(
        [
            Step((21.5, 48)),
            Step((21.5, 48)),
            Step((21.5, 48)),
            Step((21.5, 48), "cached"),
            Step((21.5, 48)),
            Step((21.5, 48)),
            Step((21.5, 48)),
        ],
        old_values=(21.5, 48),
    )
    first = sensor.read()
    assert first["status"] == "ok" and values(first) == [21.5, 48]
    clock.advance(60_000)
    failed = sensor.read()
    assert failed["status"] == "error" and failed["error_code"] == "read_error"
    assert values(failed) == [None, None]
    assert device.trace[3].outcome == "cached"
    # The third exchange can prime but must not publish after cached second.
    assert device.trace[4].triggered_generation is not None
    clock.advance(60_000)
    recovered = sensor.read()
    assert recovered["status"] == "ok" and values(recovered) == values(first)
    assert recovered["captured_at_ms"] > failed["captured_at_ms"]


@pytest.mark.parametrize("first_fault", ["timeout", "checksum_error", "read_error"])
def test_failed_prime_requires_two_verified_exchanges_within_three_starts(first_fault):
    clock, device, sensor = make_fixture(
        [
            Step((41, 90), first_fault),
            Step((22.5, 49)),
            Step(),
        ]
    )
    sample = sensor.read()
    check_bounds(device.trace, 0, clock.monotonic_ms)
    assert len(device.trace) == 3
    assert values(sample) == [22.5, 49]
    assert device.trace[2].returned_generation == device.trace[1].triggered_generation


@pytest.mark.parametrize(
    ("second", "expected_code", "quality"),
    [
        (Step(outcome="checksum_error"), "checksum_error", "invalid"),
        (Step(outcome="timeout"), "timeout", "unavailable"),
        (Step(outcome="read_error"), "read_error", "unavailable"),
    ],
)
def test_fault_after_prime_cannot_count_last_retry_as_fresh(second, expected_code, quality):
    clock, device, sensor = make_fixture([Step((30, 80)), second, Step((22, 49))])
    sample = sensor.read()
    check_bounds(device.trace, 0, clock.monotonic_ms)
    assert len(device.trace) == 3
    assert sample["status"] == "error" and sample["error_code"] == expected_code
    assert sample["captured_at_ms"] == clock.utc_ms()
    assert values(sample) == [None, None]
    assert all(m["quality"] == quality for m in sample["measurements"])
    validate_sample(sample)


@pytest.mark.parametrize("bad_value", [float("nan"), True, -41, 200])
def test_bad_fresh_frame_invalidates_whole_dht_attempt(bad_value):
    clock, device, sensor = make_fixture([Step((bad_value, 48)), Step(), Step()])
    sample = sensor.read()
    assert sample["error_code"] == "invalid_value"
    assert values(sample) == [None, None]
    assert all(m["quality"] == "invalid" for m in sample["measurements"])
    check_bounds(device.trace, 0, clock.monotonic_ms)


def test_absolute_budget_covers_powerup_wait_and_transport_timeout():
    clock, device, sensor = make_fixture([Step(duration_ms=10_000)])
    result = sensor.read()
    assert result["error_code"] == "timeout"
    assert values(result) == [None, None]
    assert clock.monotonic_ms == BUDGET_MS
    assert len(device.trace) == 1
    assert device.trace[0].end_ms == BUDGET_MS
    assert result["captured_at_ms"] == EPOCH_MS + BUDGET_MS


def test_spacing_survives_round_boundary_and_utc_adjustment():
    clock, device, sensor = make_fixture([Step(), Step(), Step(), Step()])
    first = sensor.read()
    # No wall-clock delay; next read still respects monotonic spacing.
    clock.utc_origin_ms += 400_000
    second = sensor.read()
    assert device.trace[2].start_ms - device.trace[1].end_ms >= MIN_SPACING_MS
    assert first["captured_at_ms"] != second["captured_at_ms"]
    assert second["captured_at_ms"] == clock.utc_ms()


class RecordingIntegrations(NullIntegrations):
    def __init__(self):
        super().__init__()
        self.events = []

    def enqueue_sample(self, event, *, expected_epoch=None):
        self.events.append(event)


def test_existing_collector_history_last_good_mqtt_and_ventilation_fail_closed(tmp_path):
    clock, device, dht = make_fixture(
        [
            Step((21.0, 49.0)),
            Step((6.0, 12.0)),  # first verified capture
            Step((25, 55)),
            Step(outcome="checksum_error"),
            Step((8, 15)),  # no valid capture
            Step((21.8, 48.0)),
            Step((21.8, 48.0)),  # recovery
        ]
    )
    # Distinct unmodified BME mock, independent script, never reads DHT transport.
    bme = MockSensor(
        "bme280",
        [
            {"temperature_c": 21.3, "humidity_pct": 49.0, "pressure_hpa": 1013.0},
            {"temperature_c": 21.4, "humidity_pct": 49.0, "pressure_hpa": 1012.9},
            {"temperature_c": 21.8, "humidity_pct": 48.0, "pressure_hpa": 1012.8},
        ],
        clock_ms=clock.utc_ms,
    )
    integration = RecordingIntegrations()
    store = Storage(tmp_path / "am2302-fixture.sqlite3")
    try:
        backend = Backend(
            AppConfig(mode="mock", state_dir=tmp_path),
            store,
            [dht, bme],
            MockLed(clock_ms=clock.utc_ms),
            integration,
            clock_ms=clock.utc_ms,
            monotonic_clock_ms=lambda: clock.monotonic_ms,
        )
        asyncio.run(backend.collect_round())
        first = backend.snapshot()
        assert first["ventilation"]["desired_level"] == "green"
        assert values(first["sensors"][0]) == [21.0, 49.0]
        prior_time = first["sensors"][0]["captured_at_ms"]
        prior_valid = backend.last_valid[("dht22", "temperature_c")]
        assert prior_time == prior_valid

        clock.advance(60_000)
        failed_round_start = clock.monotonic_ms
        asyncio.run(backend.collect_round())
        check_bounds(device.trace[2:5], failed_round_start, clock.monotonic_ms)
        failed = backend.snapshot()
        invalid = failed["sensors"][0]
        assert invalid["error_code"] == "checksum_error"
        assert invalid["captured_at_ms"] > prior_time
        assert values(invalid) == [None, None]
        assert backend.last_valid[("dht22", "temperature_c")] == prior_valid
        assert store.latest_valid_times("mock")[("dht22", "humidity_pct")] == prior_valid
        assert failed["ventilation"]["desired_level"] != "green"
        assert failed["led"]["write_status"] == "simulated"
        assert failed["led"]["decision_id"] == failed["ventilation"]["decision_id"]
        assert failed["sensors"][1]["status"] == "ok"
        assert values(failed["sensors"][1]) == [21.4, 49.0, 1012.9]
        assert (
            store.conn.execute(
                "SELECT COUNT(*) FROM measurements m JOIN samples s USING(sample_id) "
                "WHERE s.sensor_id='dht22' AND s.status='error' AND m.value IS NULL"
            ).fetchone()[0]
            == 2
        )

        # Actual mock events never publish. A separately built live-*shaped*
        # mapper input (not a capture or live storage/event sink) must also
        # reject the failed sample; the pure mapper performs no I/O.
        for event in integration.events:
            assert event["mode"] == "mock"
            assert map_sample(event, "fixture", "04") == ()
        assert map_sample(make_event(invalid, "live", "shape-only"), "fixture", "04") == ()
        bme_shape = make_event(failed["sensors"][1], "live", "shape-bme-only")
        assert len(map_sample(bme_shape, "fixture", "04")) == 3

        clock.advance(60_000)
        recovery_round_start = clock.monotonic_ms
        asyncio.run(backend.collect_round())
        check_bounds(device.trace[5:], recovery_round_start, clock.monotonic_ms)
        recovered = backend.snapshot()
        recovery_sample = recovered["sensors"][0]
        assert values(recovery_sample) == [21.8, 48.0]
        assert backend.last_valid[("dht22", "temperature_c")] == recovery_sample["captured_at_ms"]
        assert recovery_sample["captured_at_ms"] > invalid["captured_at_ms"]
        assert recovered["ventilation"]["desired_level"] == "green"
        assert (
            len(map_sample(make_event(recovery_sample, "live", "shape-recovery"), "fixture", "04"))
            == 2
        )
        q = parse_history_query(
            {
                "metric": "temperature_c",
                "from_ms": str(EPOCH_MS),
                "to_ms": str(clock.utc_ms() + 1),
                "bucket_ms": "60000",
            },
            60,
        )
        result = store.history("mock", q)
        assert result["series"][0]["summary"]["count"] == 2  # only real fixture conversions
        assert result["series"][0]["summary"]["min"] == 21.0
        assert result["series"][0]["summary"]["max"] == 21.8
        assert result["series"][1]["summary"]["count"] == 3
        assert (
            store.conn.execute("SELECT COUNT(*) FROM samples WHERE mode='mock'").fetchone()[0] == 6
        )
        assert (
            store.conn.execute("SELECT COUNT(*) FROM samples WHERE mode='live'").fetchone()[0] == 0
        )
        assert len(integration.events) == 6
        check_bounds(device.trace[:2], 0, device.trace[1].end_ms)
        assert len(device.trace) == 7
    finally:
        store.close()
