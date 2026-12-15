import time
import unittest

from heater import HeaterController


class HeaterMonitorTests(unittest.TestCase):
    def test_simulated_status_tracks_short_output_transitions(self):
        heater = HeaterController(gpio_pin=17, cycle_time=0.05, simulate=True)
        self.addCleanup(heater.stop)

        heater.set_duty(37.125)
        deadline = time.monotonic() + 1.0
        status = heater.monitor_status()
        while status["heater_transition_count"] < 4 and time.monotonic() < deadline:
            time.sleep(0.01)
            status = heater.monitor_status()

        self.assertEqual(status["heater_duty"], 37.125)
        self.assertTrue(status["heater_enabled"])
        self.assertTrue(status["heater_simulated"])
        self.assertGreaterEqual(status["heater_transition_count"], 4)
        self.assertIsNotNone(status["heater_last_transition_age_s"])
        self.assertIsInstance(status["heater_gpio_readback"], bool)

    def test_disabled_heater_reports_zero_output_state(self):
        heater = HeaterController(gpio_pin=17, cycle_time=0.05, simulate=True)
        self.addCleanup(heater.stop)

        heater.set_duty(60)
        heater.enable(False)
        deadline = time.monotonic() + 1.0
        status = heater.monitor_status()
        while status["heater_gpio_readback"] and time.monotonic() < deadline:
            time.sleep(0.01)
            status = heater.monitor_status()

        self.assertFalse(status["heater_enabled"])
        self.assertFalse(status["heater_gpio_readback"])


if __name__ == "__main__":
    unittest.main()
