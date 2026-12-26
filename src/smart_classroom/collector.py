"""Lifespan-owned collector, state snapshots and single decision/LED pipeline."""

from __future__ import annotations

import asyncio
import copy
import logging
import re
import threading
import time
import uuid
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
from .ventilation import VentilationEngine, freshness_signature, is_fresh, source_health

logger = logging.getLogger(__name__)


def utc_ms() -> int:
    return time.time_ns() // 1_000_000


def monotonic_ms() -> int:
    return time.monotonic_ns() // 1_000_000


CLOCK_JUMP_TOLERANCE_MS = 5_000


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
        monotonic_clock_ms: Callable[[], int] | None = None,
    ) -> None:
        self.config = config
        self.store = store
        self.sensors = list(sensors)
        if [sensor.sensor_id for sensor in self.sensors] != list(SENSOR_REGISTRY):
            raise ValueError("Adapters must match the mandatory sensor registry/order.")
        self.led_adapter = led
        self.integrations = integrations if integrations is not None else NullIntegrations()
        self.clock_ms = clock_ms
        # The real default always checks wall/monotonic offset. Deterministic
        # legacy test clocks can instead inject a matching monotonic clock.
        self.monotonic_clock_ms = (
            monotonic_clock_ms
            if monotonic_clock_ms is not None
            else (monotonic_ms if clock_ms is utc_ms else None)
        )
        self._clock_anchor: tuple[int, int | None] | None = None
        self._clock_pending = False
        self._clock_alarm_wall: int | None = None
        self._clock_alarm_samples: set[str] = set()
        self._recovery_anchor: tuple[int, int | None] | None = None
        self._checkpoint_anchor: tuple[int, int | None] | None = None
        self._run_token = str(uuid.uuid4())
        # Must durably mark the process active before any acquisition/output.
        self.store.begin_collector_run(config.mode, self._run_token, clock_ms())
        persisted_clock = store.clock_status(config.mode)
        self._clock_epoch = persisted_clock[0] if persisted_clock else None
        self._clock_global_pending = persisted_clock[1] if persisted_clock else False
        self.lock = threading.RLock()
        self.led_lock = threading.Lock()
        self.stop_event = asyncio.Event()
        self.engine = VentilationEngine()
        self.latest, self.last_valid, self.current_state = store.current_view(config.mode)
        self.revision, self.ventilation_settings = store.get_settings()
        self.collector_health = {
            "status": "starting",
            "last_sample_at_ms": max(
                (
                    state["last_attempt_at_ms"]
                    for state in self.current_state.values()
                    if state["last_attempt_at_ms"] is not None
                ),
                default=None,
            ),
            "last_error_code": None,
        }
        self.storage_health = {"status": "ok", "last_write_at_ms": None, "last_error_code": None}
        self.awaiting_local = set(SENSOR_REGISTRY)
        self.ephemeral_faults: dict[str, dict] = {}
        self.bad_sources = set(SENSOR_REGISTRY)  # fail closed until actual local acquisition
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
                alarm_write_failed = False
                with self.lock:
                    # LED serialization may have waited while wall time moved.
                    # Observe at the actual dispatch boundary, not just at
                    # decision evaluation or last offer.
                    now = self.clock_ms()
                    self._detect_clock_locked(now)
                    try:
                        self._persist_clock_alarm_locked(now)
                    except StorageError:
                        alarm_write_failed = True
                        self._storage_failure_locked("clock_state_failed")
                        self.bad_sources.update(SENSOR_REGISTRY)
                        self._refresh_time_locked(now)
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
                if alarm_write_failed:
                    # Do not spin forever creating/retrying caution commands
                    # against unavailable persistence; the collector retries.
                    return

    def _refresh_current_locked(self) -> None:
        self.latest, self.last_valid, self.current_state = self.store.current_view(self.config.mode)
        self.current_state.update(self.ephemeral_faults)
        self.bad_sources = self.awaiting_local | {
            sid
            for sid, state in self.current_state.items()
            if state["fault_code"] is not None or not state["trusted"]
        }
        if self._clock_pending or self._clock_global_pending:
            self.bad_sources.update(SENSOR_REGISTRY)

    def _collector_failure_locked(
        self, code: str, source_id: str | None = None, *, checked_at: int | None = None
    ) -> None:
        if self._clock_pending or self._clock_global_pending:
            code = "clock_uncertain"
        self.collector_health["status"] = "degraded"
        self.collector_health["last_error_code"] = code
        if source_id in SENSOR_REGISTRY:
            self.awaiting_local.discard(source_id)
            self.bad_sources.add(source_id)
            self.current_state[source_id]["checked_at_ms"] = checked_at
            self.current_state[source_id]["fault_code"] = code
            if checked_at is not None:
                try:
                    self.store.record_source_fault(self.config.mode, source_id, checked_at, code)
                    self.ephemeral_faults.pop(source_id, None)
                except StorageError:
                    # Fail closed in memory even if the other sensor commits
                    # and refreshes the database-backed source state.
                    self.ephemeral_faults[source_id] = dict(self.current_state[source_id])
                    self._storage_failure_locked("source_state_failed")
            self._evaluate_locked(self.clock_ms())

    def _storage_failure_locked(self, code: str) -> None:
        self.storage_health.update(status="error", last_error_code=code)

    def _storage_success_locked(self, now_ms: int) -> None:
        self.storage_health.update(status="ok", last_write_at_ms=now_ms, last_error_code=None)

    def ingest_event(self, event: dict, *, source_id: str | None = None) -> bool:
        """Unverified/replayed envelope: archive only; never current or MQTT."""
        try:
            validate_event(event, self.config.mode)
            if source_id is not None and event["sample"]["sensor_id"] != source_id:
                raise SampleContractError("adapter_id_mismatch")
            with self.lock:
                self.store.append_event(event, self.config.mode)
            return True
        except SampleContractError:
            logger.warning("Rejected invalid/conflicting archive event.")
            return False
        except StorageError:
            with self.lock:
                self._storage_failure_locked("sample_write_failed")
            return False

    def _clock_pair(self, wall: int) -> tuple[int, int | None]:
        return wall, self.monotonic_clock_ms() if self.monotonic_clock_ms is not None else None

    def _latch_clock_locked(self, now: int) -> None:
        self._clock_alarm_wall = (
            now if self._clock_alarm_wall is None else min(now, self._clock_alarm_wall)
        )
        self._recovery_anchor = None
        self._checkpoint_anchor = None
        self._clock_global_pending = True
        if not self._clock_pending:
            self._clock_pending = True
            self.bad_sources.update(SENSOR_REGISTRY)
            self.collector_health.update(status="degraded", last_error_code="clock_uncertain")
            self._evaluate_locked(now)

    def _detect_clock_locked(self, now: int) -> bool:
        """Observe clock continuity; latch a fail-closed alarm even between rounds."""
        wall, mono = self._clock_pair(now)
        previous = self._clock_anchor
        self._clock_anchor = wall, mono
        if previous is not None:
            wall0, mono0 = previous
            if now < wall0 or (
                mono is not None
                and mono0 is not None
                and (mono < mono0 or abs((now - wall0) - (mono - mono0)) > CLOCK_JUMP_TOLERANCE_MS)
            ):
                self._latch_clock_locked(now)
        return self._clock_pending

    def _persist_clock_alarm_locked(
        self, now: int, *, quarantine_sample_id: str | None = None
    ) -> None:
        if not self._clock_pending:
            return
        if quarantine_sample_id is not None:
            self._clock_alarm_samples.add(quarantine_sample_id)
        self.store.flag_clock_uncertain(
            self.config.mode,
            now,
            quarantine_after=self._clock_alarm_wall,
            quarantine_sample_ids=tuple(sorted(self._clock_alarm_samples)),
        )
        # Preserve these exact affected IDs across transient storage failure;
        # clear only after a committed quarantine transaction.
        self._clock_alarm_samples.clear()
        self._clock_pending = False
        self._clock_alarm_wall = None
        self._clock_global_pending = True
        state = self.store.clock_status(self.config.mode)
        self._clock_epoch = state[0] if state else None
        # A new-process stable observation interval is required; persisted
        # elapsed wall time while this process was absent is never sufficient.
        self._recovery_anchor = self._clock_pair(now)
        self._refresh_current_locked()
        self._evaluate_locked(now)

    def _observed_recovery_ms_locked(self, now: int) -> int:
        if self._recovery_anchor is None:
            self._recovery_anchor = self._clock_pair(now)
            return 0
        wall0, mono0 = self._recovery_anchor
        wall, mono = self._clock_pair(now)
        elapsed = wall - wall0
        if mono is not None and mono0 is not None:
            elapsed = min(elapsed, mono - mono0)
        return max(0, elapsed)

    def _prepare_local_round(self) -> tuple[int, bool]:
        with self.lock:
            wall = self.clock_ms()
            self._detect_clock_locked(wall)
            self._persist_clock_alarm_locked(wall)
            state = self.store.clock_status(self.config.mode)
            self._clock_global_pending = bool(state and state[1])
            recovery = self._observed_recovery_ms_locked(wall) if self._clock_global_pending else 0
            previous_epoch = state[0] if state else None
            epoch, ready = self.store.prepare_local_round(
                self.config.mode,
                wall,
                discontinuity=False,
                recovery_ms=self.config.sample_interval_s * 1000,
                recovery_observed_ms=recovery,
            )
            self._clock_epoch = epoch
            self._clock_global_pending = not ready
            if ready:
                self._recovery_anchor = None
                if self._checkpoint_anchor is None:
                    self._checkpoint_anchor = self._clock_pair(wall)
                else:
                    wall0, mono0 = self._checkpoint_anchor
                    wall1, mono1 = self._clock_pair(wall)
                    elapsed = wall1 - wall0
                    if mono0 is not None and mono1 is not None:
                        elapsed = min(elapsed, mono1 - mono0)
                    if elapsed >= self.config.sample_interval_s * 1000:
                        if not self.store.checkpoint_collector_run(
                            self.config.mode, self._run_token, epoch=epoch
                        ):
                            raise StorageError("collector_checkpoint_failed")
                        self._checkpoint_anchor = wall1, mono1
            elif previous_epoch != epoch or self._recovery_anchor is None:
                # The persistent comparison can detect correction on startup
                # before this process has an in-memory clock anchor.
                self._recovery_anchor = self._clock_pair(wall)
            if not ready:
                self._checkpoint_anchor = None
                self._refresh_current_locked()
                self.collector_health.update(status="degraded", last_error_code="clock_uncertain")
                self._evaluate_locked(wall)
            return epoch, ready

    def _check_commit_clock_locked(self, sample_id: str) -> tuple[int, bool]:
        """Checks bracket raw commit, confirmation and final offer boundary."""
        now = self.clock_ms()
        if self._detect_clock_locked(now):
            self._persist_clock_alarm_locked(now, quarantine_sample_id=sample_id)
            return now, False
        return now, not self._clock_global_pending

    def _ingest_local_event(
        self,
        event: dict,
        *,
        source_id: str,
        epoch: int,
        ready: bool,
        checked_at: int,
        clock_fault: bool,
        timestamp_untrusted: bool,
    ) -> bool:
        """Commit proven local acquisition before any current decision/publication."""
        sample = event["sample"]
        try:
            with self.lock:
                if sample["sensor_id"] != source_id:
                    raise SampleContractError("adapter_id_mismatch")
                # Check immediately before writing raw data. A read-window
                # clock fault is global even if another observation hid it.
                now = self.clock_ms()
                self._detect_clock_locked(now)
                if clock_fault:
                    self._latch_clock_locked(min(now, checked_at))
                self._persist_clock_alarm_locked(now)
                inserted, eligible = self.store.append_local_event(
                    event,
                    self.config.mode,
                    epoch=epoch,
                    ready=ready,
                    checked_at=checked_at,
                    clock_fault=clock_fault,
                    timestamp_untrusted=timestamp_untrusted,
                )
                if not inserted:
                    return True  # exact duplicate changes no head/fault/publication

                # The committed raw context is untrusted/pending. Crash or
                # clock jump here cannot leave an accepted current record.
                now_ms, stable = self._check_commit_clock_locked(event["sample_id"])
                trusted = False
                if eligible and stable:
                    trusted = self.store.confirm_local_event(
                        event,
                        self.config.mode,
                        epoch=epoch,
                        checked_at=checked_at,
                    )
                    # An adversarial clock change inside/after confirmation
                    # must quarantine this exact row before LED or sink.
                    now_ms, stable = self._check_commit_clock_locked(event["sample_id"])
                    trusted = trusted and stable
                self._storage_success_locked(now_ms)
                self.awaiting_local.discard(source_id)
                self.ephemeral_faults.pop(source_id, None)
                self._refresh_current_locked()
                # DB read and provenance reconstruction can also be delayed;
                # no previously confirmed row is offered on a changed clock.
                now_ms, stable = self._check_commit_clock_locked(event["sample_id"])
                trusted = trusted and stable
                self.collector_health["last_sample_at_ms"] = sample["captured_at_ms"]
                if trusted and self.collector_health["status"] == "starting":
                    self.collector_health["status"] = "running"
                if not trusted:
                    self.collector_health.update(
                        status="degraded",
                        last_error_code=(
                            "clock_uncertain"
                            if self._clock_global_pending or not stable
                            else ("invalid_sample" if timestamp_untrusted else "clock_uncertain")
                        ),
                    )
                self._evaluate_locked(now_ms)

                # Contractually nonblocking queue. Last clock observation at
                # offer boundary, before handing anything to the integration.
                if trusted:
                    now_ms, stable = self._check_commit_clock_locked(event["sample_id"])
                    trusted = stable
                    if trusted and is_fresh(sample["captured_at_ms"], now_ms, self.stale_after_ms):
                        try:
                            self.integrations.enqueue_sample(copy.deepcopy(event))
                            self.sink_failed = False
                        except Exception:
                            self.sink_failed = True
                            logger.warning("Integration rejected sample offer.")
        except SampleContractError:
            with self.lock:
                self._collector_failure_locked(
                    "sample_id_conflict", source_id, checked_at=checked_at
                )
            self.dispatch_pending_led()
            return False
        except StorageError:
            with self.lock:
                self._storage_failure_locked("sample_write_failed")
                self._collector_failure_locked(
                    "sample_write_failed", source_id, checked_at=checked_at
                )
            self.dispatch_pending_led()
            return False
        self.dispatch_pending_led()
        return trusted

    async def _read_one(self, sensor: Any, epoch: int, ready: bool) -> bool:
        started = self.clock_ms()
        mono_start = self.monotonic_clock_ms() if self.monotonic_clock_ms is not None else None
        try:
            sample = await asyncio.to_thread(sensor.read)
        except Exception:
            sample = failed_sample(sensor.sensor_id, self.clock_ms(), "driver_error")
            logger.warning("Sensor adapter raised an unexpected read error.")
        checked = self.clock_ms()
        mono_end = self.monotonic_clock_ms() if self.monotonic_clock_ms is not None else None
        clock_fault = checked < started or (
            mono_start is not None
            and mono_end is not None
            and (
                mono_end < mono_start
                or abs((checked - started) - (mono_end - mono_start)) > CLOCK_JUMP_TOLERANCE_MS
            )
        )
        try:
            event = make_event(sample, self.config.mode)
            if sample["sensor_id"] != sensor.sensor_id:
                raise SampleContractError("adapter_id_mismatch")
        except SampleContractError:
            with self.lock:
                self._detect_clock_locked(checked)
                if clock_fault:
                    self._latch_clock_locked(checked)
                if self._clock_pending:
                    try:
                        self._persist_clock_alarm_locked(checked)
                    except StorageError:
                        self._clock_pending = True
                        self._clock_global_pending = True
                        self.bad_sources.update(SENSOR_REGISTRY)
                self._collector_failure_locked(
                    "invalid_sample", sensor.sensor_id, checked_at=checked
                )
            logger.warning("Rejected malformed sensor adapter response.")
            await asyncio.to_thread(self.dispatch_pending_led)
            return False
        # A normalized timestamp outside this actual local acquisition window
        # remains raw evidence but cannot advance current/authenticated mapping.
        timestamp_untrusted = not started <= sample["captured_at_ms"] <= checked
        return await asyncio.to_thread(
            self._ingest_local_event,
            event,
            source_id=sensor.sensor_id,
            epoch=epoch,
            ready=ready,
            checked_at=checked,
            clock_fault=clock_fault,
            timestamp_untrusted=timestamp_untrusted,
        )

    async def collect_round(self) -> None:
        # Distinct adapters read independently; the next round starts only when
        # both bounded reads finish. No overlapping read of the same adapter.
        try:
            epoch, ready = await asyncio.to_thread(self._prepare_local_round)
        except StorageError:
            with self.lock:
                self._storage_failure_locked("clock_state_failed")
                self.awaiting_local = set(SENSOR_REGISTRY)
                self.bad_sources = set(SENSOR_REGISTRY)
                self.collector_health.update(status="degraded", last_error_code="clock_uncertain")
                self._evaluate_locked(self.clock_ms())
            await asyncio.to_thread(self.dispatch_pending_led)
            return
        if not ready:
            await asyncio.to_thread(self.dispatch_pending_led)
        outcomes = await asyncio.gather(
            *(self._read_one(sensor, epoch, ready) for sensor in self.sensors)
        )
        with self.lock:
            if all(outcomes):
                self.collector_health.update(status="running", last_error_code=None)
            else:
                self.collector_health["status"] = "degraded"

    def finish_run(self) -> bool:
        """Explicit orderly drained shutdown, never infer clean from DB close."""
        with self.led_lock, self.lock:
            now = self.clock_ms()
            self._detect_clock_locked(now)
            try:
                self._persist_clock_alarm_locked(now)
                if (
                    self._clock_pending
                    or self._clock_global_pending
                    or self.pending_led is not None
                ):
                    return False
                if self._clock_epoch is None:
                    return False
                return self.store.checkpoint_collector_run(
                    self.config.mode, self._run_token, epoch=self._clock_epoch, clean=True
                )
            except StorageError:
                # The durable active marker remains; next startup recovers
                # conservatively rather than claiming successful shutdown.
                self._storage_failure_locked("collector_checkpoint_failed")
                return False

    def tick(self) -> None:
        with self.lock:
            now = self.clock_ms()
            self._detect_clock_locked(now)
            try:
                self._persist_clock_alarm_locked(now)
            except StorageError:
                self._storage_failure_locked("clock_state_failed")
                self.bad_sources.update(SENSOR_REGISTRY)
            self._refresh_time_locked(now)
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
        # Never present suspect in-memory-unresolved rows as trusted analytics
        # while the quarantine write failed. The bounded WAL reader does not
        # hold the collector lock; reject a snapshot crossing an epoch alarm.
        with self.lock:
            self._detect_clock_locked(self.clock_ms())
            if self._clock_pending:
                raise StorageError("clock_state_unavailable")
            epoch = self._clock_epoch
        try:
            result = self.store.history(self.config.mode, query)
        except StorageError:
            with self.lock:
                self._storage_failure_locked("history_read_failed")
            raise
        with self.lock:
            self._detect_clock_locked(self.clock_ms())
            if self._clock_pending or self._clock_epoch != epoch:
                raise StorageError("clock_state_unavailable")
        return result

    def snapshot(self) -> dict:
        with self.lock:
            now_ms = self.clock_ms()
            # Catch actual expiry transitions even at the boundary between
            # background ticks. This queues a pending command; GET does not
            # dispatch GPIO or do network/adapter reads and repeated GETs do
            # not create new decisions without an input/freshness transition.
            # GET can expose a newly observed unsafe clock in memory, like
            # freshness expiry; only acquisition/tick persists the alarm.
            self._detect_clock_locked(now_ms)
            self._refresh_time_locked(now_ms)
            health = source_health(self.latest, self.last_valid, now_ms, self.stale_after_ms)
            for item in health:
                sid = item["sensor_id"]
                sample = self.latest.get(sid, {})
                state = self.current_state[sid]
                item["last_attempt_at_ms"] = state["last_attempt_at_ms"]
                item["current"] = {
                    "usable": sid not in self.bad_sources
                    and is_fresh(sample.get("captured_at_ms"), now_ms, self.stale_after_ms)
                    and any(m["quality"] == "valid" for m in sample.get("measurements", [])),
                    "fault_code": "clock_uncertain"
                    if self._clock_pending or self._clock_global_pending
                    else (
                        state["fault_code"]
                        or ("clock_uncertain" if sid in self.awaiting_local else None)
                    ),
                    "checked_at_ms": state["checked_at_ms"],
                }
            result = {
                "mode": self.config.mode,
                "server_time_ms": now_ms,
                "settings_revision": self.revision,
                "sensors": [self.latest[sid] for sid in SENSOR_REGISTRY if sid in self.latest],
                "ventilation": self.decision,
                "led": self.led_result,
                "health": {
                    "sensors": health,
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
