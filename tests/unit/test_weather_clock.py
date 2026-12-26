"""Fake clock/provider fixtures only; no external HTTP, broker, target or GPIO."""

from __future__ import annotations

import threading
from dataclasses import replace

import pytest

from smart_classroom.integrations.weather import WeatherCache, WeatherConfig, WeatherFetchError

NOW = 1_800_000_000_000
LOCATION = WeatherConfig(latitude=51.0, longitude=10.0, refresh_s=1)


class FakeClock:
    def __init__(self):
        self.utc = NOW
        self.mono = 0

    def wall(self):
        return self.utc

    def monotonic(self):
        return self.mono

    def advance(self, utc_ms, mono_ms=None):
        self.utc += utc_ms
        self.mono += utc_ms if mono_ms is None else mono_ms


def payload(at_ms, temperature=6.4):
    return {
        "current_units": {
            "time": "unixtime",
            "temperature_2m": "°C",
            "relative_humidity_2m": "%",
            "apparent_temperature": "°C",
            "weather_code": "wmo code",
            "precipitation": "mm",
            "wind_speed_10m": "km/h",
        },
        "current": {
            "time": at_ms // 1000,
            "temperature_2m": temperature,
            "relative_humidity_2m": 82,
            "apparent_temperature": 4.1,
            "weather_code": 3,
            "precipitation": 0.0,
            "wind_speed_10m": 13.7,
        },
    }


class Provider:
    def __init__(self, *responses):
        self.responses = iter(responses)
        self.calls = 0

    def __call__(self, _config):
        self.calls += 1
        response = next(self.responses)
        if isinstance(response, Exception):
            raise response
        if callable(response):
            return response()
        return response


def cache(clock, provider=None, *, config=LOCATION, path=None, mode="mock"):
    return WeatherCache(
        config,
        mode=mode,
        state_dir=path,
        fetch=provider,
        clock=clock.wall,
        monotonic=clock.monotonic,
        jitter_s=lambda _: 0.0,
    )


def snapshot_fields(status):
    return {
        key: status[key]
        for key in ("source", "location", "observed_at_ms", "fetched_at_ms", "values")
    }


def start_worker(cache):
    failures = []

    def run():
        try:
            assert cache.refresh()
        except BaseException as exc:
            failures.append(exc)

    worker = threading.Thread(target=run, daemon=True)
    worker.start()
    return worker, failures


def finish_worker(worker, failures, event):
    event.set()
    worker.join(1.0)
    assert not worker.is_alive()
    assert not failures


def test_reproduced_stale_weather_cannot_resurrect_after_wall_clock_rollback():
    clock = FakeClock()
    provider = Provider(payload(NOW))
    weather = cache(clock, provider)
    assert weather.refresh()
    initial = weather.status()
    assert initial["status"] == "fresh"
    clock.advance(1_800_001)
    assert weather.status()["status"] == "stale"
    clock.advance(10_000 - 1_800_001, 1)
    rollback = weather.status()
    assert rollback["status"] == "stale" and rollback["error_code"] == "clock_error"
    assert snapshot_fields(rollback) == snapshot_fields(initial)
    clock.advance(1_000)
    assert weather.status()["status"] == "stale"
    assert weather.status()["error_code"] == "clock_error"
    assert provider.calls == 1  # GET/status never fetches.


@pytest.mark.parametrize("provider_age", [0, 1000])
def test_monotonic_provider_and_retrieval_age_are_independent_ceilings(provider_age):
    clock = FakeClock()
    weather = cache(
        clock, Provider(payload(NOW - provider_age)), config=replace(LOCATION, freshness_s=2)
    )
    assert weather.refresh()
    assert weather.status()["status"] == "fresh"
    # Small wall/monotonic drift is under the discontinuity tolerance, so
    # only the monotonic model/retrieval age bound can expire this response.
    clock.advance(2000 - provider_age, 2000 - provider_age)
    assert weather.status()["status"] == "fresh"  # Exact existing <= limit boundary.
    clock.advance(0, 1)
    result = weather.status()
    assert result["status"] == "stale" and result["error_code"] is None
    clock.advance(0, 1)
    assert weather.status()["status"] == "stale"


def test_repeated_model_timestamp_cannot_reset_monotonic_model_age():
    clock = FakeClock()
    provider = Provider(payload(NOW), payload(NOW, 7.0))
    weather = cache(clock, provider, config=replace(LOCATION, freshness_s=2))
    assert weather.refresh()
    clock.advance(999, 1000)
    assert weather.refresh()
    same = weather.status()
    assert same["status"] == "fresh"
    assert same["observed_at_ms"] == NOW
    assert same["fetched_at_ms"] == NOW + 999 and same["values"]["temperature_c"] == 7.0
    clock.advance(999, 1001)
    status = weather.status()
    assert status["status"] == "stale" and status["error_code"] is None
    assert status["observed_at_ms"] == NOW and provider.calls == 2


def test_clock_alarm_before_status_does_not_make_old_model_fresh_even_after_refetch():
    clock = FakeClock()
    provider = Provider(payload(NOW), payload(NOW, 7.0), payload(NOW + 1000, 8.0))
    weather = cache(clock, provider, config=replace(LOCATION, freshness_s=2))
    assert weather.refresh()
    # Observer missed all elapsed-time status reads; refresh/status detect
    # the discontinuity and preserve the original provider observation.
    clock.advance(500, 3000)
    assert weather.refresh()  # detected alarm, no provider call
    assert provider.calls == 1
    assert weather.status()["status"] == "stale"
    assert weather.status()["error_code"] == "clock_error"
    clock.advance(1000)
    assert weather.refresh() and provider.calls == 2
    repeated = weather.status()
    assert repeated["status"] == "stale"
    assert repeated["observed_at_ms"] == NOW
    assert repeated["fetched_at_ms"] == NOW + 1500
    clock.advance(1000)
    assert weather.refresh() and provider.calls == 3
    recovered = weather.status()
    assert recovered["status"] == "fresh" and recovered["error_code"] is None
    assert recovered["observed_at_ms"] == NOW + 1000
    assert recovered["values"]["temperature_c"] == 8.0


def test_restart_cache_stays_stale_until_new_model_same_location_and_mode(tmp_path):
    clock = FakeClock()
    first = cache(clock, Provider(payload(NOW)), path=tmp_path)
    assert first.refresh()
    original = first.status()
    first.close()
    previous = (tmp_path / "weather-cache.json").read_bytes()
    clock2 = FakeClock()
    restarted = cache(clock2, Provider(payload(NOW), payload(NOW + 1000)), path=tmp_path)
    stale = restarted.status()
    assert stale["status"] == "stale" and snapshot_fields(stale) == snapshot_fields(original)
    assert (tmp_path / "weather-cache.json").read_bytes() == previous
    assert restarted.refresh() and restarted.status()["status"] == "stale"
    # Keep two clock domains independent and advance the new process clock.
    clock2.advance(1000)
    assert restarted.refresh() and restarted.status()["status"] == "fresh"
    assert restarted.status()["observed_at_ms"] == NOW + 1000

    changed = cache(FakeClock(), config=replace(LOCATION, latitude=50.0), path=tmp_path)
    assert changed.status()["status"] == "unavailable"
    assert changed.status()["values"] is None
    live = cache(FakeClock(), path=tmp_path, mode="live")
    assert live.status()["status"] == "unavailable"
    assert live.status()["values"] is None


def test_older_provider_model_never_overwrites_newer_cache(tmp_path):
    clock = FakeClock()
    provider = Provider(payload(NOW), payload(NOW - 1000, 99.0))
    weather = cache(clock, provider, path=tmp_path)
    assert weather.refresh()
    initial = weather.status()
    persisted = (tmp_path / "weather-cache.json").read_bytes()
    clock.advance(1000)
    assert weather.refresh()
    current = weather.status()
    assert current["error_code"] == "invalid_response"
    assert snapshot_fields(current) == snapshot_fields(initial)
    assert (tmp_path / "weather-cache.json").read_bytes() == persisted
    assert not list(tmp_path.glob(".weather-*.tmp"))


def test_timeout_retains_last_good_snapshot_and_staleness_then_fresh_recovery(tmp_path):
    clock = FakeClock()
    provider = Provider(
        payload(NOW),
        WeatherFetchError("timeout"),
        payload(NOW + 3000, 8.0),
    )
    weather = cache(clock, provider, path=tmp_path, config=replace(LOCATION, freshness_s=2))
    assert weather.refresh()
    initial = weather.status()
    persisted = (tmp_path / "weather-cache.json").read_bytes()
    clock.advance(1000)
    assert weather.refresh()
    error = weather.status()
    assert error["status"] == "fresh" and error["error_code"] == "timeout"
    assert snapshot_fields(error) == snapshot_fields(initial)
    assert (tmp_path / "weather-cache.json").read_bytes() == persisted
    clock.advance(1001)
    assert weather.status()["status"] == "stale"
    clock.advance(999)
    assert weather.refresh()
    assert weather.status()["status"] == "fresh" and weather.status()["error_code"] is None


def test_clock_epoch_change_while_provider_waits_discards_late_response(tmp_path):
    clock = FakeClock()
    entered, release = threading.Event(), threading.Event()

    def delayed():
        entered.set()
        assert release.wait(1.0)
        return payload(NOW + 1000, 99.0)

    provider = Provider(payload(NOW), delayed, payload(NOW + 2000, 7.0))
    weather = cache(clock, provider, path=tmp_path)
    assert weather.refresh()
    original = weather.status()
    persisted = (tmp_path / "weather-cache.json").read_bytes()
    clock.advance(1000)
    worker, failures = start_worker(weather)
    try:
        assert entered.wait(1.0)
        clock.advance(-500, 1)
        assert weather.status()["error_code"] == "clock_error"
        clock.advance(500, 500)
        assert not weather.refresh()  # No duplicate worker.
    finally:
        finish_worker(worker, failures, release)
    late = weather.status()
    assert late["status"] == "stale" and late["error_code"] == "clock_error"
    assert snapshot_fields(late) == snapshot_fields(original)
    assert (tmp_path / "weather-cache.json").read_bytes() == persisted
    clock.advance(1000)
    assert weather.refresh()
    recovered = weather.status()
    assert recovered["status"] == "fresh" and recovered["values"]["temperature_c"] == 7.0


def test_late_provider_completion_after_close_cannot_overwrite_existing_cache(tmp_path):
    clock = FakeClock()
    entered, release = threading.Event(), threading.Event()

    def delayed():
        entered.set()
        assert release.wait(1.0)
        return payload(NOW + 1000, 99.0)

    weather = cache(clock, Provider(payload(NOW), delayed), path=tmp_path)
    assert weather.refresh()
    original = weather.status()
    persisted = (tmp_path / "weather-cache.json").read_bytes()
    clock.advance(1000)
    worker, failures = start_worker(weather)
    try:
        assert entered.wait(1.0)
        weather.close()
    finally:
        finish_worker(worker, failures, release)
    assert snapshot_fields(weather.status()) == snapshot_fields(original)
    assert (tmp_path / "weather-cache.json").read_bytes() == persisted
    assert not weather.refresh()


def test_clock_change_during_staged_cache_write_cannot_replace_last_good(tmp_path, monkeypatch):
    clock = FakeClock()
    weather = cache(clock, Provider(payload(NOW), payload(NOW + 1000, 99.0)), path=tmp_path)
    assert weather.refresh()
    original = weather.status()
    persisted = (tmp_path / "weather-cache.json").read_bytes()
    original_stage = weather._stage_cache
    entered, release = threading.Event(), threading.Event()

    def stage(snapshot):
        tmp = original_stage(snapshot)
        entered.set()
        assert release.wait(1.0)
        return tmp

    monkeypatch.setattr(weather, "_stage_cache", stage)
    clock.advance(1000)
    worker, failures = start_worker(weather)
    try:
        assert entered.wait(1.0)
        # Disk staging must not hold the cached-status lock.
        clock.advance(-500, 1)
        stale = weather.status()
        assert stale["status"] == "stale" and stale["error_code"] == "clock_error"
    finally:
        finish_worker(worker, failures, release)
    assert snapshot_fields(weather.status()) == snapshot_fields(original)
    assert (tmp_path / "weather-cache.json").read_bytes() == persisted
    assert not list(tmp_path.glob(".weather-*.tmp"))


def test_older_http_request_timestamp_does_not_poison_valid_current_snapshot():
    clock = FakeClock()
    weather = cache(clock, Provider(payload(NOW)))
    assert weather.refresh()
    # Real backend supplies a server_time captured prior to response
    # assembly, while local paired readings reflect current time.
    prior_request = weather.status(NOW - 1)
    assert prior_request["status"] == "stale" and prior_request["error_code"] == "clock_error"
    assert weather.status()["status"] == "fresh"
    assert weather.status()["error_code"] is None


def test_invalid_monotonic_clock_and_recovery_require_new_valid_provider_observation():
    clock = FakeClock()
    weather = cache(clock, Provider(payload(NOW), payload(NOW + 1000)))
    assert weather.refresh()
    clock.mono = -1
    faulty = weather.status()
    assert faulty["status"] == "stale" and faulty["error_code"] == "clock_error"
    clock.mono = 1000
    clock.utc = NOW + 1000
    assert weather.status()["status"] == "stale"
    assert weather.refresh()
    assert weather.status()["status"] == "fresh"
