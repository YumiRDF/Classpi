"""Lifespan-owned collector, state snapshots and single decision/LED pipeline."""

from __future__ import annotations

import asyncio
import copy
import logging
import re
import threading
import time
from collections.abc import Callable, Sequence
from typing import Any

from .models import (
    SENSOR_REGISTRY,
    SampleContractError,
    failed_sample,
    is_safe_int,
    make_event,
    validate_event,
)
from .settings import AppConfig, settings_snapshot
from .storage import Storage, StorageError
from .ventilation import VentilationEngine, freshness_signature, source_health

logger = logging.getLogger(__name__)


def utc_ms() -> int:
    return time.time_ns() // 1_000_000


def empty_weather(*, failure: bool = False) -> dict:
    return {
        "status": "unavailable" if failure else "unconfigured",
        "source": "Open-Meteo",
        "location": None,
        "observed_at_ms": None,
        "fetched_at_ms": None,
        "values": None,
        "error_code": "worker_error" if failure else "missing_location",
    }


def empty_mqtt(*, failure: bool = False) -> dict:
    return {
        "status": "error" if failure else "disabled",
        "last_attempt_at_ms": None,
        "last_ack_at_ms": None,
        "last_error_code": "worker_error" if failure else None,
        "skipped_count": 0,
    }


class NullIntegrations:
    """Explicit local-only fallback, no network behavior."""

    def __init__(self, *, failure: bool = False) -> None:
        self.failure = failure

    def start(self) -> None:
        pass

    def stop(self) -> None:
        pass

    def enqueue_sample(self, event: dict) -> None:
        pass

    def get_weather_status(self, now_ms: int | None = None) -> dict:
        return empty_weather(failure=self.failure)

    def get_mqtt_status(self) -> dict:
        return empty_mqtt(failure=self.failure)


def _error_code(value: Any) -> bool:
    return isinstance(value, str) and re.fullmatch(r"[a-z][a-z0-9_]{0,63}", value) is not None


def _validate_led(result: Any, decision_id: str, mode: str) -> bool:
    if (
        not isinstance(result, dict)
        or set(result) != {"decision_id", "write_status", "last_write_at_ms", "error_code"}
        or result["decision_id"] != decision_id
    ):
        return False
    state, timestamp, error = (
        result["write_status"],
        result["last_write_at_ms"],
        result["error_code"],
    )
    if state == ("simulated" if mode == "mock" else "ok"):
        return is_safe_int(timestamp) and error is None
    if state == "error":
        return is_safe_int(timestamp) and _error_code(error)
    if state == "not_attempted":
        return timestamp is None and (error is None or _error_code(error))
    return False


class Backend:
    """Thread-safe state, one collector loop, one serialized LED dispatch."""

    def __init__(
        self,
        config: AppConfig,
        store: Storage,
        sensors: Sequence[Any],
        led: Any,
        integrations: Any | None = None,
        *,
        clock_ms: Callable[[], int] = utc_ms,
    ) -> None:
        self.config = config
        self.store = store
        self.sensors = list(sensors)
        if [sensor.sensor_id for sensor in self.sensors] != list(SENSOR_REGISTRY):
            raise ValueError("Adapters must match the mandatory sensor registry/order.")
        self.led_adapter = led
        self.integrations = integrations if integrations is not None else NullIntegrations()
        self.clock_ms = clock_ms
        self.lock = threading.RLock()
        self.led_lock = threading.Lock()
        self.stop_event = asyncio.Event()
        self.engine = VentilationEngine()
        self.latest = store.latest_samples(config.mode)
        self.last_valid = store.latest_valid_times(config.mode)
        self.revision, self.ventilation_settings = store.get_settings()
        self.collector_health = {
            "status": "starting",
            "last_sample_at_ms": max(
                (s["captured_at_ms"] for s in self.latest.values()), default=None
            ),
            "last_error_code": None,
        }
        self.storage_health = {"status": "ok", "last_write_at_ms": None, "last_error_code": None}
        self.bad_sources: set[str] = set()
        self.sink_failed = False
        self.pending_led: dict | None = None
        self.decision: dict = {}
        self.led_result: dict = {}
        self._signature: tuple | None = None
        self._evaluate_locked(clock_ms())

    @property
    def stale_after_ms(self) -> int:
        return self.config.stale_after_s * 1000

    def _usable_sources(self) -> dict[str, dict]:
        # A known malformed adapter response is not a new sample. Suppress its
        # previous sample for decisions until the next accepted attempt.
        return {sid: s for sid, s in self.latest.items() if sid not in self.bad_sources}

    def _evaluate_locked(self, now_ms: int) -> None:
        samples = self._usable_sources()
        self.decision = self.engine.evaluate(
            samples,
            self.last_valid,
            self.ventilation_settings,
            now_ms,
            self.stale_after_ms,
        )
        self._signature = freshness_signature(samples, self.last_valid, now_ms, self.stale_after_ms)
        self.pending_led = copy.deepcopy(self.decision) if self.led_adapter is not None else None
        self.led_result = {
            "decision_id": self.decision["decision_id"],
            "write_status": "pending" if self.led_adapter is not None else "not_attempted",
            "last_write_at_ms": None,
            "error_code": None if self.led_adapter is not None else "not_configured",
        }

    def _refresh_time_locked(self, now_ms: int) -> None:
        signature = freshness_signature(
            self._usable_sources(), self.last_valid, now_ms, self.stale_after_ms
        )
        if signature != self._signature:
            self._evaluate_locked(now_ms)

    def dispatch_pending_led(self) -> None:
        """Serialize commands; never replace a newer decision's pending result."""
        if self.led_adapter is None:
            return
        with self.led_lock:
            while True:
                with self.lock:
                    decision = self.pending_led
                    self.pending_led = None
                if decision is None:
                    return
                decision_id = decision["decision_id"]
                try:
                    result = self.led_adapter.write(copy.deepcopy(decision))
                    if not _validate_led(result, decision_id, self.config.mode):
                        raise ValueError("invalid_led_result")
                except Exception:
                    result = {
                        "decision_id": decision_id,
                        "write_status": "error",
                        "last_write_at_ms": self.clock_ms(),
                        "error_code": "driver_error",
                    }
                    logger.warning("LED adapter failed or returned invalid result.")
                with self.lock:
                    if self.decision["decision_id"] == decision_id:
                        self.led_result = copy.deepcopy(result)

    def _collector_failure_locked(self, code: str, source_id: str | None = None) -> None:
        self.collector_health["status"] = "degraded"
        self.collector_health["last_error_code"] = code
        if source_id in SENSOR_REGISTRY:
            self.bad_sources.add(source_id)
            self._evaluate_locked(self.clock_ms())

    def _storage_failure_locked(self, code: str) -> None:
        self.storage_health.update(status="error", last_error_code=code)

    def _storage_success_locked(self, now_ms: int) -> None:
        self.storage_health.update(status="ok", last_write_at_ms=now_ms, last_error_code=None)

    def ingest_event(self, event: dict, *, source_id: str | None = None) -> bool:
        """Commit before dispatching sensor event, never enqueue before persistence."""
        try:
            validate_event(event, self.config.mode)
            if source_id is not None and event["sample"]["sensor_id"] != source_id:
                raise SampleContractError("adapter_id_mismatch")
        except SampleContractError:
            with self.lock:
                self._collector_failure_locked("invalid_sample", source_id)
            logger.warning("Rejected invalid sensor event.")
            self.dispatch_pending_led()
            return False
        sample = event["sample"]
        try:
            with self.lock:
                inserted = self.store.append_event(event, self.config.mode)
                if not inserted:  # idempotent duplicate; no extra LED or MQTT event
                    return True
                now_ms = self.clock_ms()
                self._storage_success_locked(now_ms)
                sensor_id = sample["sensor_id"]
                timestamp = sample["captured_at_ms"]
                prior = self.latest.get(sensor_id)
                if prior is None or timestamp >= prior["captured_at_ms"]:
                    self.latest[sensor_id] = copy.deepcopy(sample)
                    self.bad_sources.discard(sensor_id)
                for measurement in sample["measurements"]:
                    if measurement["quality"] == "valid":
                        key = sensor_id, measurement["metric"]
                        self.last_valid[key] = max(timestamp, self.last_valid.get(key, timestamp))
                prior_timestamp = self.collector_health["last_sample_at_ms"]
                self.collector_health["last_sample_at_ms"] = (
                    timestamp if prior_timestamp is None else max(timestamp, prior_timestamp)
                )
                if self.collector_health["status"] == "starting":
                    self.collector_health["status"] = "running"
                self._evaluate_locked(now_ms)
        except SampleContractError:
            with self.lock:
                self._collector_failure_locked("sample_id_conflict", source_id)
            logger.warning("Rejected conflicting sample ID.")
            self.dispatch_pending_led()
            return False
        except StorageError:
            with self.lock:
                self._storage_failure_locked("sample_write_failed")
                self._collector_failure_locked("sample_write_failed", source_id)
            logger.warning("Sensor attempt could not be persisted.")
            self.dispatch_pending_led()
            return False
        # The integration contract's enqueue is nonblocking and owns network I/O.
        # It receives the committed envelope; mock events cannot reach school MQTT.
        try:
            self.integrations.enqueue_sample(copy.deepcopy(event))
            with self.lock:
                self.sink_failed = False
        except Exception:
            with self.lock:
                self.sink_failed = True
            logger.warning("Integration rejected sample offer.")
        self.dispatch_pending_led()
        return True

    async def _read_one(self, sensor: Any) -> bool:
        try:
            sample = await asyncio.to_thread(sensor.read)
        except Exception:
            sample = failed_sample(sensor.sensor_id, self.clock_ms(), "driver_error")
            logger.warning("Sensor adapter raised an unexpected read error.")
        # Validate/commit in worker thread so SQLite never blocks the event loop.
        try:
            event = make_event(sample, self.config.mode)
        except SampleContractError:
            with self.lock:
                self._collector_failure_locked("invalid_sample", sensor.sensor_id)
            logger.warning("Rejected malformed sensor adapter response.")
            await asyncio.to_thread(self.dispatch_pending_led)
            return False
        return await asyncio.to_thread(self.ingest_event, event, source_id=sensor.sensor_id)

    async def collect_round(self) -> None:
        # Distinct adapters read independently; the next round starts only when
        # both bounded reads finish. No overlapping read of the same adapter.
        outcomes = await asyncio.gather(*(self._read_one(sensor) for sensor in self.sensors))
        with self.lock:
            if all(outcomes):
                self.collector_health.update(status="running", last_error_code=None)
            else:
                self.collector_health["status"] = "degraded"

    def tick(self) -> None:
        with self.lock:
            self._refresh_time_locked(self.clock_ms())
        self.dispatch_pending_led()

    async def run(self) -> None:
        """Monotonic cadence, no catch-up burst, periodic independent stale check."""
        loop = asyncio.get_running_loop()
        interval = self.config.sample_interval_s
        next_capture = loop.time() + interval
        while not self.stop_event.is_set():
            if loop.time() >= next_capture:
                await self.collect_round()
                now = loop.time()
                next_capture += interval * (max(0, int((now - next_capture) // interval)) + 1)
            await asyncio.to_thread(self.tick)
            wait = max(0.0, min(0.5, next_capture - loop.time()))
            try:
                await asyncio.wait_for(self.stop_event.wait(), timeout=wait)
            except TimeoutError:
                pass
        with self.lock:
            self.collector_health["status"] = "stopped"

    def get_settings(self) -> dict:
        with self.lock:
            return settings_snapshot(self.config, self.revision, self.ventilation_settings)

    def update_settings(self, revision: int, changes: dict) -> dict:
        try:
            with self.lock:
                new_revision, values = self.store.patch_settings(revision, changes)
                self.revision, self.ventilation_settings = new_revision, values
                self._storage_success_locked(self.clock_ms())
                self.engine.reset()
                self._evaluate_locked(self.clock_ms())
                return settings_snapshot(self.config, self.revision, values)
        except StorageError:
            with self.lock:
                self._storage_failure_locked("settings_write_failed")
            raise

    def history(self, query: Any) -> dict:
        try:
            return self.store.history(self.config.mode, query)
        except StorageError:
            with self.lock:
                self._storage_failure_locked("history_read_failed")
            raise

    def snapshot(self) -> dict:
        with self.lock:
            now_ms = self.clock_ms()
            # Catch actual expiry transitions even at the boundary between
            # background ticks. This queues a pending command; GET does not
            # dispatch GPIO or do network/adapter reads and repeated GETs do
            # not create new decisions without an input/freshness transition.
            self._refresh_time_locked(now_ms)
            result = {
                "mode": self.config.mode,
                "server_time_ms": now_ms,
                "settings_revision": self.revision,
                "sensors": [self.latest[sid] for sid in SENSOR_REGISTRY if sid in self.latest],
                "ventilation": self.decision,
                "led": self.led_result,
                "health": {
                    "sensors": source_health(
                        self.latest, self.last_valid, now_ms, self.stale_after_ms
                    ),
                    "collector": self.collector_health,
                    "storage": self.storage_health,
                },
            }
            result = copy.deepcopy(result)
            sink_failed = self.sink_failed
        # These are cached, non-network status getters owned by integrations.
        try:
            result["weather"] = copy.deepcopy(self.integrations.get_weather_status(now_ms))
        except Exception:
            result["weather"] = empty_weather(failure=True)
        try:
            mqtt = copy.deepcopy(self.integrations.get_mqtt_status())
            if sink_failed:
                mqtt.update(status="error", last_error_code="worker_error")
            result["health"]["mqtt"] = mqtt
        except Exception:
            result["health"]["mqtt"] = empty_mqtt(failure=True)
        return result
