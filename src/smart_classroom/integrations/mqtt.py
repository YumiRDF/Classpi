"""Raw, independent sensor-to-MQTT mapping and an opt-in bounded publisher."""

from __future__ import annotations

import hashlib
import math
import random
import ssl
import threading
import uuid
from collections import deque
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from decimal import Decimal
from typing import Protocol

from .weather import clock_ms, monotonic_ms

# Exact v0.2 hardware and v1.0 API registry: unit, topic suffix, numeric guard.
_REGISTRY = {
    "dht22": {
        "temperature_c": ("°C", "temperatur", -40, 80),
        "humidity_pct": ("%", "luftfeuchte", 0, 100),
    },
    "bme280": {
        "temperature_c": ("°C", "temperatur", -40, 85),
        "humidity_pct": ("%", "luftfeuchte", 0, 100),
        "pressure_hpa": ("hPa", "luftdruck", 300, 1100),
    },
}

_ERROR_CODES = frozenset(
    {
        "missing_configuration",
        "unconfirmed_configuration",
        "invalid_configuration",
        "connect_timeout",
        "network_error",
        "tls_error",
        "auth_error",
        "broker_rejected",
        "publish_error",
        "ack_timeout",
        "queue_full",
        "sample_expired",
        "worker_error",
    }
)


def _topic_segment(value: object) -> bool:
    return (
        isinstance(value, str)
        and bool(value)
        and len(value) <= 128
        and not any(ch.isspace() or ch in "/+#\x00" for ch in value)
    )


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
class MQTTConfig:
    enabled: bool = False
    school_config_confirmed: bool = False
    host: str | None = None
    port: int | None = None
    topic_prefix: str = "ETV2628"  # provisional until teacher confirms
    group_id: str | None = None
    protocol: str = "3.1.1"
    tls: bool = True
    ca_file: str | None = field(default=None, repr=False)
    username: str | None = field(default=None, repr=False)
    password: str | None = field(default=None, repr=False)
    qos: int = 1
    retain: bool = False
    max_sample_age_s: int = 60
    ack_timeout_s: float = 10.0
    queue_size: int = 32
    # A separate deliberate opt-in for a reviewed isolated plaintext network.
    allow_plaintext: bool = False

    def error(self) -> str | None:
        if type(self.enabled) is not bool or type(self.school_config_confirmed) is not bool:
            return "invalid_configuration"
        if not self.enabled:
            return None
        if not self.school_config_confirmed:
            return "unconfirmed_configuration"
        if self.host is None or self.port is None or self.group_id is None:
            return "missing_configuration"
        if (
            not isinstance(self.host, str)
            or not self.host
            or any(ch.isspace() or ch in "/+#\x00" for ch in self.host)
            or type(self.port) is not int
            or not 1 <= self.port <= 65535
            or not _topic_segment(self.topic_prefix)
            or not _topic_segment(self.group_id)
            or self.protocol != "3.1.1"
            or type(self.tls) is not bool
            or type(self.allow_plaintext) is not bool
            or (not self.tls and not self.allow_plaintext)
            or (self.ca_file is not None and not isinstance(self.ca_file, str))
            or (not self.tls and self.ca_file is not None)
            or (not self.tls and (self.username is not None or self.password is not None))
            or (self.username is not None and not isinstance(self.username, str))
            or (self.password is not None and not isinstance(self.password, str))
            or (self.password is not None and not self.username)
            or type(self.qos) is not int
            or self.qos != 1
            or self.retain is not False
            or type(self.max_sample_age_s) is not int
            or not 1 <= self.max_sample_age_s <= 3600
            or not _finite(self.ack_timeout_s)
            or not 0 < self.ack_timeout_s <= 30
            or type(self.queue_size) is not int
            or not 1 <= self.queue_size <= 1024
        ):
            return "invalid_configuration"
        return None


@dataclass(frozen=True)
class RawMetric:
    sample_id: str
    captured_at_ms: int
    sensor_id: str
    metric: str
    topic: str
    payload: bytes


class MQTTClientError(Exception):
    """Stable nonsecret MQTT failure code."""

    def __init__(self, code: str):
        self.code = code if code in _ERROR_CODES else "worker_error"
        super().__init__(self.code)


def mqtt_status() -> dict:
    """Safe disabled state when no integration runtime exists."""
    return {
        "status": "disabled",
        "last_attempt_at_ms": None,
        "last_ack_at_ms": None,
        "last_error_code": None,
        "skipped_count": 0,
    }


def map_sample(event: Mapping, topic_prefix: str, group_id: str) -> tuple[RawMetric, ...]:
    """Map only valid, eligible live-shaped source events to raw messages.

    Pure function: no publication, no conversion/calibration/aggregation. Tests
    may supply live-shaped fixtures to this mapper without ever accessing a
    school broker. A mock-provenance event always yields no messages.
    """
    if not _topic_segment(topic_prefix) or not _topic_segment(group_id):
        raise ValueError("invalid MQTT topic segment")
    if (
        not isinstance(event, Mapping)
        or event.get("event_type") != "sensor.sample.v1"
        or event.get("mode") != "live"
        or not isinstance(event.get("sample_id"), str)
        or not event["sample_id"]
        or not isinstance(event.get("sample"), Mapping)
    ):
        return ()
    sample = event["sample"]
    sensor_id = sample.get("sensor_id")
    if not isinstance(sensor_id, str) or sensor_id not in _REGISTRY:
        return ()
    captured_at_ms = sample.get("captured_at_ms")
    measurements = sample.get("measurements")
    if (
        not _timestamp(captured_at_ms)
        or sample.get("status") not in ("ok", "partial")
        or not isinstance(measurements, list)
    ):
        return ()
    registry = _REGISTRY[sensor_id]
    seen = set()
    raw = []
    for measurement in measurements:
        if not isinstance(measurement, Mapping):
            return ()
        metric = measurement.get("metric")
        if not isinstance(metric, str):
            return ()
        if metric in seen:
            return ()  # structurally ambiguous event, no partial duplicate publication
        seen.add(metric)
        if metric not in registry:
            continue
        unit, suffix, minimum, maximum = registry[metric]
        value = measurement.get("value")
        if (
            measurement.get("quality") != "valid"
            or measurement.get("unit") != unit
            or not _finite(value)
            or not minimum <= value <= maximum
        ):
            continue
        # str(float) preserves Python's canonical numeric representation without
        # display rounding; decimal fixed-point rendering prevents exponent or comma.
        payload = format(Decimal(str(value)), "f").encode("utf-8")
        raw.append(
            RawMetric(
                sample_id=event["sample_id"],
                captured_at_ms=captured_at_ms,
                sensor_id=sensor_id,
                metric=metric,
                topic=f"{topic_prefix}/{group_id}/{sensor_id}/{suffix}",
                payload=payload,
            )
        )
    return tuple(raw)


class MQTTClient(Protocol):
    """One connection generation; bounded operations run only on worker thread."""

    def connect(self) -> bool: ...
    def is_connected(self) -> bool: ...
    def publish(
        self, topic: str, payload: bytes, *, qos: int, retain: bool, timeout_s: float
    ) -> bool: ...
    def disconnect(self) -> None: ...


MQTTClientFactory = Callable[[MQTTConfig], MQTTClient]


class MQTTPublisher:
    """Nonblocking sample ingress, bounded worker-only connection and delivery.

    A connection factory must be supplied explicitly; this class never chooses
    a real broker by itself. Each reconnect discards the old client and queue.
    """

    def __init__(
        self,
        config: MQTTConfig | None = None,
        *,
        mode: str = "mock",
        client_factory: MQTTClientFactory | None = None,
        clock: Callable[[], int] = clock_ms,
        monotonic: Callable[[], int] = monotonic_ms,
        jitter_s: Callable[[float], float] | None = None,
    ):
        if mode not in ("mock", "live"):
            raise ValueError("mode must be mock or live")
        self.config = config or MQTTConfig()
        self.mode = mode
        self._factory = client_factory
        self._clock = clock
        self._monotonic = monotonic
        self._jitter = jitter_s or (lambda cap: random.uniform(0.0, cap))
        self._lock = threading.Lock()
        self._step_lock = threading.Lock()
        self._queue: deque[RawMetric] = deque()
        self._client: MQTTClient | None = None
        self._closed = False
        self._retry_s = 1
        self._next_connect_ms: int | None = None
        self._state = mqtt_status()
        if mode == "live" and self.config.enabled is not False:
            error = self.config.error()
            if error is not None or client_factory is None:
                self._state.update(
                    status="unconfigured",
                    last_error_code=error or "missing_configuration",
                )
            else:
                self._state["status"] = "connecting"

    @property
    def active(self) -> bool:
        return (
            self.mode == "live"
            and self.config.enabled is True
            and self.config.error() is None
            and self._factory is not None
        )

    def status(self) -> dict:
        with self._lock:
            return dict(self._state)

    def offer(self, event: Mapping, now_ms: int | None = None) -> int:
        """Queue eligible raw metrics without network I/O; return count queued."""
        if not self.active:
            return 0
        # Successful validation means group_id is a confirmed string.
        messages = map_sample(event, self.config.topic_prefix, self.config.group_id)
        now = self._clock() if now_ms is None else now_ms
        accepted = 0
        with self._lock:
            if self._closed:
                return 0
            if self._state["status"] != "connected":
                self._state["skipped_count"] += len(messages)
                return 0
            for message in messages:
                if not self._is_fresh(message, now):
                    self._state["skipped_count"] += 1
                    self._state["last_error_code"] = "sample_expired"
                elif len(self._queue) >= self.config.queue_size:
                    self._state["skipped_count"] += 1
                    self._state["last_error_code"] = "queue_full"
                else:
                    self._queue.append(message)
                    accepted += 1
        return accepted

    def _is_fresh(self, message: RawMetric, now_ms: int) -> bool:
        return _timestamp(now_ms) and (
            0 <= now_ms - message.captured_at_ms <= self.config.max_sample_age_s * 1000
        )

    @staticmethod
    def _disconnect(client: MQTTClient | None) -> None:
        if client is not None:
            try:
                client.disconnect()
            except Exception:
                # The connection generation is discarded regardless of transport teardown.
                pass

    def _failure(
        self, client: MQTTClient | None, code: str, mono_ms: int, *, pending: int = 0
    ) -> None:
        with self._lock:
            if not self._closed:
                self._state["skipped_count"] += pending + len(self._queue)
                self._queue.clear()
                self._client = None
                self._state["status"] = (
                    "error"
                    if code in ("tls_error", "auth_error", "broker_rejected", "worker_error")
                    else "disconnected"
                )
                self._state["last_error_code"] = code
                base = self._retry_s
                try:
                    jitter = max(0.0, min(base * 0.1, float(self._jitter(base * 0.1))))
                    if not math.isfinite(jitter):
                        jitter = 0.0
                except (TypeError, ValueError, OverflowError):
                    jitter = 0.0
                self._next_connect_ms = mono_ms + min(60_000, math.ceil((base + jitter) * 1000))
                self._retry_s = min(60, base * 2)
        self._disconnect(client)

    def step(self, now_ms: int | None = None, *, monotonic_now_ms: int | None = None) -> None:
        """Run at most one connect attempt or publication on the dedicated worker.

        Explicit now_ms drives deterministic test timing; production uses separate
        monotonic scheduling and UTC event timestamps.
        """
        if not self.active or not self._step_lock.acquire(blocking=False):
            return
        try:
            self._step(now_ms, monotonic_now_ms)
        finally:
            self._step_lock.release()

    def _step(self, now_ms: int | None, monotonic_now_ms: int | None) -> None:
        now = self._clock() if now_ms is None else now_ms
        mono = (
            monotonic_now_ms
            if monotonic_now_ms is not None
            else (self._monotonic() if now_ms is None else now_ms)
        )

        def completed_mono() -> int:
            return self._monotonic() if now_ms is None and monotonic_now_ms is None else mono

        with self._lock:
            if self._closed:
                return
            client = self._client
            next_connect = self._next_connect_ms
        if client is None:
            if next_connect is not None and mono < next_connect:
                return
            with self._lock:
                self._state["status"] = "connecting"
            try:
                factory = self._factory
                if factory is None:
                    return
                client = factory(self.config)
                if not client.connect():
                    raise MQTTClientError("broker_rejected")
                if not client.is_connected():
                    raise MQTTClientError("network_error")
            except MQTTClientError as exc:
                self._failure(client, exc.code, completed_mono())
                return
            except TimeoutError:
                self._failure(client, "connect_timeout", completed_mono())
                return
            except OSError:
                self._failure(client, "network_error", completed_mono())
                return
            except Exception:
                self._failure(client, "worker_error", completed_mono())
                return
            with self._lock:
                closed = self._closed
                if not closed:
                    self._client = client
                    self._state.update(status="connected", last_error_code=None)
                    self._retry_s = 1
                    self._next_connect_ms = None
            if closed:
                self._disconnect(client)
            return

        try:
            if not client.is_connected():
                raise MQTTClientError("network_error")
        except Exception as exc:
            code = exc.code if isinstance(exc, MQTTClientError) else "network_error"
            self._failure(client, code, completed_mono())
            return

        with self._lock:
            if self._closed or self._client is not client or not self._queue:
                return
            message = self._queue.popleft()
            if not self._is_fresh(message, now):
                self._state["skipped_count"] += 1
                self._state["last_error_code"] = "sample_expired"
                return
            self._state["last_attempt_at_ms"] = now

        try:
            if not client.publish(
                message.topic,
                message.payload,
                qos=self.config.qos,
                retain=self.config.retain,
                timeout_s=self.config.ack_timeout_s,
            ):
                raise MQTTClientError("ack_timeout")
        except MQTTClientError as exc:
            self._failure(client, exc.code, completed_mono(), pending=1)
            return
        except TimeoutError:
            self._failure(client, "ack_timeout", completed_mono(), pending=1)
            return
        except Exception:
            self._failure(client, "publish_error", completed_mono(), pending=1)
            return
        ack_at = self._clock() if now_ms is None else now
        with self._lock:
            # Result belongs only to the client generation that issued the send.
            if not self._closed and self._client is client:
                if _timestamp(ack_at) and ack_at >= now:
                    self._state["last_ack_at_ms"] = ack_at
                    self._state["last_error_code"] = None
                else:
                    # Delivery happened, but an invalid clock cannot certify when.
                    self._state["last_error_code"] = "worker_error"

    def close(self) -> None:
        with self._lock:
            if self._closed:
                return
            self._closed = True
            client = self._client
            self._client = None
            self._state["skipped_count"] += len(self._queue)
            self._queue.clear()
            if self.active:
                self._state["status"] = "disconnected"
        self._disconnect(client)


class PahoMQTTClient:
    """Explicit, optional real MQTT transport adapter (not the default factory).

    No automatic reconnect; the supervisor creates a fresh clean-session client
    on loss to avoid stale in-flight retransmission across sessions. Paho is
    imported only when this approved factory is instantiated.
    """

    def __init__(self, config: MQTTConfig):
        if config.enabled is not True or config.error() is not None:
            raise MQTTClientError(config.error() or "missing_configuration")
        import paho.mqtt.client as paho

        self.config = config
        self._paho = paho
        group_hash = hashlib.sha256(config.group_id.encode()).hexdigest()[:8]
        client_id = f"sc-{group_hash}-{uuid.uuid4().hex[:8]}"
        self._client = paho.Client(
            callback_api_version=paho.CallbackAPIVersion.VERSION2,
            client_id=client_id,
            clean_session=True,
            protocol=paho.MQTTv311,
            reconnect_on_failure=False,
        )
        self._client.connect_timeout = config.ack_timeout_s
        self._connected = threading.Event()
        self._connack = threading.Event()
        self._conn_error: str | None = None
        self._loop_started = False
        self._client.on_connect = self._on_connect
        self._client.on_disconnect = self._on_disconnect
        if config.username is not None:
            self._client.username_pw_set(config.username, config.password)
        if config.tls:
            try:
                self._client.tls_set(ca_certs=config.ca_file)
                self._client.tls_insecure_set(False)
            except (OSError, ValueError, ssl.SSLError):
                raise MQTTClientError("tls_error") from None

    def _on_connect(self, client, userdata, flags, reason_code, properties):
        if reason_code == 0:
            self._connected.set()
        else:
            code = getattr(reason_code, "value", None)
            self._conn_error = "auth_error" if code in (134, 135) else "broker_rejected"
            self._connected.clear()
        self._connack.set()

    def _on_disconnect(self, client, userdata, disconnect_flags, reason_code, properties):
        self._connected.clear()
        self._connack.set()

    def connect(self) -> bool:
        try:
            result = self._client.connect(self.config.host, self.config.port, keepalive=60)
            if result != self._paho.MQTT_ERR_SUCCESS:
                raise MQTTClientError("network_error")
            result = self._client.loop_start()
            if result != self._paho.MQTT_ERR_SUCCESS:
                raise MQTTClientError("worker_error")
            self._loop_started = True
            if not self._connack.wait(self.config.ack_timeout_s):
                raise MQTTClientError("connect_timeout")
            if self._conn_error:
                raise MQTTClientError(self._conn_error)
            return self._connected.is_set()
        except ssl.SSLError:
            raise MQTTClientError("tls_error") from None
        except TimeoutError:
            raise MQTTClientError("connect_timeout") from None
        except OSError:
            raise MQTTClientError("network_error") from None

    def is_connected(self) -> bool:
        return self._connected.is_set() and self._client.is_connected()

    def publish(
        self, topic: str, payload: bytes, *, qos: int, retain: bool, timeout_s: float
    ) -> bool:
        if not self.is_connected():
            raise MQTTClientError("network_error")
        try:
            info = self._client.publish(topic, payload, qos=qos, retain=retain)
            if info.rc != self._paho.MQTT_ERR_SUCCESS:
                raise MQTTClientError("publish_error")
            info.wait_for_publish(timeout=timeout_s)
            return info.is_published()
        except (RuntimeError, ValueError):
            raise MQTTClientError("publish_error") from None

    def disconnect(self) -> None:
        self._connected.clear()
        try:
            self._client.disconnect()
        finally:
            if self._loop_started:
                self._client.loop_stop()
                self._loop_started = False


def make_paho_client(config: MQTTConfig) -> MQTTClient:
    """Supply explicitly only after teacher configuration and deployment review."""
    return PahoMQTTClient(config)
