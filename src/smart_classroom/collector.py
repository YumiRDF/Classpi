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

from .acquisition_contract import AcquisitionAdapter, AcquisitionLease
from .acquisition_supervisor import FakeAcquisitionSupervisor, FakeSupervisorPolicy
from .clock_quality import CLOCK_JUMP_TOLERANCE_MS as CLOCK_JUMP_TOLERANCE_MS
from .clock_quality import (
    clock_pair_continuous,
    clock_pair_valid,
    is_safe_clock_ms,
)
from .integrations.mqtt import PublisherClockView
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

    def local_clock_state(self) -> PublisherClockView:
        return PublisherClockView(False, False, None, False, False, 0)

    def set_local_clock_state(self, epoch: int, trusted: bool) -> bool:
        return True

    def closure_clock_state(self) -> PublisherClockView | None:
        return None

    def quiesce_local_clock(self) -> PublisherClockView:
        return self.local_clock_state()

    def enqueue_sample(self, event: dict, *, expected_epoch: int | None = None) -> None:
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
        fake_acquisition_adapters: Sequence[AcquisitionAdapter] | None = None,
        fake_supervisor_policy: FakeSupervisorPolicy | None = None,
    ) -> None:
        if fake_supervisor_policy is not None and (
            fake_acquisition_adapters is None
            or not isinstance(fake_supervisor_policy, FakeSupervisorPolicy)
        ):
            raise ValueError("Fake supervisor policy requires explicit fake adapters")
        if fake_acquisition_adapters is not None and (
            config.mode != "mock"
            or [adapter.sensor_id for adapter in fake_acquisition_adapters] != list(SENSOR_REGISTRY)
        ):
            raise ValueError("Explicit fake adapters must match mock sensor registry/order")
        self.config = config
        self.store = store
        self.sensors = list(sensors)
        if [sensor.sensor_id for sensor in self.sensors] != list(SENSOR_REGISTRY):
            raise ValueError("Adapters must match the mandatory sensor registry/order.")
        self.led_adapter = led
        self.integrations = integrations if integrations is not None else NullIntegrations()
        self.clock_ms = clock_ms
        # An injected UTC source never implies elapsed monotonic time.
        self.monotonic_clock_ms = monotonic_clock_ms or monotonic_ms
        self._clock_anchor: tuple[int, int] | None = None
        self._invalid_pair_seen = False
        self._alarm_needs_decision = False
        self._publisher_epoch: int | None = None
        self._publisher_released = False
        self._publisher_shutdown_uncertain = False
        self._publisher_anchor: tuple[int, int] | None = None
        self._clock_pending = False
        self._clock_alarm_wall: int | None = None
        self._clock_alarm_samples: set[str] = set()
        self._recovery_anchor: tuple[int, int] | None = None
        self._checkpoint_anchor: tuple[int, int] | None = None
        self._run_token = str(uuid.uuid4())
        # No fabricated UTC for the initial durable run marker.
        initial = self._raw_clock_pair()
        if not is_safe_clock_ms(initial[0]):
            raise StorageError("clock_state_unavailable")
        self.store.begin_collector_run(config.mode, self._run_token, initial[0])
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
        self._evaluate_locked(initial[0])
        if self._clock_epoch is not None:
            self._signal_publisher_locked(self._clock_epoch, False)
        self._observe_clock_locked(initial)
        self._fake_leases: dict[str, AcquisitionLease] = {}
        self._fake_admission_closed = threading.Event()
        self.fake_supervisor: FakeAcquisitionSupervisor | None = None
        if fake_acquisition_adapters is not None:
            policy = fake_supervisor_policy or FakeSupervisorPolicy(
                dht_interval_ms=max(2_000, config.sample_interval_s * 1000),
                bme_interval_ms=config.sample_interval_s * 1000,
            )
            self.fake_supervisor = FakeAcquisitionSupervisor(
                self, list(fake_acquisition_adapters), policy
            )
        elif fake_supervisor_policy is not None:
            raise ValueError("Fake supervisor policy requires explicit fake adapters")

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
                    observed = self._observe_clock_locked()
                    now = observed[0]
                    if not is_safe_clock_ms(now):
                        return  # no actual UTC for a new timestamped command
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
                        "last_write_at_ms": now,  # actual observed attempted dispatch time
                        "error_code": "driver_error",
                    }
                    logger.warning("LED adapter failed or returned invalid result.")
                with self.lock:
                    # A command already handed to the driver cannot be recalled.
                    # Do not certify its result as current across a new alarm.
                    observed = self._observe_clock_locked()
                    if (
                        is_safe_clock_ms(observed[0])
                        and not self._clock_pending
                        and self.decision["decision_id"] == decision_id
                    ):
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
        observed = self._observe_clock_locked()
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
            if is_safe_clock_ms(observed[0]):
                self._evaluate_locked(observed[0])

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

    def _raw_clock_pair(self) -> tuple[int | None, int | None]:
        try:
            wall = self.clock_ms()
        except Exception:
            wall = None
        try:
            mono = self.monotonic_clock_ms()
        except Exception:
            mono = None
        return (wall if is_safe_clock_ms(wall) else None, mono if is_safe_clock_ms(mono) else None)

    def _publisher_view_locked(self) -> PublisherClockView | None:
        try:
            view = self.integrations.local_clock_state()
            return view if isinstance(view, PublisherClockView) else None
        except Exception:
            self.sink_failed = True
            return None

    def _matching_released_publisher_locked(self, view: PublisherClockView | None) -> bool:
        return bool(
            view is not None
            and view.active
            and not view.closed
            and self._publisher_released
            and self._publisher_epoch == self._clock_epoch
            and view.epoch == self._clock_epoch
            and view.release_consumed
        )

    def _consume_closure_view_locked(
        self, prior: PublisherClockView | None, wall: int | None
    ) -> None:
        if prior is None:
            self._publisher_shutdown_uncertain = True
            self._publisher_released = False
            return
        if not self._publisher_released:
            return  # no released current authority to distinguish
        if self._matching_released_publisher_locked(prior):
            if not prior.trusted:
                # Already revoked BEFORE the atomic intentional closure. A
                # real independent worker fault must not become a clean run.
                self._latch_clock_locked(wall)
                self._publisher_released = False  # terminal admission may reject redundant false
            else:
                # True immediately before closure: normal lifecycle only.
                self._publisher_released = False
        else:
            # Missing/mismatched/closed prior cannot certify causal ordering.
            # Keep local monitoring independent, but do not claim clean run.
            self._publisher_shutdown_uncertain = True
            self._publisher_released = False

    def _signal_publisher_locked(self, epoch: int, trusted: bool) -> None:
        # Never construct or release authority from an event timestamp or
        # an unknown publisher epoch. This callback is bounded memory only.
        if self._publisher_epoch == epoch and self._publisher_released == trusted:
            return
        try:
            admitted = self.integrations.set_local_clock_state(epoch, trusted)
        except Exception:
            self._publisher_epoch = None  # retry false rather than claim rejected notification
            self._publisher_released = False
            self.sink_failed = True
            return
        if admitted is False:
            # Runtime gate already closed. Do not invent a release receipt;
            # the real prior release, if any, is consumed from closure view.
            return
        # This records the producer's admitted notification, not independent proof
        # of publisher trust. Offer admission checks the actual view again;
        # a consumed release that the worker revoked is feedback to the owner.
        self._publisher_epoch = epoch
        self._publisher_released = trusted

    def _latch_clock_locked(self, now: int | None) -> None:
        # Revocation must precede any durable operation including a failed
        # alarm write. Status GET may clear unsent publisher memory only.
        if self._clock_epoch is not None:
            self._signal_publisher_locked(self._clock_epoch, False)
        if is_safe_clock_ms(now):
            self._clock_alarm_wall = (
                now if self._clock_alarm_wall is None else min(now, self._clock_alarm_wall)
            )
        self._recovery_anchor = self._checkpoint_anchor = self._publisher_anchor = None
        self._clock_global_pending = True
        first = not self._clock_pending
        self._clock_pending = True
        self.bad_sources.update(SENSOR_REGISTRY)
        self.collector_health.update(status="degraded", last_error_code="clock_uncertain")
        if not is_safe_clock_ms(now):
            # Can't attach a synthetic current UTC to a decision or a GPIO
            # command. The first later valid wall observation evaluates caution.
            self._alarm_needs_decision = True
            self.pending_led = None
        elif first or self._alarm_needs_decision:
            self._alarm_needs_decision = False
            self._evaluate_locked(now)

    def _observe_clock_locked(
        self, pair: tuple[int | None, int | None] | None = None
    ) -> tuple[int | None, int | None]:
        """One actual independent pair per observation; no wall-only fallback."""
        wall, mono = pair if pair is not None else self._raw_clock_pair()
        if not clock_pair_valid(wall, mono):
            if (
                not self._invalid_pair_seen
                or not self._clock_global_pending
                or not is_safe_clock_ms(wall)
                or self._alarm_needs_decision
            ):
                self._latch_clock_locked(wall)
            self._invalid_pair_seen = True
            self._clock_anchor = None
            self._recovery_anchor = self._checkpoint_anchor = self._publisher_anchor = None
            return wall, mono
        self._invalid_pair_seen = False
        previous = self._clock_anchor
        self._clock_anchor = (wall, mono)
        if previous is not None and not clock_pair_continuous(previous, (wall, mono)):
            self._latch_clock_locked(wall)
        if self._alarm_needs_decision:
            self._alarm_needs_decision = False
            self._evaluate_locked(wall)
        view = self._publisher_view_locked()
        if view is not None and view.closed and self._publisher_released:
            try:
                prior = self.integrations.closure_clock_state()
            except Exception:
                prior = None
            self._consume_closure_view_locked(
                prior if isinstance(prior, PublisherClockView) else None, wall
            )
        elif self._matching_released_publisher_locked(view) and not view.trusted:
            self._latch_clock_locked(wall)
        return wall, mono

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
        self._clock_alarm_samples.clear()
        self._clock_pending = False
        self._clock_alarm_wall = None
        self._clock_global_pending = True
        state = self.store.clock_status(self.config.mode)
        self._clock_epoch = state[0] if state else None
        if self._clock_epoch is not None:
            self._signal_publisher_locked(self._clock_epoch, False)
        # This is a NEW actual observation after the commit/readback, not a
        # stale wall value paired with monotonic from a later DB boundary.
        observed = self._observe_clock_locked()
        if clock_pair_valid(*observed) and not self._clock_pending:
            self._recovery_anchor = observed
            self._publisher_anchor = observed
        else:
            self._recovery_anchor = self._publisher_anchor = None
        self._refresh_current_locked()
        if is_safe_clock_ms(observed[0]):
            self._evaluate_locked(observed[0])

    def _require_pair_locked(self) -> tuple[int, int]:
        """Each interior prepare/checkpoint observation independently valid.

        One missing/invalid value or a continuity alarm aborts this window;
        subsequent successful callback values cannot retroactively release it.
        """
        observed = self._observe_clock_locked()
        if self._clock_pending or not clock_pair_valid(*observed):
            if is_safe_clock_ms(observed[0]):
                self._persist_clock_alarm_locked(observed[0])
            raise StorageError("clock_state_unavailable")
        return observed

    def _elapsed_observed_locked(self, anchor: tuple[int, int], pair: tuple[int, int]) -> int:
        if not clock_pair_continuous(anchor, pair):
            self._latch_clock_locked(pair[0])
            self._persist_clock_alarm_locked(pair[0])
            raise StorageError("clock_state_unavailable")
        return min(pair[0] - anchor[0], pair[1] - anchor[1])

    def _prepare_local_round(self) -> tuple[int, bool]:
        with self.lock:
            observed = self._observe_clock_locked()
            wall = observed[0]
            if not is_safe_clock_ms(wall):
                raise StorageError("clock_state_unavailable")
            self._persist_clock_alarm_locked(wall)
            if self._clock_pending or not clock_pair_valid(*observed):
                raise StorageError("clock_state_unavailable")
            state = self.store.clock_status(self.config.mode)
            self._clock_global_pending = bool(state and state[1])
            if state is not None and self._clock_epoch != state[0]:
                self._clock_epoch = state[0]
                self._signal_publisher_locked(self._clock_epoch, False)
                self._recovery_anchor = self._publisher_anchor = None
            pair = self._require_pair_locked()  # actual readback/recovery boundary
            recovery = 0
            if self._clock_global_pending:
                if self._recovery_anchor is None:
                    self._recovery_anchor = pair
                else:
                    recovery = self._elapsed_observed_locked(self._recovery_anchor, pair)
            previous_epoch = state[0] if state else None
            epoch, ready = self.store.prepare_local_round(
                self.config.mode,
                pair[0],
                discontinuity=False,
                recovery_ms=self.config.sample_interval_s * 1000,
                recovery_observed_ms=recovery,
            )
            self._clock_epoch = epoch
            self._clock_global_pending = not ready
            if self._publisher_epoch != epoch:
                self._signal_publisher_locked(epoch, False)
                self._publisher_anchor = None
            pair = self._require_pair_locked()  # never release after invalid interior read
            if ready:
                self._recovery_anchor = None
                if self._checkpoint_anchor is None:
                    self._checkpoint_anchor = pair
                else:
                    elapsed = self._elapsed_observed_locked(self._checkpoint_anchor, pair)
                    if elapsed >= self.config.sample_interval_s * 1000:
                        if not self.store.checkpoint_collector_run(
                            self.config.mode,
                            self._run_token,
                            epoch=epoch,
                            **(
                                {"require_resolved": True}
                                if self.fake_supervisor is not None
                                else {}
                            ),
                        ):
                            raise StorageError("collector_checkpoint_failed")
                        self._checkpoint_anchor = self._require_pair_locked()
            elif previous_epoch != epoch or self._recovery_anchor is None:
                self._recovery_anchor = pair
            if not ready:
                self._checkpoint_anchor = None
                self._signal_publisher_locked(epoch, False)
                self._refresh_current_locked()
                self.collector_health.update(status="degraded", last_error_code="clock_uncertain")
                self._evaluate_locked(pair[0])
            # Publisher requires its own observed interval, including clean
            # startup. Local storage/ventilation remain independently usable.
            view = self._publisher_view_locked()
            if view is not None and view.active and not view.closed:
                if self._publisher_anchor is None:
                    self._publisher_anchor = pair
                if ready and not self._publisher_released:
                    pair = self._require_pair_locked()
                    if (
                        self._elapsed_observed_locked(self._publisher_anchor, pair)
                        >= self.config.sample_interval_s * 1000
                    ):
                        self._signal_publisher_locked(epoch, True)
            return epoch, ready

    def _check_commit_clock_locked(self, sample_id: str) -> tuple[int, bool]:
        observed = self._observe_clock_locked()
        now = observed[0]
        if self._clock_pending or not clock_pair_valid(*observed):
            self._clock_alarm_samples.add(sample_id)
            if is_safe_clock_ms(now):
                self._persist_clock_alarm_locked(now, quarantine_sample_id=sample_id)
            if not is_safe_clock_ms(now):
                raise StorageError("clock_state_unavailable")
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
                observed = self._observe_clock_locked()
                now = observed[0]
                if not is_safe_clock_ms(now):
                    raise StorageError("clock_state_unavailable")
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
                        view = self._publisher_view_locked()
                        # Inactive mock sinks retain their local contract; an
                        # active publisher receives only exact released local
                        # epoch authority, never a startup or unknown offer.
                        if view is not None and (
                            not view.active
                            or (
                                not view.closed
                                and self._publisher_released
                                and self._publisher_epoch == epoch
                                and view.epoch == epoch
                                and view.release_consumed
                                and view.trusted
                            )
                        ):
                            try:
                                self.integrations.enqueue_sample(
                                    copy.deepcopy(event), expected_epoch=epoch
                                )
                                self.sink_failed = False
                            except Exception:
                                self.sink_failed = True
                                logger.warning("Integration rejected sample offer.")
                        # Publisher can independently revoke during admission;
                        # observe rather than infer delivery from returned count.
                        _, stable = self._check_commit_clock_locked(event["sample_id"])
                        trusted = stable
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
        with self.lock:
            start = self._observe_clock_locked()
        if not clock_pair_valid(*start):
            await asyncio.to_thread(self.dispatch_pending_led)
            return False
        failed = False
        try:
            sample = await asyncio.to_thread(sensor.read)
        except Exception:
            failed = True
            logger.warning("Sensor adapter raised an unexpected read error.")
        with self.lock:
            end = self._observe_clock_locked()
            checked = end[0]
            if not is_safe_clock_ms(checked):
                return False  # cannot fabricate attempt/check timestamp
            clock_fault = not clock_pair_continuous(start, end)
        if failed:
            sample = failed_sample(sensor.sensor_id, checked, "driver_error")
        try:
            event = make_event(sample, self.config.mode)
            if sample["sensor_id"] != sensor.sensor_id:
                raise SampleContractError("adapter_id_mismatch")
        except SampleContractError:
            with self.lock:
                observed = self._observe_clock_locked()
                if clock_fault:
                    self._latch_clock_locked(checked if is_safe_clock_ms(observed[0]) else None)
                if self._clock_pending and is_safe_clock_ms(observed[0]):
                    try:
                        self._persist_clock_alarm_locked(observed[0])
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
        timestamp_untrusted = not start[0] <= sample["captured_at_ms"] <= checked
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

    @property
    def _fake_routing_closed(self) -> bool:
        return self._fake_admission_closed.is_set()

    def seal_fake_routing(self) -> None:
        """Terminal memory-only admission barrier; never wait behind a writer."""
        self._fake_admission_closed.set()

    def fake_scheduler_pair(self) -> tuple[int | None, int | None] | None:
        """Actual observed pair; a valid mono can expire a held lease even if UTC is unknown."""
        with self.lock:
            if self.fake_supervisor is None or self._fake_routing_closed:
                return None
            return self._observe_clock_locked()

    def admit_fake_attempt(self, source_id: str, budget_ms: int) -> AcquisitionLease | None:
        """Allocate retained local authorization once, before fake start."""
        with self.lock:
            if (
                self.fake_supervisor is None
                or self._fake_routing_closed
                or self.stop_event.is_set()
                or source_id not in SENSOR_REGISTRY
                or not is_safe_clock_ms(budget_ms)
                or budget_ms < 1
                or any(lease.source_id == source_id for lease in self._fake_leases.values())
            ):
                return None
            try:
                epoch, ready = self._prepare_local_round()
                pair = self._observe_clock_locked()
                if not clock_pair_valid(*pair) or self._clock_pending:
                    if is_safe_clock_ms(pair[0]):
                        self._persist_clock_alarm_locked(pair[0])
                    return None
                lease = AcquisitionLease(
                    source_id,
                    str(uuid.uuid4()),
                    epoch,
                    ready,
                    pair[0],
                    pair[1],
                    pair[1] + budget_ms,
                )
            except (StorageError, ValueError):
                self._storage_failure_locked("clock_state_failed")
                return None
            if self._fake_routing_closed:
                return None  # closure crossed preparation; no transport admission
            self._fake_leases[lease.sample_id] = lease
            return lease

    def abandon_fake_attempt(self, lease: AcquisitionLease) -> None:
        """Logical abandonment before/without a captured result; no raw row."""
        with self.lock:
            if self._fake_leases.get(lease.sample_id) == lease:
                self._fake_leases.pop(lease.sample_id)

    def close_fake_routing(self) -> None:
        """Terminal local route closure: no callback or late result may write."""
        self.seal_fake_routing()
        with self.lock:
            self._fake_leases.clear()

    def _consume_fake_lease_locked(self, lease: AcquisitionLease) -> bool:
        if (
            self.fake_supervisor is None
            or self._fake_routing_closed
            or self._fake_leases.get(lease.sample_id) != lease
        ):
            return False
        self._fake_leases.pop(lease.sample_id)
        return True

    def reject_fake_attempt(self, lease: AcquisitionLease) -> str:
        """Malformed/mismatched terminal result, no fabricated capture."""
        with self.lock:
            if not self._consume_fake_lease_locked(lease):
                return "rejected"
            end = self._observe_clock_locked()
            if self._clock_pending and is_safe_clock_ms(end[0]):
                try:
                    self._persist_clock_alarm_locked(end[0])
                except StorageError:
                    self._storage_failure_locked("clock_state_failed")
            self._collector_failure_locked("invalid_sample", lease.source_id, checked_at=end[0])
        self.dispatch_pending_led()
        return "rejected"

    def complete_fake_attempt(
        self, lease: AcquisitionLease, sample: Any, *, timeout: bool = False
    ) -> str:
        """Exact local retained lease, not a public ingress or transport callback."""
        with self.lock:
            if not self._consume_fake_lease_locked(lease):
                return "rejected"
            end = self._observe_clock_locked()
            checked = end[0]
            if not is_safe_clock_ms(checked):
                # No fabricated check/capture timestamp while UTC unavailable.
                self._collector_failure_locked("clock_uncertain", lease.source_id, checked_at=None)
                return "rejected"
            start = (lease.started_utc_ms, lease.started_mono_ms)
            clock_fault = not clock_pair_continuous(start, end)
            # Actual receipt can cross the original deadline while waiting on
            # another serialized application operation. Deadline still wins.
            timeout = timeout or (is_safe_clock_ms(end[1]) and end[1] >= lease.deadline_mono_ms)
            if timeout:
                sample = failed_sample(lease.source_id, checked, "timeout")
            try:
                if type(sample) is not dict:
                    raise SampleContractError("sample_shape")
                event = make_event(copy.deepcopy(sample), self.config.mode, lease.sample_id)
                if event["sample"]["sensor_id"] != lease.source_id:
                    raise SampleContractError("adapter_id_mismatch")
            except Exception:
                # Malformed/un-copyable fake response is a rejected attempt,
                # not a reason to crash the independent source scheduler.
                if clock_fault:
                    self._latch_clock_locked(checked)
                if self._clock_pending:
                    try:
                        self._persist_clock_alarm_locked(checked)
                    except StorageError:
                        self._storage_failure_locked("clock_state_failed")
                self._collector_failure_locked(
                    "invalid_sample", lease.source_id, checked_at=checked
                )
                event = None
        if event is None:
            self.dispatch_pending_led()
            return "rejected"
        sample = event["sample"]
        timestamp_untrusted = not start[0] <= sample["captured_at_ms"] <= checked
        trusted = self._ingest_local_event(
            event,
            source_id=lease.source_id,
            epoch=lease.epoch,
            ready=lease.ready,
            checked_at=checked,
            clock_fault=clock_fault,
            timestamp_untrusted=timestamp_untrusted,
        )
        with self.lock:
            if self._clock_pending or self._clock_global_pending:
                self.collector_health.update(status="degraded", last_error_code="clock_uncertain")
            elif timeout or not trusted:
                self.collector_health["status"] = "degraded"
            elif not self.bad_sources:
                self.collector_health.update(status="running", last_error_code=None)
        return "timeout" if timeout else "result"

    @property
    def acquisition_drained(self) -> bool:
        return self.fake_supervisor is None or bool(
            self.fake_supervisor.stop_report and self.fake_supervisor.stop_report.clean
        )

    @property
    def acquisition_clean_eligible(self) -> bool:
        return self.fake_supervisor is None or self.fake_supervisor.clean_eligible

    @property
    def acquisition_application_drained(self) -> bool:
        return self.fake_supervisor is None or self.fake_supervisor.application_drained

    async def collect_round(self) -> None:
        if self.fake_supervisor is not None:
            raise RuntimeError("Explicit fake supervisor owns acquisition")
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
                observed = self._observe_clock_locked()
                if is_safe_clock_ms(observed[0]):
                    self._evaluate_locked(observed[0])
            await asyncio.to_thread(self.dispatch_pending_led)
            return
        if not ready:
            await asyncio.to_thread(self.dispatch_pending_led)
        outcomes = await asyncio.gather(
            *(self._read_one(sensor, epoch, ready) for sensor in self.sensors)
        )
        with self.lock:
            if all(outcomes) and not self._clock_pending and not self._clock_global_pending:
                self.collector_health.update(status="running", last_error_code=None)
            else:
                self.collector_health["status"] = "degraded"
                if self._clock_pending or self._clock_global_pending:
                    self.collector_health["last_error_code"] = "clock_uncertain"

    def quiesce_publisher(self) -> None:
        """After collector drain, atomically distinguish prior independent fault.

        The publisher returns its pre-closure view from the same atomic memory
        operation that revokes it. Neither a stale snapshot nor a generation
        delta can establish whether a prior independent alarm occurred.
        """
        with self.lock:
            self._observe_clock_locked()
            try:
                prior = self.integrations.quiesce_local_clock()
            except Exception:
                prior = None
                self.sink_failed = True
            # This observation itself is fully validated. It normally consumes
            # the runtime's retained prior closure view, including a revocation
            # that occurred between the original read and atomic closure. A
            # direct returned prior/unknown is a fallback for a faulty facade,
            # not a stale clock pair or invented causal ordering.
            observed = self._observe_clock_locked()
            self._consume_closure_view_locked(
                prior if isinstance(prior, PublisherClockView) else None, observed[0]
            )

    def finish_run(self) -> bool:
        """Explicit orderly drained shutdown, never infer clean from DB close."""
        if not self.acquisition_clean_eligible:
            return False
        with self.led_lock, self.lock:
            # Even a direct drained caller must atomically quiesce before
            # claiming a clean run; normal app already made this idempotent call.
            self.quiesce_publisher()
            observed = self._observe_clock_locked()
            now = observed[0]
            if not is_safe_clock_ms(now):
                return False
            try:
                self._persist_clock_alarm_locked(now)
                if (
                    self._clock_pending
                    or self._clock_global_pending
                    or self.pending_led is not None
                    or self._publisher_shutdown_uncertain
                ):
                    return False
                if self._clock_epoch is None:
                    return False
                return self.store.checkpoint_collector_run(
                    self.config.mode,
                    self._run_token,
                    epoch=self._clock_epoch,
                    clean=True,
                    **({"require_resolved": True} if self.fake_supervisor is not None else {}),
                )
            except StorageError:
                # The durable active marker remains; next startup recovers
                # conservatively rather than claiming successful shutdown.
                self._storage_failure_locked("collector_checkpoint_failed")
                return False

    def tick(self) -> None:
        with self.lock:
            observed = self._observe_clock_locked()
            now = observed[0]
            if not is_safe_clock_ms(now):
                return
            try:
                self._persist_clock_alarm_locked(now)
            except StorageError:
                self._storage_failure_locked("clock_state_failed")
                self.bad_sources.update(SENSOR_REGISTRY)
            self._refresh_time_locked(now)
        self.dispatch_pending_led()

    async def run(self) -> None:
        """Monotonic cadence, no catch-up burst, periodic independent stale check."""
        if self.fake_supervisor is not None:
            await self.fake_supervisor.run()
            with self.lock:
                self.collector_health["status"] = "stopped"
            return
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
                observed = self._observe_clock_locked()
                if not is_safe_clock_ms(observed[0]):
                    raise StorageError("clock_state_unavailable")
                new_revision, values = self.store.patch_settings(revision, changes)
                self.revision, self.ventilation_settings = new_revision, values
                self._storage_success_locked(observed[0])
                self.engine.reset()
                self._evaluate_locked(observed[0])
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
            self._observe_clock_locked()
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
            self._observe_clock_locked()
            if self._clock_pending or self._clock_epoch != epoch:
                raise StorageError("clock_state_unavailable")
        return result

    def snapshot(self) -> dict:
        with self.lock:
            observed = self._observe_clock_locked()
            now_ms = observed[0]
            if not is_safe_clock_ms(now_ms):
                raise StorageError("clock_state_unavailable")
            # Catch actual expiry transitions even at the boundary between
            # background ticks. This queues a pending command; GET does not
            # dispatch GPIO or do network/adapter reads and repeated GETs do
            # not create new decisions without an input/freshness transition.
            # GET can expose a newly observed unsafe clock in memory, like
            # freshness expiry; only acquisition/tick persists the alarm.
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
