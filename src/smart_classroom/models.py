"""Version 1 sensor/event and HTTP request validation."""

from __future__ import annotations

import math
import re
import uuid
from dataclasses import dataclass
from typing import Any

MAX_SAFE_INT = (1 << 53) - 1
DAY_MS = 86_400_000
MAX_HISTORY_MS = 366 * DAY_MS
MAX_BUCKETS = 1000
MODES = ("mock", "live")
SENSOR_REGISTRY = {
    "dht22": {
        "temperature_c": ("°C", -40, 80),
        "humidity_pct": ("%", 0, 100),
    },
    "bme280": {
        "temperature_c": ("°C", -40, 85),
        "humidity_pct": ("%", 0, 100),
        "pressure_hpa": ("hPa", 300, 1100),
    },
}
SAMPLE_ERROR_CODES = (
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


class SampleContractError(ValueError):
    """Malformed normalized sample or event; never contains raw driver text."""


class ApiError(Exception):
    """A deliberate, sanitized HTTP error."""

    def __init__(
        self,
        status: int,
        code: str,
        message: str,
        fields: list[dict[str, str]] | None = None,
        current_revision: int | None = None,
    ) -> None:
        super().__init__(code)
        self.status = status
        self.code = code
        self.message = message
        self.fields = fields or []
        self.current_revision = current_revision

    def body(self) -> dict[str, Any]:
        return {
            "error": {
                "code": self.code,
                "message": self.message,
                "fields": self.fields,
                "current_revision": self.current_revision,
            }
        }


def validation_error(path: str, message: str) -> ApiError:
    return ApiError(
        422, "validation_error", "Request validation failed.", [{"path": path, "message": message}]
    )


def is_safe_int(value: Any) -> bool:
    return type(value) is int and 0 <= value <= MAX_SAFE_INT


def is_finite_number(value: Any) -> bool:
    # bool is an int subclass and must never be treated as a measurement.
    if type(value) not in (int, float):
        return False
    try:
        return math.isfinite(value)
    except OverflowError:
        return False


def validate_sample(sample: Any) -> None:
    if not isinstance(sample, dict) or set(sample) != {
        "sensor_id",
        "captured_at_ms",
        "status",
        "measurements",
        "error_code",
    }:
        raise SampleContractError("sample_shape")
    sensor_id = sample["sensor_id"]
    if not isinstance(sensor_id, str) or sensor_id not in SENSOR_REGISTRY:
        raise SampleContractError("unknown_sensor")
    if not is_safe_int(sample["captured_at_ms"]):
        raise SampleContractError("invalid_capture_time")
    registry = SENSOR_REGISTRY[sensor_id]
    measurements = sample["measurements"]
    if not isinstance(measurements, list) or len(measurements) != len(registry):
        raise SampleContractError("metric_count")
    valid_count = 0
    for measurement, (metric, (unit, low, high)) in zip(
        measurements, registry.items(), strict=True
    ):
        if not isinstance(measurement, dict) or set(measurement) != {
            "metric",
            "value",
            "unit",
            "quality",
        }:
            raise SampleContractError("measurement_shape")
        if measurement["metric"] != metric or measurement["unit"] != unit:
            raise SampleContractError("metric_registry")
        quality, value = measurement["quality"], measurement["value"]
        if quality == "valid":
            if not is_finite_number(value) or not low <= value <= high:
                raise SampleContractError("metric_value")
            valid_count += 1
        elif quality not in ("invalid", "unavailable") or value is not None:
            raise SampleContractError("metric_quality")
    expected = "ok" if valid_count == len(registry) else "partial" if valid_count else "error"
    if sample["status"] != expected:
        raise SampleContractError("sample_status")
    error = sample["error_code"]
    if expected == "ok" and error is not None:
        raise SampleContractError("unexpected_error_code")
    if expected != "ok" and error not in SAMPLE_ERROR_CODES:
        raise SampleContractError("missing_error_code")


def validate_event(event: Any, expected_mode: str | None = None) -> None:
    if (
        not isinstance(event, dict)
        or set(event) != {"event_type", "sample_id", "mode", "sample"}
        or event["event_type"] != "sensor.sample.v1"
    ):
        raise SampleContractError("event_shape")
    sample_id = event["sample_id"]
    if not isinstance(sample_id, str) or not 1 <= len(sample_id) <= 128:
        raise SampleContractError("sample_id")
    if event["mode"] not in MODES or (expected_mode is not None and event["mode"] != expected_mode):
        raise SampleContractError("mode_mismatch")
    validate_sample(event["sample"])


def make_event(sample: dict, mode: str, sample_id: str | None = None) -> dict:
    event = {
        "event_type": "sensor.sample.v1",
        "sample_id": sample_id if sample_id is not None else str(uuid.uuid4()),
        "mode": mode,
        "sample": sample,
    }
    validate_event(event, expected_mode=mode)
    return event


def failed_sample(sensor_id: str, captured_at_ms: int, code: str) -> dict:
    """An actual failed read attempt, not a fabricated successful measurement."""
    return {
        "sensor_id": sensor_id,
        "captured_at_ms": captured_at_ms,
        "status": "error",
        "measurements": [
            {"metric": metric, "value": None, "unit": fields[0], "quality": "unavailable"}
            for metric, fields in SENSOR_REGISTRY[sensor_id].items()
        ],
        "error_code": code,
    }


@dataclass(frozen=True)
class HistoryQuery:
    metric: str
    sensor_ids: tuple[str, ...]
    from_ms: int
    to_ms: int
    bucket_ms: int

    @property
    def bucket_count(self) -> int:
        return (self.to_ms - self.from_ms + self.bucket_ms - 1) // self.bucket_ms


def _integer_query(value: Any, name: str) -> int:
    if not isinstance(value, str) or not re.fullmatch(r"[0-9]{1,16}", value):
        raise validation_error(name, "A nonnegative integer is required.")
    number = int(value)
    if not is_safe_int(number):
        raise validation_error(name, "Integer is outside the supported range.")
    return number


def parse_history_query(params: dict[str, str], sample_interval_s: int) -> HistoryQuery:
    allowed = {"metric", "from_ms", "to_ms", "sensor_ids", "bucket_ms"}
    if set(params) - allowed:
        raise validation_error("query", "Unknown history query parameter.")
    metric = params.get("metric")
    supported = tuple(sid for sid, metrics in SENSOR_REGISTRY.items() if metric in metrics)
    if not supported:
        raise validation_error("metric", "Unknown or unsupported metric.")
    start = _integer_query(params.get("from_ms"), "from_ms")
    end = _integer_query(params.get("to_ms"), "to_ms")
    if end <= start or end - start > MAX_HISTORY_MS:
        raise validation_error("to_ms", "Range must be positive and at most 366 days.")
    if "sensor_ids" in params:
        sensors = tuple(params["sensor_ids"].split(","))
        if len(set(sensors)) != len(sensors) or any(sid not in supported for sid in sensors):
            raise validation_error("sensor_ids", "Use unique sensor IDs supporting the metric.")
    else:
        sensors = supported
    requested = params.get("bucket_ms", "auto")
    if requested == "auto":
        # ceil(range / 500) rounded upward to whole seconds.
        bucket = max(sample_interval_s * 1000, ((end - start + 499_999) // 500_000) * 1000)
    else:
        bucket = _integer_query(requested, "bucket_ms")
        if bucket < 1000:
            raise validation_error("bucket_ms", "Bucket width must be at least 1000 ms.")
    query = HistoryQuery(metric, sensors, start, end, bucket)
    if query.bucket_count > MAX_BUCKETS:
        raise validation_error("bucket_ms", "Request must contain at most 1000 buckets.")
    return query
