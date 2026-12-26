"""Pure observations plus in-process ASGI mock lifecycle; no OS/network operations."""

import sqlite3
from contextlib import closing
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from smart_classroom.app import create_app
from smart_classroom.collector import NullIntegrations
from smart_classroom.integrations.lan_rebind import (
    LOOPBACK,
    ActiveLink,
    ApprovedProfile,
    Binding,
    NetworkSnapshot,
    Outcome,
    RebindPolicy,
    choose_binding,
)
from smart_classroom.settings import AppConfig
from smart_classroom.storage import Storage

HOME = ApprovedProfile("fixture-home", "wlan0")
SCHOOL = ApprovedProfile("fixture-school", "wlan0")
ETHERNET = ApprovedProfile("fixture-wired", "eth0")
APPROVED = frozenset((HOME, SCHOOL, ETHERNET))
HOME_BINDING = Binding("10.101.1.7", HOME)
SCHOOL_BINDING = Binding("172.22.1.7", SCHOOL)
RENEWED = Binding("172.22.1.9", SCHOOL)


def link(profile, *addresses):
    return ActiveLink(profile.profile_id, profile.interface, addresses)


def observation(generation, captured_at, *bindings):
    return NetworkSnapshot(
        generation, tuple(link(b.profile, b.host) for b in bindings), captured_at
    )


@pytest.mark.parametrize(
    "links",
    [
        None,  # snapshot acquisition failed
        (),
        (link(HOME),),  # active profile, DHCP still pending
        (ActiveLink(None, "wlan0", ("10.101.1.7",)),),
        (ActiveLink("fixture-unknown", "wlan0", ("10.101.1.7",)),),
        (ActiveLink(HOME.profile_id, "wlan1", ("10.101.1.7",)),),
        (ActiveLink(HOME.profile_id, "tun0", ("10.101.1.7",)),),
        (link(HOME, "8.8.8.8"),),
        (link(HOME, "100.64.1.7"),),  # CGNAT, not RFC1918
        (link(HOME, "169.254.1.7"),),
        (link(HOME, "127.0.0.1"),),
        (link(HOME, "0.0.0.0"),),
        (link(HOME, "::"),),
        (link(HOME, "fd12::2"),),
        (link(HOME, "999.1.7.2"),),
        (link(HOME, "10.101.1.7/24"),),  # caller must supply assigned host, no guess
        (link(HOME, "10.101.1.7", "10.101.1.8"),),
        (link(HOME, "10.101.1.7"), link(HOME, "10.101.1.8")),
        (link(HOME, "10.101.1.7"), link(ETHERNET, "172.22.1.7")),
        (link(HOME, "10.101.1.7"), link(SCHOOL, "10.101.1.7")),
        (link(HOME, "10.101.1.7"), ActiveLink("guest", "eth0", ("10.101.1.7",))),
        (link(HOME, "10.101.1.7"), link(ETHERNET)),
    ],
)
def test_fail_closed_selection(links):
    assert choose_binding(APPROVED, NetworkSnapshot(1, links, 0)) is LOOPBACK


@pytest.mark.parametrize("address", ["10.1.1.7", "172.16.10.7", "172.31.10.7", "192.168.8.7"])
def test_one_exact_approved_profile_and_address(address):
    entry = link(HOME, address, address)
    assert choose_binding(APPROVED, NetworkSnapshot(1, (entry, entry), 0)) == Binding(address, HOME)


@pytest.mark.parametrize("host", ["0.0.0.0", "::", "127.0.0.1", "8.8.8.8", "100.64.1.1"])
def test_no_wildcard_or_non_lan_ip_construction(host):
    with pytest.raises(ValueError):
        Binding(host, HOME)


def policy(tmp_path, active=LOOPBACK, settle_ms=200, snapshot_max_age_ms=30_000):
    return RebindPolicy(
        approved=APPROVED,
        state_dir=tmp_path / "state",
        active=active,
        settle_ms=settle_ms,
        snapshot_max_age_ms=snapshot_max_age_ms,
    )


def test_dhcp_burst_then_duplicate_and_reordered_events_do_not_restart(tmp_path):
    p = policy(tmp_path, active=SCHOOL_BINDING)
    p.observe(observation(1, 0, SCHOOL_BINDING), 0)
    assert p.authorized_lan(0) == SCHOOL_BINDING
    assert p.claim(0) is None
    intermediate = Binding("172.22.1.8", SCHOOL)
    p.observe(observation(2, 100, intermediate), 100)
    assert p.authorized_lan(100) is None
    assert p.claim(299) is None
    p.observe(observation(3, 299, RENEWED), 299)
    assert p.observe(observation(4, 350, RENEWED), 350)
    assert not p.observe(observation(2, 100, intermediate), 360)
    assert not p.observe(observation(4, 350, RENEWED), 370)
    assert p.claim(498) is None
    change = p.claim(499)
    assert change.source == SCHOOL_BINDING and change.target == RENEWED
    assert p.claim(500) is None
    assert p.authorized_lan(500) is None
    assert p.may_start(change, 500)
    p.complete(change, Outcome.REPLACED)
    assert p.authorized_lan(500) == RENEWED
    assert p.claim(600) is None
    p.observe(observation(5, 601, RENEWED), 601)
    assert p.claim(900) is None
    with pytest.raises(ValueError):
        p.complete(change, Outcome.REPLACED)


def test_same_ip_different_approved_profile_changes_effective_identity(tmp_path):
    p = policy(tmp_path, active=HOME_BINDING)
    p.observe(observation(1, 0, HOME_BINDING), 0)
    switched = Binding(HOME_BINDING.host, SCHOOL)
    p.observe(observation(2, 10, switched), 10)
    assert p.authorized_lan(10) is None
    assert p.claim(209) is None
    plan = p.claim(210)
    assert plan.target == switched


def test_stale_plan_is_revalidated_after_stop_and_before_start(tmp_path):
    p = policy(tmp_path, active=HOME_BINDING)
    p.observe(observation(1, 0, HOME_BINDING), 0)
    p.observe(observation(2, 10, SCHOOL_BINDING), 10)
    transition = p.claim(210)
    p.observe(NetworkSnapshot(3, None, 211), 211)
    assert not p.may_start(transition, 211)
    assert p.authorized_lan(211) is None and p.claim(211) is None
    p.complete(transition, Outcome.LOOPBACK_RECOVERY)
    assert p.active == LOOPBACK and p.claim(212) is None
    assert not p.observe(observation(2, 10, SCHOOL_BINDING), 500)
    assert p.claim(500) is None and p.authorized_lan(500) is None


def test_update_during_start_never_authorizes_old_target(tmp_path):
    p = policy(tmp_path, active=HOME_BINDING)
    p.observe(observation(1, 0, HOME_BINDING), 0)
    p.observe(observation(2, 1, SCHOOL_BINDING), 1)
    plan = p.claim(201)
    assert p.may_start(plan, 201)
    # A network change races AFTER the adapter's last pre-start check.
    p.observe(NetworkSnapshot(3, None, 202), 202)
    p.complete(plan, Outcome.REPLACED)
    assert p.active == SCHOOL_BINDING and p.authorized_lan(202) is None
    recovery = p.claim(202)
    assert recovery.source == SCHOOL_BINDING and recovery.target == LOOPBACK


def test_known_start_failure_rolls_back_to_loopback_no_retry_storm(tmp_path):
    p = policy(tmp_path, active=HOME_BINDING)
    p.observe(observation(1, 0, HOME_BINDING), 0)
    p.observe(observation(2, 1, SCHOOL_BINDING), 1)
    transition = p.claim(201)
    p.complete(transition, Outcome.LOOPBACK_RECOVERY)
    assert p.active == LOOPBACK and p.authorized_lan(201) is None
    p.observe(observation(3, 500, SCHOOL_BINDING), 500)
    assert p.claim(10_000) is None
    p.observe(observation(4, 10_001, RENEWED), 10_001)
    assert p.claim(10_201).target == RENEWED


def test_unconfirmed_stop_or_start_means_no_second_collector(tmp_path):
    p = policy(tmp_path, active=HOME_BINDING)
    p.observe(observation(1, 0, HOME_BINDING), 0)
    p.observe(NetworkSnapshot(2, None, 1), 1)
    transition = p.claim(1)
    assert transition.target == LOOPBACK
    p.complete(transition, Outcome.UNCERTAIN)
    p.observe(observation(3, 2, SCHOOL_BINDING), 2)
    assert p.claim(5_000) is None and p.authorized_lan(5000) is None and p.uncertain


def test_known_all_start_failures_never_claim_collection_continues(tmp_path):
    p = policy(tmp_path)
    p.observe(observation(1, 0, SCHOOL_BINDING), 0)
    plan = p.claim(200)
    p.complete(plan, Outcome.STOPPED)
    assert p.active is None and not p.uncertain and p.authorized_lan(200) is None
    assert p.claim(500) is None
    p.observe(NetworkSnapshot(2, (), 501), 501)
    assert p.claim(501).target == LOOPBACK


class MockAppFixture:
    """Real app lifespan/SQLite in-process; does not bind sockets or use systemctl."""

    def __init__(self, path: Path):
        self.state_dir = path
        self.clock_ms = 1_798_218_000_000
        self.mono_ms = 0
        self.starts = []
        self.stops = 0
        self.client = None
        self.active_app = None
        self.expected_settings = None
        self.sample_rows = ()
        self.measurement_rows = ()
        store = Storage(path / "measurements.sqlite3")
        try:
            self.expected_settings = store.patch_settings(0, {"temperature_yellow_c": 25})
        finally:
            store.close()

    def start(self, binding, state_dir):
        assert self.client is None and state_dir == self.state_dir
        cfg = AppConfig(
            mode="mock",
            host=binding.host,
            state_dir=state_dir,
            admin_token=None,
            sample_interval_s=60,
        )
        self.active_app = create_app(
            cfg,
            clock_ms=lambda: self.clock_ms,
            monotonic_clock_ms=lambda: self.mono_ms,
            integrations_factory=NullIntegrations,
        )
        self.client = TestClient(self.active_app)
        self.client.__enter__()
        self.starts.append(binding)
        self.clock_ms += 60_000
        self.mono_ms += 60_000
        self.check()

    def check(self):
        client = self.client
        settings = client.get("/api/v1/settings").json()
        expected_revision, expected_values = self.expected_settings
        assert settings["revision"] == expected_revision
        assert settings["ventilation"] == expected_values
        assert settings["writes_enabled"] is False
        status = client.get("/api/v1/status").json()
        assert status["mode"] == "mock" and status["health"]["mqtt"]["status"] == "disabled"
        assert status["weather"]["status"] == "unconfigured"
        assert status["led"]["write_status"] == "simulated"
        history = client.get(
            "/api/v1/history",
            params={
                "metric": "temperature_c",
                "from_ms": 1_798_218_000_000,
                "to_ms": 1_798_218_000_000 + 20 * 60_000,
                "bucket_ms": 60_000,
            },
        ).json()
        # Read through a separate read-only connection; the genuine writer stays leased.
        uri = (self.state_dir / "measurements.sqlite3").as_uri() + "?mode=ro"
        with closing(sqlite3.connect(uri, uri=True)) as reader:
            samples = tuple(reader.execute("SELECT * FROM samples ORDER BY seq"))
            measurements = tuple(
                reader.execute(
                    "SELECT m.* FROM measurements m JOIN samples s USING(sample_id) "
                    "ORDER BY s.seq,m.ordinal"
                )
            )
        assert samples[: len(self.sample_rows)] == self.sample_rows
        assert measurements[: len(self.measurement_rows)] == self.measurement_rows
        assert len(samples) == 2 * len(self.starts)
        assert len(measurements) == 5 * len(self.starts)
        self.sample_rows, self.measurement_rows = samples, measurements
        for series in history["series"]:
            assert series["summary"]["count"] == len(self.starts)
            assert [point["count"] for point in series["points"]][: len(self.starts)] == [1] * len(
                self.starts
            )

    def verify_lease_guard(self):
        # Actual app lease independently rejects a simultaneous second collector.
        duplicate = create_app(
            AppConfig(state_dir=self.state_dir), integrations_factory=NullIntegrations
        )
        with pytest.raises(RuntimeError, match="already has an active collector"):
            with TestClient(duplicate):
                pytest.fail("Second collector must not start")

    def stop(self):
        assert self.client is not None
        self.client.__exit__(None, None, None)
        assert self.active_app.state.runtime is None
        self.client = None
        self.active_app = None
        self.stops += 1

    def apply(self, p, tick, *, reject_target=False):
        plan = p.claim(tick)
        if plan is None:
            return False
        if plan.source is not None:
            self.stop()
        # Fixture has observed old lifespan exit and the existing lease release.
        if not p.may_start(plan, tick) or reject_target:
            self.start(LOOPBACK, plan.state_dir)
            p.complete(plan, Outcome.LOOPBACK_RECOVERY)
        else:
            self.start(plan.target, plan.state_dir)
            p.complete(plan, Outcome.REPLACED)
        self.verify_lease_guard()
        return True


def test_home_offline_school_renew_guest_ambiguous_recovery_preserves_real_mock_state(tmp_path):
    state = tmp_path / "state"
    app = MockAppFixture(state)
    app.start(LOOPBACK, state)
    p = policy(tmp_path)
    try:
        p.observe(observation(1, 0, HOME_BINDING), 0)
        assert app.apply(p, 200) and p.authorized_lan(200) == HOME_BINDING
        assert app.starts == [LOOPBACK, HOME_BINDING]
        p.observe(observation(2, 201, HOME_BINDING), 201)
        assert not app.apply(p, 800)
        app.check()  # Duplicate demand must not append startup samples.

        p.observe(observation(3, 801), 801)
        assert p.authorized_lan(801) is None
        assert app.apply(p, 801)  # Offline fallback, immediate.
        assert app.starts[-1] == LOOPBACK
        assert not p.observe(observation(2, 201, HOME_BINDING), 802)
        assert not app.apply(p, 802)

        p.observe(observation(4, 803, SCHOOL_BINDING), 803)
        assert app.apply(p, 1003)
        p.observe(observation(5, 1004, Binding("172.22.1.8", SCHOOL)), 1004)
        p.observe(observation(6, 1005, RENEWED), 1005)
        p.observe(observation(7, 1100, RENEWED), 1100)
        assert p.authorized_lan(1204) is None and not app.apply(p, 1204)
        assert app.apply(p, 1205)
        assert app.starts[-2:] == [SCHOOL_BINDING, RENEWED]
        assert not app.apply(p, 2000)

        p.observe(NetworkSnapshot(8, (ActiveLink("guest", "wlan0", (RENEWED.host,)),), 2001), 2001)
        assert app.apply(p, 2001) and p.active == LOOPBACK
        p.observe(
            NetworkSnapshot(9, (link(HOME, HOME_BINDING.host), link(ETHERNET, "172.22.1.8")), 2002),
            2002,
        )
        assert not app.apply(p, 2202) and p.authorized_lan(2202) is None
        p.observe(observation(10, 2203, SCHOOL_BINDING), 2203)
        assert app.apply(p, 2403, reject_target=True)  # Synthetic known start failure.
        assert p.active == LOOPBACK and p.authorized_lan(2403) is None
        assert not app.apply(p, 2500)
        p.observe(observation(11, 2501, RENEWED), 2501)
        assert app.apply(p, 2701)
        app.check()
        assert app.starts == [
            LOOPBACK,
            HOME_BINDING,
            LOOPBACK,
            SCHOOL_BINDING,
            RENEWED,
            LOOPBACK,
            LOOPBACK,
            RENEWED,
        ]
        assert app.stops == len(app.starts) - 1
    finally:
        if app.client is not None:
            app.stop()
    # Read actual persisted samples and settings after the final graceful app shutdown.
    store = Storage(state / "measurements.sqlite3")
    try:
        assert store.get_settings() == app.expected_settings
        assert store.conn.execute("SELECT COUNT(*) FROM samples").fetchone()[0] == 2 * len(
            app.starts
        )
        assert store.conn.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
    finally:
        store.close()


def test_snapshot_silence_reproduces_ritsu_return_and_expires_at_exact_boundary(tmp_path):
    p = policy(tmp_path, active=HOME_BINDING)
    assert p.observe(observation(1, 0, HOME_BINDING), 0)
    assert p.authorized_lan(29_999) == HOME_BINDING
    p.tick(30_000)  # Independent watchdog, no new input.
    assert p.desired == LOOPBACK and p.authorized_lan(30_000) is None
    # Original independent return: even a very late claim must choose loopback.
    plan = p.claim(600_000)
    assert plan.source == HOME_BINDING and plan.target == LOOPBACK
    assert p.claim(600_000) is None
    p.complete(plan, Outcome.REPLACED)
    assert p.active == LOOPBACK and p.claim(700_000) is None


def test_duplicate_old_generation_does_not_refresh_silence_watchdog(tmp_path):
    p = policy(tmp_path, active=HOME_BINDING, snapshot_max_age_ms=1000)
    p.observe(observation(2, 0, HOME_BINDING), 0)
    assert not p.observe(observation(2, 0, HOME_BINDING), 900)
    assert not p.observe(observation(1, 0, HOME_BINDING), 950)
    assert p.authorized_lan(999) == HOME_BINDING
    assert p.authorized_lan(1000) is None
    assert not p.observe(observation(2, 0, HOME_BINDING), 1001)
    assert p.claim(1001).target == LOOPBACK


def test_fresh_same_target_heartbeat_extends_age_without_start_or_debounce_reset(tmp_path):
    p = policy(tmp_path, snapshot_max_age_ms=1000)
    p.observe(observation(1, 0, SCHOOL_BINDING), 0)
    p.observe(observation(2, 100, SCHOOL_BINDING), 100)
    assert p.claim(199) is None
    plan = p.claim(200)
    assert plan.target == SCHOOL_BINDING
    p.complete(plan, Outcome.REPLACED)
    assert p.authorized_lan(1099) == SCHOOL_BINDING
    assert p.claim(1099) is None
    assert p.authorized_lan(1100) is None
    assert p.claim(1100).target == LOOPBACK


def test_freshness_uses_acquisition_not_late_delivery_timestamp(tmp_path):
    p = policy(tmp_path, active=HOME_BINDING, snapshot_max_age_ms=1000)
    p.observe(observation(1, 0, HOME_BINDING), 0)
    assert p.observe(observation(2, 100, HOME_BINDING), 900)
    assert p.authorized_lan(1099) == HOME_BINDING
    assert p.authorized_lan(1100) is None
    # Higher generation but capture exactly one max-age ago must not reopen.
    assert not p.observe(observation(3, 100, HOME_BINDING), 1100)
    assert p.claim(1100).target == LOOPBACK


def test_delayed_newer_snapshot_cannot_start_after_settle_window(tmp_path):
    p = policy(tmp_path, snapshot_max_age_ms=1000)
    assert p.observe(observation(1, 0, HOME_BINDING), 900)
    assert p.claim(999) is None  # New target not yet settled.
    assert p.claim(1100) is None  # Now expired; already on loopback.
    assert p.authorized_lan(1100) is None


def test_newer_future_or_retrograde_capture_fails_closed_then_reacquires(tmp_path):
    p = policy(tmp_path, active=HOME_BINDING, snapshot_max_age_ms=1000)
    p.observe(observation(1, 100, HOME_BINDING), 100)
    assert not p.observe(observation(2, 201, HOME_BINDING), 200)
    assert p.authorized_lan(200) is None
    # A generation with inconsistent backwards acquisition is also rejected.
    assert not p.observe(observation(3, 99, HOME_BINDING), 201)
    plan = p.claim(201)
    assert plan.target == LOOPBACK
    p.complete(plan, Outcome.REPLACED)
    assert p.observe(observation(4, 202, SCHOOL_BINDING), 202)
    assert p.claim(401) is None
    plan = p.claim(402)
    assert plan.target == SCHOOL_BINDING
    p.complete(plan, Outcome.REPLACED)
    assert p.authorized_lan(402) == SCHOOL_BINDING


def test_watchdog_expires_while_approved_transition_is_in_flight(tmp_path):
    p = policy(tmp_path, active=HOME_BINDING, snapshot_max_age_ms=1000)
    p.observe(observation(1, 0, HOME_BINDING), 0)
    p.observe(observation(2, 1, SCHOOL_BINDING), 1)
    plan = p.claim(201)
    assert p.may_start(plan, 1000)
    assert not p.may_start(plan, 1001)
    assert p.authorized_lan(1001) is None and p.claim(1001) is None
    p.complete(plan, Outcome.LOOPBACK_RECOVERY)
    assert p.active == LOOPBACK and p.claim(1002) is None


def test_watchdog_expires_after_prestart_check_before_start_completion(tmp_path):
    p = policy(tmp_path, snapshot_max_age_ms=1000)
    p.observe(observation(1, 0, SCHOOL_BINDING), 0)
    plan = p.claim(200)
    assert p.may_start(plan, 999)
    p.tick(1000)  # Races after prestart; no current snapshot by completion.
    p.complete(plan, Outcome.REPLACED)
    assert p.active == SCHOOL_BINDING
    assert p.authorized_lan(1000) is None
    recovery = p.claim(1000)
    assert recovery.source == SCHOOL_BINDING and recovery.target == LOOPBACK


def test_bad_policy_clock_fails_closed_and_old_snapshot_cannot_restore(tmp_path):
    p = policy(tmp_path, active=HOME_BINDING)
    p.observe(observation(1, 100, HOME_BINDING), 100)
    with pytest.raises(ValueError, match="monotonic"):
        p.authorized_lan(99)
    assert p.desired == LOOPBACK and p.authorized_lan(100) is None
    assert not p.observe(observation(1, 100, HOME_BINDING), 101)
    assert p.claim(101).target == LOOPBACK


@pytest.mark.parametrize("max_age", [False, 0, 200, 60_001])
def test_max_age_is_bounded_and_larger_than_settle(tmp_path, max_age):
    with pytest.raises(ValueError, match="Snapshot max age"):
        policy(tmp_path, snapshot_max_age_ms=max_age)


def test_observer_silence_fallback_then_fresh_recovery_preserves_actual_mock_state(tmp_path):
    state = tmp_path / "state"
    app = MockAppFixture(state)
    app.start(LOOPBACK, state)
    p = policy(tmp_path, snapshot_max_age_ms=1000)
    try:
        p.observe(observation(1, 0, HOME_BINDING), 0)
        assert app.apply(p, 200) and p.authorized_lan(200) == HOME_BINDING
        p.observe(observation(2, 201, HOME_BINDING), 201)
        assert not app.apply(p, 1200)
        assert p.authorized_lan(1200) == HOME_BINDING
        assert p.authorized_lan(1201) is None
        assert app.apply(p, 1201) and p.active == LOOPBACK
        assert not p.observe(observation(2, 201, HOME_BINDING), 1202)
        assert not p.observe(observation(3, 201, HOME_BINDING), 1202)
        assert not app.apply(p, 1202)
        p.observe(observation(4, 1203, SCHOOL_BINDING), 1203)
        assert app.apply(p, 1403) and p.authorized_lan(1403) == SCHOOL_BINDING
        assert not app.apply(p, 1500)
        app.check()
        assert app.starts == [LOOPBACK, HOME_BINDING, LOOPBACK, SCHOOL_BINDING]
        assert app.stops == len(app.starts) - 1
    finally:
        if app.client is not None:
            app.stop()
    store = Storage(state / "measurements.sqlite3")
    try:
        assert store.get_settings() == app.expected_settings
        assert store.conn.execute("SELECT COUNT(*) FROM samples").fetchone()[0] == 8
        assert store.conn.execute("SELECT COUNT(*) FROM measurements").fetchone()[0] == 20
        assert store.conn.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
    finally:
        store.close()
