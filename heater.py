import threading
import time

try:
    import RPi.GPIO as GPIO
    HAS_GPIO = True
except Exception:
    HAS_GPIO = False

class HeaterController:
    """
    Time-proportional SSR controller.
    set_duty(percent) controls fraction of cycle_time the SSR is ON.
    enable(False) forces duty to 0 without losing the stored duty (so you can re-enable).
    """
    def __init__(self, gpio_pin, cycle_time=2.0, simulate=False):
        self.gpio_pin = int(gpio_pin)
        self.cycle_time = float(cycle_time)
        self.simulate = simulate
        self._duty = 0.0
        self._enabled = True
        self._output_high = False
        self._transition_count = 0
        self._last_transition_time = None
        self._stop = False
        self._lock = threading.Lock()
        if not self.simulate and not HAS_GPIO:
            raise RuntimeError("RPi.GPIO is not available.")
        if not self.simulate:
            GPIO.setmode(GPIO.BCM)
            GPIO.setup(self.gpio_pin, GPIO.OUT)
            GPIO.output(self.gpio_pin, GPIO.LOW)
        self._thread = threading.Thread(target=self._run, daemon=True)
        self._thread.start()

    def set_duty(self, percent):
        with self._lock:
            self._duty = max(0.0, min(100.0, float(percent)))

    def enable(self, v=True):
        with self._lock:
            self._enabled = bool(v)

    def stop(self):
        self._stop = True
        self._thread.join(timeout=2.0)
        self._set_output(False)
        if not self.simulate:
            GPIO.cleanup(self.gpio_pin)

    def monitor_status(self):
        with self._lock:
            last_transition_age_s = (
                None
                if self._last_transition_time is None
                else time.monotonic() - self._last_transition_time
            )
            if self.simulate:
                gpio_readback = self._output_high
                gpio_readback_error = None
            else:
                try:
                    gpio_readback = bool(GPIO.input(self.gpio_pin))
                    gpio_readback_error = None
                except RuntimeError as error:
                    gpio_readback = None
                    gpio_readback_error = str(error)
            return {
                "heater_duty": self._duty,
                "heater_enabled": self._enabled,
                "heater_gpio_pin": self.gpio_pin,
                "heater_gpio_readback": gpio_readback,
                "heater_gpio_readback_error": gpio_readback_error,
                "heater_simulated": self.simulate,
                "heater_transition_count": self._transition_count,
                "heater_last_transition_age_s": last_transition_age_s,
            }

    def _set_output(self, high):
        high = bool(high)
        with self._lock:
            if high == self._output_high:
                return
            if not self.simulate:
                GPIO.output(self.gpio_pin, GPIO.HIGH if high else GPIO.LOW)
            self._output_high = high
            self._transition_count += 1
            self._last_transition_time = time.monotonic()

    def _run(self):
        while not self._stop:
            with self._lock:
                duty = self._duty if self._enabled else 0.0
            on_time = (duty / 100.0) * self.cycle_time
            off_time = self.cycle_time - on_time
            if on_time > 0:
                self._set_output(True)
                time.sleep(on_time)
            if off_time > 0:
                self._set_output(False)
                time.sleep(off_time)
