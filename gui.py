import sys

import pyqtgraph as pg
from PySide6 import QtCore, QtGui, QtWidgets


APP_STYLE = """
QWidget {
    background: #0d141a;
    color: #f0f5f8;
    font-family: sans-serif;
    font-size: 16px;
}

/* Ensure labels inside tinted state cards don't inherit the dark #0d141a background */
QFrame#card QLabel, QFrame#panel QLabel {
    background: transparent;
}

QLabel#muted {
    color: #a3b5bf;
    font-weight: 600;
}

QLabel#eyebrow {
    color: #b4c4ce;
    font-size: 13px;
    font-weight: 700;
    letter-spacing: 0.4px;
}

QLabel#temperature {
    font-size: 36px;
    font-weight: 800;
}

QLabel#monitorValue {
    font-size: 19px;
    font-weight: 800;
}

QLabel#pageTitle {
    font-size: 24px;
    font-weight: 800;
}

/* Base panel & default card */
QFrame#panel, QFrame#card {
    background: #17232c;
    border: 2px solid #2d414e;
    border-radius: 12px;
}

/* --- Dynamic State Cards (High-Contrast for Translucent Door Viewing) --- */
QFrame#card[state="cool"] {
    background: #122c40;
    border: 2px solid #4db5f5;
}
QFrame#card[state="cool"] QLabel#temperature {
    color: #7ccbfa;
}
QFrame#card[state="cool"] QLabel#muted {
    color: #bce4fc;
}

QFrame#card[state="normal"] {
    background: #11332c;
    border: 2px solid #2ec492;
}
QFrame#card[state="normal"] QLabel#temperature {
    color: #6ee7b7;
}
QFrame#card[state="normal"] QLabel#muted {
    color: #bbf7d0;
}

QFrame#card[state="warning"] {
    background: #3d2c10;
    border: 3px solid #f59e0b;
}
QFrame#card[state="warning"] QLabel#temperature {
    color: #fcd34d;
}
QFrame#card[state="warning"] QLabel#muted {
    color: #fef08a;
}

QFrame#card[state="critical"] {
    background: #45161a;
    border: 3px solid #ef4444;
}
QFrame#card[state="critical"] QLabel#temperature {
    color: #fca5a5;
}
QFrame#card[state="critical"] QLabel#muted {
    color: #fecaca;
}

QFrame#card[state="unknown"] {
    background: #1d272e;
    border: 2px dashed #5a6d78;
}
QFrame#card[state="unknown"] QLabel#temperature {
    color: #8fa1ab;
}

/* --- Buttons & Inputs --- */
QPushButton {
    background: #263a47;
    border: 2px solid #3c5664;
    border-radius: 9px;
    min-height: 48px;
    padding: 0 16px;
    font-weight: 700;
}
QPushButton:hover { background: #334d5d; }
QPushButton:checked { border: 3px solid #ffffff; }

QPushButton#primary { background: #0f766e; border-color: #2dd4bf; }
QPushButton#primary:hover { background: #149187; }

QPushButton#danger { background: #991b1b; border-color: #f87171; }
QPushButton#danger:hover { background: #b91c1c; }

QPushButton#warning { background: #92400e; border-color: #fbbf24; }
QPushButton#warning:hover { background: #b45309; }

QComboBox, QDoubleSpinBox {
    background: #0b1217;
    border: 2px solid #3c5664;
    border-radius: 8px;
    min-height: 48px;
    padding: 0 10px;
    font-size: 20px;
    font-weight: 700;
}
QComboBox QAbstractItemView {
    background: #17232c;
    selection-background-color: #0f766e;
}
QDoubleSpinBox::up-button, QDoubleSpinBox::down-button { width: 32px; }

QProgressBar {
    background: #0b1217;
    border: 1px solid #2d414e;
    border-radius: 7px;
    min-height: 16px;
    text-align: center;
    font-weight: 700;
}
QProgressBar::chunk {
    background: #24b49e;
    border-radius: 6px;
}
QRadioButton { spacing: 8px; }
"""


class SensorCard(QtWidgets.QFrame):
    def __init__(self, name, thresholds, display_name=None, compact=False):
        super().__init__()
        self.thresholds = thresholds
        self.setObjectName("card")
        self.setProperty("state", "unknown")
        self.setMinimumHeight(68 if compact else 78)
        self.setMaximumHeight(78 if compact else 92)
        self.setSizePolicy(QtWidgets.QSizePolicy.Policy.Expanding, QtWidgets.QSizePolicy.Policy.Fixed)

        layout = QtWidgets.QHBoxLayout(self) if compact else QtWidgets.QVBoxLayout(self)
        layout.setContentsMargins(12, 7, 12, 7)
        layout.setSpacing(8 if compact else 2)
        self.name_label = QtWidgets.QLabel(display_name or name.replace("_", " "))
        self.name_label.setObjectName("eyebrow")
        self.value_label = QtWidgets.QLabel("--.- °C")
        self.value_label.setObjectName("temperature")
        self.state_label = QtWidgets.QLabel("Waiting")
        self.state_label.setObjectName("muted")
        if compact:
            layout.addWidget(self.name_label, 2)
            layout.addWidget(self.value_label, 1)
            layout.addWidget(self.state_label, 1)
        else:
            layout.addWidget(self.name_label)
            layout.addWidget(self.value_label)
            layout.addWidget(self.state_label)

    def _severity(self, value):
        warning = self.thresholds.get("warning_c")
        critical = self.thresholds.get("critical_c")
        cool_below = self.thresholds.get("cool_below_c")
        if critical is not None and value >= float(critical):
            return "critical", "Critical temperature"
        if warning is not None and value >= float(warning):
            return "warning", "Temperature elevated"
        if cool_below is not None and value < float(cool_below):
            return "cool", "Cool"
        return "normal", "In range"

    def set_reading(self, reading):
        if reading is None:
            severity, state = "unknown", "Sensor unavailable"
            self.value_label.setText("--.- °C")
        else:
            severity, state = self._severity(float(reading))
            self.value_label.setText(f"{reading:.1f} °C")

        # APP_STYLE defines the card background, border, and label colors for
        # each state. Refresh the stylesheet after changing the selector property.
        self.setProperty("state", severity)
        style = self.style()
        style.unpolish(self)
        style.polish(self)
        self.update()
        self.state_label.setText(state)


class DetailsWindow(QtWidgets.QMainWindow):
    """Expanded sensor plots, useful on a connected HDMI monitor."""

    def __init__(self, controller, return_to_dashboard):
        super().__init__()
        self.controller = controller
        self.return_to_dashboard = return_to_dashboard
        self.setWindowTitle("BrewaTaco — Temp Plots")
        self.resize(1000, 700)
        self.setMinimumSize(720, 520)

        container = QtWidgets.QWidget()
        layout = QtWidgets.QVBoxLayout(container)
        layout.setContentsMargins(18, 14, 18, 14)
        header = QtWidgets.QHBoxLayout()
        heading = QtWidgets.QLabel("Temp Plots")
        heading.setObjectName("pageTitle")
        header.addWidget(heading)
        header.addStretch(1)
        dashboard_button = QtWidgets.QPushButton("Dashboard")
        dashboard_button.clicked.connect(self.return_to_dashboard)
        header.addWidget(dashboard_button)
        layout.addLayout(header)

        self.plot_widget = pg.GraphicsLayoutWidget()
        layout.addWidget(self.plot_widget, 1)
        self.curves = {}
        for row, name in enumerate(controller.sensors):
            plot = self.plot_widget.addPlot(row=row, col=0, title=name.replace("_", " "))
            plot.showGrid(x=True, y=True, alpha=0.25)
            plot.setLabel("left", "Temperature", units="°C")
            plot.setLabel("bottom", "Elapsed time", units="s")
            plot.setMinimumHeight(150)
            self.curves[name] = plot.plot(pen=pg.mkPen("#42d6bd", width=2))

        self.setCentralWidget(container)
        self.refresh_timer = QtCore.QTimer(self)
        self.refresh_timer.setInterval(2000)
        self.refresh_timer.timeout.connect(self.refresh)
        self.refresh_timer.start()

    def refresh(self):
        for name, curve in self.curves.items():
            history = self.controller.get_history(name, max_points=1200)
            if not history:
                continue
            origin = history[0][0]
            x_values = [timestamp - origin for timestamp, _ in history]
            y_values = [float("nan") if value is None else value for _, value in history]
            curve.setData(x_values, y_values)

    def closeEvent(self, event):
        event.ignore()
        self.hide()


class MainWindow(QtWidgets.QMainWindow):
    def __init__(self, controller):
        super().__init__()
        self.controller = controller
        self.setWindowTitle("Kern Brewing")
        self.setMinimumSize(900, 600)
        self.setStyleSheet(APP_STYLE)
        pg.setConfigOptions(antialias=False, background="#101820", foreground="#dce7eb")
        self.sensor_names = list(controller.sensors)
        self.cards = {}
        thresholds = controller.cfg.get("display", {}).get("temperature_thresholds_c", {})

        root = QtWidgets.QWidget()
        root_layout = QtWidgets.QVBoxLayout(root)
        root_layout.setContentsMargins(14, 10, 14, 10)
        root_layout.setSpacing(7)
        self.setCentralWidget(root)

        header = QtWidgets.QHBoxLayout()
        title = QtWidgets.QLabel("BrewaTaco")
        title.setObjectName("pageTitle")
        self.connection_label = QtWidgets.QLabel("●  Starting sensors")
        self.connection_label.setObjectName("muted")
        header.addWidget(title)
        header.addSpacing(12)
        header.addWidget(self.connection_label)
        header.addStretch(1)
        self.details_button = QtWidgets.QPushButton("Temp Plots  ·  Ctrl+D")
        header.addWidget(self.details_button)
        root_layout.addLayout(header)

        # Arrange brewing probes in explicit pairs, with a shorter enclosure row.
        sensor_grid = QtWidgets.QGridLayout()
        sensor_grid.setHorizontalSpacing(9)
        sensor_grid.setVerticalSpacing(6)
        ordered_rows = [
            ("Mash_tun", "Mash_out"),
            ("RIMS_Kettle", "Boil_kettle"),
            ("Controller_Enclosure",),
        ]
        listed = {name for row in ordered_rows for name in row}
        ordered_rows.extend(
            tuple(self.sensor_names[index:index + 2])
            for index in range(0, len([name for name in self.sensor_names if name not in listed]), 2)
        )
        extras = [name for name in self.sensor_names if name not in listed]
        for row_index, row_names in enumerate(ordered_rows):
            # Skip the placeholder row if no additional sensors exist.
            if not row_names or not any(name in self.sensor_names for name in row_names):
                continue
            for column, name in enumerate(row_names):
                if name not in self.sensor_names:
                    continue
                compact = name == "Controller_Enclosure"
                title_text = "Control Enclosure" if compact else name.replace("_", " ")
                card = SensorCard(name, thresholds.get(name, {}), title_text, compact=compact)
                self.cards[name] = card
                sensor_grid.addWidget(card, row_index, column)
        # Give the lone enclosure card the same row width as one standard card.
        sensor_grid.setColumnStretch(0, 1)
        sensor_grid.setColumnStretch(1, 1)
        root_layout.addLayout(sensor_grid)

        plot_panel = QtWidgets.QFrame()
        plot_panel.setObjectName("panel")
        plot_panel.setMinimumHeight(260)
        plot_panel.setMaximumHeight(420)
        plot_layout = QtWidgets.QVBoxLayout(plot_panel)
        plot_layout.setContentsMargins(12, 7, 12, 7)
        plot_layout.setSpacing(6)

        plot_header = QtWidgets.QHBoxLayout()
        plot_title = QtWidgets.QLabel("Live temperature")
        plot_title.setObjectName("pageTitle")
        plot_header.addWidget(plot_title)
        plot_header.addStretch(1)

        # Chart selector is separate from control logic.
        self.plot_sensor_group = QtWidgets.QButtonGroup(self)
        self.plot_sensor_group.setExclusive(True)
        self.plot_buttons = {}
        self.plot_sensor_name = "Mash_tun" if "Mash_tun" in self.sensor_names else self.sensor_names[0]

        selector_row = QtWidgets.QHBoxLayout()
        selector_row.setSpacing(8)
        for name in self.sensor_names:
            button = QtWidgets.QRadioButton(name.replace("_", " "))
            button.setChecked(name == self.plot_sensor_name)
            self.plot_buttons[name] = button
            self.plot_sensor_group.addButton(button)
            selector_row.addWidget(button)

        plot_header.addLayout(selector_row)
        plot_layout.addLayout(plot_header)

        self.plot = pg.PlotWidget()
        self.plot.showGrid(x=True, y=True, alpha=0.25)
        self.plot.setLabel("left", "Temperature", units="°C")
        self.plot.setLabel("bottom", "Elapsed time", units="s")
        self.plot.setMinimumHeight(220)
        self.temperature_curve = self.plot.plot(pen=pg.mkPen("#42d6bd", width=3))
        self.setpoint_line = pg.InfiniteLine(
            angle=0,
            movable=False,
            pen=pg.mkPen("#f1b85b", width=2, style=QtCore.Qt.PenStyle.DashLine),
        )
        self.plot.addItem(self.setpoint_line)
        plot_layout.addWidget(self.plot, 1)
        root_layout.addWidget(plot_panel, 1)

        controls = QtWidgets.QFrame()
        controls.setObjectName("panel")
        controls_layout = QtWidgets.QHBoxLayout(controls)
        controls_layout.setContentsMargins(12, 8, 12, 8)
        controls_layout.setSpacing(10)

        target_group = QtWidgets.QVBoxLayout()
        target_label = QtWidgets.QLabel("Target temperature")
        target_label.setObjectName("eyebrow")
        self.target_spin = QtWidgets.QDoubleSpinBox()
        self.target_spin.setRange(0, 150)
        self.target_spin.setDecimals(1)
        self.target_spin.setSingleStep(0.5)
        self.target_spin.setSuffix(" °C")
        self.target_spin.setKeyboardTracking(False)
        try:
            self.target_spin.setValue(float(controller.pid.setpoint))
        except (TypeError, ValueError):
            self.target_spin.setValue(65.0)
        target_group.addWidget(target_label)
        target_group.addWidget(self.target_spin)
        controls_layout.addLayout(target_group, 2)

        mode_group = QtWidgets.QVBoxLayout()
        mode_label = QtWidgets.QLabel("Heater quick controls")
        mode_label.setObjectName("eyebrow")

        self.auto_button = QtWidgets.QPushButton("AUTO")
        self.off_button = QtWidgets.QPushButton("HEATER\nOFF")
        self.full_button = QtWidgets.QPushButton("HEATER\n100%")
        self.mode_buttons = {"auto": self.auto_button, "off": self.off_button, "full": self.full_button}

        buttons = QtWidgets.QVBoxLayout()
        for mode, button in self.mode_buttons.items():
            button.setCheckable(True)
            button.setMinimumHeight(66)
            button.setMinimumWidth(112)
            button.clicked.connect(lambda checked=False, selected=mode: self.set_output_mode(selected))
            buttons.addWidget(button)

        mode_group.addWidget(mode_label)
        mode_group.addLayout(buttons)
        controls_layout.addLayout(mode_group, 4)

        control_temp_group = QtWidgets.QVBoxLayout()
        control_temp_label = QtWidgets.QLabel("Control temperature")
        control_temp_label.setObjectName("eyebrow")
        self.control_sensor_combo = QtWidgets.QComboBox()
        self.control_sensor_combo.addItems(self.sensor_names)
        configured_sensor = str(controller.target_sensor_name)
        if configured_sensor in self.sensor_names:
            self.control_sensor_combo.setCurrentText(configured_sensor)
        else:
            self.control_sensor_combo.setCurrentIndex(0)
        self.control_sensor_combo.setMinimumWidth(180)
        control_temp_group.addWidget(control_temp_label)
        control_temp_group.addWidget(self.control_sensor_combo)
        controls_layout.addLayout(control_temp_group, 2)

        output_group = QtWidgets.QVBoxLayout()
        output_label = QtWidgets.QLabel("Heater output")
        output_label.setObjectName("eyebrow")
        self.duty_label = QtWidgets.QLabel("0%")
        self.duty_label.setObjectName("temperature")
        self.duty_bar = QtWidgets.QProgressBar()
        self.duty_bar.setRange(0, 100)
        self.duty_bar.setTextVisible(False)
        output_group.addWidget(output_label)
        output_group.addWidget(self.duty_label)
        output_group.addWidget(self.duty_bar)
        controls_layout.addLayout(output_group, 1)
        root_layout.addWidget(controls)

        heater_monitor = QtWidgets.QFrame()
        heater_monitor.setObjectName("panel")
        monitor_layout = QtWidgets.QGridLayout(heater_monitor)
        monitor_layout.setContentsMargins(12, 8, 12, 8)
        monitor_layout.setHorizontalSpacing(18)
        monitor_layout.setVerticalSpacing(6)
        monitor_title = QtWidgets.QLabel("Heater monitor")
        monitor_title.setObjectName("eyebrow")
        monitor_layout.addWidget(monitor_title, 0, 0, 1, 3)

        self.heater_monitor_labels = {}
        monitor_fields = (
            ("Duty command", "duty"),
            ("Mode", "mode"),
            ("Output enabled", "enabled"),
            (f"GPIO {controller.heater.gpio_pin} readback", "readback"),
            ("Transitions", "transitions"),
            ("Since last transition", "transition_age"),
        )
        for index, (title, key) in enumerate(monitor_fields):
            cell = QtWidgets.QVBoxLayout()
            label = QtWidgets.QLabel(title)
            label.setObjectName("muted")
            value = QtWidgets.QLabel("—")
            value.setObjectName("monitorValue")
            cell.addWidget(label)
            cell.addWidget(value)
            self.heater_monitor_labels[key] = value
            monitor_layout.addLayout(cell, 1 + index // 3, index % 3)
        root_layout.addWidget(heater_monitor)

        self.safety_label = QtWidgets.QLabel("Safety status: waiting for sensor data")
        self.safety_label.setObjectName("muted")
        self.safety_label.setWordWrap(True)
        root_layout.addWidget(self.safety_label)

        self.details_window = DetailsWindow(controller, self.return_to_dashboard)
        self.details_button.clicked.connect(self.show_details)

        # Plot selector is independent from control logic.
        self.plot_sensor_group.buttonClicked.connect(self.on_plot_sensor_changed)
        self.control_sensor_combo.currentTextChanged.connect(self.on_control_sensor_changed)
        self.target_spin.valueChanged.connect(self.on_target_changed)
        controller.signals.data_updated.connect(self.on_data_updated)

        self.gui_timer = QtCore.QTimer(self)
        self.gui_timer.setInterval(1000)
        self.gui_timer.timeout.connect(self.refresh_plot)
        self.gui_timer.start()

        self.details_shortcut = QtGui.QShortcut(QtGui.QKeySequence("Ctrl+D"), self)
        self.details_shortcut.activated.connect(self.show_details)
        self.auto_shortcut = QtGui.QShortcut(QtGui.QKeySequence("Ctrl+1"), self)
        self.auto_shortcut.activated.connect(lambda: self.set_output_mode("auto"))
        self.off_shortcut = QtGui.QShortcut(QtGui.QKeySequence("Ctrl+2"), self)
        self.off_shortcut.activated.connect(lambda: self.set_output_mode("off"))
        self.full_shortcut = QtGui.QShortcut(QtGui.QKeySequence("Ctrl+3"), self)
        self.full_shortcut.activated.connect(lambda: self.set_output_mode("full"))
        self._sync_mode_buttons(controller.output_mode)
        self._update_setpoint_line()

    def on_target_changed(self, value):
        self.controller.pid.setpoint = float(value)
        self._update_setpoint_line()

    def on_control_sensor_changed(self, name):
        if not name:
            return
        self.controller.target_sensor_name = name
        self._update_setpoint_line()

    def set_output_mode(self, mode):
        self.controller.set_output_mode(mode)
        self._sync_mode_buttons(mode)

    def _sync_mode_buttons(self, mode):
        for name, button in self.mode_buttons.items():
            button.blockSignals(True)
            button.setChecked(name == mode)
            button.setObjectName({"auto": "primary", "off": "danger", "full": "warning"}[name])
            button.style().unpolish(button)
            button.style().polish(button)
            button.blockSignals(False)

    def _update_setpoint_line(self):
        try:
            self.setpoint_line.setValue(float(self.controller.pid.setpoint))
        except (TypeError, ValueError):
            pass

    def on_plot_sensor_changed(self, button):
        self.plot_sensor_name = next(
            sensor
            for sensor, radio in self.plot_buttons.items()
            if radio is button
        )
        self.refresh_plot()

    def on_data_updated(self, payload):
        latest = payload.get("latest", {})
        readings_ok = True
        for name, card in self.cards.items():
            entry = latest.get(name)
            value = entry[1] if entry else None
            card.set_reading(value)
            readings_ok = readings_ok and value is not None

        duty = max(0, min(100, int(float(payload.get("heater_duty", 0.0) or 0.0))))
        self.duty_label.setText(f"{duty}%")
        self.duty_bar.setValue(duty)
        mode = payload.get("output_mode", "auto")
        self._sync_mode_buttons(mode)
        commanded_duty = float(payload.get("heater_duty", 0.0) or 0.0)
        self.heater_monitor_labels["duty"].setText(f"{commanded_duty:.4f}%")
        self.heater_monitor_labels["mode"].setText(str(mode).upper())
        self.heater_monitor_labels["enabled"].setText(
            "Enabled" if payload.get("heater_enabled") else "Disabled"
        )
        readback = payload.get("heater_gpio_readback")
        readback_error = payload.get("heater_gpio_readback_error")
        if readback_error:
            readback_text = "Unavailable"
        elif readback is None:
            readback_text = "Unavailable"
        elif payload.get("heater_simulated"):
            readback_text = f"Simulated {'HIGH' if readback else 'LOW'}"
        else:
            readback_text = "HIGH" if readback else "LOW"
        self.heater_monitor_labels["readback"].setText(readback_text)
        self.heater_monitor_labels["readback"].setToolTip(readback_error or "")
        self.heater_monitor_labels["transitions"].setText(
            str(payload.get("heater_transition_count", 0))
        )
        transition_age = payload.get("heater_last_transition_age_s")
        self.heater_monitor_labels["transition_age"].setText(
            "Never" if transition_age is None else f"{float(transition_age):.1f} s ago"
        )

        rims_entry = latest.get("RIMS_Kettle")
        rims_value = rims_entry[1] if rims_entry else None
        if not readings_ok:
            text, color = "Safety: sensor reading missing — heater output forced to 0%.", "#ff827b"
        elif rims_value is not None and float(rims_value) >= self.controller.RIMS_MAX:
            text = f"SAFETY CUTOFF: RIMS at {float(rims_value):.1f} °C; heater disabled until it cools below the reset threshold."
            color = "#ff827b"
        elif payload.get("rims_delta_limited"):
            cutoff = payload.get("rims_delta_cutoff_c")
            text = f"Adaptive RIMS limit: heating paused at {float(cutoff):.1f} °C until the kettle cools."
            color = "#f1bd61"
        elif payload.get("rims_delta_control_active"):
            cutoff = payload.get("rims_delta_cutoff_c")
            text = f"Adaptive RIMS limit: {float(cutoff):.1f} °C · PID automatic control"
            color = "#74d5ad"
        elif mode == "full":
            text = "Manual 100% output selected. Sensor watchdog and RIMS over-temperature cutoff remain active."
            color = "#f1bd61"
        elif mode == "off":
            text, color = "Heater output is off. Select AUTO to return to PID temperature control.", "#aab8bf"
        else:
            text, color = "Safety interlocks active · PID automatic control", "#74d5ad"
        self.safety_label.setText(text)
        self.safety_label.setStyleSheet(f"color: {color};")
        self.connection_label.setText("●  Sensors connected" if readings_ok else "●  Sensor fault / waiting")
        self.connection_label.setStyleSheet(f"color: {'#74d5ad' if readings_ok else '#ff827b'};")

    def refresh_plot(self, *_):
        name = self.plot_sensor_name
        if not name:
            return
        history = self.controller.get_history(name, max_points=600)
        if history:
            origin = history[0][0]
            x_values = [timestamp - origin for timestamp, _ in history]
            y_values = [float("nan") if value is None else value for _, value in history]
            self.temperature_curve.setData(x_values, y_values)
        self._update_setpoint_line()

    def show_details(self):
        app = QtWidgets.QApplication.instance()
        current_screen = self.screen()
        secondary = next((screen for screen in app.screens() if screen != current_screen), None)
        if secondary is not None:
            self.details_window.setGeometry(secondary.availableGeometry())
        self.details_window.showMaximized()
        self.details_window.raise_()
        self.details_window.activateWindow()
        self.details_window.refresh()

    def return_to_dashboard(self):
        self.details_window.hide()
        self.showNormal()
        self.raise_()
        self.activateWindow()

    def showEvent(self, event):
        super().showEvent(event)
        if len(QtWidgets.QApplication.screens()) > 1:
            QtCore.QTimer.singleShot(0, self.show_details)

    def closeEvent(self, event):
        self.details_window.hide()
        super().closeEvent(event)


def run_gui(controller):
    app = QtWidgets.QApplication.instance() or QtWidgets.QApplication(sys.argv)
    app.setApplicationName("BrewaTaco")
    app.setStyle("Fusion")
    app.setStyleSheet(APP_STYLE)
    window = MainWindow(controller)
    primary = app.primaryScreen()
    if primary is not None:
        window.setGeometry(primary.availableGeometry())
    window.showMaximized()
    sys.exit(app.exec())
