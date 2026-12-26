"""Check actual mock application/frontend entrypoint with isolated in-process state (not a browser)."""

import math
from pathlib import Path
from tempfile import TemporaryDirectory

from fastapi.testclient import TestClient

from smart_classroom.app import create_app
from smart_classroom.settings import AppConfig


def main() -> None:
    with TemporaryDirectory(prefix="classpi-ui-smoke-") as directory:
        app = create_app(AppConfig(mode="mock", state_dir=Path(directory), admin_token=None))
        with TestClient(app, client=("127.0.0.1", 12345)) as client:
            home = client.get("/")
            css = client.get("/assets/dashboard.css")
            script = client.get("/assets/dashboard.js")
            locale = client.get("/assets/locale.js")
            assert all(response.status_code == 200 for response in (home, css, script, locale))
            assert all(
                client.get("/assets/fonts/" + name).status_code == 200
                for name in (
                    "IBMPlexSans_400Regular.ttf",
                    "IBMPlexSans_700Bold.ttf",
                    "SpaceGrotesk_400Regular.ttf",
                    "SpaceGrotesk_700Bold.ttf",
                )
            )
            assert "classpi.ui-language" in locale.text
            assert "/assets/dashboard.js" in home.text and "renderVentilation" in script.text
            assert client.get("/assets/../tests/logic-test.cjs").status_code != 200
            assert (
                client.get("/assets/../tests/fixtures/current-source-time-quality.json").status_code
                != 200
            )
            status = client.get("/api/v1/status")
            assert status.status_code == 200
            data = status.json()
            assert data["mode"] == "mock"
            assert {sample["sensor_id"] for sample in data["sensors"]} == {"dht22", "bme280"}
            assert data["led"]["write_status"] == "simulated"
            assert data["weather"]["status"] == "unconfigured"
            assert data["health"]["mqtt"]["status"] == "disabled"
            source_health = data["health"]["sensors"]
            if any("current" in item for item in source_health):
                assert all(
                    isinstance(item["current"]["usable"], bool)
                    and "fault_code" in item["current"]
                    and "checked_at_ms" in item["current"]
                    for item in source_health
                )
            settings = client.get("/api/v1/settings")
            assert settings.status_code == 200 and not settings.json()["writes_enabled"]
            end = data["server_time_ms"] + 1
            history = client.get(
                "/api/v1/history",
                params={
                    "metric": "temperature_c",
                    "sensor_ids": "dht22,bme280",
                    "from_ms": end - 86_400_000,
                    "to_ms": end,
                    "bucket_ms": "auto",
                },
            )
            assert history.status_code == 200
            stream = history.json()
            assert stream["mode"] == "mock" and stream["unit"] == "°C"
            assert {series["sensor_id"] for series in stream["series"]} == {"dht22", "bme280"}
            expected = math.ceil((stream["to_ms"] - stream["from_ms"]) / stream["bucket_ms"])
            assert all(
                len(series["points"]) == expected <= 1000
                and sum(point["count"] for point in series["points"]) == series["summary"]["count"]
                for series in stream["series"]
            )
            if "time_quality" in stream:
                quality = stream["time_quality"]
                assert quality["policy"] == "local-time-v2"
                assert {item["sensor_id"] for item in quality["series"]} == {"dht22", "bme280"}
                for series in stream["series"]:
                    item = next(
                        q for q in quality["series"] if q["sensor_id"] == series["sensor_id"]
                    )
                    assert len(item["quarantined_per_bucket"]) == expected
                    assert len(item["legacy_or_imported_per_bucket"]) == expected
                    assert sum(item["quarantined_per_bucket"]) == item["quarantined_count"]
                    assert (
                        sum(item["legacy_or_imported_per_bucket"])
                        == item["legacy_or_imported_count"]
                    )
            mutation = client.patch(
                "/api/v1/settings",
                json={
                    "revision": settings.json()["revision"],
                    "ventilation": {"temperature_yellow_c": 25},
                },
            )
            assert mutation.status_code == 403
            print(
                "PASS: actual mock FastAPI entrypoint, / and local assets 200, independent sensor "
                f"IDs and simulated LED, {expected} bounded aligned buckets, weather unconfigured/"
                "MQTT disabled, settings write denied without configured admin."
            )


if __name__ == "__main__":
    main()
