"""HW-SUPERVISOR-001: a deterministic, test-only supervision model.

No subprocess, threads, device access, transport, or production scheduler. A
fake release acknowledgement models the *required* proof from a future helper;
it does not establish physical release. The application sink is injected.
"""

from __future__ import annotations

from collections.abc import Callable
from copy import deepcopy
from dataclasses import dataclass

from smart_classroom.models import (
    SENSOR_REGISTRY,
    SampleContractError,
    failed_sample,
    make_event,
)


@dataclass
class FakeClock:
    mono_ms: int = 0
    utc_origin_ms: int = 1_798_218_000_000

    def utc_ms(self) -> int:
        return self.utc_origin_ms + self.mono_ms

    def advance(self, ms: int) -> None:
        if type(ms) is not int or ms < 0:
            raise ValueError("monotonic clock cannot run backwards")
        self.mono_ms += ms


@dataclass(frozen=True)
class Lease:
    source: str
    sample_id: str
    start_ms: int
    start_utc_ms: int
    deadline_ms: int


@dataclass(frozen=True)
class FakeReply:
    lease: Lease
    captured_mono_ms: int
    captured_utc_ms: int
    sample: dict


class FakeOwnership:
    """One exclusive simulated owner per lane, independent of UI result.

    Share this ledger between fixture supervisor instances to model restart
    while old ownership is unresolved. The IDs never restart with the app.
    Only an exact explicit release signal clears a held lease.
    """

    def __init__(self) -> None:
        self.held: dict[str, Lease] = {}
        self.starts: list[Lease] = []
        self.releases: list[Lease] = []
        self.serial = 0

    def try_start(self, source: str, now_ms: int, utc_ms: int, budget_ms: int) -> Lease | None:
        if source in self.held:
            return None
        self.serial += 1
        lease = Lease(
            source, f"hw-supervisor-{source}-{self.serial}", now_ms, utc_ms, now_ms + budget_ms
        )
        self.held[source] = lease
        self.starts.append(lease)
        return lease

    def acknowledge(self, lease: Lease) -> bool:
        if self.held.get(lease.source) != lease:
            return False
        self.held.pop(lease.source)
        self.releases.append(lease)
        return True


@dataclass
class Slot:
    next_due_ms: int
    lease: Lease | None = None
    terminal: bool = False


@dataclass(frozen=True)
class StopReport:
    state: str
    held_sources: tuple[str, ...]
    unfinished_sources: tuple[str, ...]
    deadline_ms: int


class FakeSupervisor:
    """Model independent cadence, logical deadline and exclusive ownership.

    A caller drives monotonic polls and explicit replies / release signals.
    Timeout is one null attempt, not a synthetic capture every blocked period.
    Terminal result and transport release must both occur before new ownership.
    No public event fields are added; the real backend remains the sole writer.
    """

    def __init__(
        self,
        clock: FakeClock,
        ownership: FakeOwnership,
        emit: Callable[[dict], bool],
        tick: Callable[[], None],
        *,
        interval_ms: int = 1000,
        budgets: dict[str, int] | None = None,
        register_starts: Callable[[tuple[Lease, ...]], None] | None = None,
    ) -> None:
        self.clock = clock
        self.ownership = ownership
        self.emit = emit
        self.tick = tick
        self.register_starts = register_starts
        self.interval_ms = interval_ms
        self.budgets = dict(budgets) if budgets is not None else {"dht22": 2500, "bme280": 500}
        if (
            type(interval_ms) is not int
            or interval_ms <= 0
            or set(self.budgets) != set(SENSOR_REGISTRY)
        ):
            raise ValueError("invalid fixture schedule")
        if any(type(ms) is not int or ms <= 0 for ms in self.budgets.values()):
            raise ValueError("invalid fixture deadline")
        self.slots = {source: Slot(clock.mono_ms) for source in SENSOR_REGISTRY}
        self.stop_deadline_ms: int | None = None
        self.outcomes: list[tuple[str, bool]] = []
        self.rejected = 0

    def _retire(self, slot: Slot) -> None:
        if slot.lease is not None and slot.terminal:
            if self.ownership.held.get(slot.lease.source) != slot.lease:
                slot.lease = None
                slot.terminal = False

    def _finish(self, slot: Slot, sample: dict) -> bool:
        assert slot.lease is not None and not slot.terminal
        event = make_event(deepcopy(sample), "mock", slot.lease.sample_id)
        slot.terminal = True
        stored = self.emit(event)  # Return false if receiver actually rejects.
        self.outcomes.append((event["sample_id"], stored))
        self._retire(slot)
        return stored

    def _expire(self) -> None:
        for slot in self.slots.values():
            lease = slot.lease
            if lease is not None and not slot.terminal:
                cutoff = lease.deadline_ms
                if self.stop_deadline_ms is not None:
                    cutoff = min(cutoff, self.stop_deadline_ms)
                if self.clock.mono_ms >= cutoff:
                    # This is actual observation of the failed attempt at this
                    # fake instant, not a back-dated/fabricated capture timestamp.
                    self._finish(slot, failed_sample(lease.source, self.clock.utc_ms(), "timeout"))
            self._retire(slot)

    def poll(self) -> tuple[Lease, ...]:
        self._expire()
        self.tick()  # Independent even when either fake owner is still held.
        if self.stop_deadline_ms is not None:
            return ()
        started = []
        now = self.clock.mono_ms
        for source, slot in self.slots.items():
            if now < slot.next_due_ms:
                continue
            # Advance directly to the next schedule; never burst missed periods.
            slot.next_due_ms += (
                (now - slot.next_due_ms) // self.interval_ms + 1
            ) * self.interval_ms
            if slot.lease is not None:
                continue
            lease = self.ownership.try_start(source, now, self.clock.utc_ms(), self.budgets[source])
            if lease is not None:
                slot.lease = lease
                started.append(lease)
        admitted = tuple(started)
        # Record the actual fake round's acquisition context before any reply.
        if admitted and self.register_starts is not None:
            self.register_starts(admitted)
        return admitted

    def submit(self, reply: FakeReply) -> bool:
        self._expire()  # Deadline wins even when result arrives before next poll.
        slot = self.slots.get(reply.lease.source)
        if (
            slot is None
            or slot.lease != reply.lease
            or slot.terminal
            or type(reply.captured_mono_ms) is not int
            or not reply.lease.start_ms <= reply.captured_mono_ms <= self.clock.mono_ms
            or not isinstance(reply.sample, dict)
            or reply.sample.get("sensor_id") != reply.lease.source
            or reply.sample.get("captured_at_ms") != reply.captured_utc_ms
        ):
            self.rejected += 1
            return False
        try:
            make_event(reply.sample, "mock", reply.lease.sample_id)
        except SampleContractError:
            self.rejected += 1
            return False
        # No UTC correction, latest-value substitution, or public metadata.
        # The receiver owns UTC trust/rollback/epoch semantics.
        return self._finish(slot, reply.sample)

    def acknowledge_release(self, lease: Lease) -> bool:
        self._expire()
        if not self.ownership.acknowledge(lease):
            return False
        for slot in self.slots.values():
            self._retire(slot)
        return True

    def request_stop(self, budget_ms: int) -> StopReport:
        if type(budget_ms) is not int or budget_ms < 0:
            raise ValueError("invalid stop budget")
        if self.stop_deadline_ms is None:
            self.stop_deadline_ms = self.clock.mono_ms + budget_ms
        return self.stop_report()

    def stop_report(self) -> StopReport:
        if self.stop_deadline_ms is None:
            raise ValueError("stop not requested")
        self._expire()
        self.tick()
        held = tuple(sorted(self.ownership.held))
        unfinished = tuple(
            sorted(
                source
                for source, slot in self.slots.items()
                if slot.lease is not None and not slot.terminal
            )
        )
        if not held and not unfinished:
            state = "released"
        elif self.clock.mono_ms >= self.stop_deadline_ms:
            state = "blocked"
        else:
            state = "draining"
        return StopReport(state, held, unfinished, self.stop_deadline_ms)
