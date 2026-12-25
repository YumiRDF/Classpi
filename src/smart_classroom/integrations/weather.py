"""Open-Meteo contract adapter and independently refreshed last-known-good cache."""

from __future__ import annotations

import asyncio
import json
import math
import os
import random
import tempfile
import threading
import time
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from email.utils import parsedate_to_datetime
from pathlib import Path
from urllib.parse import urlencode

_PROVIDER = "Open-Meteo"
_ENDPOINT = "https://api.open-meteo.com/v1/forecast"
_FIELDS = {
    "temperature_2m": ("temperature_c", "°C"),
    "relative_humidity_2m": ("humidity_pct", "%"),
    "apparent_temperature": ("apparent_temperature_c", "°C"),
    "weather_code": ("weather_code", "wmo code"),
    "precipitation": ("precipitation_mm", "mm"),
    "wind_speed_10m": ("wind_speed_kmh", "km/h"),
}
_VALUE_KEYS = tuple(field for field, _ in _FIELDS.values())
_ERROR_CODES = frozenset(
    {
        "missing_location",
        "invalid_location",
        "timeout",
        "network_error",
        "rate_limited",
        "http_error",
        "invalid_response",
        "partial_response",
        "clock_error",
        "cache_io_error",
        "worker_error",
    }
)
_MAX_RESPONSE_BYTES = 64 * 1024
_MAX_FUTURE_MS = 900_000


def clock_ms() -> int:
    return time.time_ns() // 1_000_000


def monotonic_ms() -> int:
    return time.monotonic_ns() // 1_000_000


def _finite(value: object) -> bool:
    if type(value) not in (int, float):
        return False
    try:
        return math.isfinite(value)
    except OverflowError:
        return False


def _timestamp(value: object) -> bool:
    return type(value) is int and 0 <= value <= 2**53 - 1


@dataclass(frozen=True)
class WeatherConfig:
    enabled: bool = True
    latitude: float | None = None
    longitude: float | None = None
    refresh_s: int = 900
    freshness_s: int = 1800
    timeout_s: float = 5.0

    def error(self) -> str | None:
        if type(self.enabled) is not bool:
            return "invalid_location"
        if not self.enabled:
            return None
        if self.latitude is None or self.longitude is None:
            return "missing_location"
        if (
            not _finite(self.latitude)
            or not _finite(self.longitude)
            or not -90 <= self.latitude <= 90
            or not -180 <= self.longitude <= 180
            or type(self.refresh_s) is not int
            or not 1 <= self.refresh_s <= 86_400
            or type(self.freshness_s) is not int
            or not 1 <= self.freshness_s <= 86_400
            or not _finite(self.timeout_s)
            or not 0 < self.timeout_s <= 30
        ):
            return "invalid_location"
        return None

    @property
    def location(self) -> dict[str, float] | None:
        if self.latitude is None or self.longitude is None or self.error() is not None:
            return None
        if not _finite(self.latitude) or not _finite(self.longitude):
            return None
        if not -90 <= self.latitude <= 90 or not -180 <= self.longitude <= 180:
            return None
        return {"latitude": float(self.latitude), "longitude": float(self.longitude)}


@dataclass(frozen=True)
class WeatherSnapshot:
    location: dict[str, float]
    observed_at_ms: int
    fetched_at_ms: int
    values: dict[str, int | float | None]
    mode: str


class WeatherFetchError(Exception):
    """Sanitized failure; do not expose upstream exception text in status."""

    def __init__(self, code: str, retry_after_s: int | None = None):
        self.code = code if code in _ERROR_CODES else "network_error"
        self.retry_after_s = (
            retry_after_s
            if type(retry_after_s) is int and 0 <= retry_after_s <= 2**31 - 1
            else None
        )
        super().__init__(self.code)


def weather_status() -> dict:
    """Safe unconfigured status for a backend that has not created a runtime."""
    return _empty_status(WeatherConfig(), "unconfigured", "missing_location")


def _empty_status(config: WeatherConfig, status: str, error_code: str | None = None) -> dict:
    return {
        "status": status,
        "source": _PROVIDER,
        "location": config.location,
        "observed_at_ms": None,
        "fetched_at_ms": None,
        "values": None,
        "error_code": error_code,
    }


def _valid_value(field: str, value: object) -> bool:
    if not _finite(value):
        return False
    if field == "weather_code":
        return type(value) is int and 0 <= value <= 99
    if field == "humidity_pct":
        return 0 <= value <= 100
    if field in ("precipitation_mm", "wind_speed_kmh"):
        return value >= 0
    return True


def _validate_snapshot(snapshot: WeatherSnapshot) -> None:
    if (
        snapshot.mode not in ("mock", "live")
        or not _timestamp(snapshot.observed_at_ms)
        or not _timestamp(snapshot.fetched_at_ms)
        or snapshot.observed_at_ms > snapshot.fetched_at_ms + _MAX_FUTURE_MS
        or set(snapshot.values) != set(_VALUE_KEYS)
        or not any(value is not None for value in snapshot.values.values())
        or any(
            value is not None and not _valid_value(key, value)
            for key, value in snapshot.values.items()
        )
    ):
        raise WeatherFetchError("invalid_response")


def parse_open_meteo(
    payload: Mapping,
    config: WeatherConfig,
    fetched_at_ms: int,
    *,
    mode: str = "live",
) -> WeatherSnapshot:
    """Validate one coherent current response, converting provider seconds to ms."""
    location = config.location
    if not config.enabled or location is None or config.error() is not None:
        raise WeatherFetchError(config.error() or "missing_location")
    if not isinstance(payload, Mapping):
        raise WeatherFetchError("invalid_response")
    current = payload.get("current")
    units = payload.get("current_units")
    if not isinstance(current, Mapping) or not isinstance(units, Mapping):
        raise WeatherFetchError("invalid_response")
    provider_time = current.get("time")
    if type(provider_time) is not int or units.get("time") != "unixtime":
        raise WeatherFetchError("invalid_response")
    values: dict[str, int | float | None] = {}
    for provider_field, (field, expected_unit) in _FIELDS.items():
        value = current.get(provider_field)
        declared_unit = units.get(provider_field)
        if declared_unit is not None and declared_unit != expected_unit:
            raise WeatherFetchError("invalid_response")
        if value is not None and (declared_unit != expected_unit or not _valid_value(field, value)):
            raise WeatherFetchError("invalid_response")
        values[field] = value
    snapshot = WeatherSnapshot(location, provider_time * 1000, fetched_at_ms, values, mode)
    _validate_snapshot(snapshot)
    return snapshot


def build_open_meteo_url(config: WeatherConfig) -> str:
    """Build only the fixed, documented provider endpoint; no request is sent."""
    if config.error() is not None or not config.enabled or config.location is None:
        raise WeatherFetchError(config.error() or "missing_location")
    params = {
        **config.location,
        "current": ",".join(_FIELDS),
        "temperature_unit": "celsius",
        "wind_speed_unit": "kmh",
        "precipitation_unit": "mm",
        "timeformat": "unixtime",
        "timezone": "GMT",
    }
    return f"{_ENDPOINT}?{urlencode(params)}"


def _retry_after_seconds(value: str | None) -> int | None:
    if not value:
        return None
    try:
        seconds = int(value)
    except ValueError:
        try:
            dt = parsedate_to_datetime(value)
            if dt.tzinfo is None:
                return None
            seconds = math.ceil(dt.timestamp() - time.time())
        except (ValueError, TypeError, OverflowError):
            return None
    return min(max(seconds, 0), 2**31 - 1)


def fetch_open_meteo(config: WeatherConfig) -> Mapping:
    """Explicit opt-in HTTPS transport with a total async request deadline.

    Use only from the dedicated integration worker, not a running event loop.
    httpx is imported here (not at package import); the default runtime never
    creates a network client. Redirects are rejected and body size bounded.
    """
    import httpx

    async def request() -> bytes:
        async with asyncio.timeout(config.timeout_s):
            async with httpx.AsyncClient(
                timeout=config.timeout_s, follow_redirects=False
            ) as client:
                async with client.stream(
                    "GET",
                    build_open_meteo_url(config),
                    headers={"Accept": "application/json", "User-Agent": "ClassPi/1.0"},
                ) as response:
                    if response.status_code != 200:
                        retry_after = _retry_after_seconds(response.headers.get("Retry-After"))
                        raise WeatherFetchError(
                            "rate_limited" if response.status_code == 429 else "http_error",
                            retry_after if response.status_code in (429, 503) else None,
                        )
                    body = bytearray()
                    async for chunk in response.aiter_bytes(chunk_size=8192):
                        body.extend(chunk)
                        if len(body) > _MAX_RESPONSE_BYTES:
                            raise WeatherFetchError("invalid_response")
                    return bytes(body)

    try:
        body = asyncio.run(request())
    except (TimeoutError, httpx.TimeoutException):
        raise WeatherFetchError("timeout") from None
    except (httpx.RequestError, OSError):
        raise WeatherFetchError("network_error") from None
    try:
        payload = json.loads(body)
    except (ValueError, UnicodeError):
        raise WeatherFetchError("invalid_response") from None
    if not isinstance(payload, Mapping):
        raise WeatherFetchError("invalid_response")
    return payload


WeatherFetch = Callable[[WeatherConfig], Mapping]


class WeatherCache:
    """Thread-safe status, independent refresh and optional atomic disk cache.

    Transport is injected. Omitting it makes refresh a no-op, even with location
    settings. In mock mode callers may inject a deterministic fixture provider;
    the built-in real provider is explicitly blocked.
    """

    def __init__(
        self,
        config: WeatherConfig | None = None,
        *,
        mode: str = "mock",
        state_dir: Path | None = None,
        fetch: WeatherFetch | None = None,
        clock: Callable[[], int] = clock_ms,
        monotonic: Callable[[], int] = monotonic_ms,
        jitter_s: Callable[[float], float] | None = None,
    ):
        if mode not in ("mock", "live"):
            raise ValueError("mode must be mock or live")
        self.config = config or WeatherConfig()
        self.mode = mode
        self._fetch = None if mode == "mock" and fetch is fetch_open_meteo else fetch
        self._clock = clock
        self._monotonic = monotonic
        self._jitter = jitter_s or (lambda cap: random.uniform(0.0, cap))
        self._cache_path = Path(state_dir) / "weather-cache.json" if state_dir else None
        self._lock = threading.Lock()
        self._closed = threading.Event()
        self._snapshot: WeatherSnapshot | None = None
        self._error_code: str | None = None
        self._refreshing = False
        self._next_due_ms: int | None = None
        self._retry_s = 30
        self._load_cache()

    @property
    def active(self) -> bool:
        return (
            not self._closed.is_set()
            and self.config.enabled is True
            and self.config.error() is None
            and self.config.location is not None
            and self._fetch is not None
        )

    def close(self) -> None:
        """Prevent future refreshes and discard results still waiting on transport."""
        self._closed.set()

    def _load_cache(self) -> None:
        if (
            self._cache_path is None
            or self.config.enabled is not True
            or self.config.location is None
            or self.config.error() is not None
        ):
            return
        try:
            with self._cache_path.open("rb") as f:
                raw = f.read(_MAX_RESPONSE_BYTES + 1)
            if len(raw) > _MAX_RESPONSE_BYTES:
                raise ValueError("cache too large")
            data = json.loads(raw)
            if not isinstance(data, dict) or data.get("schema_version") != 1:
                return
            # A different mode/location is not an error; never display its data.
            if data.get("mode") != self.mode or data.get("location") != self.config.location:
                return
            if not isinstance(data.get("values"), dict):
                raise ValueError("invalid cache")
            snapshot = WeatherSnapshot(
                location=self.config.location,
                observed_at_ms=data["observed_at_ms"],
                fetched_at_ms=data["fetched_at_ms"],
                values=data["values"],
                mode=self.mode,
            )
            _validate_snapshot(snapshot)
            self._snapshot = snapshot
            if any(value is None for value in snapshot.values.values()):
                self._error_code = "partial_response"
        except FileNotFoundError:
            return
        except (OSError, ValueError, TypeError, KeyError, WeatherFetchError):
            self._error_code = "cache_io_error"

    def _persist(self, snapshot: WeatherSnapshot) -> None:
        if self._cache_path is None:
            return
        data = {
            "schema_version": 1,
            "mode": snapshot.mode,
            "location": snapshot.location,
            "observed_at_ms": snapshot.observed_at_ms,
            "fetched_at_ms": snapshot.fetched_at_ms,
            "values": snapshot.values,
        }
        temp_path: Path | None = None
        try:
            self._cache_path.parent.mkdir(parents=True, exist_ok=True)
            with tempfile.NamedTemporaryFile(
                mode="w",
                encoding="utf-8",
                dir=self._cache_path.parent,
                prefix=".weather-",
                suffix=".tmp",
                delete=False,
            ) as f:
                temp_path = Path(f.name)
                json.dump(data, f, allow_nan=False, separators=(",", ":"))
                f.flush()
                os.fsync(f.fileno())
            os.replace(temp_path, self._cache_path)
        finally:
            if temp_path is not None:
                temp_path.unlink(missing_ok=True)

    def status(self, now_ms: int | None = None) -> dict:
        if self.config.enabled is False:
            return _empty_status(self.config, "disabled")
        error = self.config.error()
        if error is not None:
            return _empty_status(self.config, "unconfigured", error)
        now = self._clock() if now_ms is None else now_ms
        with self._lock:
            snapshot, latest_error = self._snapshot, self._error_code
        if snapshot is None:
            return _empty_status(self.config, "unavailable", latest_error)
        clock_error = (
            not _timestamp(now)
            or now < snapshot.fetched_at_ms
            or now + _MAX_FUTURE_MS < snapshot.observed_at_ms
        )
        age_limit = self.config.freshness_s * 1000
        fresh = (
            not clock_error
            and now - snapshot.fetched_at_ms <= age_limit
            and max(0, now - snapshot.observed_at_ms) <= age_limit
        )
        return {
            "status": "fresh" if fresh else "stale",
            "source": _PROVIDER,
            "location": dict(snapshot.location),
            "observed_at_ms": snapshot.observed_at_ms,
            "fetched_at_ms": snapshot.fetched_at_ms,
            "values": dict(snapshot.values),
            "error_code": "clock_error" if clock_error else latest_error,
        }

    def refresh(self, now_ms: int | None = None, *, monotonic_now_ms: int | None = None) -> bool:
        """Attempt one due refresh and schedule next; true means attempted, not succeeded.

        The live runtime omits arguments to use UTC and monotonic clocks.
        Deterministic fixtures can pass now_ms; it also drives due timing unless
        a separate monotonic value is supplied.
        """
        if not self.active:
            return False
        now = self._clock() if now_ms is None else now_ms
        mono = (
            monotonic_now_ms
            if monotonic_now_ms is not None
            else (self._monotonic() if now_ms is None else now_ms)
        )
        with self._lock:
            if self._refreshing or (self._next_due_ms is not None and mono < self._next_due_ms):
                return False
            self._refreshing = True
        snapshot = None
        error_code = None
        retry_after = None
        try:
            if not _timestamp(now):
                raise WeatherFetchError("clock_error")
            fetch = self._fetch
            if fetch is None:
                return False
            payload = fetch(self.config)
            if self._closed.is_set():
                # No late result may replace the cache after shutdown was requested.
                return True
            fetched_at = self._clock() if now_ms is None else now
            if fetched_at < now:
                raise WeatherFetchError("clock_error")
            snapshot = parse_open_meteo(payload, self.config, fetched_at, mode=self.mode)
            if any(value is None for value in snapshot.values.values()):
                error_code = "partial_response"
            try:
                if not self._closed.is_set():
                    self._persist(snapshot)
            except OSError:
                error_code = "cache_io_error"
        except WeatherFetchError as exc:
            error_code, retry_after = exc.code, exc.retry_after_s
        except TimeoutError:
            error_code = "timeout"
        except OSError:
            error_code = "network_error"
        except (ValueError, TypeError, KeyError):
            error_code = "invalid_response"
        except Exception:
            # Unknown local/provider adapter failures are not fabricated network errors.
            error_code = "worker_error"
        finally:
            completed_mono = (
                self._monotonic() if now_ms is None and monotonic_now_ms is None else mono
            )
            with self._lock:
                self._refreshing = False
                if not self._closed.is_set():
                    if snapshot is not None:
                        self._snapshot = snapshot
                        self._retry_s = 30
                        delay = self.config.refresh_s
                    else:
                        cap = self.config.refresh_s
                        base = min(self._retry_s, cap)
                        try:
                            jitter = max(0.0, min(base * 0.1, float(self._jitter(base * 0.1))))
                            if not math.isfinite(jitter):
                                jitter = 0.0
                        except (ValueError, TypeError, OverflowError):
                            jitter = 0.0
                        delay = max(min(cap, math.ceil(base + jitter)), retry_after or 0)
                        self._retry_s = min(cap, base * 2)
                    self._error_code = error_code
                    self._next_due_ms = completed_mono + delay * 1000
        return True
