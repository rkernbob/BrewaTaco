# BrewaTaco

BrewaTaco is a Python temperature-monitoring and mash-control application designed for a Raspberry Pi 4. It provides a PySide6 dashboard, live temperature plots, PID control, and heater safety interlocks.

> **Safety:** Keep the heater disconnected while installing and testing. Software interlocks do not replace correctly rated hardware thermal cutoffs, safe electrical wiring, or supervision.

## Features

- Reads configured DS18B20 one-wire probes and a thermistor through a CedarGrove NAU7802 ADC.
- Displays sensor readings, connection status, heater mode, and a live temperature plot.
- Supports automatic PID control and manual heater-off/full modes.
- Applies a sensor watchdog and RIMS over-temperature cutoff with hysteresis.
- Optionally limits the RIMS-to-mash temperature difference during automatic mash control.
- Offers simulation mode for exercising the application without sensor hardware.

## Requirements

- Raspberry Pi 4 running Raspberry Pi OS (or another supported Linux system) and Python 3.
- I²C enabled for the NAU7802, one-wire enabled for DS18B20 probes, and GPIO support for the heater.
- Git, if cloning this repository.

## Install and run

Run these commands from a terminal on the Pi. If you already have the project directory, start with `cd` into it; otherwise clone the repository:

```bash
git clone https://github.com/rkernbob/BrewaTaco.git
cd BrewaTaco
```

Create and activate a virtual environment (creation is needed only once):

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
```

Start with hardware enabled:

```bash
python run.py
```

To exercise the GUI without accessing physical sensors or the heater:

```bash
python run.py --simulate
```

Press **Ctrl+C** in the terminal to stop the application. The `.venv` directory is local to your checkout and should not be committed.

## NAU7802 wiring and configuration

Enable I²C in Raspberry Pi OS and verify the ADC appears at the configured address. The current configuration uses address `0x2A`, gain `1`, channel `1`, one active channel, and the CedarGrove library's default sample rate. The library is initialized with internal calibration; the application waits briefly for calibration to settle and times out rather than waiting forever for a conversion.

The thermistor conversion assumes this divider topology:

- `E+` connects through the 20 kΩ fixed resistor to `A+`.
- The thermistor connects from `A+` to `E-`.
- `A-` connects to the midpoint of two 10 kΩ resistors forming a half-excitation reference.

The NAU7802 reads the differential voltage `A+ - A-`. The software adds the half-excitation offset to recover the divider ratio, calculates thermistor resistance, then converts resistance to °C using the configured beta model. Check the actual wiring and resistor values before connecting the heater; the calculation depends on this topology and on the ADC's signed differential reading.

In `config.yaml`, `r_fixed_ohms`, `r0_ohms`, `t0_kelvin`, `beta`, and `full_scale` define the initial thermistor model. These are starting estimates, not guaranteed calibration values. The two-point calibration is disabled by default: enter measured resistance and temperature values for both points under `sensors.nau7802.two_point_calibration` to activate a fit. Do not populate those fields with guessed values. The configured ratio and temperature bounds reject out-of-range readings; sensor read timeouts and conversion errors produce missing readings and are exposed in controller status.

The thermistor and bridge must be validated experimentally against a trusted thermometer at multiple temperatures before using readings for heater control. Keep the heater disconnected during initial sensor tests and retain independent hardware over-temperature protection.

## Other hardware and safety configuration

Edit `config.yaml` to replace example one-wire IDs and verify the heater GPIO, sensor locations, control parameters, and safety thresholds against the actual installation. Confirm plausible readings with the heater disconnected. Simulation mode exercises application behavior but does not validate physical wiring, sensors, or safety devices.

Key intervals in `config.yaml`:

- `control.cycle_time_seconds`: duration of one heater duty cycle.
- `control.control_interval_s`: interval for PID recalculation and heater duty updates.
- `logging.sample_interval_s`: sensor polling and GUI refresh interval.

The optional `control.rims_delta_control` soft limit is disabled by default. To
try it, tune `near_target_delta_c`, `cold_mash_delta_c`,
`full_warmup_error_c`, and `hysteresis_c` for the installed sensors and flow,
then set `enabled: true`. It applies only when AUTO targets `Mash_tun`: the
allowed RIMS-to-mash delta interpolates linearly from the near-target value to
the cold-mash value as mash error grows. The GUI reports the active kettle
cutoff and when heating is paused by this limit. The independent
`safety.RIMS_MAX_C` cutoff remains active in every output mode; this feature
does not replace hardware thermal protection or supervised calibration.

## Project files

- `run.py` — application entry point (`--config` selects a configuration file; `--simulate` enables simulation).
- `config.yaml` — sensor IDs, NAU7802 bridge/calibration settings, control parameters, safety limits, and display thresholds.
- `gui.py` — dashboard and temperature plots.
- `controller.py` — sensor polling, PID control, and safety interlocks.
- `rims_control.py` — optional interpolated RIMS temperature cutoff.
- `sensors.py` — DS18B20 and NAU7802 sensor interfaces.
- `pid_controller.py` — PID implementation.
- `heater.py` — time-proportional heater output control.
- `requirements.txt` — Python package dependencies.
- `brewataco.service` — example systemd unit; edit its user, paths, and Python executable before use.

## Troubleshooting

- **A Python module is missing:** activate `.venv` and run `python -m pip install -r requirements.txt` again.
- **The NAU7802 is unavailable:** confirm I²C is enabled, check the device address and wiring, and inspect the controller's sensor error status for initialization or conversion details.
- **Sensor readings are missing:** check configured one-wire IDs, enabled interfaces, wiring, permissions, and sensor error messages. The controller watchdog forces heater output to zero when required readings are absent or stale.
- **GUI does not open:** run from the Pi's graphical desktop session and inspect terminal output for Qt or display errors.

## Development notes

Sensor polling and control run in background threads. Temperature history is bounded by `logging.history_length` in `config.yaml`.
