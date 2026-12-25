from smart_classroom.models import SENSOR_REGISTRY, failed_sample
from smart_classroom.settings import DEFAULT_VENTILATION
from smart_classroom.ventilation import VentilationEngine, source_health

STALE = 180_000
T0 = 1_000_000


def samples(a_temp=21, b_temp=21, a_humidity=48, b_humidity=48, *, time=T0, pressure=1013):
    result = {}
    for sid, values in (
        ("dht22", (a_temp, a_humidity)),
        ("bme280", (b_temp, b_humidity, pressure)),
    ):
        metrics = [
            {
                "metric": name,
                "value": value,
                "unit": fields[0],
                "quality": "valid" if value is not None else "unavailable",
            }
            for (name, fields), value in zip(SENSOR_REGISTRY[sid].items(), values, strict=True)
        ]
        n = sum(m["quality"] == "valid" for m in metrics)
        result[sid] = {
            "sensor_id": sid,
            "captured_at_ms": time,
            "status": "ok" if n == len(metrics) else "partial" if n else "error",
            "measurements": metrics,
            "error_code": None if n == len(metrics) else "read_error",
        }
    return result


def last_valid(values):
    return {
        (sid, m["metric"]): sample["captured_at_ms"]
        for sid, sample in values.items()
        for m in sample["measurements"]
        if m["quality"] == "valid"
    }


def evaluate(engine, values, now=T0, prior=None):
    return engine.evaluate(
        values, last_valid(values) if prior is None else prior, DEFAULT_VENTILATION, now, STALE
    )


def test_inclusive_thresholds_hysteresis_and_recovery():
    engine = VentilationEngine()
    expected = [
        (23.99, "green"),
        (24, "yellow"),
        (28, "red"),
        (27.5, "red"),
        (27.49, "yellow"),
        (23.5, "yellow"),
        (23.49, "green"),
    ]
    for value, level in expected:
        decision = evaluate(engine, samples(value, value))
        assert decision["desired_level"] == level
        assert decision["quality"] == "fresh" and decision["reasons"]
    assert evaluate(engine, samples(a_humidity=70, b_humidity=70))["desired_level"] == "red"


def test_max_per_sensor_no_fusion_and_disagreement():
    engine = VentilationEngine()
    decision = evaluate(engine, samples(22, 24))
    assert decision["desired_level"] == "yellow" and decision["quality"] == "fresh"
    assert any(
        r["code"] == "threshold_yellow" and r["sensor_ids"] == ["bme280"] and r["value"] == 24
        for r in decision["reasons"]
    )
    engine.reset()
    assert evaluate(engine, samples(20, 22))["quality"] == "fresh"
    disagreement = evaluate(engine, samples(20, 22.01))
    assert disagreement["quality"] == "degraded" and disagreement["desired_level"] == "yellow"
    assert any(r["code"] == "sensor_disagreement" for r in disagreement["reasons"])


def test_freshness_boundary_and_unknown_caution():
    engine = VentilationEngine()
    values = samples()
    assert evaluate(engine, values, T0 + STALE)["desired_level"] == "green"
    expired = evaluate(engine, values, T0 + STALE + 1)
    assert expired["desired_level"] == "yellow" and expired["quality"] == "stale"
    assert evaluate(engine, {}, T0)["quality"] == "unavailable"
    assert evaluate(engine, {}, T0)["desired_level"] == "yellow"


def test_recent_failed_attempt_never_uses_last_good_and_known_red_not_masked():
    engine = VentilationEngine()
    old = samples()
    prior = last_valid(old)
    current = {
        "dht22": failed_sample("dht22", T0 + 1000, "timeout"),
        "bme280": failed_sample("bme280", T0 + 1000, "read_error"),
    }
    decision = evaluate(engine, current, T0 + 1000, prior)
    assert decision["quality"] == "unavailable" and decision["desired_level"] == "yellow"
    health = source_health(current, prior, T0 + 1000, STALE)
    assert health[0]["freshness"] == "fresh"  # historical recency, current sample is failed
    assert health[0]["last_attempt_at_ms"] == T0 + 1000
    assert health[0]["last_valid_at_ms"] == T0
    red = samples(b_temp=29, b_humidity=75, time=T0 + 1000)
    red["dht22"] = current["dht22"]
    decision = evaluate(engine, red, T0 + 1000, {**prior, **last_valid(red)})
    assert decision["quality"] == "degraded" and decision["desired_level"] == "red"


def test_pressure_fault_does_not_change_ventilation_and_stale_hysteresis_resets():
    engine = VentilationEngine()
    partial = samples(pressure=None)
    assert partial["bme280"]["status"] == "partial"
    assert evaluate(engine, partial)["quality"] == "fresh"
    assert evaluate(engine, samples(28, 28))["desired_level"] == "red"
    assert evaluate(engine, samples(28, 28), T0 + STALE + 1)["quality"] == "stale"
    assert (
        evaluate(engine, samples(27.5, 27.5, time=T0 + STALE + 2), T0 + STALE + 2)["desired_level"]
        == "yellow"
    )


def test_time_anomaly_not_fresh():
    values = samples(time=T0 + 1)
    decision = evaluate(VentilationEngine(), values, T0)
    assert decision["quality"] == "stale" and decision["desired_level"] == "yellow"
