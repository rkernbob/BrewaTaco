import threading
import time
from collections import deque

import yaml
from PySide6.QtCore import QObject, Signal

from heater import HeaterController
from pid_controller import PID
from rims_control import AdaptiveRIMSCutoff
from sensors import NAU7802Sensor, OneWireSensor


class DataSignals(QObject):
    # Emitted with latest sensor values and controller status for the GUI.
    data_updated = Signal(dict)


class Controller:
    def __init__(self, config_path="config.yaml", simulate=False):
        with open(config_path) as config_file:
            self.cfg = yaml.safe_load(config_file)
        self.simulate = simulate

        self.sensors = {}
        for name, device_id in self.cfg["sensors"]["one_wire_ids"].items():
            self.sensors[name] = OneWireSensor(name, device_id=device_id, simulate=simulate)
        nau_cfg = self.cfg["sensors"]["nau7802"]
        self.sensors["Boil_kettle"] = NAU7802Sensor(
            "Boil_kettle",
            config=nau_cfg,
            simulate=simulate,
            simulation_min_c=nau_cfg.get("simulation_min_c", 20.0),
            simulation_max_c=nau_cfg.get("simulation_max_c", 105.0),
        )

        sample_interval = float(self.cfg["logging"]["sample_interval_s"])
        history_length = max(1, int(self.cfg["logging"]["history_length"]))
        self.data = {name: deque(maxlen=history_length) for name in self.sensors}
        self._data_lock = threading.Lock()
        self.signals = DataSignals()

        self.heater = HeaterController(
            self.cfg["heater"]["gpio_pin"],
            cycle_time=self.cfg["control"]["cycle_time_seconds"],
            simulate=simulate,
        )

        control_cfg = self.cfg["control"]
        pid_cfg = control_cfg["pid"]
        default_target = control_cfg["default_target"]
        self.pid = PID(
            pid_cfg["Kp"],
            pid_cfg["Ki"],
            pid_cfg["Kd"],
            setpoint=default_target if isinstance(default_target, (int, float)) else 65.0,
            output_limits=(0.0, 100.0),
            integrator_limit=pid_cfg.get("integrator_limit"),
        )
        # Do not silently select a different probe if the configured target is
        # missing. The operator must explicitly choose a detected sensor.
        self.target_sensor_name = (
            default_target
            if isinstance(default_target, str)
            and default_target in self.sensors
            and getattr(self.sensors[default_target], "available", True)
            else None
        )
        if not isinstance(default_target, str):
            self.pid.setpoint = float(default_target)

        safety_cfg = self.cfg["safety"]
        self.RIMS_MAX = float(safety_cfg["RIMS_MAX_C"])
        self.RIMS_HYST = float(safety_cfg["RIMS_HYSTERESIS_C"])
        self.sensor_timeout = float(safety_cfg.get("sensor_timeout_s", 10.0))
        rims_delta_cfg = control_cfg.get("rims_delta_control", {})
        self.rims_delta_cutoff = None
        if rims_delta_cfg.get("enabled", False):
            self.rims_delta_cutoff = AdaptiveRIMSCutoff(
                near_target_delta_c=rims_delta_cfg["near_target_delta_c"],
                cold_mash_delta_c=rims_delta_cfg["cold_mash_delta_c"],
                full_warmup_error_c=rims_delta_cfg["full_warmup_error_c"],
                hysteresis_c=rims_delta_cfg["hysteresis_c"],
            )
        self._rims_delta_status = {
            "rims_delta_control_active": False,
            "rims_delta_cutoff_c": None,
            "rims_delta_limited": False,
        }
        self._rims_delta_status_lock = threading.Lock()

        # Manual output selections are honored only while sensor and RIMS
        # interlocks are healthy. The normal mode remains PID/automatic.
        self._mode_lock = threading.Lock()
        self._output_mode = "auto"
        self._stop = False
        self._sample_interval = sample_interval
        self._control_interval = float(control_cfg.get("control_interval_s", 0.5))

        self._poll_thread = threading.Thread(target=self._poll_loop, daemon=True)
        self._ctrl_thread = threading.Thread(target=self._control_loop, daemon=True)
        self._poll_thread.start()
        self._ctrl_thread.start()

    @property
    def output_mode(self):
        with self._mode_lock:
            return self._output_mode

    @property
    def available_sensor_names(self):
        return [
            name for name, sensor in self.sensors.items()
            if getattr(sensor, "available", True)
        ]

    def set_output_mode(self, mode):
        if mode not in {"auto", "off", "full"}:
            raise ValueError("Output mode must be 'auto', 'off', or 'full'.")
        with self._mode_lock:
            self._output_mode = mode

    def set_target_sensor(self, sensor_name):
        if sensor_name not in self.sensors:
            raise ValueError(f"Unknown sensor: {sensor_name}")
        if not getattr(self.sensors[sensor_name], "available", True):
            raise ValueError(f"Sensor is unavailable: {sensor_name}")
        self.target_sensor_name = sensor_name

    def stop(self):
        self._stop = True
        self.heater.stop()

    def _poll_loop(self):
        while not self._stop:
            timestamp = time.time()
            with self._data_lock:
                for name, sensor in self.sensors.items():
                    try:
                        value = sensor.read()
                    except Exception as error:
                        value = None
                        if hasattr(sensor, "error"):
                            sensor.error = f"Sensor {name} read failed: {error}"
                    self.data[name].append((timestamp, value))
                latest = {
                    name: self.data[name][-1] if self.data[name] else (timestamp, None)
                    for name in self.data
                }
                sensor_errors = {
                    name: sensor.error
                    for name, sensor in self.sensors.items()
                    if getattr(sensor, "error", None)
                }
            heater_status = self.heater.monitor_status()
            with self._rims_delta_status_lock:
                rims_delta_status = dict(self._rims_delta_status)
            payload = {
                "timestamp": timestamp,
                "latest": latest,
                "sensor_errors": sensor_errors,
                "output_mode": self.output_mode,
                "pid_setpoint": self.pid.setpoint,
                "target_sensor": self.target_sensor_name,
                **rims_delta_status,
                **heater_status,
            }
            self.signals.data_updated.emit(payload)
            time.sleep(self._sample_interval)

    def _control_loop(self):
        rims_disabled = False
        while not self._stop:
            loop_started = time.time()
            with self._data_lock:
                latest = {
                    name: self.data[name][-1] if self.data[name] else (None, None)
                    for name in self.data
                }

            now = time.time()
            mode = self.output_mode
            adaptive_rims_active = (
                self.rims_delta_cutoff is not None
                and mode == "auto"
                and self.target_sensor_name == "Mash_tun"
            )
            # Unrelated display probes may be unavailable without stopping
            # heater control. RIMS remains a mandatory over-temperature
            # interlock; AUTO also requires its selected target probe.
            required_sensors = ["RIMS_Kettle"]
            if mode == "auto" and self.target_sensor_name:
                required_sensors.append(self.target_sensor_name)
            sensor_ok = bool(self.target_sensor_name or mode != "auto") and all(
                name in latest
                and latest[name][0] is not None
                and latest[name][1] is not None
                and now - latest[name][0] <= self.sensor_timeout
                for name in required_sensors
            )

            rims_entry = latest.get("RIMS_Kettle")
            rims_temp = rims_entry[1] if rims_entry and rims_entry[0] is not None else None
            adaptive_rims_limited = False
            adaptive_rims_cutoff = None
            if adaptive_rims_active and sensor_ok and rims_temp is not None:
                mash_entry = latest.get("Mash_tun")
                mash_temp = mash_entry[1] if mash_entry else None
                try:
                    setpoint = float(self.pid.setpoint)
                except (TypeError, ValueError):
                    setpoint = None
                if mash_temp is not None and setpoint is not None:
                    adaptive_rims_cutoff, adaptive_rims_limited = (
                        self.rims_delta_cutoff.update(
                            mash_temp,
                            rims_temp,
                            setpoint,
                            self.RIMS_MAX,
                        )
                    )
            elif self.rims_delta_cutoff is not None:
                self.rims_delta_cutoff.reset()

            with self._rims_delta_status_lock:
                self._rims_delta_status = {
                    "rims_delta_control_active": (
                        adaptive_rims_active and sensor_ok and adaptive_rims_cutoff is not None
                    ),
                    "rims_delta_cutoff_c": adaptive_rims_cutoff,
                    "rims_delta_limited": adaptive_rims_limited,
                }

            if rims_temp is not None:
                if rims_temp >= self.RIMS_MAX:
                    self.heater.enable(False)
                    self.pid.reset()
                    rims_disabled = True
                elif rims_disabled and rims_temp <= self.RIMS_MAX - self.RIMS_HYST:
                    self.heater.enable(True)
                    rims_disabled = False

            if not sensor_ok or rims_disabled:
                # Required-sensor watchdog and RIMS cutoff override manual output.
                self.heater.set_duty(0.0)
            elif mode == "off":
                self.heater.set_duty(0.0)
            elif mode == "full":
                self.heater.set_duty(100.0)
            elif adaptive_rims_limited:
                self.pid.reset()
                self.heater.set_duty(0.0)
            else:
                measurement = None
                if isinstance(self.target_sensor_name, str):
                    entry = latest.get(self.target_sensor_name)
                    measurement = entry[1] if entry else None
                try:
                    setpoint = float(self.pid.setpoint)
                except (TypeError, ValueError):
                    setpoint = None
                if measurement is not None and setpoint is not None:
                    self.heater.set_duty(self.pid.update(measurement))
                else:
                    self.heater.set_duty(0.0)

            elapsed = time.time() - loop_started
            time.sleep(max(0.0, self._control_interval - elapsed))

    def get_history(self, sensor_name, max_points=1000):
        with self._data_lock:
            history = list(self.data.get(sensor_name, []))
        if max_points and len(history) > max_points:
            return history[-max_points:]
        return history
