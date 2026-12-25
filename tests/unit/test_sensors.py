"""Mock sensor/LED contract tests; no Raspberry Pi or external service needed."""

import json
import unittest
from itertools import count

from smart_classroom.sensors import FixtureRead, MockLed, MockSensor, make_mock_sensors

SAMPLE_FIELDS = {"sensor_id", "captured_at_ms", "status", "measurements", "error_code"}
MEASUREMENT_FIELDS = {"metric", "value", "unit", "quality"}
LED_FIELDS = {"decision_id", "write_status", "last_write_at_ms", "error_code"}


def by_metric(sample):
    return {entry["metric"]: entry for entry in sample["measurements"]}


def clock_from(start=1798210000000, step=1):
    return count(start, step).__next__


class SensorTests(unittest.TestCase):
    def assert_shape(self, sample):
        self.assertEqual(set(sample), SAMPLE_FIELDS)
        self.assertIs(type(sample["captured_at_ms"]), int)
        for entry in sample["measurements"]:
            self.assertEqual(set(entry), MEASUREMENT_FIELDS)
            if entry["quality"] != "valid":
                self.assertIsNone(entry["value"])
        # Reject any accidental NaN/Infinity introduced by a bad mock reading.
        json.dumps(sample, allow_nan=False)

    def test_default_adapters_are_independent_ordered_and_raw(self):
        clock = clock_from()
        dht, bme = make_mock_sensors(clock_ms=clock)
        self.assertEqual([dht.sensor_id, bme.sensor_id], ["dht22", "bme280"])
        first, second = dht.read(), bme.read()
        for sample in (first, second):
            self.assert_shape(sample)
            self.assertEqual(sample["status"], "ok")
            self.assertIsNone(sample["error_code"])
        self.assertEqual(first["captured_at_ms"], 1798210000000)
        self.assertEqual(second["captured_at_ms"], 1798210000001)
        self.assertEqual(
            first["measurements"],
            [
                {"metric": "temperature_c", "value": 21.5, "unit": "°C", "quality": "valid"},
                {"metric": "humidity_pct", "value": 48.2, "unit": "%", "quality": "valid"},
            ],
        )
        self.assertEqual(
            second["measurements"],
            [
                {"metric": "temperature_c", "value": 21.7, "unit": "°C", "quality": "valid"},
                {"metric": "humidity_pct", "value": 47.9, "unit": "%", "quality": "valid"},
                {"metric": "pressure_hpa", "value": 1013.2, "unit": "hPa", "quality": "valid"},
            ],
        )

    def test_partial_bme_retains_null_row_and_no_substitution(self):
        bme = MockSensor(
            "bme280",
            [
                {"temperature_c": 21.7, "humidity_pct": 47.9, "pressure_hpa": 1013.2},
                FixtureRead(
                    {"temperature_c": 22.1, "pressure_hpa": 1009.4}, error_codes=("read_error",)
                ),
            ],
            clock_ms=clock_from(),
        )
        good, partial = bme.read(), bme.read()
        self.assert_shape(partial)
        self.assertEqual(partial["status"], "partial")
        self.assertEqual(partial["error_code"], "read_error")
        self.assertEqual(
            by_metric(partial)["humidity_pct"],
            {"metric": "humidity_pct", "value": None, "unit": "%", "quality": "unavailable"},
        )
        self.assertEqual(by_metric(partial)["temperature_c"]["value"], 22.1)
        self.assertEqual(by_metric(partial)["pressure_hpa"]["value"], 1009.4)
        self.assertGreater(partial["captured_at_ms"], good["captured_at_ms"])

    def test_bad_dht_frame_invalidates_every_metric_and_other_sensor_continues(self):
        dht, bme = make_mock_sensors(
            clock_ms=clock_from(),
            fixtures={
                "dht22": [
                    {"temperature_c": 20.0, "humidity_pct": 51.0},
                    FixtureRead(
                        {"temperature_c": 99, "humidity_pct": 49}, error_codes=("checksum_error",)
                    ),
                    {"temperature_c": 23.2, "humidity_pct": 48.3},
                ]
            },
        )
        first = dht.read()
        failed = dht.read()
        other = bme.read()
        recovered = dht.read()
        self.assert_shape(failed)
        self.assertEqual(failed["status"], "error")
        self.assertEqual(failed["error_code"], "checksum_error")
        self.assertTrue(
            all(m["quality"] == "invalid" and m["value"] is None for m in failed["measurements"])
        )
        self.assertEqual(other["status"], "ok")
        self.assertEqual(recovered["status"], "ok")
        self.assertEqual(by_metric(recovered)["temperature_c"]["value"], 23.2)
        self.assertTrue(
            first["captured_at_ms"]
            < failed["captured_at_ms"]
            < other["captured_at_ms"]
            < recovered["captured_at_ms"]
        )

    def test_each_sensor_has_its_own_script_index(self):
        dht, bme = make_mock_sensors(
            clock_ms=clock_from(),
            fixtures={
                "dht22": [
                    {"temperature_c": 20, "humidity_pct": 50},
                    {"temperature_c": 21, "humidity_pct": 51},
                ],
                "bme280": [
                    {"temperature_c": 22, "humidity_pct": 52, "pressure_hpa": 1010},
                    {"temperature_c": 23, "humidity_pct": 53, "pressure_hpa": 1011},
                ],
            },
        )
        self.assertEqual(by_metric(dht.read())["temperature_c"]["value"], 20)
        self.assertEqual(by_metric(dht.read())["temperature_c"]["value"], 21)
        self.assertEqual(by_metric(bme.read())["temperature_c"]["value"], 22)
        self.assertEqual(by_metric(dht.read())["temperature_c"]["value"], 21)
        self.assertEqual(by_metric(bme.read())["temperature_c"]["value"], 23)

    def test_invalid_candidates_are_null_invalid_not_clamped(self):
        for raw in (
            101,
            -1,
            True,
            False,
            "48",
            float("nan"),
            float("inf"),
            -float("inf"),
            10**1000,
            [],
        ):
            with self.subTest(candidate=type(raw).__name__):
                sample = MockSensor(
                    "dht22", [{"temperature_c": 20, "humidity_pct": raw}], clock_ms=clock_from()
                ).read()
                self.assert_shape(sample)
                self.assertEqual(sample["status"], "partial")
                self.assertEqual(sample["error_code"], "invalid_value")
                self.assertEqual(
                    by_metric(sample)["humidity_pct"],
                    {"metric": "humidity_pct", "value": None, "unit": "%", "quality": "invalid"},
                )

    def test_inclusive_numeric_bounds_preserved(self):
        cases = {
            "dht22": (
                {"temperature_c": -40, "humidity_pct": 0},
                {"temperature_c": 80, "humidity_pct": 100},
            ),
            "bme280": (
                {"temperature_c": -40, "humidity_pct": 0, "pressure_hpa": 300},
                {"temperature_c": 85, "humidity_pct": 100, "pressure_hpa": 1100},
            ),
        }
        for sensor, values_list in cases.items():
            for values in values_list:
                with self.subTest(sensor=sensor, values=values):
                    sample = MockSensor(sensor, [values], clock_ms=clock_from()).read()
                    self.assert_shape(sample)
                    self.assertEqual(sample["status"], "ok")
                    self.assertEqual(
                        {m["metric"]: m["value"] for m in sample["measurements"]}, values
                    )

    def test_invalid_bme_pressure_has_no_previous_value(self):
        bme = MockSensor(
            "bme280",
            [{"temperature_c": 25, "humidity_pct": 50, "pressure_hpa": 0}],
            clock_ms=clock_from(),
        )
        sample = bme.read()
        self.assertEqual(sample["status"], "partial")
        self.assertEqual(by_metric(sample)["pressure_hpa"]["quality"], "invalid")
        self.assertIsNone(by_metric(sample)["pressure_hpa"]["value"])

    def test_missing_devices_and_error_precedence(self):
        fixture = FixtureRead(
            {"temperature_c": 24, "humidity_pct": 30},
            error_codes=("timeout", "not_detected", "permission_denied"),
        )
        sample = MockSensor("dht22", [fixture], clock_ms=clock_from()).read()
        self.assert_shape(sample)
        self.assertEqual(sample["status"], "error")
        self.assertEqual(sample["error_code"], "permission_denied")
        self.assertTrue(
            all(
                m["quality"] == "unavailable" and m["value"] is None for m in sample["measurements"]
            )
        )

    def test_missing_values_have_read_error_and_all_expected_rows(self):
        sample = MockSensor("bme280", [{}], clock_ms=clock_from()).read()
        self.assert_shape(sample)
        self.assertEqual(sample["status"], "error")
        self.assertEqual(sample["error_code"], "read_error")
        self.assertEqual(
            [m["metric"] for m in sample["measurements"]],
            ["temperature_c", "humidity_pct", "pressure_hpa"],
        )
        self.assertTrue(all(m["quality"] == "unavailable" for m in sample["measurements"]))

    def test_compensation_dependency_fault_can_invalidate_all_affected_metrics(self):
        sample = MockSensor(
            "bme280",
            [
                FixtureRead(
                    {"temperature_c": 23, "humidity_pct": 50, "pressure_hpa": 1001},
                    invalid_metrics=("temperature_c", "humidity_pct", "pressure_hpa"),
                    error_codes=("invalid_value",),
                )
            ],
            clock_ms=clock_from(),
        ).read()
        self.assertEqual(sample["status"], "error")
        self.assertEqual(sample["error_code"], "invalid_value")
        self.assertTrue(all(m["quality"] == "invalid" for m in sample["measurements"]))

    def test_fault_end_of_script_repeats_fault_with_new_timestamp(self):
        sensor = MockSensor(
            "dht22", [FixtureRead(error_codes=("timeout",))], clock_ms=clock_from(step=60000)
        )
        one, two = sensor.read(), sensor.read()
        self.assertEqual(one["status"], two["status"])
        self.assertEqual(one["error_code"], "timeout")
        self.assertEqual(two["error_code"], "timeout")
        self.assertEqual(two["captured_at_ms"] - one["captured_at_ms"], 60000)
        self.assertEqual(one["measurements"], two["measurements"])

    def test_returned_mutation_never_corrupts_later_fixture(self):
        source = {"temperature_c": 22.3, "humidity_pct": 44.4}
        sensor = MockSensor("dht22", [source], clock_ms=clock_from())
        source["temperature_c"] = 999
        first = sensor.read()
        first["measurements"][0]["value"] = 123
        second = sensor.read()
        self.assertEqual(by_metric(second)["temperature_c"]["value"], 22.3)

    def test_bad_fixture_configuration_is_rejected(self):
        invalid_fixtures = [
            [],
            [{"not_a_metric": 1}],
            [FixtureRead(invalid_metrics=("pressure_hpa",))],
            [FixtureRead(error_codes=("arbitrary_exception_text",))],
            [FixtureRead({"temperature_c": 20, "humidity_pct": 50}, error_codes=("timeout",))],
        ]
        for fixtures in invalid_fixtures:
            with self.subTest(fixtures=fixtures):
                with self.assertRaises(ValueError):
                    MockSensor("dht22", fixtures)
        with self.assertRaises(ValueError):
            make_mock_sensors(fixtures={"unknown": [{}]})
        with self.assertRaises(ValueError):
            MockSensor("unknown", [{}])

    def test_invalid_clock_rejected_and_does_not_spend_fixture(self):
        times = iter([-1, 2**53, True, 1.5, 1798210000100, 1798210000101])
        sensor = MockSensor(
            "dht22",
            [{"temperature_c": 20, "humidity_pct": 50}, {"temperature_c": 21, "humidity_pct": 51}],
            clock_ms=times.__next__,
        )
        for _ in range(4):
            with self.assertRaises(ValueError):
                sensor.read()
        self.assertEqual(by_metric(sensor.read())["temperature_c"]["value"], 20)
        self.assertEqual(by_metric(sensor.read())["temperature_c"]["value"], 21)


class MockLedTests(unittest.TestCase):
    def test_all_three_colors_and_same_decision_id_simulation_only(self):
        led = MockLed(clock_ms=clock_from())
        for i, level in enumerate(("green", "yellow", "red")):
            command = {
                "decision_id": f"decision-{i}",
                "desired_level": level,
                "reasons": [{"code": "fixture"}],
            }
            result = led.write(command)
            self.assertEqual(set(result), LED_FIELDS)
            self.assertEqual(
                result,
                {
                    "decision_id": command["decision_id"],
                    "write_status": "simulated",
                    "last_write_at_ms": 1798210000000 + i,
                    "error_code": None,
                },
            )
        history = led.history
        self.assertEqual([h["desired_level"] for h in history], ["green", "yellow", "red"])
        self.assertTrue(all(h["mode"] == "mock" for h in history))
        self.assertTrue(all(h["led"]["write_status"] == "simulated" for h in history))

    def test_led_mock_failure_has_timestamp_no_actual_light_claim(self):
        led = MockLed(clock_ms=clock_from(), fail_decision_ids=("fail",))
        good = led.write({"decision_id": "good", "desired_level": "green"})
        error = led.write({"decision_id": "fail", "desired_level": "red"})
        self.assertEqual(good["write_status"], "simulated")
        self.assertEqual(
            error,
            {
                "decision_id": "fail",
                "write_status": "error",
                "last_write_at_ms": 1798210000001,
                "error_code": "mock_write_error",
            },
        )
        self.assertNotEqual(error["last_write_at_ms"], good["last_write_at_ms"])
        self.assertEqual(len(led.history), 2)

    def test_disabled_led_does_not_attempt_write_or_read_clock(self):
        def forbidden_clock():
            raise AssertionError("no attempt means no write completion timestamp")

        led = MockLed(clock_ms=forbidden_clock, enabled=False)
        result = led.write({"decision_id": "unconfigured", "desired_level": "yellow"})
        self.assertEqual(
            result,
            {
                "decision_id": "unconfigured",
                "write_status": "not_attempted",
                "last_write_at_ms": None,
                "error_code": "output_disabled",
            },
        )

    def test_invalid_decisions_rejected_without_recording_attempt(self):
        led = MockLed(clock_ms=clock_from())
        for command in (
            None,
            {},
            {"decision_id": "", "desired_level": "green"},
            {"decision_id": "x", "desired_level": "off"},
            {"decision_id": "x", "desired_level": "unknown"},
        ):
            with self.subTest(command=command):
                with self.assertRaises(ValueError):
                    led.write(command)
        self.assertEqual(led.history, [])

    def test_mock_history_is_bounded(self):
        led = MockLed(clock_ms=clock_from(), history_limit=2)
        for i in range(3):
            led.write({"decision_id": str(i), "desired_level": "yellow"})
        self.assertEqual([entry["led"]["decision_id"] for entry in led.history], ["1", "2"])
        with self.assertRaises(ValueError):
            MockLed(history_limit=0)
        with self.assertRaises(ValueError):
            MockLed(fail_decision_ids="not-a-sequence-of-ids")

    def test_mock_history_is_not_mutated_by_caller(self):
        led = MockLed(clock_ms=clock_from())
        result = led.write({"decision_id": "x", "desired_level": "red"})
        result["write_status"] = "ok"
        history = led.history
        history[0]["led"]["write_status"] = "ok"
        self.assertEqual(led.history[0]["led"]["write_status"], "simulated")


if __name__ == "__main__":
    unittest.main()
