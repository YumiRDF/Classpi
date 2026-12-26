"""Lifecycle façade: separate optional workers, nonblocking collector ingress."""

from __future__ import annotations

import threading
import time
from collections.abc import Callable, Mapping
from dataclasses import replace
from pathlib import Path

from .mqtt import MQTTClientFactory, MQTTConfig, MQTTPublisher, PublisherClockView
from .weather import WeatherCache, WeatherConfig, WeatherFetch, clock_ms, monotonic_ms


class IntegrationRuntime:
    """One runtime per service lifespan; safe defaults create no network workers."""

    def __init__(
        self,
        mode: str = "mock",
        state_dir: Path | None = None,
        *,
        weather_config: WeatherConfig | None = None,
        mqtt_config: MQTTConfig | None = None,
        weather_fetch: WeatherFetch | None = None,
        mqtt_client_factory: MQTTClientFactory | None = None,
        clock: Callable[[], int] = clock_ms,
        monotonic: Callable[[], int] = monotonic_ms,
    ):
        self.weather = WeatherCache(
            weather_config,
            mode=mode,
            state_dir=state_dir,
            fetch=weather_fetch,
            clock=clock,
            monotonic=monotonic,
        )
        self.mqtt = MQTTPublisher(
            mqtt_config,
            mode=mode,
            client_factory=mqtt_client_factory,
            clock=clock,
            monotonic=monotonic,
        )
        self._stop = threading.Event()
        self._mqtt_wake = threading.Event()
        self._lifecycle_lock = threading.Lock()
        # Short admission gate, never held over clocks, transport, weather
        # providers or a thread join. Atomic publisher revocation is pure memory.
        self._admission_lock = threading.Lock()
        self._admission_closed = False
        self._closure_prior: PublisherClockView | None = None
        self._threads: list[threading.Thread] = []
        self._started = False
        self._stopped = False

    def get_weather_status(self, now_ms: int | None = None) -> dict:
        return self.weather.status(now_ms)

    def get_mqtt_status(self) -> dict:
        return self.mqtt.status()

    def local_clock_state(self) -> PublisherClockView:
        """Immutable local feedback: logical closure overrides admission.

        ``closed`` here means the runtime no longer admits samples/signals;
        actual publisher closure and stop() result separately report transport
        teardown. No clock, transport or provider operation is performed.
        """
        with self._admission_lock:
            view = self.mqtt.local_clock_state()
            return replace(view, closed=True) if self._admission_closed else view

    def closure_clock_state(self) -> PublisherClockView | None:
        """First actual atomic pre-revocation view, retained on repeated closure."""
        with self._admission_lock:
            return self._closure_prior

    def quiesce_local_clock(self) -> PublisherClockView:
        """Irreversibly close local admission, returning true prior publisher view."""
        with self._admission_lock:
            if not self._admission_closed:
                self._admission_closed = True
                # The publisher returns the actual view before revocation
                # under its own short state lock; never infer causal order
                # from separate getter and setter observations.
                try:
                    self._closure_prior = self.mqtt.revoke_local_clock_for_shutdown()
                finally:
                    # Even an unverified closure must shut the worker down;
                    # the collector will not certify a clean causal view.
                    self._stop.set()
                    self._mqtt_wake.set()
            if self._closure_prior is None:
                raise RuntimeError("publisher_closure_unverified")
            return self._closure_prior

    def set_local_clock_state(self, epoch: int, trusted: bool) -> bool:
        """Bounded signal; return admission receipt, NOT clock-trust proof."""
        with self._admission_lock:
            if self._admission_closed:
                return False
            self.mqtt.set_local_clock_state(epoch, trusted)
            return True

    def enqueue_sample(self, event: Mapping, *, expected_epoch: int | None = None) -> int:
        """Confirmed local acquisition with its retained epoch; no transport wait."""
        with self._admission_lock:
            if self._admission_closed:
                return 0
        # Mapping and clock reads must not hold the admission gate. An offer
        # already started when close wins is rejected by publisher generation /
        # terminal shutdown gate or its already-admitted unsent metrics discarded.
        count = self.mqtt.offer(event, expected_epoch=expected_epoch)
        with self._admission_lock:
            if self._admission_closed:
                return 0
            if count:
                self._mqtt_wake.set()
        return count

    def start(self) -> None:
        """Start only explicitly configured, injected integrations."""
        with self._lifecycle_lock:
            with self._admission_lock:
                if self._started or self._stopped or self._admission_closed:
                    return
                self._started = True
            if self.weather.active:
                self._threads.append(
                    threading.Thread(
                        target=self._weather_worker, name="classpi-weather", daemon=True
                    )
                )
            if self.mqtt.active:
                self._threads.append(
                    threading.Thread(target=self._mqtt_worker, name="classpi-mqtt", daemon=True)
                )
            for thread in self._threads:
                thread.start()

    def _weather_worker(self) -> None:
        while not self._stop.is_set():
            self.weather.refresh()
            self._stop.wait(1.0)

    def _mqtt_worker(self) -> None:
        try:
            while not self._stop.is_set():
                self.mqtt.step()
                self._mqtt_wake.wait(0.2)
                self._mqtt_wake.clear()
        finally:
            self.mqtt.close()

    def stop(self, timeout_s: float = 2.0) -> bool:
        """Signal shutdown and wait only within one bounded lifecycle timeout.

        False means an external operation/daemon thread has not exited yet; no
        unbounded join or network operation is performed on the caller thread.
        """
        with self._lifecycle_lock:
            self._stopped = True
            try:
                self.quiesce_local_clock()
            except Exception:
                # Admission is already closed and worker signalled; no causal
                # clock proof is invented. Continue bounded actual teardown.
                pass
            self.weather.close()
            self._mqtt_wake.set()
            threads = tuple(self._threads)
        deadline = time.monotonic() + max(timeout_s, 0)
        for thread in threads:
            if thread is not threading.current_thread():
                thread.join(max(0, deadline - time.monotonic()))
        if not any(t.name == "classpi-mqtt" for t in threads):
            # No worker was started, so no transport can be connected.
            self.mqtt.close()
        return not any(thread.is_alive() for thread in threads)


def make_integrations(
    mode: str = "mock",
    state_dir: Path | None = None,
    *,
    weather_config: WeatherConfig | None = None,
    mqtt_config: MQTTConfig | None = None,
    weather_fetch: WeatherFetch | None = None,
    mqtt_client_factory: MQTTClientFactory | None = None,
    clock: Callable[[], int] = clock_ms,
    monotonic: Callable[[], int] = monotonic_ms,
) -> IntegrationRuntime:
    return IntegrationRuntime(
        mode,
        state_dir,
        weather_config=weather_config,
        mqtt_config=mqtt_config,
        weather_fetch=weather_fetch,
        mqtt_client_factory=mqtt_client_factory,
        clock=clock,
        monotonic=monotonic,
    )
