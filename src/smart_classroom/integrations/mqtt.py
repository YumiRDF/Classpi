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

from ..clock_quality import clock_pair_continuous, clock_pair_valid, is_safe_clock_ms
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
    return is_safe_clock_ms(value)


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


@dataclass(frozen=True, slots=True)
class PublisherClockView:
    """Internal immutable feedback; not part of the REST/MQTT event schema.

    ``active`` is immutable-lifespan configuration eligibility; ``closed``
    overrides all others. On an active, open, known epoch, a consumed release
    with ``trusted=False`` denotes revocation, not a transport outage. The
    generation is an opaque process-local observation/admission token.
    """

    active: bool
    closed: bool
    epoch: int | None
    trusted: bool
    release_consumed: bool
    generation: int


@dataclass(frozen=True)
class _QueuedMetric:
    raw: RawMetric
    epoch: int
    generation: int
    enqueue_mono_ms: int
    age_at_enqueue_ms: int


@dataclass(frozen=True)
class _ClockObservation:
    generation: int
    sequence: int
    utc_ms: int | None
    mono_ms: int | None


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
        self._queue: deque[_QueuedMetric] = deque()
        # Future collector seam: no source event is eligible until its current
        # process-local epoch is explicitly trusted. Never infer trust from UTC.
        self._clock_epoch: int | None = None
        self._clock_trusted = False
        self._clock_release_used = False
        self._clock_generation = 0
        self._clock_pair: tuple[int, int] | None = None
        self._observation_sequence = 0
        self._last_observation_sequence = 0
        self._inflight_claim = False
        self._clock_warning = False
        self._client: MQTTClient | None = None
        self._closed = False
        # Terminal local-admission latch, separate from actual transport close.
        self._shutdown_revoked = False
        self._retry_s = 1
        self._next_connect_ms: int | None = None
        self._retry_delay_ms: int | None = None
        # Connection backoff belongs to the observed monotonic clock domain,
        # not to a trusted acquisition epoch. Track it even while untrusted.
        self._retry_last_mono_ms: int | None = None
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
        # Mode/config/factory are fixed by the reviewed lifespan. Recording
        # this fact once avoids even re-validating configuration in feedback.
        self._feedback_active = self._state["status"] == "connecting"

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

    def local_clock_state(self) -> PublisherClockView:
        """Return local immutable feedback; no clock, transport or callbacks.

        Configuration is fixed for this publisher lifespan. Only the six
        bounded fields are copied while holding its short memory-state lock.
        """
        with self._lock:
            return self._local_clock_view_locked()

    def _local_clock_view_locked(self) -> PublisherClockView:
        return PublisherClockView(
            active=self._feedback_active,
            closed=self._closed,
            epoch=self._clock_epoch,
            trusted=self._clock_trusted,
            release_consumed=self._clock_release_used,
            generation=self._clock_generation,
        )

    def revoke_local_clock_for_shutdown(self) -> PublisherClockView:
        """Atomically copy PRE-revocation feedback and close local admission.

        The caller retains the first returned view to distinguish a preexisting
        independent revocation from intentional lifecycle revocation. No clock,
        configuration validation, transport, DB or callback is performed here.
        Actual transport closure remains worker-owned and independently visible.
        This terminal publisher-lifespan latch never grants a later release.
        """
        with self._lock:
            before = self._local_clock_view_locked()
            if self._feedback_active and not self._closed and not self._shutdown_revoked:
                self._shutdown_revoked = True
                if self._clock_trusted:
                    self._invalidate_clock_locked("sample_expired")
            return before

    def set_local_clock_state(self, epoch: int, trusted: bool) -> None:
        """Apply the future internal collector signal; never perform transport I/O.

        Each epoch can be explicitly released once. A notification of a newer
        epoch invalidates the old generation even if it is already trusted.
        Revocation/local discontinuity cannot be undone by replaying a trusted
        notification for that epoch. Older notifications are ignored.
        """
        if not self.active:
            return
        with self._lock:
            if self._closed or self._shutdown_revoked:
                return
            if not _timestamp(epoch) or type(trusted) is not bool:
                self._invalidate_clock_locked("worker_error")
                return
            if self._clock_epoch is not None and epoch < self._clock_epoch:
                return
            if self._clock_epoch is None or epoch > self._clock_epoch:
                previously_eligible = self._clock_trusted or bool(self._queue)
                self._discard_queue_locked()
                self._clock_epoch = epoch
                self._clock_trusted = False
                self._clock_release_used = False
                self._clock_generation += 1
                self._clock_pair = None
                if previously_eligible:
                    self._state["last_error_code"] = "sample_expired"
                    self._clock_warning = True
            if not trusted:
                if self._clock_trusted:
                    self._invalidate_clock_locked("sample_expired")
                return
            if not self._clock_release_used:
                self._clock_release_used = True
                self._clock_trusted = True
                self._clock_generation += 1
                self._clock_pair = None

    def _discard_queue_locked(self) -> None:
        self._state["skipped_count"] += len(self._queue)
        self._queue.clear()

    def _invalidate_clock_locked(self, code: str) -> None:
        self._discard_queue_locked()
        self._clock_trusted = False
        self._clock_release_used = True
        self._clock_generation += 1
        self._clock_pair = None
        self._state["last_error_code"] = code
        self._clock_warning = True

    def _read_clock(self, now_ms: int | None, monotonic_now_ms: int | None) -> _ClockObservation:
        # Take a generation/ordering ticket first; clock callbacks never hold
        # the state lock or delay the collector's clock signal behind I/O.
        with self._lock:
            generation = self._clock_generation
            self._observation_sequence += 1
            sequence = self._observation_sequence
        try:
            utc = self._clock() if now_ms is None else now_ms
            # Explicit UTC must never be treated as elapsed monotonic time.
            # Deterministic fixtures can provide each override independently.
            mono = self._monotonic() if monotonic_now_ms is None else monotonic_now_ms
        except Exception:
            utc, mono = None, None
        return _ClockObservation(generation, sequence, utc, mono)

    def _observe_clock_locked(self, observation: _ClockObservation) -> bool:
        """Reject crossing/obsolete observations, latch actual clock faults."""
        if (
            self._shutdown_revoked
            or observation.generation != self._clock_generation
            or observation.sequence <= self._last_observation_sequence
        ):
            return False
        self._last_observation_sequence = observation.sequence
        utc, mono = observation.utc_ms, observation.mono_ms
        self._observe_retry_clock_locked(mono)
        if not self._clock_trusted:
            return False
        if not clock_pair_valid(utc, mono):
            self._invalidate_clock_locked("worker_error")
            return False
        if self._clock_pair is not None:
            if not clock_pair_continuous(self._clock_pair, (utc, mono)):
                self._invalidate_clock_locked("worker_error")
                return False
        self._clock_pair = (utc, mono)
        return True

    def _observe_retry_clock_locked(self, mono_ms: int | None) -> None:
        """Rebase a scheduled backoff only on an observed valid mono regression.

        Restart the previously selected bounded delay in the lower domain;
        do not release or revoke an acquisition epoch, change transport/ACK
        evidence, or replay data. The separate trusted-pair guard still handles
        acquisition-clock discontinuities.
        """
        if not _timestamp(mono_ms):
            return
        previous = self._retry_last_mono_ms
        if previous is not None and mono_ms < previous and self._next_connect_ms is not None:
            assert self._retry_delay_ms is not None
            self._next_connect_ms = mono_ms + self._retry_delay_ms
        self._retry_last_mono_ms = mono_ms

    def offer(
        self,
        event: Mapping,
        now_ms: int | None = None,
        *,
        monotonic_now_ms: int | None = None,
        expected_epoch: int | None = None,
    ) -> int:
        """Queue raw metrics only for the producer's retained local epoch.

        ``expected_epoch`` is private admission authority, not a raw field.
        Missing, malformed, old or mismatched authority never changes clock
        trust or timestamps; valid-shaped suppressed metrics count as skipped.
        Check at entry and final append, never infer authority from a snapshot
        or capture time. The sole producer must supply its actual local token.
        """
        if not self.active:
            return 0
        with self._lock:
            if self._closed or self._shutdown_revoked:
                return 0
            starting_generation = self._clock_generation
            authorized_at_start = self._matches_expected_epoch_locked(expected_epoch)
        # Successful validation means group_id is a confirmed string.
        messages = map_sample(event, self.config.topic_prefix, self.config.group_id)
        if not messages:
            return 0
        # Reject wrong authority before any clock callback. A concurrent epoch
        # transition during mapping cannot turn an unauthorized offer into an
        # authorized one, and cannot reset the independently observed clock.
        with self._lock:
            if self._closed or self._shutdown_revoked:
                return 0
            if (
                not authorized_at_start
                or starting_generation != self._clock_generation
                or not self._matches_expected_epoch_locked(expected_epoch)
            ):
                self._state["skipped_count"] += len(messages)
                return 0
        observation = self._read_clock(now_ms, monotonic_now_ms)
        accepted = 0
        with self._lock:
            if self._closed or self._shutdown_revoked:
                return 0
            if (
                starting_generation != self._clock_generation
                or not self._matches_expected_epoch_locked(expected_epoch)
            ):
                self._state["skipped_count"] += len(messages)
                return 0
            if not self._observe_clock_locked(observation):
                self._state["skipped_count"] += len(messages)
                if self._state["last_error_code"] is None:
                    self._state["last_error_code"] = "sample_expired"
                    self._clock_warning = True
                return 0
            if self._state["status"] != "connected":
                self._state["skipped_count"] += len(messages)
                return 0
            now, mono = observation.utc_ms, observation.mono_ms
            assert self._clock_epoch is not None and now is not None and mono is not None
            for message in messages:
                if not self._is_fresh(message, now):
                    self._state["skipped_count"] += 1
                    self._state["last_error_code"] = "sample_expired"
                elif len(self._queue) >= self.config.queue_size:
                    self._state["skipped_count"] += 1
                    self._state["last_error_code"] = "queue_full"
                else:
                    self._queue.append(
                        _QueuedMetric(
                            message,
                            self._clock_epoch,
                            self._clock_generation,
                            mono,
                            now - message.captured_at_ms,
                        )
                    )
                    accepted += 1
        return accepted

    def _matches_expected_epoch_locked(self, expected_epoch: int | None) -> bool:
        return _timestamp(expected_epoch) and expected_epoch == self._clock_epoch

    def _is_fresh(self, message: RawMetric, now_ms: int) -> bool:
        return _timestamp(now_ms) and (
            0 <= now_ms - message.captured_at_ms <= self.config.max_sample_age_s * 1000
        )

    def _queued_is_fresh(self, item: _QueuedMetric, now_ms: int, mono_ms: int) -> bool:
        return (
            self._clock_trusted
            and item.epoch == self._clock_epoch
            and item.generation == self._clock_generation
            and self._is_fresh(item.raw, now_ms)
            and 0 <= mono_ms - item.enqueue_mono_ms
            and item.age_at_enqueue_ms + mono_ms - item.enqueue_mono_ms
            <= self.config.max_sample_age_s * 1000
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
        # Worker-only retry calculation; an injected jitter callback must not
        # delay the state/ingress lock or the clock-alarm signal.
        base = self._retry_s
        try:
            jitter = max(0.0, min(base * 0.1, float(self._jitter(base * 0.1))))
            if not math.isfinite(jitter):
                jitter = 0.0
        except (TypeError, ValueError, OverflowError):
            jitter = 0.0
        with self._lock:
            if not self._closed:
                self._state["skipped_count"] += pending
                if pending:
                    self._inflight_claim = False
                self._discard_queue_locked()
                self._client = None
                self._state["status"] = (
                    "error"
                    if code in ("tls_error", "auth_error", "broker_rejected", "worker_error")
                    else "disconnected"
                )
                self._state["last_error_code"] = code
                # This is now the transport failure reason. Any existing
                # clock revocation still controls eligibility independently.
                self._clock_warning = False
                # Another accepted observation may have changed the domain
                # while the failed operation or retry-jitter callback ran.
                anchor = self._retry_last_mono_ms
                if anchor is None:
                    anchor = mono_ms
                self._retry_delay_ms = min(60_000, math.ceil((base + jitter) * 1000))
                self._next_connect_ms = anchor + self._retry_delay_ms
                self._retry_s = min(60, base * 2)
        self._disconnect(client)

    def step(self, now_ms: int | None = None, *, monotonic_now_ms: int | None = None) -> None:
        """Run at most one connect attempt or publication on the dedicated worker.

        Explicit fixture overrides are independent; production reads distinct
        monotonic scheduling and UTC event timestamps.
        """
        if not self.active or not self._step_lock.acquire(blocking=False):
            return
        try:
            with self._lock:
                if self._closed or self._shutdown_revoked:
                    return
            self._step(now_ms, monotonic_now_ms)
        finally:
            self._step_lock.release()

    def _step(self, now_ms: int | None, monotonic_now_ms: int | None) -> None:
        opening = self._read_clock(now_ms, monotonic_now_ms)
        mono = opening.mono_ms

        with self._lock:
            if self._closed or self._shutdown_revoked:
                return
            if (
                opening.generation != self._clock_generation
                or opening.sequence <= self._last_observation_sequence
            ):
                return
            self._observe_clock_locked(opening)
            # Transport supervision has its own lifecycle, but invalid clock
            # values cannot supply even a monotonic retry deadline.
            if not _timestamp(opening.utc_ms) or not _timestamp(mono):
                return
            client = self._client

        def completed_mono() -> int:
            completed = self._read_clock(now_ms, monotonic_now_ms)
            with self._lock:
                if not self._closed:
                    self._observe_clock_locked(completed)
                # A genuine observed rollback supplies the new retry domain;
                # rejecting it here would schedule against the obsolete one.
                return self._retry_last_mono_ms if self._retry_last_mono_ms is not None else mono

        if client is None:
            with self._lock:
                if self._closed or self._shutdown_revoked or self._client is not None:
                    return
                # Read current domain and deadline together. Ingress can have
                # observed a rollback after the opening observation.
                if self._next_connect_ms is not None and (
                    self._retry_last_mono_ms is None
                    or self._retry_last_mono_ms < self._next_connect_ms
                ):
                    return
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
            connected = self._read_clock(now_ms, monotonic_now_ms)
            with self._lock:
                retired = self._closed or self._shutdown_revoked
                if not retired:
                    self._observe_clock_locked(connected)
                    self._client = client
                    self._state["status"] = "connected"
                    # Preserve a clock/expiry or delivery warning until a new
                    # certified ACK; connection success is not delivery proof.
                    if not self._clock_warning and self._state["last_error_code"] not in (
                        "sample_expired",
                        "queue_full",
                        "publish_error",
                        "ack_timeout",
                    ):
                        self._state["last_error_code"] = None
                    self._retry_s = 1
                    self._next_connect_ms = None
                    self._retry_delay_ms = None
            if retired:
                self._disconnect(client)
            return

        try:
            if not client.is_connected():
                raise MQTTClientError("network_error")
        except Exception as exc:
            code = exc.code if isinstance(exc, MQTTClientError) else "network_error"
            self._failure(client, code, completed_mono())
            return

        # is_connected() can take time. Validate a new observation immediately
        # before the atomic handoff, not one taken at the beginning of step().
        sending = self._read_clock(now_ms, monotonic_now_ms)
        with self._lock:
            if self._closed or self._shutdown_revoked or self._client is not client:
                return
            if not self._observe_clock_locked(sending):
                return
            if not self._queue:
                return
            item = self._queue.popleft()
            now, send_mono = sending.utc_ms, sending.mono_ms
            assert now is not None and send_mono is not None
            if not self._queued_is_fresh(item, now, send_mono):
                self._state["skipped_count"] += 1
                self._state["last_error_code"] = "sample_expired"
                return
            message = item.raw
            send_generation = item.generation
            self._state["last_attempt_at_ms"] = now
            self._inflight_claim = True

        # The handoff above is the in-flight boundary. No state lock is held
        # over transport/ACK; a subsequent alarm cannot recall a claimed send.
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
        completion = self._read_clock(now_ms, monotonic_now_ms)
        with self._lock:
            # Result belongs only to the client and clock generation that
            # issued the send; a real transfer may already have happened.
            if not self._closed and self._client is client:
                self._inflight_claim = False
                if (
                    send_generation == self._clock_generation
                    and self._observe_clock_locked(completion)
                    and completion.utc_ms >= now
                    and completion.mono_ms >= send_mono
                ):
                    self._state["last_ack_at_ms"] = completion.utc_ms
                    self._state["last_error_code"] = None
                    self._clock_warning = False
                else:
                    # The transport reported an ACK; an invalid clock/generation
                    # cannot certify the completion time or recall the send.
                    self._state["skipped_count"] += 1
                    self._state["last_error_code"] = "worker_error"
                    self._clock_warning = True

    def close(self) -> None:
        with self._lock:
            if self._closed:
                return
            self._closed = True
            client = self._client
            self._client = None
            self._discard_queue_locked()
            if self._inflight_claim:
                # A late completion after explicit close cannot certify
                # delivery; account for this claimed send exactly once.
                self._inflight_claim = False
                self._state["skipped_count"] += 1
                self._state["last_error_code"] = "worker_error"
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
