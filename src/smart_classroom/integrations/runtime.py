"""Lifecycle façade: separate optional workers, nonblocking collector ingress."""

from __future__ import annotations

import threading
import time
from collections.abc import Callable, Mapping
from pathlib import Path

from .mqtt import MQTTClientFactory, MQTTConfig, MQTTPublisher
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
        self._threads: list[threading.Thread] = []
        self._started = False
        self._stopped = False

    def get_weather_status(self, now_ms: int | None = None) -> dict:
        return self.weather.status(now_ms)

    def get_mqtt_status(self) -> dict:
        return self.mqtt.status()

    def enqueue_sample(self, event: Mapping) -> int:
        """Call after successful local persistence; never waits on MQTT transport."""
        if self._stop.is_set():
            return 0
        count = self.mqtt.offer(event)
        if count:
            self._mqtt_wake.set()
        return count

    def start(self) -> None:
        """Start only explicitly configured, injected integrations."""
        with self._lifecycle_lock:
            if self._started or self._stopped:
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
            self._stop.set()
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
