from concurrent.futures import ThreadPoolExecutor

import pytest
from fastapi.testclient import TestClient

from smart_classroom.app import create_app
from smart_classroom.collector import NullIntegrations
from smart_classroom.sensors import make_mock_sensors
from smart_classroom.settings import AppConfig


class Clock:
    def __init__(self, value=1_798_218_000_000):
        self.value = value
        self.mono = 0

    def advance(self, span):
        self.value += span
        self.mono += span

    def monotonic(self):
        return self.mono

    def __call__(self):
        return self.value


class RecordingIntegration(NullIntegrations):
    def __init__(self):
        super().__init__()
        self.events = []
        self.started = self.stopped = False

    def start(self):
        self.started = True

    def stop(self):
        self.stopped = True

    def enqueue_sample(self, event, *, expected_epoch=None):
        self.events.append(event)


def local_client(app):
    return TestClient(app, client=("127.0.0.1", 50000), base_url="http://127.0.0.1")


def config(tmp_path, token=None):
    return AppConfig(state_dir=tmp_path / "state", web_dir=tmp_path / "web", admin_token=token)


def test_lifespan_default_mock_status_static_and_get_stability(tmp_path):
    cfg = config(tmp_path)
    (cfg.web_dir / "assets").mkdir(parents=True)
    (cfg.web_dir / "index.html").write_text("<h1>Test dashboard</h1>", encoding="utf-8")
    (cfg.web_dir / "assets" / "dashboard.css").write_text("body {}", encoding="utf-8")
    (cfg.web_dir / "private.txt").write_text("not served", encoding="utf-8")
    clock = Clock()
    app = create_app(cfg, clock_ms=clock, monotonic_clock_ms=clock.monotonic)
    with local_client(app) as client:
        response = client.get("/api/v1/status")
        assert response.status_code == 200 and response.headers["cache-control"] == "no-store"
        body = response.json()
        assert body["mode"] == "mock"
        assert [s["sensor_id"] for s in body["sensors"]] == ["dht22", "bme280"]
        assert [len(s["measurements"]) for s in body["sensors"]] == [2, 3]
        assert body["ventilation"]["desired_level"] == "green"
        assert body["led"]["write_status"] == "simulated"
        assert body["led"]["decision_id"] == body["ventilation"]["decision_id"]
        assert body["weather"]["status"] == "unconfigured"
        assert body["health"]["mqtt"]["status"] == "disabled"
        assert (
            client.get("/api/v1/status").json()["ventilation"]["decision_id"]
            == body["ventilation"]["decision_id"]
        )
        assert "Test dashboard" in client.get("/").text
        assert client.get("/assets/dashboard.css").status_code == 200
        assert client.get("/private.txt").status_code == 404
        assert client.get("/api/v1/unknown").json()["error"]["code"] == "not_found"
        assert client.post("/api/v1/status").json()["error"]["code"] == "method_not_allowed"


def test_api_history_after_restart_and_no_read_on_get(tmp_path):
    clock = Clock()
    cfg = config(tmp_path)
    integration = RecordingIntegration()
    app = create_app(
        cfg,
        clock_ms=clock,
        monotonic_clock_ms=clock.monotonic,
        integrations_factory=lambda: integration,
    )
    begin = clock()
    with local_client(app) as client:
        assert integration.started and len(integration.events) == 2
        for _ in range(3):
            assert client.get("/api/v1/status").status_code == 200
        assert len(integration.events) == 2  # no new acquisition from GET
        assert all(e["mode"] == "mock" for e in integration.events)
    assert integration.stopped
    clock.advance(60_000)
    reopened = create_app(cfg, clock_ms=clock, monotonic_clock_ms=clock.monotonic)
    with local_client(reopened) as client:
        response = client.get(
            "/api/v1/history",
            params={
                "metric": "temperature_c",
                "from_ms": begin,
                "to_ms": begin + 120_000,
                "bucket_ms": 60_000,
            },
        )
        assert response.status_code == 200
        for series in response.json()["series"]:
            assert series["summary"]["count"] == 2
            assert [point["count"] for point in series["points"]] == [1, 1]
        assert client.get("/api/v1/history?metric=temperature_c").status_code == 422
        assert (
            client.get("/api/v1/history?metric=temperature_c&metric=humidity_pct").status_code
            == 422
        )


def test_time_expiry_without_new_sample_is_one_transition(tmp_path):
    clock = Clock()
    app = create_app(config(tmp_path), clock_ms=clock, monotonic_clock_ms=clock.monotonic)
    with local_client(app) as client:
        first = client.get("/api/v1/status").json()
        clock.advance(180_000)
        boundary = client.get("/api/v1/status").json()
        assert boundary["ventilation"]["decision_id"] == first["ventilation"]["decision_id"]
        clock.advance(1)
        stale = client.get("/api/v1/status").json()
        assert stale["ventilation"]["quality"] == "stale"
        assert stale["ventilation"]["desired_level"] == "yellow"
        assert stale["ventilation"]["decision_id"] != first["ventilation"]["decision_id"]
        assert (
            client.get("/api/v1/status").json()["ventilation"]["decision_id"]
            == stale["ventilation"]["decision_id"]
        )


def test_settings_security_and_revision_atomicity(tmp_path):
    cfg = config(tmp_path, token="test-only-token")
    headers = {"Authorization": "Bearer test-only-token"}
    clock = Clock()
    with local_client(
        create_app(cfg, clock_ms=clock, monotonic_clock_ms=clock.monotonic)
    ) as client:
        initial = client.get("/api/v1/settings").json()
        assert initial["writes_enabled"] and initial["revision"] == 0
        body = {"revision": 0, "ventilation": {"temperature_yellow_c": 25}}
        assert client.patch("/api/v1/settings", json=body).status_code == 401
        assert (
            client.patch(
                "/api/v1/settings", json=body, headers={"Authorization": "Bearer bad"}
            ).status_code
            == 401
        )
        assert client.patch("/api/v1/settings", content="bad", headers=headers).status_code == 415
        assert (
            client.patch(
                "/api/v1/settings",
                content="{bad",
                headers={**headers, "Content-Type": "application/json"},
            ).status_code
            == 400
        )
        assert (
            client.patch(
                "/api/v1/settings",
                content='{"revision":0,"revision":0,"ventilation":{}}',
                headers={**headers, "Content-Type": "application/json"},
            ).status_code
            == 400
        )
        invalid = client.patch(
            "/api/v1/settings",
            headers=headers,
            json={
                "revision": 0,
                "ventilation": {"temperature_red_c": 20, "humidity_yellow_pct": 66},
            },
        )
        assert invalid.status_code == 422 and invalid.json()["error"]["fields"]
        assert client.get("/api/v1/settings").json() == initial
        before = client.get("/api/v1/status").json()["ventilation"]["decision_id"]
        response = client.patch("/api/v1/settings", headers=headers, json=body)
        assert response.status_code == 200
        assert response.json()["revision"] == 1
        assert response.json()["ventilation"]["temperature_yellow_c"] == 25
        conflict = client.patch("/api/v1/settings", headers=headers, json=body)
        assert conflict.status_code == 409 and conflict.json()["error"]["current_revision"] == 1
        status = client.get("/api/v1/status").json()
        assert status["settings_revision"] == 1 and status["ventilation"]["decision_id"] != before
        assert "test-only-token" not in repr(cfg)
    # Restart persistence.
    with local_client(
        create_app(cfg, clock_ms=clock, monotonic_clock_ms=clock.monotonic)
    ) as client:
        assert client.get("/api/v1/settings").json()["ventilation"]["temperature_yellow_c"] == 25


def test_nonloopback_cannot_enable_writes_even_with_forwarded_header(tmp_path):
    cfg = config(tmp_path, token="test-only-token")
    app = create_app(cfg)
    with TestClient(app, client=("192.0.2.10", 12345), base_url="http://192.0.2.1") as client:
        assert client.get("/api/v1/settings").json()["writes_enabled"] is False
        result = client.patch(
            "/api/v1/settings",
            json={"revision": 0, "ventilation": {"temperature_yellow_c": 25}},
            headers={"Authorization": "Bearer test-only-token", "X-Forwarded-For": "127.0.0.1"},
        )
        assert result.status_code == 403
        assert result.json()["error"]["code"] == "settings_write_disabled"
        assert client.get("/api/v1/settings").json()["revision"] == 0


def test_default_writes_disabled_even_locally(tmp_path):
    with local_client(create_app(config(tmp_path))) as client:
        assert client.get("/api/v1/settings").json()["writes_enabled"] is False
        result = client.patch(
            "/api/v1/settings", json={"revision": 0, "ventilation": {"temperature_yellow_c": 25}}
        )
        assert result.status_code == 403


def test_concurrent_patch_loser_does_not_overwrite(tmp_path):
    cfg = config(tmp_path, token="test-only-token")
    with local_client(create_app(cfg)) as client:

        def update(value):
            return client.patch(
                "/api/v1/settings",
                headers={"Authorization": "Bearer test-only-token"},
                json={"revision": 0, "ventilation": {"temperature_yellow_c": value}},
            )

        with ThreadPoolExecutor(max_workers=2) as pool:
            responses = list(pool.map(update, (25, 26)))
        assert sorted(r.status_code for r in responses) == [200, 409]
        winner = next(r.json() for r in responses if r.status_code == 200)
        assert client.get("/api/v1/settings").json() == winner


def test_integration_fault_does_not_stop_local_collecting(tmp_path):
    class Faulty(NullIntegrations):
        def enqueue_sample(self, event, *, expected_epoch=None):
            raise RuntimeError("untrusted integration text")

        def get_weather_status(self, now_ms=None):
            raise RuntimeError("untrusted integration text")

        def get_mqtt_status(self):
            raise RuntimeError("untrusted integration text")

    with local_client(create_app(config(tmp_path), integrations_factory=Faulty)) as client:
        status = client.get("/api/v1/status").json()
        assert len(status["sensors"]) == 2 and status["health"]["storage"]["status"] == "ok"
        assert status["health"]["collector"]["status"] == "running"
        assert status["ventilation"]["desired_level"] == "green"
        assert status["weather"]["status"] == "unavailable"
        assert status["health"]["mqtt"]["status"] == "error"
        assert "untrusted integration text" not in str(status)


def test_malformed_adapter_does_not_forge_data_or_stop_other_sensor(tmp_path):
    clock = Clock()

    class BadSensor:
        sensor_id = "dht22"

        def read(self):
            return {"sensor_id": "dht22", "fake": True}

    def factory():
        return [BadSensor(), make_mock_sensors(clock_ms=clock)[1]]

    with local_client(
        create_app(
            config(tmp_path),
            sensors_factory=factory,
            clock_ms=clock,
            monotonic_clock_ms=clock.monotonic,
        )
    ) as client:
        status = client.get("/api/v1/status").json()
        assert [s["sensor_id"] for s in status["sensors"]] == ["bme280"]
        assert status["health"]["collector"]["status"] == "degraded"
        assert status["ventilation"]["quality"] == "degraded"
        assert status["ventilation"]["desired_level"] == "yellow"


def test_led_failure_separate_from_recommendation(tmp_path):
    class FailedLed:
        def write(self, decision):
            raise RuntimeError("test-only failure")

    with local_client(create_app(config(tmp_path), led_factory=FailedLed)) as client:
        status = client.get("/api/v1/status").json()
        assert status["ventilation"]["desired_level"] == "green"
        assert status["led"]["decision_id"] == status["ventilation"]["decision_id"]
        assert status["led"]["write_status"] == "error"


def test_single_state_directory_collector_lease(tmp_path):
    cfg = config(tmp_path)
    with local_client(create_app(cfg)) as first:
        assert first.get("/api/v1/status").status_code == 200
        with pytest.raises(RuntimeError, match="active collector"):
            with local_client(create_app(cfg)):
                pass
    with local_client(create_app(cfg)) as again:
        assert again.get("/api/v1/status").status_code == 200


def test_live_mode_rejected_before_hardware_access(tmp_path):
    with pytest.raises(ValueError, match="Live mode"):
        create_app(AppConfig(mode="live", state_dir=tmp_path))
