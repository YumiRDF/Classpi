"""Pure sensor-freshness and deterministic ventilation policy."""

from __future__ import annotations

import uuid
from collections.abc import Callable

from .models import SENSOR_REGISTRY

METRICS = ("temperature_c", "humidity_pct")
LEVELS = ("green", "yellow", "red")


def is_fresh(timestamp: int | None, now_ms: int, stale_after_ms: int) -> bool:
    return timestamp is not None and 0 <= now_ms - timestamp <= stale_after_ms


def source_health(
    samples: dict[str, dict],
    last_valid_times: dict[tuple[str, str], int],
    now_ms: int,
    stale_after_ms: int,
) -> list[dict]:
    entries = []
    for sid, metrics in SENSOR_REGISTRY.items():
        valid_times = [
            last_valid_times[(sid, metric)]
            for metric in metrics
            if (sid, metric) in last_valid_times
        ]
        last = max(valid_times, default=None)
        attempt = samples.get(sid, {}).get("captured_at_ms")
        age = now_ms - last if last is not None and now_ms >= last else None
        freshness = (
            "never"
            if last is None
            else ("fresh" if is_fresh(last, now_ms, stale_after_ms) else "stale")
        )
        entries.append(
            {
                "sensor_id": sid,
                "freshness": freshness,
                "last_attempt_at_ms": attempt,
                "last_valid_at_ms": last,
                "age_ms": age,
            }
        )
    return entries


def freshness_signature(
    samples: dict[str, dict],
    last_valid_times: dict[tuple[str, str], int],
    now_ms: int,
    stale_after_ms: int,
) -> tuple:
    """Decision transitions are driven by inputs/time, never by polling alone."""
    latest = tuple(
        (sid, is_fresh(samples.get(sid, {}).get("captured_at_ms"), now_ms, stale_after_ms))
        for sid in SENSOR_REGISTRY
    )
    prior = tuple(
        (sid, metric, is_fresh(last_valid_times.get((sid, metric)), now_ms, stale_after_ms))
        for sid in SENSOR_REGISTRY
        for metric in METRICS
    )
    return latest, prior


def _reason(
    code: str,
    message: str,
    metric: str | None = None,
    sensor_ids: list[str] | None = None,
    value: float | None = None,
    threshold: float | None = None,
) -> dict:
    return {
        "code": code,
        "message": message,
        "metric": metric,
        "sensor_ids": sensor_ids or [],
        "value": value,
        "threshold": threshold,
    }


class VentilationEngine:
    """State is limited to per-metric hysteresis; history/logging are outside."""

    def __init__(self, id_factory: Callable[[], str] | None = None) -> None:
        self.id_factory = id_factory or (lambda: str(uuid.uuid4()))
        self.previous: dict[str, int] = {}

    def reset(self) -> None:
        self.previous.clear()

    def evaluate(
        self,
        samples: dict[str, dict],
        last_valid_times: dict[tuple[str, str], int],
        settings: dict,
        now_ms: int,
        stale_after_ms: int,
    ) -> dict:
        fresh_values: dict[str, list[tuple[str, float]]] = {m: [] for m in METRICS}
        reasons = []
        complete = True
        for sensor_id in SENSOR_REGISTRY:
            sample = samples.get(sensor_id)
            items = {m["metric"]: m for m in sample["measurements"]} if sample else {}
            for metric in METRICS:
                item = items.get(metric)
                if item is None or item["quality"] != "valid":
                    complete = False
                    reasons.append(
                        _reason(
                            "sensor_missing",
                            "Current sensor value unavailable.",
                            metric,
                            [sensor_id],
                        )
                    )
                elif not is_fresh(sample["captured_at_ms"], now_ms, stale_after_ms):
                    complete = False
                    reasons.append(
                        _reason(
                            "sensor_stale", "Sensor value is no longer fresh.", metric, [sensor_id]
                        )
                    )
                else:
                    fresh_values[metric].append((sensor_id, item["value"]))

        severities = []
        any_input = any(fresh_values.values())
        for metric, prefix, suffix in (
            ("temperature_c", "temperature", "_c"),
            ("humidity_pct", "humidity", "_pct"),
        ):
            sources = fresh_values[metric]
            if not sources:
                self.previous.pop(metric, None)
                continue
            tolerance = settings[f"{prefix}_disagreement{suffix}"]
            values = [value for _, value in sources]
            delta = max(values) - min(values)
            if len(values) == 2 and delta > tolerance:
                complete = False
                reasons.append(
                    _reason(
                        "sensor_disagreement",
                        "Sensors differ beyond configured tolerance.",
                        metric,
                        [sid for sid, _ in sources],
                        delta,
                        tolerance,
                    )
                )
            value = max(values)
            max_sources = [sid for sid, number in sources if number == value]
            yellow, red = settings[f"{prefix}_yellow{suffix}"], settings[f"{prefix}_red{suffix}"]
            hysteresis = settings[f"{prefix}_hysteresis{suffix}"]
            raw = 2 if value >= red else 1 if value >= yellow else 0
            previous = self.previous.get(metric, 0)
            if raw == 2 or (previous == 2 and value >= red - hysteresis):
                severity = 2
            elif raw == 1 or (previous >= 1 and value >= yellow - hysteresis):
                severity = 1
            else:
                severity = 0
            self.previous[metric] = severity
            severities.append(severity)
            if severity > raw:
                threshold = (red if severity == 2 else yellow) - hysteresis
                reasons.append(
                    _reason(
                        "hysteresis_hold",
                        "Recommendation held by hysteresis.",
                        metric,
                        max_sources,
                        value,
                        threshold,
                    )
                )
            elif severity:
                threshold = red if severity == 2 else yellow
                reasons.append(
                    _reason(
                        "threshold_red" if severity == 2 else "threshold_yellow",
                        "Configured red threshold reached."
                        if severity == 2
                        else "Configured yellow threshold reached.",
                        metric,
                        max_sources,
                        value,
                        threshold,
                    )
                )

        if not any_input:
            previous_times = [
                timestamp
                for (sid, metric), timestamp in last_valid_times.items()
                if sid in SENSOR_REGISTRY and metric in METRICS
            ]
            quality = (
                "stale"
                if previous_times
                and all(not is_fresh(t, now_ms, stale_after_ms) for t in previous_times)
                else "unavailable"
            )
            reasons.append(_reason("no_usable_readings", "No usable fresh ventilation readings."))
        else:
            quality = "fresh" if complete else "degraded"
        level = max(severities, default=0)
        if quality != "fresh":
            level = max(level, 1)
        if not reasons:
            reasons.append(
                _reason(
                    "within_thresholds",
                    "Both sensors report fresh temperature and humidity within configured thresholds.",
                    sensor_ids=list(SENSOR_REGISTRY),
                )
            )
        return {
            "decision_id": self.id_factory(),
            "desired_level": LEVELS[level],
            "reasons": reasons,
            "quality": quality,
            "computed_at_ms": now_ms,
        }
