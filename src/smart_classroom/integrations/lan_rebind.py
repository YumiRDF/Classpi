"""Pure, mock-fixture LAN rebinding policy. Not wired to any OS, service or HTTP entrypoint.

An eventual deployment adapter must collect trustworthy local snapshots, run an
independent monotonic silence watchdog even without network events, enforce
ingress authorization immediately, and validate stop/start outcomes. Neither
raw dispatcher events nor this module's logical authorization are a firewall.
"""

from __future__ import annotations

import ipaddress
import re
from dataclasses import dataclass
from enum import Enum
from pathlib import Path

_PRIVATE_NETWORKS = tuple(
    ipaddress.IPv4Network(net) for net in ("10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16")
)
_LAN_INTERFACE = re.compile(r"(?:eth|en|wl)[A-Za-z0-9_.-]*", re.ASCII)
DEFAULT_SNAPSHOT_MAX_AGE_MS = 30_000  # Fixture only, not a deployed timeout.


@dataclass(frozen=True)
class ApprovedProfile:
    """Opaque local profile identifier and exact conventional LAN interface."""

    profile_id: str
    interface: str

    def __post_init__(self) -> None:
        if not isinstance(self.profile_id, str) or not self.profile_id.strip():
            raise ValueError("An exact profile identifier is required.")
        if not isinstance(self.interface, str) or not _LAN_INTERFACE.fullmatch(self.interface):
            raise ValueError("An exact conventional LAN interface is required.")


@dataclass(frozen=True)
class ActiveLink:
    """A trusted adapter's active physical LAN link; include addressless active links."""

    profile_id: str | None
    interface: str
    assigned_ipv4: tuple[str, ...]


@dataclass(frozen=True)
class NetworkSnapshot:
    """Fresh, complete local state with generation assigned at trusted acquisition.

    Both generation and captured_at_ms are assigned at trusted local acquisition,
    using the same monotonic clock as the policy; not event-payload or delivery
    timestamps. Missing/failed acquisition is a new generation with links=None.
    """

    generation: int
    links: tuple[ActiveLink, ...] | None
    captured_at_ms: int

    def __post_init__(self) -> None:
        if type(self.generation) is not int or self.generation < 0:
            raise ValueError("Generation must be a nonnegative integer.")
        if type(self.captured_at_ms) is not int or self.captured_at_ms < 0:
            raise ValueError("Snapshot acquisition requires a nonnegative monotonic timestamp.")


def _private_ipv4(address: str) -> bool:
    if not isinstance(address, str):
        return False
    try:
        ipv4 = ipaddress.IPv4Address(address)
    except ValueError:
        return False
    return any(ipv4 in network for network in _PRIVATE_NETWORKS)


@dataclass(frozen=True)
class Binding:
    """Effective binding. A profile/interface change counts even if the IP repeats."""

    host: str
    profile: ApprovedProfile | None = None

    def __post_init__(self) -> None:
        if self.profile is None and self.host == "127.0.0.1":
            return
        if not isinstance(self.profile, ApprovedProfile) or not _private_ipv4(self.host):
            raise ValueError("Only explicit approved private IPv4 or loopback is supported.")


LOOPBACK = Binding("127.0.0.1")


def choose_binding(approved: frozenset[ApprovedProfile], snapshot: NetworkSnapshot) -> Binding:
    """Fail closed unless exactly one link and one assigned private IPv4 are unambiguous.

    The input is a complete trusted physical LAN inventory, not an arbitrary event.
    Repeated identical rows/addresses are harmless. A second active physical link,
    addressless link, malformed address, unknown profile, or nonprivate address
    forces loopback; a private address alone is not network authorization. This
    stateless helper does not establish freshness; the timed policy owns that gate.
    """
    if not snapshot.links:
        return LOOPBACK
    if not isinstance(snapshot.links, tuple) or not all(
        isinstance(link, ActiveLink)
        and isinstance(link.assigned_ipv4, tuple)
        and all(isinstance(address, str) for address in link.assigned_ipv4)
        for link in snapshot.links
    ):
        return LOOPBACK
    # Group duplicate rows by complete identity and consolidate assigned addresses.
    grouped: dict[ApprovedProfile, set[str]] = {}
    for link in snapshot.links:
        try:
            profile = ApprovedProfile(link.profile_id, link.interface)
        except (ValueError, TypeError):
            return LOOPBACK
        if profile not in approved or not link.assigned_ipv4:
            return LOOPBACK
        grouped.setdefault(profile, set()).update(link.assigned_ipv4)
    if len(grouped) != 1:
        return LOOPBACK
    profile, addresses = next(iter(grouped.items()))
    if len(addresses) != 1:
        return LOOPBACK
    address = next(iter(addresses))
    return Binding(address, profile) if _private_ipv4(address) else LOOPBACK


@dataclass(frozen=True)
class Transition:
    """One serialized lease handover; state directory is invariant."""

    sequence: int
    source: Binding | None
    target: Binding
    state_dir: Path


class Outcome(Enum):
    REPLACED = "replaced"
    LOOPBACK_RECOVERY = "loopback_recovery"
    STOPPED = "stopped"
    UNCERTAIN = "uncertain"


class RebindPolicy:
    """Policy/fixture controller, not a process supervisor.

    A caller reports actual lifecycle outcomes; UNCERTAIN means a collector may
    still exist. Further starts are blocked until independently verified recovery
    outside this fixture. A known failure will not spin on the same target.
    """

    def __init__(
        self,
        *,
        approved: frozenset[ApprovedProfile],
        state_dir: Path,
        active: Binding | None,
        settle_ms: int = 200,
        snapshot_max_age_ms: int = DEFAULT_SNAPSHOT_MAX_AGE_MS,
    ) -> None:
        if type(settle_ms) is not int or not 1 <= settle_ms <= 60_000:
            raise ValueError("Settle interval must be 1..60000 ms.")
        if type(snapshot_max_age_ms) is not int or not settle_ms < snapshot_max_age_ms <= 60_000:
            raise ValueError("Snapshot max age must exceed settle time and be at most 60000 ms.")
        if not all(isinstance(item, ApprovedProfile) for item in approved):
            raise ValueError("Only explicit profile/interface pairs are authorized.")
        self.approved = frozenset(approved)
        self.state_dir = Path(state_dir)
        if not self.state_dir.is_absolute():
            raise ValueError("An invariant absolute state directory is required.")
        self.settle_ms = settle_ms
        self.snapshot_max_age_ms = snapshot_max_age_ms
        self.active = active
        self.desired = LOOPBACK  # No trusted observation yet.
        self._last_generation = -1
        self._last_acquired_at: int | None = None
        self._trusted_snapshot_at: int | None = None
        self._last_now = -1
        self._desired_since = 0
        self._sequence = 0
        self._in_flight: Transition | None = None
        self._failed_target: Binding | None = None
        self.uncertain = False

    def _set_desired(self, desired: Binding, now_ms: int) -> None:
        if desired != self.desired:
            self.desired = desired
            self._desired_since = now_ms
            self._failed_target = None

    def tick(self, now_ms: int) -> None:
        """Advance watchdog even when no events arrive; expire at age >= limit.

        A real adapter needs an independent bounded watchdog/ingress enforcement.
        This deterministic tick cannot schedule itself or change the actual OS.
        """
        if type(now_ms) is not int or now_ms < 0 or now_ms < self._last_now:
            self._trusted_snapshot_at = None
            self._set_desired(LOOPBACK, max(0, self._last_now))
            raise ValueError("A nonnegative monotonic fixture clock is required.")
        self._last_now = now_ms
        if (
            self._trusted_snapshot_at is None
            or now_ms - self._trusted_snapshot_at >= self.snapshot_max_age_ms
        ):
            self._trusted_snapshot_at = None
            self._set_desired(LOOPBACK, now_ms)

    def observe(self, snapshot: NetworkSnapshot, now_ms: int) -> bool:
        """Reject duplicate/reordered or stale acquisitions; no delivery-based renewal."""
        self.tick(now_ms)
        if snapshot.generation <= self._last_generation:
            return False
        self._last_generation = snapshot.generation
        acquired = snapshot.captured_at_ms
        if (
            acquired > now_ms
            or now_ms - acquired >= self.snapshot_max_age_ms
            or (self._last_acquired_at is not None and acquired < self._last_acquired_at)
        ):
            # A newer but invalid observation must not open or extend LAN trust.
            self._trusted_snapshot_at = None
            self._set_desired(LOOPBACK, now_ms)
            return False
        self._last_acquired_at = acquired
        self._trusted_snapshot_at = acquired
        self._set_desired(choose_binding(self.approved, snapshot), now_ms)
        return True

    def authorized_lan(self, now_ms: int) -> Binding | None:
        """Timed logical ingress gate ONLY; not actual firewall or watchdog scheduling."""
        self.tick(now_ms)
        if (
            self._trusted_snapshot_at is not None
            and not self.uncertain
            and self._in_flight is None
            and self.active is not None
            and self.active.profile is not None
            and self.active == self.desired
        ):
            return self.active
        return None

    def _settled(self, now_ms: int) -> bool:
        # Unsafe/offline/ambiguous state is never delayed for debouncing.
        return self.desired == LOOPBACK or now_ms - self._desired_since >= self.settle_ms

    def claim(self, now_ms: int) -> Transition | None:
        """Claim at most one handover; caller must stop/drain before starting its target."""
        self.tick(now_ms)
        if (
            self.uncertain
            or self._in_flight is not None
            or self.active == self.desired
            or self._failed_target == self.desired
            or not self._settled(now_ms)
        ):
            return None
        self._sequence += 1
        self._in_flight = Transition(self._sequence, self.active, self.desired, self.state_dir)
        return self._in_flight

    def may_start(self, transition: Transition, now_ms: int) -> bool:
        """Revalidate target immediately before start; this does NOT prove old lease exited."""
        self.tick(now_ms)
        return (
            self._in_flight == transition
            and not self.uncertain
            and transition.target == self.desired
            and self._settled(now_ms)
        )

    def complete(self, transition: Transition, outcome: Outcome) -> None:
        """Record actual outcome; may not fabricate a successful start or stopped lease.

        REPLACED: stopped/lease released and target verified started.
        LOOPBACK_RECOVERY: stopped/lease released; target not used/failed without
        residual worker; original private state reopened on confirmed loopback.
        STOPPED: no worker remains; all attempts failed or were cancelled.
        UNCERTAIN: stop/start outcome unknown; never authorize LAN or start again.
        """
        if self._in_flight != transition or not isinstance(outcome, Outcome):
            raise ValueError("Only the outstanding transition can be completed.")
        if outcome is Outcome.REPLACED:
            self.active = transition.target
            self._failed_target = None
        elif outcome is Outcome.LOOPBACK_RECOVERY:
            self.active = LOOPBACK
            self._failed_target = transition.target
        elif outcome is Outcome.STOPPED:
            self.active = None
            self._failed_target = transition.target
        else:
            self.active = None
            self.uncertain = True
        self._in_flight = None
