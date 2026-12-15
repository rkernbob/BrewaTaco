import math
import random
import time

# DS18B20 via kernel w1
try:
    from w1thermsensor import W1ThermSensor, Sensor as W1SensorType
    from w1thermsensor.errors import NoSensorFoundError
    HAS_W1 = True
except Exception:
    HAS_W1 = False
    NoSensorFoundError = None

# NAU7802 via CedarGrove library
try:
    import board
    from cedargrove_nau7802 import NAU7802
    HAS_NAU7802 = True
except Exception:
    HAS_NAU7802 = False


class OneWireSensor:
    def __init__(self, name, device_id=None, simulate=False):
        self.name = name
        self.device_id = device_id
        self.simulate = simulate
        self.value_c = None
        self.error = None
        self._sensor = None
        if not self.simulate and not HAS_W1:
            raise RuntimeError("w1thermsensor not found. Install w1thermsensor and enable w1 on the Pi.")
        if not self.simulate:
            try:
                if device_id:
                    self._sensor = W1ThermSensor(sensor_type=W1SensorType.DS18B20, sensor_id=device_id)
                else:
                    self._sensor = W1ThermSensor()
            except NoSensorFoundError as error:
                # Keep the application running; read() will report no value and
                # the GUI will display this probe as unavailable.
                self.error = str(error)

    def read(self):
        if self.simulate:
            self.value_c = 20.0 + 15.0 * random.random()
            return self.value_c
        if self._sensor is None:
            self.value_c = None
            return None
        try:
            self.value_c = self._sensor.get_temperature()
            self.error = None
        except Exception as error:
            self.value_c = None
            self.error = f"Failed to read one-wire sensor {self.name}: {error}"
        return self.value_c


class NAU7802Sensor:
    """Read a thermistor in the lower leg of a Wheatstone-style divider."""

    def __init__(
        self,
        name,
        config,
        simulate=False,
        simulation_min_c=20.0,
        simulation_max_c=105.0,
    ):
        self.name = name
        self.config = config
        self.simulate = simulate
        self.value_c = None
        self.error = None
        self.available = True
        self._nau = None
        self._simulation_started = time.monotonic()

        self.r_fixed = float(config["r_fixed_ohms"])
        self.r0 = float(config["r0_ohms"])
        self.t0 = float(config["t0_kelvin"])
        self.beta = float(config["beta"])
        self.full_scale = float(config.get("full_scale", 8388608.0))
        self.read_timeout_s = float(config.get("read_timeout_s", 2.0))
        self.min_ratio = float(config.get("min_voltage_ratio", 0.01))
        self.max_ratio = float(config.get("max_voltage_ratio", 0.99))
        self.min_temperature_c = float(config.get("min_temperature_c", -20.0))
        self.max_temperature_c = float(config.get("max_temperature_c", 150.0))
        self.simulation_min_c = float(simulation_min_c)
        self.simulation_max_c = float(simulation_max_c)
        self.raw_adc = None

        if self.r_fixed <= 0 or self.r0 <= 0 or self.t0 <= 0 or self.beta <= 0:
            raise ValueError("NAU7802 thermistor constants must be positive.")
        if self.full_scale <= 0 or self.read_timeout_s <= 0:
            raise ValueError("NAU7802 full_scale and read_timeout_s must be positive.")
        if not 0.0 < self.min_ratio < self.max_ratio < 1.0:
            raise ValueError("NAU7802 voltage ratio limits must satisfy 0 < min < max < 1.")
        if self.min_temperature_c >= self.max_temperature_c:
            raise ValueError("NAU7802 temperature limits must be increasing.")

        self._two_point = self._load_two_point_calibration(config.get("two_point_calibration", {}))

        if not self.simulate:
            if not HAS_NAU7802:
                raise RuntimeError(
                    "CedarGrove NAU7802 support is unavailable. Install cedargrove-nau7802 "
                    "and adafruit-blinka, and enable I2C."
                )
            try:
                self._nau = NAU7802(
                    board.I2C(),
                    address=int(config.get("i2c_address", 0x2A)),
                    active_channels=int(config.get("active_channels", 1)),
                )
                self._nau.enable(True)
                self._nau.gain = int(config.get("gain", 1))
                self._nau.channel = int(config.get("channel", 1))
                self._nau.calibrate(str(config.get("calibration", "INTERNAL")))
                # Allow the internal calibration to settle before the first read.
                time.sleep(float(config.get("calibration_settle_s", 0.5)))
            except Exception as error:
                self.available = False
                raise RuntimeError(f"Could not initialize NAU7802 sensor {name}: {error}") from error

    @staticmethod
    def _load_two_point_calibration(config):
        """Return reciprocal-temperature/log-resistance fit or None for beta fallback."""
        first = config.get("point_1", {}) or {}
        second = config.get("point_2", {}) or {}
        first_r, first_c = first.get("resistance_ohms"), first.get("temperature_c")
        second_r, second_c = second.get("resistance_ohms"), second.get("temperature_c")
        values = (first_r, first_c, second_r, second_c)
        if all(value is None for value in values):
            return None
        if any(value is None for value in values):
            raise ValueError(
                "NAU7802 two-point calibration requires resistance and temperature "
                "for both points; leave all four values null to use the beta model."
            )
        r1, r2 = float(first_r), float(second_r)
        t1_c, t2_c = float(first_c), float(second_c)
        if r1 <= 0 or r2 <= 0 or t1_c <= -273.15 or t2_c <= -273.15:
            raise ValueError("NAU7802 calibration resistances and absolute temperatures must be positive.")
        if math.isclose(r1, r2) or math.isclose(t1_c, t2_c):
            raise ValueError("NAU7802 calibration points must have distinct resistance and temperature values.")
        x1, x2 = math.log(r1), math.log(r2)
        y1, y2 = 1.0 / (t1_c + 273.15), 1.0 / (t2_c + 273.15)
        slope = (y2 - y1) / (x2 - x1)
        intercept = y1 - slope * x1
        return intercept, slope

    def _temperature_from_resistance(self, resistance_ohms):
        if self._two_point is None:
            inverse_kelvin = (math.log(resistance_ohms / self.r0) / self.beta) + (1.0 / self.t0)
        else:
            intercept, slope = self._two_point
            inverse_kelvin = intercept + slope * math.log(resistance_ohms)
        if inverse_kelvin <= 0 or not math.isfinite(inverse_kelvin):
            raise ValueError("Thermistor conversion produced an invalid absolute temperature.")
        return (1.0 / inverse_kelvin) - 273.15

    def _read_resistance(self):
        deadline = time.monotonic() + self.read_timeout_s
        while not self._nau.available():
            if time.monotonic() >= deadline:
                raise TimeoutError(f"Timed out waiting {self.read_timeout_s:g}s for an NAU7802 sample.")
            time.sleep(min(0.01, max(0.0, deadline - time.monotonic())))

        raw = float(self._nau.read())
        self.raw_adc = raw
        if not math.isfinite(raw):
            raise ValueError("NAU7802 returned a non-finite ADC reading.")
        # CedarGrove driver v2.1.4 returns twice the signed 24-bit ADC count.
        signed_count = raw / 2.0
        if signed_count < -self.full_scale or signed_count >= self.full_scale:
            raise ValueError(
                f"NAU7802 ADC reading {signed_count:g} is outside the signed 24-bit range."
            )

        # Convert the ADC count to volts, then restore the half-excitation
        # reference at A- to calculate the divider ratio.
        adc_reference_v = float(self.config["adc_reference_voltage_v"])
        excitation_v = float(self.config["excitation_voltage_v"])
        gain = float(self.config.get("gain", 1))
        if adc_reference_v <= 0 or excitation_v <= 0 or gain <= 0:
            raise ValueError("NAU7802 reference voltage, excitation voltage, and gain must be positive.")

        differential_v = (
            signed_count / self.full_scale * adc_reference_v / (2.0 * gain)
        )
        voltage_ratio = 0.5 + differential_v / excitation_v
        if not self.min_ratio < voltage_ratio < self.max_ratio:
            raise ValueError(
                f"NAU7802 divider ratio {voltage_ratio:.5f} is outside the configured "
                f"range ({self.min_ratio:g}, {self.max_ratio:g}); check wiring and calibration."
            )
        resistance = self.r_fixed * voltage_ratio / (1.0 - voltage_ratio)
        if not math.isfinite(resistance) or resistance <= 0:
            raise ValueError("NAU7802 conversion produced an invalid thermistor resistance.")
        return resistance

    def read(self):
        if self.simulate:
            # Simulate a kettle warming from room temperature toward a realistic
            # boil, rather than generating readings only in the mash range.
            elapsed = time.monotonic() - self._simulation_started
            span = max(0.0, self.simulation_max_c - self.simulation_min_c)
            progress = 1.0 - math.exp(-elapsed / 240.0)
            self.value_c = min(
                self.simulation_max_c,
                self.simulation_min_c + span * progress + random.uniform(-0.15, 0.15),
            )
            self.error = None
            return self.value_c

        try:
            resistance = self._read_resistance()
            temperature = self._temperature_from_resistance(resistance)
            if not self.min_temperature_c <= temperature <= self.max_temperature_c:
                raise ValueError(
                    f"Calculated temperature {temperature:.2f} °C is outside the configured "
                    f"range [{self.min_temperature_c:g}, {self.max_temperature_c:g}] °C."
                )
            self.value_c = temperature
            self.error = None
        except Exception as error:
            self.value_c = None
            self.error = f"NAU7802 sensor {self.name}: {error}"
        return self.value_c
