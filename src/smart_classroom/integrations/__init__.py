"""Optional server-side integrations; importing and default startup are offline."""

from .mqtt import (
    MQTTClient,
    MQTTClientError,
    MQTTConfig,
    MQTTPublisher,
    RawMetric,
    make_paho_client,
    map_sample,
    mqtt_status,
)
from .runtime import IntegrationRuntime, make_integrations
from .weather import (
    WeatherCache,
    WeatherConfig,
    WeatherFetchError,
    WeatherSnapshot,
    build_open_meteo_url,
    fetch_open_meteo,
    parse_open_meteo,
    weather_status,
)

__all__ = [
    "IntegrationRuntime",
    "MQTTClient",
    "MQTTClientError",
    "MQTTConfig",
    "MQTTPublisher",
    "RawMetric",
    "WeatherCache",
    "WeatherConfig",
    "WeatherFetchError",
    "WeatherSnapshot",
    "build_open_meteo_url",
    "fetch_open_meteo",
    "make_integrations",
    "make_paho_client",
    "map_sample",
    "mqtt_status",
    "parse_open_meteo",
    "weather_status",
]
