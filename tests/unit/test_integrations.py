"""Contract/offline fixtures only: no Pi, real HTTP request or real broker."""

from __future__ import annotations

import threading
from copy import deepcopy
from dataclasses import replace
from urllib.parse import parse_qs, urlparse

import pytest

from smart_classroom.integrations import (
    MQTTClientError,
    MQTTConfig,
    MQTTPublisher,
    WeatherCache,
    WeatherConfig,
    WeatherFetchError,
    build_open_meteo_url,
    fetch_open_meteo,
    make_integrations,
    make_paho_client,
    map_sample,
    mqtt_status,
    parse_open_meteo,
    weather_status,
)

pytestmark = pytest.mark.unit

NOW = 1_800_000_000_000
LOCATION = WeatherConfig(latitude=51.0, longitude=10.0)
MQTT = MQTTConfig(
    enabled=True,
    school_config_confirmed=True,
    host="fixture.invalid",
    port=8883,
    group_id="04",
)


def no_jitter(_cap: float) -> float:
    return 0.0


def provider_fixture(at_ms: int = NOW) -> dict:
    # Fictional provider data; no external HTTP calls.
    return {
        "current_units": {
            "time": "unixtime",
            "interval": "seconds",
            "temperature_2m": "°C",
            "relative_humidity_2m": "%",
            "apparent_temperature": "°C",
            "weather_code": "wmo code",
            "precipitation": "mm",
            "wind_speed_10m": "km/h",
        },
        "current": {
            "time": at_ms // 1000,
            "interval": 900,
            "temperature_2m": 6.4,
            "relative_humidity_2m": 82,
            "apparent_temperature": 4.1,
            "weather_code": 3,
            "precipitation": 0.0,
            "wind_speed_10m": 13.7,
        },
    }


def raw_event(sensor_id: str = "dht22", *, at_ms: int = NOW, mode: str = "live") -> dict:
    # Live-shaped test input to a pure mapper or fake transport, never school data.
    temperature, humidity = (21.5, 48.2) if sensor_id == "dht22" else (21.7, 47.9)
    measurements = [
        {"metric": "temperature_c", "value": temperature, "unit": "°C", "quality": "valid"},
        {"metric": "humidity_pct", "value": humidity, "unit": "%", "quality": "valid"},
    ]
    if sensor_id == "bme280":
        measurements.append(
            {"metric": "pressure_hpa", "value": 1013.2, "unit": "hPa", "quality": "valid"}
        )
    return {
        "event_type": "sensor.sample.v1",
        "sample_id": f"fixture-{sensor_id}-{at_ms}",
        "mode": mode,
        "sample": {
            "sensor_id": sensor_id,
            "captured_at_ms": at_ms,
            "status": "ok",
            "measurements": measurements,
            "error_code": None,
        },
    }


class FakeMQTT:
    def __init__(
        self,
        *,
        connect_error: str | None = None,
        ack: bool = True,
        publish_entered: threading.Event | None = None,
        publish_release: threading.Event | None = None,
    ):
        self.connected = False
        self.connect_error = connect_error
        self.ack = ack
        self.publish_entered = publish_entered
        self.publish_release = publish_release
        self.published: list[tuple] = []
        self.disconnect_count = 0

    def connect(self) -> bool:
        if self.connect_error:
            raise MQTTClientError(self.connect_error)
        self.connected = True
        return True

    def is_connected(self) -> bool:
        return self.connected

    def publish(self, topic, payload, *, qos, retain, timeout_s):
        self.published.append((topic, payload, qos, retain))
        if self.publish_entered:
            self.publish_entered.set()
        if self.publish_release:
            assert self.publish_release.wait(1.0), "fixture publisher was not released"
        return self.ack

    def disconnect(self):
        self.connected = False
        self.disconnect_count += 1


def publisher(factory, **kwargs):
    result = MQTTPublisher(
        kwargs.pop("config", MQTT),
        mode=kwargs.pop("mode", "live"),
        client_factory=factory,
        jitter_s=no_jitter,
        **kwargs,
    )
    # Isolated fixtures explicitly supply the new collector trust signal. No
    # product runtime/collector hook is activated by these publisher tests.
    result.set_local_clock_state(0, True)
    return result


def test_default_runtime_status_and_lifecycle_offline(tmp_path):
    def forbidden(*_args):
        raise AssertionError("default/mock entry point attempted external transport")

    runtime = make_integrations(
        "mock", tmp_path, weather_fetch=forbidden, mqtt_client_factory=forbidden
    )
    runtime.start()
    runtime.start()
    assert runtime.get_weather_status(NOW) == weather_status()
    assert runtime.get_mqtt_status() == mqtt_status()
    assert runtime.enqueue_sample(raw_event()) == 0
    assert runtime.stop()
    assert runtime.stop()
    assert not list(tmp_path.iterdir())
    # Returned status copies cannot corrupt subsequent reads.
    runtime.get_mqtt_status()["status"] = "connected"
    assert runtime.get_mqtt_status()["status"] == "disabled"


def test_weather_request_mapping_and_timestamp_conversion():
    query = parse_qs(urlparse(build_open_meteo_url(LOCATION)).query)
    assert query["timeformat"] == ["unixtime"]
    assert query["timezone"] == ["GMT"]
    assert query["latitude"] == ["51.0"]
    assert query["longitude"] == ["10.0"]
    assert query["temperature_unit"] == ["celsius"]
    assert query["wind_speed_unit"] == ["kmh"]
    assert query["precipitation_unit"] == ["mm"]
    assert set(query["current"][0].split(",")) == {
        "temperature_2m",
        "relative_humidity_2m",
        "apparent_temperature",
        "weather_code",
        "precipitation",
        "wind_speed_10m",
    }
    snapshot = parse_open_meteo(provider_fixture(NOW - 900_000), LOCATION, NOW, mode="mock")
    assert snapshot.observed_at_ms == NOW - 900_000
    assert snapshot.fetched_at_ms == NOW
    assert snapshot.values == {
        "temperature_c": 6.4,
        "humidity_pct": 82,
        "apparent_temperature_c": 4.1,
        "weather_code": 3,
        "precipitation_mm": 0.0,
        "wind_speed_kmh": 13.7,
    }


@pytest.mark.parametrize(
    "change",
    [
        ("relative_humidity_2m", 101),
        ("temperature_2m", float("nan")),
        ("temperature_2m", True),
        ("apparent_temperature", "4"),
        ("weather_code", 3.5),
        ("wind_speed_10m", -1),
        ("precipitation", float("inf")),
        ("time", NOW // 1000 + 901),
    ],
)
def test_weather_invalid_fields_reject_entire_response(change):
    payload = provider_fixture()
    payload["current"][change[0]] = change[1]
    with pytest.raises(WeatherFetchError, match="invalid_response"):
        parse_open_meteo(payload, LOCATION, NOW)


def test_weather_wrong_unit_and_all_null_rejected():
    wrong = provider_fixture()
    wrong["current_units"]["temperature_2m"] = "°F"
    with pytest.raises(WeatherFetchError, match="invalid_response"):
        parse_open_meteo(wrong, LOCATION, NOW)
    empty = provider_fixture()
    for name in tuple(empty["current"]):
        if name not in ("time", "interval"):
            empty["current"][name] = None
    with pytest.raises(WeatherFetchError, match="invalid_response"):
        parse_open_meteo(empty, LOCATION, NOW)


def test_weather_partial_snapshot_and_dual_freshness_boundary(tmp_path):
    payload = provider_fixture(NOW - 900_000)
    payload["current"]["precipitation"] = None
    cache = WeatherCache(LOCATION, state_dir=tmp_path, fetch=lambda _: payload)
    assert cache.status(NOW, monotonic_now_ms=NOW)["status"] == "unavailable"
    assert cache.refresh(NOW, monotonic_now_ms=NOW)
    status = cache.status(NOW, monotonic_now_ms=NOW)
    assert status["status"] == "fresh"
    assert status["error_code"] == "partial_response"
    assert status["values"]["precipitation_mm"] is None
    # Provider age alone can expire while fetch time is only 15 minutes old.
    assert cache.status(NOW + 900_000, monotonic_now_ms=NOW + 900_000)["status"] == "fresh"
    assert cache.status(NOW + 900_001, monotonic_now_ms=NOW + 900_001)["status"] == "stale"
    assert cache.status(NOW - 1, monotonic_now_ms=NOW + 900_002)["error_code"] == "clock_error"

    # Retrieval age can independently expire while model valid time is younger.
    later = WeatherCache(LOCATION, fetch=lambda _: provider_fixture(NOW + 900_000))
    assert later.refresh(NOW, monotonic_now_ms=NOW)
    assert later.status(NOW + 1_800_000, monotonic_now_ms=NOW + 1_800_000)["status"] == "fresh"
    assert later.status(NOW + 1_800_001, monotonic_now_ms=NOW + 1_800_001)["status"] == "stale"


def test_weather_retry_backoff_preserves_cache_and_no_fetch_on_status():
    responses = iter(
        [
            provider_fixture(),
            WeatherFetchError("timeout"),
            WeatherFetchError("rate_limited", retry_after_s=120),
            provider_fixture(NOW + 1_050_000),
        ]
    )
    calls = []

    def fetch(_config):
        calls.append(True)
        value = next(responses)
        if isinstance(value, Exception):
            raise value
        return value

    cache = WeatherCache(replace(LOCATION, freshness_s=1000), fetch=fetch, jitter_s=no_jitter)
    assert cache.refresh(NOW, monotonic_now_ms=NOW)
    for _ in range(10):
        assert cache.status(NOW + 5_000, monotonic_now_ms=NOW + 5_000)["status"] == "fresh"
    assert len(calls) == 1
    assert not cache.refresh(NOW + 899_999, monotonic_now_ms=NOW + 899_999)
    assert cache.refresh(NOW + 900_000, monotonic_now_ms=NOW + 900_000)
    failed = cache.status(NOW + 900_000, monotonic_now_ms=NOW + 900_000)
    assert failed["status"] == "fresh"
    assert failed["error_code"] == "timeout"
    assert failed["fetched_at_ms"] == NOW
    assert not cache.refresh(NOW + 929_999, monotonic_now_ms=NOW + 929_999)
    assert cache.refresh(NOW + 930_000, monotonic_now_ms=NOW + 930_000)
    assert cache.status(NOW + 1_000_001, monotonic_now_ms=NOW + 1_000_001)["status"] == "stale"
    assert (
        cache.status(NOW + 1_000_001, monotonic_now_ms=NOW + 1_000_001)["error_code"]
        == "rate_limited"
    )
    assert not cache.refresh(NOW + 1_049_999, monotonic_now_ms=NOW + 1_049_999)
    assert cache.refresh(NOW + 1_050_000, monotonic_now_ms=NOW + 1_050_000)
    assert cache.status(NOW + 1_050_000, monotonic_now_ms=NOW + 1_050_000)["error_code"] is None
    assert (
        cache.status(NOW + 1_050_000, monotonic_now_ms=NOW + 1_050_000)["fetched_at_ms"]
        == NOW + 1_050_000
    )
    assert len(calls) == 4


def test_weather_cache_restart_and_location_mode_invalidation(tmp_path):
    first = WeatherCache(
        LOCATION, mode="live", state_dir=tmp_path, fetch=lambda _: provider_fixture()
    )
    first.refresh(NOW, monotonic_now_ms=NOW)
    assert (tmp_path / "weather-cache.json").exists()
    restarted = WeatherCache(LOCATION, mode="live", state_dir=tmp_path)
    assert restarted.status(NOW + 1, monotonic_now_ms=NOW + 1)["values"]["temperature_c"] == 6.4
    assert restarted.status(NOW + 1, monotonic_now_ms=NOW + 1)["status"] == "stale"
    assert restarted.status(NOW + 1_800_001, monotonic_now_ms=NOW + 1_800_001)["status"] == "stale"
    changed = WeatherCache(replace(LOCATION, latitude=50.0), mode="live", state_dir=tmp_path)
    assert changed.status(NOW, monotonic_now_ms=NOW)["values"] is None
    mock = WeatherCache(LOCATION, mode="mock", state_dir=tmp_path)
    assert mock.status(NOW, monotonic_now_ms=NOW)["values"] is None
    (tmp_path / "weather-cache.json").write_text("bad cached JSON")
    corrupt = WeatherCache(LOCATION, mode="live", state_dir=tmp_path)
    assert corrupt.status(NOW, monotonic_now_ms=NOW)["status"] == "unavailable"
    assert corrupt.status(NOW, monotonic_now_ms=NOW)["error_code"] == "cache_io_error"


def test_weather_cache_io_failure_keeps_memory_and_gate_defaults(tmp_path):
    bad_state = tmp_path / "not-a-directory"
    bad_state.write_text("fixture")
    cache = WeatherCache(LOCATION, state_dir=bad_state, fetch=lambda _: provider_fixture())
    assert cache.refresh(NOW, monotonic_now_ms=NOW)
    assert cache.status(NOW, monotonic_now_ms=NOW)["values"]["temperature_c"] == 6.4
    assert cache.status(NOW, monotonic_now_ms=NOW)["error_code"] == "cache_io_error"

    def forbidden(_):
        pytest.fail("disabled/unconfigured weather attempted request")

    assert not WeatherCache(fetch=forbidden).refresh(NOW)
    assert not WeatherCache(replace(LOCATION, enabled=False), fetch=forbidden).refresh(NOW)
    assert not WeatherCache(LOCATION).refresh(NOW)  # transport must be explicit
    assert not WeatherCache(LOCATION, mode="mock", fetch=fetch_open_meteo).refresh(NOW)
    assert WeatherCache(replace(LOCATION, latitude=91)).status(NOW)["status"] == "unconfigured"


def test_weather_overlapping_refresh_does_not_block_status():
    entered, release = threading.Event(), threading.Event()

    def fetch(_):
        entered.set()
        assert release.wait(1.0)
        return provider_fixture()

    cache = WeatherCache(LOCATION, fetch=fetch)
    thread = threading.Thread(target=lambda: cache.refresh(NOW, monotonic_now_ms=NOW), daemon=True)
    thread.start()
    try:
        assert entered.wait(1.0)
        assert cache.status(NOW, monotonic_now_ms=NOW)["status"] == "unavailable"
        assert not cache.refresh(NOW, monotonic_now_ms=NOW)
    finally:
        release.set()
        thread.join(1.0)
    assert not thread.is_alive()
    assert cache.status(NOW, monotonic_now_ms=NOW)["status"] == "fresh"


def test_open_meteo_transport_with_mock_httpx_only(monkeypatch):
    # Exercise HTTP response handling with in-process MockTransport, no sockets.
    import httpx

    real_client = httpx.AsyncClient
    requests = []

    def handler(request):
        requests.append(request)
        return httpx.Response(200, json=provider_fixture())

    monkeypatch.setattr(
        httpx,
        "AsyncClient",
        lambda **kw: real_client(transport=httpx.MockTransport(handler), **kw),
    )
    payload = fetch_open_meteo(LOCATION)
    assert payload["current"]["temperature_2m"] == 6.4
    assert len(requests) == 1
    assert requests[0].url.host == "api.open-meteo.com"
    assert requests[0].url.scheme == "https"

    monkeypatch.setattr(
        httpx,
        "AsyncClient",
        lambda **kw: real_client(
            transport=httpx.MockTransport(
                lambda _: httpx.Response(429, headers={"Retry-After": "123"})
            ),
            **kw,
        ),
    )
    with pytest.raises(WeatherFetchError) as raised:
        fetch_open_meteo(LOCATION)
    assert raised.value.code == "rate_limited"
    assert raised.value.retry_after_s == 123


def test_mqtt_exact_five_topics_raw_payload_and_prefix():
    messages = [
        *map_sample(raw_event(), "ETV2628", "04"),
        *map_sample(raw_event("bme280"), "ETV2628", "04"),
    ]
    assert [(m.topic, m.payload) for m in messages] == [
        ("ETV2628/04/dht22/temperatur", b"21.5"),
        ("ETV2628/04/dht22/luftfeuchte", b"48.2"),
        ("ETV2628/04/bme280/temperatur", b"21.7"),
        ("ETV2628/04/bme280/luftfeuchte", b"47.9"),
        ("ETV2628/04/bme280/luftdruck", b"1013.2"),
    ]
    assert map_sample(raw_event(), "klasse", "04")[0].topic == "klasse/04/dht22/temperatur"
    assert map_sample(raw_event(), "klasse", "08")[0].topic == "klasse/08/dht22/temperatur"
    assert not map_sample(raw_event(mode="mock"), "ETV2628", "04")
    with pytest.raises(ValueError):
        map_sample(raw_event(), "ETV2628/+", "04")
    with pytest.raises(ValueError):
        map_sample(raw_event(), "ETV2628", " 04")
    with pytest.raises(ValueError):
        map_sample(raw_event(), "ETV2628", 4)  # a number would lose the leading zero


def test_mqtt_partial_wrong_unit_invalid_duplicate_and_unknown_metrics():
    event = raw_event("bme280")
    event["sample"]["status"] = "partial"
    event["sample"]["measurements"][1].update(value=None, quality="unavailable")
    assert [m.metric for m in map_sample(event, "ETV2628", "04")] == [
        "temperature_c",
        "pressure_hpa",
    ]
    event["sample"]["measurements"][2]["unit"] = "Pa"
    assert [m.metric for m in map_sample(event, "ETV2628", "04")] == ["temperature_c"]
    event["sample"]["measurements"][0]["value"] = True
    assert not map_sample(event, "ETV2628", "04")
    original = raw_event()
    duplicate = deepcopy(original)
    duplicate["sample"]["measurements"].append(duplicate["sample"]["measurements"][0])
    assert not map_sample(duplicate, "ETV2628", "04")
    extra = deepcopy(original)
    extra["sample"]["measurements"].append(
        {"metric": "co2_ppm", "unit": "ppm", "quality": "valid", "value": 500}
    )
    assert len(map_sample(extra, "ETV2628", "04")) == 2


def test_mqtt_no_factory_or_unconfirmed_config_never_connects():
    # Project group "04" is known, but must be explicitly configured at deployment.
    # No school publisher or default group may be enabled merely by that fact.
    assert MQTTConfig().group_id is None
    assert MQTTConfig().enabled is False
    assert MQTTConfig().school_config_confirmed is False

    def forbidden(_):
        pytest.fail("disabled/unconfirmed/mock MQTT factory invoked")

    for config, mode in [
        (MQTTConfig(), "live"),
        (replace(MQTT, school_config_confirmed=False), "live"),
        (replace(MQTT, group_id=None), "live"),
        (replace(MQTT, tls=False), "live"),
        (
            replace(MQTT, tls=False, allow_plaintext=True, username="fixture-user"),
            "live",
        ),
        (MQTT, "mock"),
    ]:
        pub = publisher(forbidden, config=config, mode=mode)
        pub.step(NOW, monotonic_now_ms=NOW)
        assert pub.offer(raw_event(), NOW, monotonic_now_ms=NOW, expected_epoch=0) == 0
        assert pub.status()["status"] in ("disabled", "unconfigured")
        assert pub.status()["last_attempt_at_ms"] is None
        assert pub.status()["skipped_count"] == 0
    absent = MQTTPublisher(MQTT, mode="live")
    absent.step(NOW, monotonic_now_ms=NOW)
    assert absent.status()["status"] == "unconfigured"


def test_mqtt_connection_ack_and_raw_send():
    fake = FakeMQTT()
    pub = publisher(lambda _: fake)
    assert pub.status()["status"] == "connecting"
    assert pub.offer(raw_event(), NOW, monotonic_now_ms=NOW, expected_epoch=0) == 0
    assert pub.status()["skipped_count"] == 2
    pub.step(NOW, monotonic_now_ms=NOW)
    assert pub.status()["status"] == "connected"
    assert pub.status()["last_attempt_at_ms"] is None
    assert pub.status()["last_ack_at_ms"] is None
    assert pub.offer(raw_event(), NOW, monotonic_now_ms=NOW, expected_epoch=0) == 2
    assert fake.published == []
    pub.step(NOW + 1, monotonic_now_ms=NOW + 1)
    pub.step(NOW + 2, monotonic_now_ms=NOW + 2)
    assert fake.published == [
        ("ETV2628/04/dht22/temperatur", b"21.5", 1, False),
        ("ETV2628/04/dht22/luftfeuchte", b"48.2", 1, False),
    ]
    assert pub.status()["last_attempt_at_ms"] == NOW + 2
    assert pub.status()["last_ack_at_ms"] == NOW + 2
    pub.close()
    assert fake.disconnect_count == 1


def test_mqtt_failure_backoff_fresh_connection_and_no_replay():
    refused = FakeMQTT(connect_error="auth_error")
    first = FakeMQTT()
    recovered = FakeMQTT()
    clients = iter([refused, first, recovered])
    factory_calls = []

    def factory(_):
        factory_calls.append(True)
        return next(clients)

    pub = publisher(factory)
    pub.step(NOW, monotonic_now_ms=NOW)
    assert pub.status()["status"] == "error"
    assert pub.status()["last_error_code"] == "auth_error"
    pub.step(NOW + 999, monotonic_now_ms=NOW + 999)
    assert len(factory_calls) == 1
    pub.step(NOW + 1000, monotonic_now_ms=NOW + 1000)
    assert pub.status()["status"] == "connected"
    assert (
        pub.offer(
            raw_event(at_ms=NOW + 1000), NOW + 1000, monotonic_now_ms=NOW + 1000, expected_epoch=0
        )
        == 2
    )
    pub.step(NOW + 1001, monotonic_now_ms=NOW + 1001)
    assert pub.status()["last_ack_at_ms"] == NOW + 1001
    # The second old queued metric must be dropped, not replayed.
    first.connected = False
    pub.step(NOW + 1002, monotonic_now_ms=NOW + 1002)
    assert pub.status()["status"] == "disconnected"
    assert pub.status()["last_ack_at_ms"] == NOW + 1001
    assert pub.status()["skipped_count"] == 1
    assert first.disconnect_count == 1
    assert (
        pub.offer(
            raw_event("bme280", at_ms=NOW + 1002),
            NOW + 1002,
            monotonic_now_ms=NOW + 1002,
            expected_epoch=0,
        )
        == 0
    )
    assert pub.status()["skipped_count"] == 4
    pub.step(NOW + 2001, monotonic_now_ms=NOW + 2001)
    assert len(factory_calls) == 2
    pub.step(NOW + 2002, monotonic_now_ms=NOW + 2002)
    assert len(factory_calls) == 3
    pub.step(NOW + 2003, monotonic_now_ms=NOW + 2003)
    assert recovered.published == []
    assert (
        pub.offer(
            raw_event(at_ms=NOW + 2003), NOW + 2003, monotonic_now_ms=NOW + 2003, expected_epoch=0
        )
        == 2
    )
    pub.step(NOW + 2004, monotonic_now_ms=NOW + 2004)
    assert recovered.published == [("ETV2628/04/dht22/temperatur", b"21.5", 1, False)]
    pub.close()


def test_mqtt_queue_bound_expiry_and_ack_timeout():
    timed_out = FakeMQTT(ack=False)
    pub = publisher(lambda _: timed_out, config=replace(MQTT, queue_size=1))
    pub.step(NOW, monotonic_now_ms=NOW)
    assert pub.offer(raw_event(), NOW, monotonic_now_ms=NOW, expected_epoch=0) == 1
    assert pub.status()["skipped_count"] == 1
    assert pub.status()["last_error_code"] == "queue_full"
    pub.step(NOW + 60_001, monotonic_now_ms=NOW + 60_001)  # expired while queued, no send
    assert timed_out.published == []
    assert pub.status()["skipped_count"] == 2
    assert (
        pub.offer(
            raw_event(at_ms=NOW), NOW + 60_001, monotonic_now_ms=NOW + 60_001, expected_epoch=0
        )
        == 0
    )
    assert pub.status()["skipped_count"] == 4
    assert (
        pub.offer(
            raw_event(at_ms=NOW + 60_001),
            NOW + 60_001,
            monotonic_now_ms=NOW + 60_001,
            expected_epoch=0,
        )
        == 1
    )
    pub.step(NOW + 60_002, monotonic_now_ms=NOW + 60_002)  # attempted, but no matching ACK
    assert len(timed_out.published) == 1
    assert pub.status()["last_attempt_at_ms"] == NOW + 60_002
    assert pub.status()["last_ack_at_ms"] is None
    assert pub.status()["last_error_code"] == "ack_timeout"
    assert pub.status()["status"] == "disconnected"
    assert pub.status()["skipped_count"] == 6
    pub.close()


def test_mqtt_inflight_transport_does_not_block_collector_or_fake_ack():
    entered, release = threading.Event(), threading.Event()
    fake = FakeMQTT(publish_entered=entered, publish_release=release)
    pub = publisher(lambda _: fake)
    pub.step(NOW, monotonic_now_ms=NOW)
    assert pub.offer(raw_event(), NOW, monotonic_now_ms=NOW, expected_epoch=0) == 2
    thread = threading.Thread(
        target=lambda: pub.step(NOW + 1, monotonic_now_ms=NOW + 1), daemon=True
    )
    thread.start()
    try:
        assert entered.wait(1.0)
        assert pub.status()["last_attempt_at_ms"] == NOW + 1
        assert pub.status()["last_ack_at_ms"] is None
        # While transport is waiting, another collector event can enqueue.
        assert (
            pub.offer(raw_event("bme280"), NOW + 1, monotonic_now_ms=NOW + 1, expected_epoch=0) == 3
        )
    finally:
        release.set()
        thread.join(1.0)
    assert not thread.is_alive()
    assert pub.status()["last_ack_at_ms"] == NOW + 1
    pub.close()


def test_runtime_workers_independent_when_external_weather_stalls(tmp_path):
    entered, release = threading.Event(), threading.Event()
    mqtt_connected = threading.Event()
    mqtt_published = threading.Event()

    class NotifyingMQTT(FakeMQTT):
        def connect(self):
            result = super().connect()
            mqtt_connected.set()
            return result

        def publish(self, *args, **kwargs):
            result = super().publish(*args, **kwargs)
            mqtt_published.set()
            return result

    fake = NotifyingMQTT()

    def weather_fetch(_):
        entered.set()
        assert release.wait(2.0)
        raise WeatherFetchError("timeout")

    runtime = make_integrations(
        "live",
        tmp_path,
        weather_config=LOCATION,
        mqtt_config=MQTT,
        weather_fetch=weather_fetch,
        mqtt_client_factory=lambda _: fake,
        clock=lambda: NOW,
        monotonic=lambda: NOW,
    )
    runtime.mqtt.set_local_clock_state(0, True)  # fake-only fixture signal
    runtime.start()
    try:
        assert entered.wait(1.0)
        assert mqtt_connected.wait(1.0)
        # Connect callback may precede the status lock update by a few operations.
        deadline = threading.Event()
        for _ in range(100):
            if runtime.get_mqtt_status()["status"] == "connected":
                break
            deadline.wait(0.01)
        assert runtime.get_weather_status(NOW)["status"] == "unavailable"
        # The production runtime is intentionally unmodified: unscoped raw
        # ingress cannot gain epoch authority. Explicit fake producer admission
        # is still serviced by its independent worker.
        assert runtime.enqueue_sample(raw_event()) == 0
        assert runtime.mqtt.offer(raw_event(), expected_epoch=0) == 2
        assert mqtt_published.wait(1.0)
        release.set()
        for _ in range(100):
            if runtime.get_weather_status(NOW)["error_code"] == "timeout":
                break
            deadline.wait(0.01)
        assert runtime.get_weather_status(NOW)["error_code"] == "timeout"
    finally:
        release.set()
        assert runtime.stop(timeout_s=2.0)
    assert runtime.get_mqtt_status()["last_ack_at_ms"] == NOW


def test_paho_adapter_lazy_real_factory_isolated_stub(monkeypatch):
    import paho.mqtt.client as paho

    instances = []

    class StubInfo:
        rc = paho.MQTT_ERR_SUCCESS

        def wait_for_publish(self, timeout):
            assert timeout == MQTT.ack_timeout_s

        def is_published(self):
            return True

    class StubPaho:
        def __init__(self, **kwargs):
            instances.append(self)
            self.options = kwargs
            self.active = False
            self.sent = []
            self.tls_insecure = None

        def tls_set(self, *, ca_certs):
            assert ca_certs is None

        def tls_insecure_set(self, value):
            self.tls_insecure = value

        def connect(self, host, port, keepalive):
            assert host == "fixture.invalid" and port == 8883
            self.active = True
            return paho.MQTT_ERR_SUCCESS

        def loop_start(self):
            self.on_connect(self, None, None, 0, None)
            return paho.MQTT_ERR_SUCCESS

        def is_connected(self):
            return self.active

        def publish(self, topic, payload, *, qos, retain):
            self.sent.append((topic, payload, qos, retain))
            return StubInfo()

        def disconnect(self):
            self.active = False

        def loop_stop(self):
            pass

    monkeypatch.setattr(paho, "Client", StubPaho)
    client = make_paho_client(MQTT)
    assert client.connect()
    assert client.publish("fixture/topic", b"12.5", qos=1, retain=False, timeout_s=10.0)
    assert instances[0].options["clean_session"] is True
    assert instances[0].options["reconnect_on_failure"] is False
    assert instances[0].tls_insecure is False
    assert instances[0].sent == [("fixture/topic", b"12.5", 1, False)]
    client.disconnect()
    assert not client.is_connected()


def test_runtime_stop_is_bounded_and_discards_late_weather_result(tmp_path):
    entered, release = threading.Event(), threading.Event()

    def slow_provider(_):
        entered.set()
        assert release.wait(2.0), "fixture provider not released"
        return provider_fixture()

    runtime = make_integrations(
        "mock",
        tmp_path,
        weather_config=LOCATION,
        weather_fetch=slow_provider,
        clock=lambda: NOW,
        monotonic=lambda: NOW,
    )
    runtime.start()
    try:
        assert entered.wait(1.0)
        # Worker is still held by the fake provider, not the shutdown caller.
        assert runtime.stop(timeout_s=0.01) is False
        assert runtime.get_weather_status(NOW)["status"] == "unavailable"
    finally:
        release.set()
        assert runtime.stop(timeout_s=2.0)
    assert runtime.get_weather_status(NOW)["values"] is None
    assert not (tmp_path / "weather-cache.json").exists()


@pytest.mark.integration
def test_actual_api_default_status_matches_integration_contract(tmp_path):
    """Exercise the ordinary ASGI entrypoint without sockets or real hardware."""
    from fastapi.testclient import TestClient

    from smart_classroom.app import create_app
    from smart_classroom.settings import AppConfig

    with TestClient(create_app(AppConfig(mode="mock", state_dir=tmp_path))) as client:
        response = client.get("/api/v1/status")
        assert response.status_code == 200
        status = response.json()
        assert status["mode"] == "mock"
        assert status["weather"] == weather_status()
        assert status["health"]["mqtt"] == mqtt_status()
        assert {sample["sensor_id"] for sample in status["sensors"]} == {"dht22", "bme280"}
