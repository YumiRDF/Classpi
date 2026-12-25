"""Runtime configuration and persisted ventilation settings validation."""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from .models import ApiError, is_finite_number, is_safe_int, validation_error

DEFAULT_VENTILATION = {
    "temperature_yellow_c": 24,
    "temperature_red_c": 28,
    "humidity_yellow_pct": 60,
    "humidity_red_pct": 70,
    "temperature_hysteresis_c": 0.5,
    "humidity_hysteresis_pct": 3,
    "temperature_disagreement_c": 2,
    "humidity_disagreement_pct": 10,
}


@dataclass(frozen=True)
class AppConfig:
    mode: str = "mock"
    state_dir: Path = Path(".smart-classroom-state")
    web_dir: Path = Path(__file__).resolve().parents[2] / "web"
    host: str = "127.0.0.1"
    port: int = 8080
    sample_interval_s: int = 60
    stale_after_s: int = 180
    admin_token: str | None = field(default=None, repr=False)

    def __post_init__(self) -> None:
        if self.mode not in ("mock", "live"):
            raise ValueError("Invalid SMART_CLASSROOM_MODE")
        if not 1 <= self.port <= 65535:
            raise ValueError("Invalid SMART_CLASSROOM_PORT")
        if not 1 <= self.sample_interval_s <= 86_400:
            raise ValueError("Invalid SMART_CLASSROOM_SAMPLE_INTERVAL_S")
        if not 2 * self.sample_interval_s <= self.stale_after_s <= 7 * 86_400:
            raise ValueError("Invalid SMART_CLASSROOM_STALE_AFTER_S")
        object.__setattr__(self, "state_dir", Path(self.state_dir))
        object.__setattr__(self, "web_dir", Path(self.web_dir))

    @classmethod
    def from_env(cls) -> AppConfig:
        interval = int(os.environ.get("SMART_CLASSROOM_SAMPLE_INTERVAL_S", "60"))
        return cls(
            mode=os.environ.get("SMART_CLASSROOM_MODE", "mock"),
            state_dir=Path(os.environ.get("SMART_CLASSROOM_STATE_DIR", ".smart-classroom-state")),
            web_dir=Path(
                os.environ.get(
                    "SMART_CLASSROOM_WEB_DIR", str(Path(__file__).resolve().parents[2] / "web")
                )
            ),
            host=os.environ.get("SMART_CLASSROOM_HOST", "127.0.0.1"),
            port=int(os.environ.get("SMART_CLASSROOM_PORT", "8080")),
            sample_interval_s=interval,
            stale_after_s=int(os.environ.get("SMART_CLASSROOM_STALE_AFTER_S", str(interval * 3))),
            admin_token=os.environ.get("SMART_CLASSROOM_ADMIN_TOKEN") or None,
        )

    @property
    def writes_enabled(self) -> bool:
        return bool(self.admin_token)


def validate_ventilation(values: Any) -> None:
    if not isinstance(values, dict) or set(values) != set(DEFAULT_VENTILATION):
        raise validation_error(
            "ventilation", "A complete known ventilation configuration is required."
        )
    fields: list[dict[str, str]] = []

    def issue(name: str, message: str) -> None:
        fields.append({"path": f"ventilation.{name}", "message": message})

    for name, value in values.items():
        if not is_finite_number(value):
            issue(name, "A finite number is required.")
    if fields:
        raise ApiError(422, "validation_error", "Settings are invalid.", fields)

    for prefix, suffix, maximum, max_hysteresis, max_disagreement in (
        ("temperature", "_c", 50, 5, 20),
        ("humidity", "_pct", 100, 20, 100),
    ):
        yellow_key, red_key = f"{prefix}_yellow{suffix}", f"{prefix}_red{suffix}"
        hysteresis_key = f"{prefix}_hysteresis{suffix}"
        disagreement_key = f"{prefix}_disagreement{suffix}"
        yellow, red = values[yellow_key], values[red_key]
        hysteresis, disagreement = values[hysteresis_key], values[disagreement_key]
        if not 0 <= yellow <= maximum:
            issue(yellow_key, f"Yellow threshold must be between 0 and {maximum}.")
        if not 0 <= red <= maximum or red <= yellow:
            issue(red_key, f"Red threshold must exceed yellow and be at most {maximum}.")
        if (
            not 0 <= hysteresis <= max_hysteresis
            or hysteresis >= red - yellow
            or hysteresis > yellow
        ):
            issue(hysteresis_key, "Hysteresis must be nonnegative, within its limit and below gap.")
        if not 0 < disagreement <= max_disagreement:
            issue(
                disagreement_key,
                f"Disagreement tolerance must be positive, at most {max_disagreement}.",
            )
    if fields:
        raise ApiError(422, "validation_error", "Settings are invalid.", fields)


def validate_settings_patch(body: Any) -> tuple[int, dict]:
    if not isinstance(body, dict) or set(body) != {"revision", "ventilation"}:
        raise validation_error(
            "body", "Expected revision and a nonempty partial ventilation object."
        )
    if not is_safe_int(body["revision"]):
        raise validation_error("revision", "A nonnegative integer revision is required.")
    changes = body["ventilation"]
    if not isinstance(changes, dict) or not changes:
        raise validation_error("ventilation", "A nonempty object is required.")
    if set(changes) - set(DEFAULT_VENTILATION):
        raise validation_error("ventilation", "Unknown or read-only ventilation field.")
    return body["revision"], changes


def settings_snapshot(config: AppConfig, revision: int, ventilation: dict) -> dict:
    return {
        "revision": revision,
        "writes_enabled": config.writes_enabled,
        "ventilation": dict(ventilation),
        "sampling": {"interval_s": config.sample_interval_s, "stale_after_s": config.stale_after_s},
    }
