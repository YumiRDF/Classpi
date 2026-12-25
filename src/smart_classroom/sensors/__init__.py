"""Mock-first classroom sensor and LED adapters.

No GPIO, bus access, network access or hardware-specific imports occur here.
"""

from .mock import FixtureRead, MockLed, MockSensor, make_mock_sensors

__all__ = ["FixtureRead", "MockLed", "MockSensor", "make_mock_sensors"]
