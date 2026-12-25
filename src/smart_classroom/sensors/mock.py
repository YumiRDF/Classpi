"""Deterministic adapters implementing the v0.2 sensor/LED contract.

All readings and LED commands here are simulated. The collector supplies the
``mode=mock`` event envelope; this module never touches physical hardware.
"""

from __future__ import annotations

import math
import time
from collections import deque
from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass, field
from threading import Lock
from typing import Final

Clock = Callable[[], int]
_MAX_SAFE_INTEGER: Final = (1 << 53) - 1

# Registry order is part of the shared adapter contract.
_METRICS: Final = {
    "dht22": (
        ("temperature_c", "°C", -40, 80),
        ("humidity_pct", "%", 0, 100),
    ),
    "bme280": (
        ("temperature_c", "°C", -40, 85),
        ("humidity_pct", "%", 0, 100),
        ("pressure_hpa", "hPa", 300, 1100),
    ),
}
_ERROR_CODES: Final = (
    "not_configured",
    "permission_denied",
    "not_detected",
    "chip_mismatch",
    "timeout",
    "checksum_error",
    "read_error",
    "invalid_value",
    "driver_error",
)
# These faults mean there was no usable acquisition from the expected device.
_UNAVAILABLE_FAILURES: Final = frozenset(_ERROR_CODES[:4])
_DEFAULT_VALUES: Final = {
    "dht22": {"temperature_c": 21.5, "humidity_pct": 48.2},
    "bme280": {"temperature_c": 21.7, "humidity_pct": 47.9, "pressure_hpa": 1013.2},
}


def _utc_ms() -> int:
    return time.time_ns() // 1_000_000


def _timestamp(clock_ms: Clock) -> int:
    value = clock_ms()
    if type(value) is not int or not 0 <= value <= _MAX_SAFE_INTEGER:
        raise ValueError("clock_ms must return a nonnegative safe integer UTC millisecond")
    return value


@dataclass(frozen=True)
class FixtureRead:
    """One scripted measurement attempt, before normalization.

    ``values`` contains only this capture's values, in the registered units.
    Omitted/None values are unavailable. ``invalid_metrics`` explicitly marks
    affected corrupt/dependent readings, even if a number was supplied.
    ``error_codes`` can describe one or more known causes in an attempt; the
    stable contract precedence selects the primary code. A DHT22 checksum
    failure invalidates its complete frame, irrespective of supplied values.
    """

    values: Mapping[str, object] = field(default_factory=dict)
    invalid_metrics: tuple[str, ...] = ()
    error_codes: tuple[str, ...] = ()


def _normalize_fixture(sensor_id: str, fixture: FixtureRead) -> dict:
    """Compile a fixture to a contract-compliant measurement result.

    This is not a real driver or an assertion that any physical value exists.
    Compile each fixture once, then return fresh copies from read().
    """
    specs = _METRICS[sensor_id]
    expected = {metric for metric, _, _, _ in specs}
    if not isinstance(fixture.values, Mapping):
        raise ValueError("fixture values must be a mapping")
    if set(fixture.values) - expected or set(fixture.invalid_metrics) - expected:
        raise ValueError("fixture contains an unregistered metric")
    errors = set(fixture.error_codes)
    if not errors <= set(_ERROR_CODES):
        raise ValueError("fixture contains an unregistered sample error code")
    explicit_errors = bool(errors)
    invalid = set(fixture.invalid_metrics)
    no_device_capture = bool(errors & _UNAVAILABLE_FAILURES)
    bad_dht_frame = sensor_id == "dht22" and "checksum_error" in errors
    measurements = []
    for metric, unit, lower, upper in specs:
        raw = fixture.values.get(metric)
        if no_device_capture:
            quality = "unavailable"
        elif bad_dht_frame or metric in invalid:
            quality = "invalid"
        elif raw is None:
            quality = "unavailable"
        elif type(raw) in (int, float) and lower <= raw <= upper and math.isfinite(raw):
            quality = "valid"
        else:
            quality = "invalid"
        measurements.append(
            {
                "metric": metric,
                "value": raw if quality == "valid" else None,
                "unit": unit,
                "quality": quality,
            }
        )

    valid_count = sum(m["quality"] == "valid" for m in measurements)
    if valid_count == len(measurements):
        if explicit_errors:
            raise ValueError("fixture cannot declare a fault with every metric valid")
        return {"status": "ok", "measurements": measurements, "error_code": None}

    if any(m["quality"] == "invalid" for m in measurements):
        errors.add("invalid_value")
    if not explicit_errors and any(m["quality"] == "unavailable" for m in measurements):
        errors.add("read_error")
    # Every non-ok fixture must now have at least one stable, known error code.
    error_code = next(code for code in _ERROR_CODES if code in errors)
    return {
        "status": "partial" if valid_count else "error",
        "measurements": measurements,
        "error_code": error_code,
    }


class MockSensor:
    """A deterministic, independent scripted sensor with no I/O beyond its clock."""

    def __init__(
        self,
        sensor_id: str,
        fixtures: Iterable[FixtureRead | Mapping[str, object]],
        *,
        clock_ms: Clock | None = None,
    ) -> None:
        if sensor_id not in _METRICS:
            raise ValueError("unregistered sensor ID")
        self._sensor_id = sensor_id
        self._clock_ms = _utc_ms if clock_ms is None else clock_ms
        self._fixtures = tuple(
            _normalize_fixture(
                sensor_id, item if isinstance(item, FixtureRead) else FixtureRead(item)
            )
            for item in fixtures
        )
        if not self._fixtures:
            raise ValueError("sensor must have at least one fixture")
        self._index = 0
        self._lock = Lock()

    @property
    def sensor_id(self) -> str:
        """Stable registered source identifier; never changed across captures."""
        return self._sensor_id

    def read(self) -> dict:
        """Return the next capture, holding the final scripted step when exhausted.

        Each call has a fresh timestamp from its clock, including fault steps.
        Holding the last fixture represents another *simulated acquisition*;
        it is not replay of a cached timestamp or a real sensor reading.
        """
        with self._lock:
            captured_at_ms = _timestamp(self._clock_ms)
            result = self._fixtures[self._index]
            self._index = min(self._index + 1, len(self._fixtures) - 1)
            return {
                "sensor_id": self.sensor_id,
                "captured_at_ms": captured_at_ms,
                "status": result["status"],
                "measurements": [dict(m) for m in result["measurements"]],
                "error_code": result["error_code"],
            }


def make_mock_sensors(
    *,
    clock_ms: Clock | None = None,
    fixtures: Mapping[str, Iterable[FixtureRead | Mapping[str, object]]] | None = None,
) -> list[MockSensor]:
    """Return DHT22 then BME280 adapters, with separate scripts and captures.

    A missing sensor script uses its default fixed valid fixture. To exercise a
    missing device, supply an explicit failure fixture, not an empty script.
    A callable clock returns UTC milliseconds; both sensors call it independently.
    """
    scripts = {} if fixtures is None else fixtures
    if set(scripts) - set(_METRICS):
        raise ValueError("fixtures contain an unregistered sensor ID")
    return [
        MockSensor(
            sensor_id, scripts.get(sensor_id, (_DEFAULT_VALUES[sensor_id],)), clock_ms=clock_ms
        )
        for sensor_id in _METRICS
    ]


class MockLed:
    """Record fake LED commands, with explicit simulation and failure results.

    The backend determines desired_level; this adapter does not infer a color
    from sensor values. It cannot provide actual light readback or GPIO evidence.
    """

    def __init__(
        self,
        *,
        clock_ms: Clock | None = None,
        fail_decision_ids: Iterable[str] = (),
        enabled: bool = True,
        history_limit: int = 1024,
    ) -> None:
        if type(enabled) is not bool:
            raise ValueError("enabled must be a boolean")
        if type(history_limit) is not int or history_limit <= 0:
            raise ValueError("history_limit must be a positive integer")
        if isinstance(fail_decision_ids, str):
            raise ValueError("failure decision IDs must be an iterable of strings, not one string")
        self._clock_ms = _utc_ms if clock_ms is None else clock_ms
        self._fail_ids = frozenset(fail_decision_ids)
        if any(not isinstance(item, str) or not item for item in self._fail_ids):
            raise ValueError("failure decision IDs must be nonempty strings")
        self._enabled = enabled
        self._history: deque[dict] = deque(maxlen=history_limit)
        self._lock = Lock()

    @property
    def history(self) -> list[dict]:
        """Return independent snapshots of the bounded mock command history."""
        with self._lock:
            return [
                {
                    "mode": entry["mode"],
                    "desired_level": entry["desired_level"],
                    "led": dict(entry["led"]),
                }
                for entry in self._history
            ]

    def write(self, decision: dict) -> dict:
        """Attempt one fake command and return the exact 4-field LED result."""
        if not isinstance(decision, dict):
            raise ValueError("decision must be a dictionary")
        decision_id = decision.get("decision_id")
        if not isinstance(decision_id, str) or not decision_id:
            raise ValueError("decision_id must be a nonempty string")
        desired_level = decision.get("desired_level")
        if desired_level not in ("green", "yellow", "red"):
            raise ValueError("desired_level must be green, yellow or red")

        with self._lock:
            if not self._enabled:
                status, timestamp, error = "not_attempted", None, "output_disabled"
            elif decision_id in self._fail_ids:
                status, timestamp, error = "error", _timestamp(self._clock_ms), "mock_write_error"
            else:
                status, timestamp, error = "simulated", _timestamp(self._clock_ms), None
            result = {
                "decision_id": decision_id,
                "write_status": status,
                "last_write_at_ms": timestamp,
                "error_code": error,
            }
            self._history.append(
                {"mode": "mock", "desired_level": desired_level, "led": dict(result)}
            )
            return result
