"""Explicit fake-only acquisition scheduling; no device adapters or default activation.

A result's terminal outcome, cancellation request and explicit ownership release
are independent. Only reviewed private Backend ingress can persist a sample.
"""

from __future__ import annotations

import asyncio
import logging
from dataclasses import dataclass
from typing import TYPE_CHECKING

from .acquisition_contract import (
    AcquisitionAdapter,
    AcquisitionHandle,
    AcquisitionLease,
    AcquisitionRelease,
    AcquisitionResult,
)
from .clock_quality import is_safe_clock_ms
from .models import SENSOR_REGISTRY

if TYPE_CHECKING:
    from .collector import Backend

logger = logging.getLogger(__name__)


def start_owned_operation(function, *args, **kwargs) -> asyncio.Future:
    """Signal completion from the actual executor worker, not a canceled wrapper.

    This private future is awaited only through shielding. The executor job
    does not belong to an externally canceled caller's task hierarchy.
    """
    loop = asyncio.get_running_loop()
    completed = loop.create_future()

    def settle(result, error):
        if error is None:
            completed.set_result(result)
        else:
            completed.set_exception(error)

    def execute():
        try:
            result = function(*args, **kwargs)
        except BaseException as error:
            # asyncio Future cannot directly carry StopIteration.
            if isinstance(error, StopIteration):
                error = RuntimeError("Unexpected operation termination")
            loop.call_soon_threadsafe(settle, None, error)
        else:
            loop.call_soon_threadsafe(settle, result, None)

    loop.run_in_executor(None, execute)
    return completed


async def await_owned_task(task: asyncio.Future, *, cancellation_pending: bool = False):
    """Drain actual owned work, preserving cancellation even if that work fails.

    Never cancel the inner task. Ordinary uncanceled failures still propagate;
    if an external cancellation was already observed, retrieve/report any later
    owned failure and propagate cancellation only after actual work is terminal.
    """
    while not task.done():
        try:
            await asyncio.shield(task)
        except asyncio.CancelledError:
            cancellation_pending = True
        except BaseException:
            if not cancellation_pending or not task.done():
                raise
            # The shield can raise the actual worker's failure before the
            # post-loop cancellation branch. Do not lose canceled intent.
            break
    if cancellation_pending:
        if not task.cancelled():
            failure = task.exception()
            if failure is not None:
                logger.warning(
                    "Owned fake operation failed during cancellation (%s).",
                    type(failure).__name__,
                )
        raise asyncio.CancelledError
    return task.result()


@dataclass(frozen=True)
class FakeSupervisorPolicy:
    """Explicit injected scheduling policy, in ms; no environment/config switch."""

    dht_interval_ms: int = 2_000
    bme_interval_ms: int = 1_000
    dht_deadline_ms: int = 2_500
    bme_deadline_ms: int = 500
    poll_ms: int = 20
    tick_ms: int = 500
    stop_grace_ms: int = 150

    def __post_init__(self) -> None:
        values = (
            self.dht_interval_ms,
            self.bme_interval_ms,
            self.dht_deadline_ms,
            self.bme_deadline_ms,
            self.poll_ms,
            self.tick_ms,
            self.stop_grace_ms,
        )
        if any(not is_safe_clock_ms(value) or value < 1 for value in values):
            raise ValueError("Invalid fake acquisition scheduling policy")
        if (
            self.dht_interval_ms < 2_000
            or self.poll_ms > 100
            or self.tick_ms > 500
            or self.stop_grace_ms > 5_000
        ):
            raise ValueError("Unsafe fake acquisition pacing/stop bound")


@dataclass(frozen=True)
class FakeSupervisorStopReport:
    routing_closed: bool
    application_drained: bool
    held_leases: tuple[AcquisitionLease, ...]
    uncertain_sources: tuple[str, ...]

    @property
    def clean(self) -> bool:
        return (
            self.routing_closed
            and self.application_drained
            and not self.held_leases
            and not self.uncertain_sources
        )


@dataclass
class _Lane:
    adapter: AcquisitionAdapter
    interval_ms: int
    budget_ms: int
    next_due_ms: int | None = None
    lease: AcquisitionLease | None = None
    handle: AcquisitionHandle | None = None
    terminal: bool = False
    release_confirmed: bool = False
    cancel_requested: bool = False
    release_examined: bool = False
    uncertain: bool = False


class FakeAcquisitionSupervisor:
    """Actual scheduler for explicitly injected cooperative fake handles only.

    The supervisor owns no transport task. It polls Future state without
    canceling/awaiting held transport futures. Application work is performed
    one-at-a-time and awaited, shielded from interruption before store close.
    A bounded fake transport release wait never asserts physical bus release.
    """

    def __init__(
        self, backend: Backend, adapters: list[AcquisitionAdapter], policy: FakeSupervisorPolicy
    ):
        if backend.config.mode != "mock" or [a.sensor_id for a in adapters] != list(
            SENSOR_REGISTRY
        ):
            raise ValueError("Explicit fake adapters must match mock sensor registry/order")
        self.backend = backend
        self.policy = policy
        self._lanes = [
            _Lane(adapters[0], policy.dht_interval_ms, policy.dht_deadline_ms),
            _Lane(adapters[1], policy.bme_interval_ms, policy.bme_deadline_ms),
        ]
        self.routing_open = True
        self.stop_report: FakeSupervisorStopReport | None = None
        self._application_task: asyncio.Future | None = None
        self._stop_task: asyncio.Task | None = None
        self._last_mono: int | None = None
        self._next_tick_mono: int | None = None
        self._next_real_tick = 0.0
        self._started = False
        self.run_succeeded = False
        self.application_failed = False

    @property
    def clean_eligible(self) -> bool:
        """Ownership drain is necessary, never proof the actual run succeeded."""
        return bool(
            self.run_succeeded
            and not self.application_failed
            and self.stop_report
            and self.stop_report.clean
        )

    def record_application_failure(self) -> None:
        """Latch failed actual work even when its waiter propagates cancellation."""
        self.application_failed = True

    @property
    def application_drained(self) -> bool:
        return self._application_task is None or self._application_task.done()

    async def _application(self, function, *args, **kwargs):
        # Never leave a detached SQLite/LED application operation writing after
        # the caller's store closes. Normal fake transport stop cannot delay
        # this application lane; actual I/O already executing must drain.
        if not self.application_drained:
            raise RuntimeError("Parallel application operation is not allowed")
        task = start_owned_operation(function, *args, **kwargs)
        self._application_task = task
        try:
            return await asyncio.shield(task)
        except asyncio.CancelledError:
            self.close_admission()
            # Repeated cancellation is not transport release or permission to
            # close a database underneath an actual admitted writer.
            await await_owned_task(task, cancellation_pending=True)
            raise
        finally:
            if task.done():
                if task.cancelled() or task.exception() is not None:
                    self.record_application_failure()
                self._application_task = None

    def close_admission(self) -> None:
        self.routing_open = False
        self.backend.seal_fake_routing()
        self.backend.stop_event.set()

    @staticmethod
    def _cancel(lane: _Lane) -> None:
        if lane.handle is not None and not lane.cancel_requested:
            lane.cancel_requested = True
            try:
                lane.handle.request_cancel()
            except Exception:
                lane.uncertain = True

    @staticmethod
    def _terminal(lane: _Lane) -> None:
        if lane.handle is not None and not lane.terminal:
            lane.terminal = True
            try:
                lane.handle.mark_terminal()
            except Exception:
                lane.uncertain = True

    @staticmethod
    def _observe_release(lane: _Lane) -> None:
        if lane.handle is None or lane.release_examined:
            return
        if lane.handle.released.done():
            lane.release_examined = True
            try:
                result = lane.handle.released.result()
            except (Exception, asyncio.CancelledError):
                lane.uncertain = True
                return
            if isinstance(result, AcquisitionRelease) and result.lease == lane.lease:
                lane.release_confirmed = True
            else:
                # A completed/canceled/mismatched future is not release proof.
                lane.uncertain = True

    @staticmethod
    def _retire(lane: _Lane) -> None:
        if lane.terminal and lane.release_confirmed and not lane.uncertain:
            lane.handle = None
            lane.lease = None
            lane.terminal = lane.release_confirmed = lane.cancel_requested = (
                lane.release_examined
            ) = False

    async def _observe_mono(self) -> int | None:
        pair = await self._application(self.backend.fake_scheduler_pair)
        return pair[1] if pair is not None and is_safe_clock_ms(pair[1]) else None

    async def _process_lane(self, lane: _Lane, now: int) -> None:
        self._observe_release(lane)
        if lane.handle is not None and not lane.terminal and not self.backend.stop_event.is_set():
            lease = lane.lease
            if lease is None:
                lane.uncertain = True
                return
            if now >= lease.deadline_mono_ms:
                # Deadline wins over a result not observed before the bound.
                self._cancel(lane)
                await self._application(
                    self.backend.complete_fake_attempt, lease, None, timeout=True
                )
                self._terminal(lane)
            elif lane.handle.result.done():
                try:
                    result = lane.handle.result.result()
                except (Exception, asyncio.CancelledError):
                    result = None
                if isinstance(result, AcquisitionResult) and result.lease == lease:
                    outcome = await self._application(
                        self.backend.complete_fake_attempt, lease, result.sample
                    )
                    if outcome != "result":
                        self._cancel(lane)
                else:
                    self._cancel(lane)
                    await self._application(self.backend.reject_fake_attempt, lease)
                self._terminal(lane)
        self._observe_release(lane)
        self._retire(lane)

        if (
            not self.routing_open
            or self.backend.stop_event.is_set()
            or lane.uncertain
            or lane.handle is not None
        ):
            return
        if lane.next_due_ms is not None and now < lane.next_due_ms:
            return
        lease = await self._application(
            self.backend.admit_fake_attempt, lane.adapter.sensor_id, lane.budget_ms
        )
        if lease is None:
            lane.next_due_ms = now + lane.interval_ms
            return
        if not self.routing_open or self.backend.stop_event.is_set():
            await self._application(self.backend.abandon_fake_attempt, lease)
            return  # not physically/fakely started; no invented failure row
        lane.next_due_ms = lease.started_mono_ms + lane.interval_ms  # no catch-up
        try:
            handle = lane.adapter.start(lease)
        except Exception:
            # Contract failure provides no proof of ownership release. Do not
            # start another source owner after an ambiguous start exception.
            lane.lease = lease
            lane.uncertain = True
            await self._application(self.backend.reject_fake_attempt, lease)
            return
        if handle is None:
            await self._application(self.backend.abandon_fake_attempt, lease)
            return  # adapter's shared ledger rejected without starting anything
        try:
            valid_handle = (
                handle.lease == lease
                and isinstance(handle.result, asyncio.Future)
                and isinstance(handle.released, asyncio.Future)
                and handle.result.get_loop() is asyncio.get_running_loop()
                and handle.released.get_loop() is asyncio.get_running_loop()
            )
        except Exception:
            valid_handle = False
        if not valid_handle:
            # Never operate a mismatched handle or grant a replacement when
            # an adapter may have taken ownership without a valid contract.
            lane.lease = lease
            lane.uncertain = True
            await self._application(self.backend.reject_fake_attempt, lease)
            return
        lane.lease, lane.handle = lease, handle
        # An immediate fake result is considered on the next scheduler poll.

    async def _poll(self) -> None:
        loop = asyncio.get_running_loop()
        mono = await self._observe_mono()
        if not self.routing_open or self.backend.stop_event.is_set():
            return
        if mono is None:
            # Independent expiry/caution still observes invalid clock; no
            # scheduling or elapsed-time inference without valid pair.
            if loop.time() >= self._next_real_tick:
                await self._application(self.backend.tick)
                self._next_real_tick = loop.time() + self.policy.tick_ms / 1000
            return
        if self._last_mono is not None and mono < self._last_mono:
            # Old monotonic deadlines cannot be moved into a new domain.
            # Abandon logical routing without a fabricated timeout; retain
            # ownership pending explicit release, restart pacing conservatively.
            for lane in self._lanes:
                self._cancel(lane)
                if lane.lease is not None:
                    await self._application(self.backend.abandon_fake_attempt, lane.lease)
                self._terminal(lane)
                lane.next_due_ms = mono + lane.interval_ms
            self._next_tick_mono = None
        self._last_mono = mono
        if (
            self._next_tick_mono is None
            or mono >= self._next_tick_mono
            or loop.time() >= self._next_real_tick
        ):
            await self._application(self.backend.tick)
            self._next_tick_mono = mono + self.policy.tick_ms
            self._next_real_tick = loop.time() + self.policy.tick_ms / 1000
        for lane in self._lanes:
            if self.backend.stop_event.is_set():
                break
            # Fresh independent observation per lane, not time carried across
            # another source's storage/LED operation.
            mono = await self._observe_mono()
            if mono is None or not self.routing_open or self.backend.stop_event.is_set():
                break
            await self._process_lane(lane, mono)

    async def run(self) -> None:
        if self._started:
            raise RuntimeError("Fake supervisor may only start once")
        self._started = True
        cancelled = False
        try:
            while not self.backend.stop_event.is_set() and self.routing_open:
                await self._poll()
                try:
                    await asyncio.wait_for(
                        self.backend.stop_event.wait(), timeout=self.policy.poll_ms / 1000
                    )
                except TimeoutError:
                    pass
        except asyncio.CancelledError:
            cancelled = True
            raise
        except BaseException:
            self.record_application_failure()
            raise
        finally:
            await self.stop(cancellation_pending=cancelled)
        # Only a naturally returned scheduler with successfully returned stop
        # reaches this line; a direct cancellation or failure never does.
        self.run_succeeded = True

    async def stop(self, *, cancellation_pending: bool = False) -> FakeSupervisorStopReport:
        self.close_admission()
        if self._stop_task is None:
            self._stop_task = asyncio.create_task(self._finish_stop())
        return await await_owned_task(self._stop_task, cancellation_pending=cancellation_pending)

    async def _finish_stop(self) -> FakeSupervisorStopReport:
        # Closure and real application drain are independent of fake transport
        # release grace. Do not leave an admitted application worker behind.
        operation = self._application_task
        if operation is not None:
            try:
                await await_owned_task(operation)
            finally:
                if operation.done():
                    if operation.cancelled() or operation.exception() is not None:
                        self.record_application_failure()
                    if self._application_task is operation:
                        self._application_task = None
        # Clear retained leases only after application drain, without blocking
        # the event loop on a lock that may be held by the writer.
        await await_owned_task(start_owned_operation(self.backend.close_fake_routing))
        for lane in self._lanes:
            self._observe_release(lane)
            if lane.handle is not None:
                self._cancel(lane)
                self._terminal(lane)  # abandonment is NOT a timeout result
                self._retire(lane)
        loop = asyncio.get_running_loop()
        deadline = loop.time() + self.policy.stop_grace_ms / 1000
        while (
            any(lane.handle is not None and not lane.release_confirmed for lane in self._lanes)
            and loop.time() < deadline
        ):
            await asyncio.sleep(min(self.policy.poll_ms / 1000, max(0.0, deadline - loop.time())))
            for lane in self._lanes:
                self._observe_release(lane)
                self._retire(lane)
        held = tuple(lane.lease for lane in self._lanes if lane.lease is not None)
        uncertain = tuple(lane.adapter.sensor_id for lane in self._lanes if lane.uncertain)
        self.stop_report = FakeSupervisorStopReport(
            self.backend._fake_routing_closed, self.application_drained, held, uncertain
        )
        return self.stop_report
