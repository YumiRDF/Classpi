"""Private cooperative acquisition contract v0.1.0 (fake-only candidate).

Metadata and protocols only: no driver, device access, transport, scheduler,
clock acquisition or public API. The actual receiver owns local provenance and
all state writes; the opt-in supervisor accepts only cooperative test fakes.
An application timeout, cancellation request or terminal result is not proof
that an underlying resource was released.
"""

from __future__ import annotations

from asyncio import Future
from dataclasses import dataclass
from typing import Protocol

from .clock_quality import clock_pair_valid, is_safe_clock_ms
from .models import SENSOR_REGISTRY, is_safe_int

ACQUISITION_CONTRACT_VERSION = "0.1.0"


@dataclass(frozen=True, slots=True)
class AcquisitionLease:
    """One exact local admission, not a sensor value or authentication token.

    ``sample_id`` is allocated by the receiver once and never reused for a
    second attempt. ``epoch``/``ready`` and the paired start observations are
    retained from actual local admission; a returned result must not obtain a
    newer epoch or timestamp. Deadline uses the same monotonic domain.
    """

    source_id: str
    sample_id: str
    epoch: int
    ready: bool
    started_utc_ms: int
    started_mono_ms: int
    deadline_mono_ms: int

    def __post_init__(self) -> None:
        if type(self.source_id) is not str or self.source_id not in SENSOR_REGISTRY:
            raise ValueError("unregistered acquisition source")
        if type(self.sample_id) is not str or not 1 <= len(self.sample_id) <= 128:
            raise ValueError("invalid acquisition sample identity")
        if not is_safe_int(self.epoch) or type(self.ready) is not bool:
            raise ValueError("invalid local acquisition epoch/readiness")
        if not clock_pair_valid(self.started_utc_ms, self.started_mono_ms):
            raise ValueError("invalid paired acquisition start")
        if (
            not is_safe_clock_ms(self.deadline_mono_ms)
            or self.deadline_mono_ms <= self.started_mono_ms
        ):
            raise ValueError("invalid monotonic acquisition deadline")


@dataclass(frozen=True, slots=True)
class AcquisitionResult:
    """Untrusted reply; its wrapper is immutable, nested payload is not.

    The receiver independently checks exact lease, source, normalization,
    actual receipt clock/epoch/window and deadline before copying/committing
    the raw sample. No result or capture timestamp implies a release signal.
    """

    lease: AcquisitionLease
    sample: dict


@dataclass(frozen=True, slots=True)
class AcquisitionRelease:
    """Explicit cooperative fake acknowledgement for exactly one lease.

    No claim about electrical, operating-system or physical resource release.
    A mismatched/cancelled/exceptional future is not this acknowledgement.
    """

    lease: AcquisitionLease


class AcquisitionHandle(Protocol):
    """A cooperative fake handle with independent result and release futures.

    The receiver observes futures without cancelling them or using task/future
    completion as proof of release. It never trusts a release for another lease.
    No callbacks from the fake port may write to backend state or storage.
    """

    @property
    def lease(self) -> AcquisitionLease: ...

    @property
    def result(self) -> Future[AcquisitionResult]: ...

    @property
    def released(self) -> Future[AcquisitionRelease]: ...

    def request_cancel(self) -> None:
        """Nonblocking cooperative cancellation request; never an acknowledgement."""
        ...

    def mark_terminal(self) -> None:
        """Idempotent logical routing disposition only, not a release or commit proof.

        The receiver calls after deciding the one attempt's outcome (or safe
        abandonment), so later results cannot alter that route. A fake owner
        is retired only after this and its separate exact release signal.
        """
        ...


class AcquisitionAdapter(Protocol):
    """Synchronous, nonblocking admission interface for cooperative test fakes.

    ``None`` means no newly admitted attempt (occupied lane, duplicate ID,
    incompatible source, or not yet safe for the modeled schedule); do not invent
    a failed physical capture for a rejected admission. No real adapter is
    supplied, selected or approved by this protocol.
    """

    @property
    def sensor_id(self) -> str: ...

    def start(self, lease: AcquisitionLease) -> AcquisitionHandle | None: ...
