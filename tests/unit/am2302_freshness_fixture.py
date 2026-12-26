"""Test-only AM2302 prior-conversion policy and deterministic transport.

No RPi, GPIO, clocks, sleeps or sensor libraries are used. This is a conservative
candidate for future adapter review, NOT a live driver. The actual AM2302 has no
frame generation number; only the fake records it as an independent test oracle.
"""

from __future__ import annotations

from collections import deque
from dataclasses import dataclass
from threading import Lock

from smart_classroom.models import SENSOR_REGISTRY, is_finite_number, validate_sample

MIN_SPACING_MS = 2_000
POWERUP_SETTLE_MS = 2_001
BUDGET_MS = 8_000
MAX_STARTS = 3
EPOCH_MS = 1_798_218_000_000


@dataclass
class FakeClock:
    """Independent monotonic and UTC clocks; advancing never sleeps."""

    monotonic_ms: int = 0
    utc_origin_ms: int = EPOCH_MS

    def utc_ms(self) -> int:
        return self.utc_origin_ms + self.monotonic_ms

    def advance_to(self, target: int) -> None:
        if target < self.monotonic_ms:
            raise ValueError("monotonic clock cannot move backwards")
        self.monotonic_ms = target

    def advance(self, span: int) -> None:
        self.advance_to(self.monotonic_ms + span)


@dataclass(frozen=True)
class Step:
    """One fake bus exchange: returns previous conversion and triggers next.

    "cached" simulates a library returning a cached frame with no verified bus
    transaction; "checksum_error"/"timeout" model uncertain trigger outcomes.
    For checksum failure, the fake can still advance its internal conversion
    (the policy cannot assume it did). This matters for conservative re-priming.
    """

    next_values: tuple[object, object] = (21.5, 48.0)
    outcome: str = "ok"
    duration_ms: int = 25

    def __post_init__(self) -> None:
        if self.outcome not in {"ok", "cached", "checksum_error", "timeout", "read_error"}:
            raise ValueError("unknown fake outcome")
        if type(self.duration_ms) is not int or self.duration_ms < 0:
            raise ValueError("invalid fake duration")


@dataclass(frozen=True)
class Reply:
    values: tuple[object, object] | None
    exchange_proven: bool
    error_code: str | None


@dataclass(frozen=True)
class ExchangeTrace:
    start_ms: int
    end_ms: int
    returned_generation: int | None
    triggered_generation: int | None
    outcome: str


class FakePreviousConversionTransport:
    """Scripted previous-conversion device. No physical or network transport."""

    def __init__(
        self,
        clock: FakeClock,
        steps: list[Step],
        *,
        old_values: tuple[object, object] = (8.0, 15.0),
    ) -> None:
        self.clock = clock
        self.steps = deque(steps)
        self.stored_values = old_values
        self.generation = 0  # fake-only oracle; policy never reads it
        self.trace: list[ExchangeTrace] = []

    def exchange(self, deadline_ms: int) -> Reply:
        start = self.clock.monotonic_ms
        if start >= deadline_ms:
            raise ValueError("fixture attempted exchange outside its budget")
        if not self.steps:
            raise AssertionError("fixture has no more scripted exchanges")
        step = self.steps.popleft()
        end = min(start + step.duration_ms, deadline_ms)
        self.clock.advance_to(end)
        returned = self.stored_values
        old_generation = self.generation
        if start + step.duration_ms > deadline_ms or step.outcome == "timeout":
            # The fake cannot attest a successful exchange. A real device may
            # or may not have converted; the next valid exchange must prime.
            self.trace.append(ExchangeTrace(start, end, None, None, "timeout"))
            return Reply(None, False, "timeout")
        if step.outcome == "read_error":
            self.trace.append(ExchangeTrace(start, end, None, None, "read_error"))
            return Reply(None, False, "read_error")
        if step.outcome == "cached":
            self.trace.append(ExchangeTrace(start, end, old_generation, None, "cached"))
            return Reply(returned, False, None)
        self.stored_values = step.next_values
        self.generation += 1
        self.trace.append(ExchangeTrace(start, end, old_generation, self.generation, step.outcome))
        if step.outcome == "checksum_error":
            return Reply(returned, True, "checksum_error")
        return Reply(returned, True, None)


class FreshCaptureFixture:
    """Conservative mock-only candidate for fresh AM2302 capture.

    The first verified exchange in *each* scheduled attempt is a prime: it
    discards a previous possibly old conversion. Never compare numeric values
    for freshness; equal room readings can be genuine. After any unproven,
    cached, corrupted or failed exchange, the next successful exchange primes
    again. Only the following verified, checksum-successful frame can represent
    a conversion requested during this scheduled attempt. Wait at least 2 s
    after the previous exchange completes (stricter than start-spacing alone);
    wait >2 s after power-up. On creation of a new adapter, conservatively wait at least
    2 s from initialization as its prior bus transaction time is unknown. This
    assumes exclusive ownership and the previous adapter is already stopped;
    a real transport/lifecycle must enforce that independently. Three bus starts
    and an 8 s elapsed budget maximum,
    including waits/transport. The fake enforces the deadline; physical timeout
    and evidence of actual forced bus exchanges remain future driver gates.
    """

    sensor_id = "dht22"

    def __init__(
        self,
        clock: FakeClock,
        transport: FakePreviousConversionTransport,
        *,
        power_on_ms: int = 0,
    ) -> None:
        self.clock = clock
        self.transport = transport
        self.power_on_ms = power_on_ms
        self.initialized_at_ms = clock.monotonic_ms
        self.last_exchange_end_ms: int | None = None
        self._lock = Lock()

    def _sample(self, values: tuple[object, object] | None, code: str | None) -> dict:
        specs = SENSOR_REGISTRY[self.sensor_id]
        quality = (
            "valid"
            if code is None
            else ("invalid" if code in {"checksum_error", "invalid_value"} else "unavailable")
        )
        result = {
            "sensor_id": self.sensor_id,
            "captured_at_ms": self.clock.utc_ms(),
            "status": "ok" if code is None else "error",
            "measurements": [
                {
                    "metric": metric,
                    "value": values[i] if code is None and values is not None else None,
                    "unit": fields[0],
                    "quality": quality,
                }
                for i, (metric, fields) in enumerate(specs.items())
            ],
            "error_code": code,
        }
        validate_sample(result)
        return result

    @staticmethod
    def _numeric_frame(values: tuple[object, object] | None) -> bool:
        return (
            values is not None
            and len(values) == 2
            and all(
                is_finite_number(v) and lo <= v <= hi
                for v, (_, lo, hi) in zip(values, SENSOR_REGISTRY["dht22"].values(), strict=True)
            )
        )

    def read(self) -> dict:
        with self._lock:
            deadline = self.clock.monotonic_ms + BUDGET_MS
            primed_this_attempt = False
            faults: set[str] = set()
            for _ in range(MAX_STARTS):
                ready = max(
                    self.clock.monotonic_ms,
                    self.power_on_ms + POWERUP_SETTLE_MS,
                    self.initialized_at_ms + MIN_SPACING_MS,
                )
                if self.last_exchange_end_ms is not None:
                    ready = max(ready, self.last_exchange_end_ms + MIN_SPACING_MS)
                if ready >= deadline:
                    self.clock.advance_to(deadline)
                    faults.add("timeout")
                    break
                self.clock.advance_to(ready)
                reply = self.transport.exchange(deadline)
                self.last_exchange_end_ms = self.clock.monotonic_ms
                if self.clock.monotonic_ms > deadline:
                    faults.add("timeout")
                    break
                if reply.error_code is not None or not reply.exchange_proven:
                    faults.add(reply.error_code or "read_error")
                    primed_this_attempt = False
                    continue
                if not primed_this_attempt:
                    # Discard even a valid-looking old frame. A successful bus
                    # exchange is only evidence that this attempt primed.
                    primed_this_attempt = True
                    continue
                if self._numeric_frame(reply.values):
                    return self._sample(reply.values, None)
                faults.add("invalid_value")
                primed_this_attempt = False
            # Shared contract error precedence for observed faults, no new enum.
            code = next(
                (
                    c
                    for c in ("timeout", "checksum_error", "read_error", "invalid_value")
                    if c in faults
                ),
                "read_error",
            )
            return self._sample(None, code)
