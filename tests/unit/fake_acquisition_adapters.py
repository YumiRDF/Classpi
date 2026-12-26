"""Cooperative fake transport for actual-supervisor tests only.

No network, drivers, real threads, tasks, hardware devices, subprocesses or
backend/DB callbacks. Future delivery and explicit acknowledgement model the
required separation of result and ownership; they cannot prove physical I/O
release, actual process shutdown, or durable ownership across OS restarts.
Use in one cooperative asyncio loop; a shared ledger models a new supervisor
while the old fake owner remains held.
"""

from __future__ import annotations

import asyncio
from collections import deque
from collections.abc import Callable, Iterable
from copy import deepcopy
from dataclasses import dataclass

from smart_classroom.acquisition_contract import (
    AcquisitionLease,
    AcquisitionRelease,
    AcquisitionResult,
)
from smart_classroom.models import SENSOR_REGISTRY
from smart_classroom.sensors import MockSensor

DHT_MIN_START_SPACING_MS = 2000


def successful_sample(
    lease: AcquisitionLease,
    *,
    temperature_c: float = 21.0,
    humidity_pct: float = 48.0,
    pressure_hpa: float = 1013.0,
    captured_at_ms: int | None = None,
) -> dict:
    """Deterministic mock result at its explicitly supplied acquisition instant.

    By default the instantaneous fake captures exactly at actual admission, not
    at result delivery. Tests can pass another observed UTC instant, including a
    deliberately adversarial timestamp for receiver validation. No real data.
    """
    values = {"temperature_c": temperature_c, "humidity_pct": humidity_pct}
    if lease.source_id == "bme280":
        values["pressure_hpa"] = pressure_hpa
    stamp = lease.started_utc_ms if captured_at_ms is None else captured_at_ms
    return MockSensor(lease.source_id, [values], clock_ms=lambda: stamp).read()


@dataclass(frozen=True, slots=True)
class FakePlan:
    """Optional immediate scripted result and separate on-admission release.

    The default creates both futures pending (held). For a fast mock reading,
    use ``FakePlan(successful_sample, True)``. A factory can deliberately throw
    or produce malformed data to exercise the receiver; a throw does not itself
    imply release. No callback should block: this is a cooperative fake.
    """

    result_factory: Callable[[AcquisitionLease], dict] | None = None
    release_on_start: bool = False

    def __post_init__(self) -> None:
        if self.result_factory is not None and not callable(self.result_factory):
            raise ValueError("invalid fake result factory")
        if type(self.release_on_start) is not bool:
            raise ValueError("invalid fake release plan")


class FakeOwnershipLedger:
    """Exclusive modeled ownership plus permanent attempt-ID history.

    A lane stays occupied after either result or release alone. Logical terminal
    and exact release must both be observed. Last admitted DHT start survives
    fixture-adapter/supervisor replacement via this same in-memory ledger.
    """

    def __init__(self) -> None:
        self._active: dict[str, FakeAcquisitionHandle] = {}
        self._seen_ids: set[str] = set()
        self._last_starts: dict[str, int] = {}
        self.starts: list[AcquisitionLease] = []
        self.retired: list[AcquisitionLease] = []

    def held_leases(self) -> tuple[AcquisitionLease, ...]:
        return tuple(self._active[source].lease for source in sorted(self._active))

    def _owns(self, handle: FakeAcquisitionHandle) -> bool:
        return self._active.get(handle.lease.source_id) is handle

    def _admit(self, lease: AcquisitionLease) -> FakeAcquisitionHandle | None:
        if lease.source_id in self._active or lease.sample_id in self._seen_ids:
            return None
        last = self._last_starts.get(lease.source_id)
        spacing = DHT_MIN_START_SPACING_MS if lease.source_id == "dht22" else 0
        if last is not None and lease.started_mono_ms - last < spacing:
            return None  # includes monotonic regression for either source.
        handle = FakeAcquisitionHandle(lease, self)
        self._active[lease.source_id] = handle
        self._seen_ids.add(lease.sample_id)
        self._last_starts[lease.source_id] = lease.started_mono_ms
        self.starts.append(lease)
        return handle

    def _maybe_retire(self, handle: FakeAcquisitionHandle) -> None:
        if self._owns(handle) and handle.terminal and handle.explicitly_released:
            del self._active[handle.lease.source_id]
            self.retired.append(handle.lease)


class FakeAcquisitionHandle:
    def __init__(self, lease: AcquisitionLease, ledger: FakeOwnershipLedger) -> None:
        self._lease = lease
        self._ledger = ledger
        loop = asyncio.get_running_loop()
        self._result: asyncio.Future[AcquisitionResult] = loop.create_future()
        self._released: asyncio.Future[AcquisitionRelease] = loop.create_future()
        self._terminal = False
        self._explicitly_released = False
        self.cancel_requests = 0

    @property
    def lease(self) -> AcquisitionLease:
        return self._lease

    @property
    def result(self) -> asyncio.Future[AcquisitionResult]:
        return self._result

    @property
    def released(self) -> asyncio.Future[AcquisitionRelease]:
        return self._released

    @property
    def terminal(self) -> bool:
        return self._terminal

    @property
    def explicitly_released(self) -> bool:
        return self._explicitly_released

    def _matching(self, lease: AcquisitionLease) -> bool:
        return type(lease) is AcquisitionLease and self._lease == lease and self._ledger._owns(self)

    def submit_result(self, lease: AcquisitionLease, sample: dict) -> bool:
        """Submit one raw isolated fake reply, never a state write or release."""
        if not self._matching(lease) or self._terminal or self._result.done():
            return False
        # Preserve acquisition values/UTC, but prevent caller alias mutation.
        # Do not validate sample shape here; actual receiver owns that gate.
        self._result.set_result(AcquisitionResult(lease, deepcopy(sample)))
        return True

    def fail_result(self, lease: AcquisitionLease, exc: Exception) -> bool:
        """An exceptional fake result is also separate from release."""
        if not self._matching(lease) or self._terminal or self._result.done():
            return False
        self._result.set_exception(exc)
        return True

    def acknowledge_release(self, lease: AcquisitionLease) -> bool:
        """Exact explicit fake acknowledgement, not `Future.done()`/cancel."""
        if not self._matching(lease) or self._released.done():
            return False
        self._explicitly_released = True
        self._released.set_result(AcquisitionRelease(lease))
        self._ledger._maybe_retire(self)
        return True

    def request_cancel(self) -> None:
        # Deliberately do not cancel either future or signal physical release.
        self.cancel_requests += 1

    def mark_terminal(self) -> None:
        # Logical routing disposition only; late submissions no longer admitted.
        # No sample/DB callback or alteration of pending result/release futures.
        self._terminal = True
        self._ledger._maybe_retire(self)


class CooperativeFakeAdapter:
    """Nonblocking fake adapter; share a ledger across sources/instances.

    No admitted handle for an occupied or too-soon lane, wrong source or reused
    identity; rejected admission does not consume a script plan or fabricate a
    raw sample. Ordinary test code uses explicit submit/release methods. The
    futures are exposed per the private protocol so adversarial receiver tests
    can inject malformed or mismatched envelopes directly (not a real adapter).
    """

    def __init__(
        self,
        sensor_id: str,
        *,
        ledger: FakeOwnershipLedger | None = None,
        plans: Iterable[FakePlan] = (),
        default_plan: FakePlan | None = None,
    ) -> None:
        if type(sensor_id) is not str or sensor_id not in SENSOR_REGISTRY:
            raise ValueError("unregistered fake source")
        self.sensor_id = sensor_id
        self.ledger = ledger if ledger is not None else FakeOwnershipLedger()
        self._plans = deque(plans)
        self._default = default_plan if default_plan is not None else FakePlan()
        if any(type(plan) is not FakePlan for plan in (*self._plans, self._default)):
            raise ValueError("invalid cooperative fake plan")
        self.handles: list[FakeAcquisitionHandle] = []

    @property
    def latest(self) -> FakeAcquisitionHandle | None:
        return self.handles[-1] if self.handles else None

    @property
    def start_count(self) -> int:
        return len(self.handles)

    def start(self, lease: AcquisitionLease) -> FakeAcquisitionHandle | None:
        if type(lease) is not AcquisitionLease or lease.source_id != self.sensor_id:
            return None
        handle = self.ledger._admit(lease)
        if handle is None:
            return None
        self.handles.append(handle)
        plan = self._plans.popleft() if self._plans else self._default
        if plan.result_factory is not None:
            try:
                sample = plan.result_factory(lease)
                handle.submit_result(lease, sample)
            except Exception as exc:
                # Even a malformed/scripted factory or uncopyable payload cannot
                # lose the admitted handle: receiver sees an exceptional result
                # and still requires explicit release.
                handle.fail_result(lease, exc)
        if plan.release_on_start:
            handle.acknowledge_release(lease)
        return handle
