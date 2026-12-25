from copy import deepcopy

import pytest

from smart_classroom.models import (
    SENSOR_REGISTRY,
    ApiError,
    SampleContractError,
    make_event,
    parse_history_query,
)
from smart_classroom.storage import SampleConflict, Storage


def event(sid, timestamp, values, sample_id, mode="mock"):
    metrics = [
        {
            "metric": name,
            "unit": fields[0],
            "value": values.get(name),
            "quality": "valid" if values.get(name) is not None else "unavailable",
        }
        for name, fields in SENSOR_REGISTRY[sid].items()
    ]
    n = sum(m["quality"] == "valid" for m in metrics)
    return make_event(
        {
            "sensor_id": sid,
            "captured_at_ms": timestamp,
            "status": "ok" if n == len(metrics) else "partial" if n else "error",
            "measurements": metrics,
            "error_code": None if n == len(metrics) else "read_error",
        },
        mode,
        sample_id,
    )


def test_durable_raw_faults_mode_isolation_and_idempotency(tmp_path):
    path = tmp_path / "test.sqlite3"
    dht = event("dht22", 1000, {"temperature_c": 21.5, "humidity_pct": 48.2}, "a")
    partial = event("bme280", 1100, {"temperature_c": 21.7, "pressure_hpa": 1013.2}, "b")
    fault = event("dht22", 1200, {}, "c")
    store = Storage(path)
    try:
        assert store.conn.execute("PRAGMA journal_mode").fetchone()[0] == "wal"
        for item in (dht, partial, fault):
            assert store.append_event(item)
        assert not store.append_event(dht)
        changed = deepcopy(dht)
        changed["sample"]["measurements"][0]["value"] = 22
        with pytest.raises(SampleConflict):
            store.append_event(changed)
        assert store.append_event(event("dht22", 1300, {"temperature_c": 40}, "live-a", "live"))
        assert store.latest_samples("mock")["dht22"] == fault["sample"]
        assert store.latest_valid_times("mock")[("dht22", "temperature_c")] == 1000
        assert store.conn.execute("SELECT COUNT(*) FROM measurements").fetchone()[0] == 9
        assert (
            store.conn.execute("SELECT COUNT(*) FROM measurements WHERE value IS NULL").fetchone()[
                0
            ]
            == 4
        )
    finally:
        store.close()
    reopened = Storage(path)
    try:
        assert reopened.latest_samples("mock")["bme280"] == partial["sample"]
        assert reopened.latest_samples("mock")["dht22"] == fault["sample"]
        assert reopened.latest_samples("live")["dht22"]["measurements"][0]["value"] == 40
    finally:
        reopened.close()


def test_malformed_events_never_persist(tmp_path):
    store = Storage(tmp_path / "test.sqlite3")
    try:
        original = event("dht22", 1000, {"temperature_c": 20, "humidity_pct": 40}, "x")
        for value in (True, "20", float("nan"), float("inf"), 99):
            malformed = deepcopy(original)
            malformed["sample"]["measurements"][0]["value"] = value
            with pytest.raises(SampleContractError):
                store.append_event(malformed)
        wrong_unit = deepcopy(original)
        wrong_unit["sample"]["measurements"][0]["unit"] = "F"
        with pytest.raises(SampleContractError):
            store.append_event(wrong_unit)
        missing = deepcopy(original)
        missing["sample"]["measurements"].pop()
        with pytest.raises(SampleContractError):
            store.append_event(missing)
        with pytest.raises(SampleContractError):
            store.append_event(original, expected_mode="live")
        assert store.conn.execute("SELECT COUNT(*) FROM samples").fetchone()[0] == 0
    finally:
        store.close()


def test_exact_bucket_boundary_gap_and_weighted_summary(tmp_path):
    store = Storage(tmp_path / "test.sqlite3")
    try:
        for i, t, value in [
            (0, 999, 19),
            (1, 1000, 10),
            (2, 1999, 20),
            (3, 2000, 30),
            (4, 3000, None),
            (5, 3500, 40),
            (6, 7000, 50),
        ]:
            store.append_event(event("dht22", t, {"temperature_c": value}, str(i)))
        store.append_event(event("bme280", 2000, {"temperature_c": 50}, "b"))
        store.append_event(event("dht22", 2000, {"temperature_c": 80}, "live", "live"))
        query = parse_history_query(
            {"metric": "temperature_c", "from_ms": "1000", "to_ms": "7000", "bucket_ms": "2000"}, 60
        )
        result = store.history("mock", query)
        a, b = result["series"]
        assert result["unit"] == "°C"
        assert a["sensor_id"] == "dht22"
        assert [p["count"] for p in a["points"]] == [3, 1, 0]
        assert a["points"][-1] == {
            "start_ms": 5000,
            "end_ms": 7000,
            "count": 0,
            "min": None,
            "max": None,
            "mean": None,
        }
        assert a["summary"] == {"count": 4, "min": 10, "max": 40, "mean": 25}
        assert b["summary"] == {"count": 1, "min": 50, "max": 50, "mean": 50}
        assert store.history("live", query)["series"][0]["summary"]["mean"] == 80
    finally:
        store.close()


def test_capture_time_not_arrival_order(tmp_path):
    store = Storage(tmp_path / "test.sqlite3")
    try:
        newest = event("dht22", 2000, {"temperature_c": 24}, "new")
        old = event("dht22", 1000, {"temperature_c": 20}, "old")
        tie = event("dht22", 2000, {"temperature_c": 25}, "tie")
        store.append_event(newest)
        store.append_event(old)
        assert store.latest_samples("mock")["dht22"] == newest["sample"]
        store.append_event(tie)
        assert store.latest_samples("mock")["dht22"] == tie["sample"]
    finally:
        store.close()


def test_history_validation_and_bounded_auto():
    base = {"metric": "temperature_c", "from_ms": "1000", "to_ms": str(366 * 86400000 + 1000)}
    query = parse_history_query(base, 60)
    assert 1 <= query.bucket_count <= 500
    assert query.sensor_ids == ("dht22", "bme280")
    pressure = parse_history_query({**base, "metric": "pressure_hpa"}, 60)
    assert pressure.sensor_ids == ("bme280",)
    for overrides in (
        {"bucket_ms": "1000"},
        {"to_ms": str(367 * 86400000 + 1000)},
        {"to_ms": "1000"},
        {"sensor_ids": "dht22,dht22"},
        {"metric": "pressure_hpa", "sensor_ids": "dht22"},
        {"from_ms": "-1"},
        {"bucket_ms": "0"},
    ):
        with pytest.raises(ApiError) as err:
            parse_history_query({**base, **overrides}, 60)
        assert err.value.status == 422


def test_settings_revision_and_invalid_patch_rollback(tmp_path):
    path = tmp_path / "settings.sqlite3"
    store = Storage(path)
    try:
        revision, defaults = store.get_settings()
        assert revision == 0
        new_revision, updated = store.patch_settings(0, {"temperature_yellow_c": 25})
        assert new_revision == 1 and updated["temperature_yellow_c"] == 25
        with pytest.raises(ApiError) as conflict:
            store.patch_settings(0, {"temperature_yellow_c": 23})
        assert conflict.value.status == 409 and conflict.value.current_revision == 1
        with pytest.raises(ApiError) as invalid:
            store.patch_settings(1, {"temperature_red_c": 20, "humidity_yellow_pct": 65})
        assert invalid.value.status == 422
        assert store.get_settings() == (1, updated)
    finally:
        store.close()
    reopened = Storage(path)
    try:
        assert reopened.get_settings() == (1, updated)
        assert defaults["temperature_yellow_c"] == 24
    finally:
        reopened.close()


def test_sparse_long_range_history_does_not_prune_raw(tmp_path):
    store = Storage(tmp_path / "long.sqlite3")
    try:
        # Representative sparse year-long timestamps, not a continuous-year benchmark.
        day_ms = 86_400_000
        for day in range(365):
            store.append_event(event("dht22", day * day_ms, {"temperature_c": 20}, f"day-{day}"))
        query = parse_history_query(
            {
                "metric": "temperature_c",
                "sensor_ids": "dht22",
                "from_ms": "0",
                "to_ms": str(366 * day_ms),
            },
            60,
        )
        history = store.history("mock", query)
        series = history["series"][0]
        assert len(series["points"]) == query.bucket_count <= 500
        assert series["summary"] == {"count": 365, "min": 20, "max": 20, "mean": 20}
        assert sum(p["count"] for p in series["points"]) == 365
        assert store.conn.execute("SELECT COUNT(*) FROM samples").fetchone()[0] == 365
        assert store.conn.execute("SELECT COUNT(*) FROM measurements").fetchone()[0] == 730
    finally:
        store.close()
