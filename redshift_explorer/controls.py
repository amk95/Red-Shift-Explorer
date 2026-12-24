"""Mode switch, presets, sliders with number boxes, and the two toggles."""

from __future__ import annotations

import re
from typing import Callable

from PySide6.QtCore import QSignalBlocker, Qt, Signal
from PySide6.QtGui import QFont, QValidator
from PySide6.QtWidgets import (
    QButtonGroup, QDoubleSpinBox, QGridLayout, QHBoxLayout, QLabel, QPushButton,
    QSlider, QVBoxLayout, QWidget,
)

from . import theme, wording
from .color import WIEN_NM_K, light_band
from .physics import C_KM_S, MAX_BETA, Mode
from .scales import fraction_to_speed, log_fraction, log_value, speed_to_fraction
from .state import H0_RANGE, OMEGA_M_RANGE, PRESETS, TEMPERATURE_RANGE, State

_NUMBER = re.compile(r"^\s*([+-]?(?:\d+\.?\d*|\.\d+))([^\d.]*)$")


class NumberBox(QDoubleSpinBox):
    """A number box that understands units, so "0.1c" and "-300" both work."""

    def __init__(self, units: dict[str, float], decimals: int, sign: bool = False):
        super().__init__()
        self._units = units
        self._unit = next(iter(units))
        self._shown_decimals = decimals
        self._sign = sign
        self.setDecimals(8)  # keep full precision; only the display is rounded
        self.setKeyboardTracking(False)
        self.setAlignment(Qt.AlignmentFlag.AlignRight)
        self.setButtonSymbols(QDoubleSpinBox.ButtonSymbols.NoButtons)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setFixedWidth(136)
        self.setFont(theme.font(13))

    def set_unit(self, units: dict[str, float]) -> None:
        self._units, self._unit = units, next(iter(units))

    def _parse(self, text: str) -> float | None:
        match = _NUMBER.match(text.replace(",", "").replace(wording.MINUS, "-"))
        if not match:
            return None
        unit = match.group(2).strip().lower()
        for name, factor in self._units.items():
            if unit == name.lower():
                return float(match.group(1)) * factor
        return float(match.group(1)) if not unit else None

    def textFromValue(self, value: float) -> str:
        number = wording.number(value, self._shown_decimals, self._sign)
        return f"{number} {self._unit}".strip()

    def valueFromText(self, text: str) -> float:
        # Leaving the box without typing must not replace the exact value with
        # its rounded display.
        if text == self.textFromValue(self.value()):
            return self.value()
        value = self._parse(text)
        return self.value() if value is None else value

    def validate(self, text: str, position: int):
        ok = self._parse(text) is not None
        state = QValidator.State.Acceptable if ok else QValidator.State.Intermediate
        return state, text, position

    def fixup(self, text: str) -> str:
        return self.textFromValue(self.value())

    def wheelEvent(self, event) -> None:
        event.ignore() if not self.hasFocus() else super().wheelEvent(event)


class CalmSlider(QSlider):
    """A slider that jumps to a click and lets the panel scroll past it."""

    STEPS = 4000

    def __init__(self, detent: bool = False):
        super().__init__(Qt.Orientation.Horizontal)
        self.setRange(-self.STEPS if detent else 0, self.STEPS)
        self.setPageStep(self.STEPS // 20)
        self.setSingleStep(self.STEPS // 200)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)

    def wheelEvent(self, event) -> None:
        event.ignore() if not self.hasFocus() else super().wheelEvent(event)


class SliderRow(QWidget):
    """Label and number box above a slider. Emits `edited` for user changes only."""

    edited = Signal(float)

    def __init__(self, title: str, box: NumberBox, to_fraction: Callable[[float], float],
                 from_fraction: Callable[[float], float], signed: bool = False,
                 ends: tuple[str, str] | None = None, tip: str = ""):
        super().__init__()
        self.box = box
        self._to_fraction, self._from_fraction = to_fraction, from_fraction
        self._signed = signed
        self.slider = CalmSlider(detent=signed)
        label = QLabel(title)
        label.setFont(theme.font(13))
        plain = re.sub(r"<[^>]+>", "", title)
        self.slider.setAccessibleName(plain)
        box.setAccessibleName(plain)
        if tip:
            for widget in (label, box, self.slider):
                widget.setToolTip(tip)

        top = QHBoxLayout()
        top.setContentsMargins(0, 0, 0, 0)
        top.addWidget(label, 1)
        top.addWidget(box)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(1)
        layout.addLayout(top)
        layout.addWidget(self.slider)
        if ends:
            row = QHBoxLayout()
            row.setContentsMargins(0, 0, 0, 0)
            for text, side in zip(ends, (Qt.AlignmentFlag.AlignLeft, Qt.AlignmentFlag.AlignRight)):
                end = QLabel(text)
                end.setFont(theme.font(11))
                end.setProperty("muted", True)
                end.setAlignment(side)
                row.addWidget(end)
            layout.addLayout(row)

        box.valueChanged.connect(self.edited)
        self.slider.valueChanged.connect(self._slider_moved)

    def _slider_moved(self, position: int) -> None:
        if self._signed and abs(position) <= CalmSlider.STEPS * 0.015:
            position = 0  # a small catch at zero, or it could never be hit exactly
        self.edited.emit(self._from_fraction(position / CalmSlider.STEPS))

    def set_range(self, low: float, high: float) -> None:
        with QSignalBlocker(self.box):
            self.box.setRange(low, high)

    def show_value(self, value: float) -> None:
        with QSignalBlocker(self.box), QSignalBlocker(self.slider):
            self.box.setValue(value)
            if not self.slider.isSliderDown():
                self.slider.setValue(round(self._to_fraction(value) * CalmSlider.STEPS))


def _linear(low: float, high: float):
    return (lambda v: (v - low) / (high - low)), (lambda f: low + f * (high - low))


class Controls(QWidget):
    def __init__(self, state: State, parent: QWidget | None = None):
        super().__init__(parent)
        self.state = state
        self.setObjectName("scrolled")
        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 14, 16, 14)
        layout.setSpacing(10)

        self.mode_buttons: dict[Mode, QPushButton] = {}
        group = QButtonGroup(self)
        switch = QHBoxLayout()
        switch.setSpacing(0)
        for mode, text, tip in (
            (Mode.STAR, "Star", "Inside the Milky Way: Doppler shift only"),
            (Mode.GALAXY, "Galaxy", "Across the universe: Doppler shift plus expansion of space"),
        ):
            button = QPushButton(text)
            button.setCheckable(True)
            button.setProperty("segment", True)
            button.setFont(theme.font(14, QFont.Weight.DemiBold))
            button.setToolTip(tip)
            button.clicked.connect(lambda _=False, m=mode: state.set_mode(m))
            group.addButton(button)
            switch.addWidget(button)
            self.mode_buttons[mode] = button
        layout.addLayout(switch)

        self.preset_buttons: dict[str, QPushButton] = {}
        presets = QGridLayout()
        presets.setSpacing(6)
        counts = {Mode.STAR: 0, Mode.GALAXY: 0}
        for preset in PRESETS:
            button = QPushButton(preset.label)
            button.setFont(theme.font(12))
            button.setToolTip(preset.hint)
            button.clicked.connect(lambda _=False, p=preset: state.apply_preset(p))
            presets.addWidget(button, counts[preset.mode], 0 if preset.mode is Mode.STAR else 1)
            counts[preset.mode] += 1
            self.preset_buttons[preset.key] = button
        layout.addLayout(presets)

        self.distance = SliderRow(
            "Distance", NumberBox({"ly": 1.0}, 2),
            lambda v: log_fraction(v, *state.distance_range),
            lambda f: log_value(f, *state.distance_range),
            tip="Logarithmic: equal slider steps multiply the distance.")
        self.distance.edited.connect(state.set_distance)

        speed_units = {"km/s": 1.0, "c": C_KM_S}
        top_speed = MAX_BETA * C_KM_S

        def speed_row(title: str, ends: tuple[str, str], setter, tip: str) -> SliderRow:
            row = SliderRow(title, NumberBox(speed_units, 1, sign=True),
                            lambda v: speed_to_fraction(v / C_KM_S),
                            lambda f: fraction_to_speed(f) * C_KM_S,
                            signed=True, ends=ends, tip=tip)
            row.set_range(-top_speed, top_speed)
            row.box.setSingleStep(100.0)
            row.edited.connect(lambda km_s: setter(km_s / C_KM_S))
            return row

        self.radial = speed_row(
            "Radial v<sub>r</sub>", ("toward you", "away from you"), state.set_beta_r,
            "Speed along the line of sight. Type km/s, or a fraction of light speed such as 0.1c.")
        self.sideways = speed_row(
            "Transverse v<sub>t</sub>", ("clockwise", "counterclockwise"), state.set_beta_t,
            "Speed across the line of sight. The sign only says which way round;\n"
            "it does not change the redshift. Type km/s, or a fraction such as 0.5c.")

        self.temperature = SliderRow(
            "Temperature", NumberBox({"K": 1.0}, 0),
            lambda v: log_fraction(v, *TEMPERATURE_RANGE),
            lambda f: log_value(f, *TEMPERATURE_RANGE),
            tip="Surface temperature of the object. Its colour is a blackbody at T / (1 + z).")
        self.temperature.set_range(*TEMPERATURE_RANGE)
        self.temperature.box.setSingleStep(100.0)
        self.temperature.edited.connect(state.set_temperature)
        self.seen_as = QLabel()
        self.seen_as.setFont(theme.font(11))
        self.seen_as.setProperty("muted", True)

        self.h0 = SliderRow("Hubble constant H<sub>0</sub>",
                            NumberBox({"km/s/Mpc": 1.0}, 1), *_linear(*H0_RANGE),
                            tip="How fast space expands today: km/s of extra speed for every Mpc of distance.")
        self.h0.set_range(*H0_RANGE)
        self.h0.box.setSingleStep(0.1)
        self.h0.edited.connect(lambda v: state.set_cosmology(h0=v))
        self.omega_m = SliderRow("Matter density \u03a9<sub>m</sub>",
                                 NumberBox({"": 1.0}, 3), *_linear(*OMEGA_M_RANGE),
                                 tip="Share of the universe's energy that is matter. The rest is "
                                     "dark energy.")
        self.omega_m.set_range(*OMEGA_M_RANGE)
        self.omega_m.box.setSingleStep(0.005)
        self.omega_m.edited.connect(lambda v: state.set_cosmology(omega_m=v))
        self.omega_l = QLabel()
        self.omega_l.setFont(theme.font(11))
        self.omega_l.setProperty("muted", True)

        self.exaggerate = QPushButton()
        self.exaggerate.setCheckable(True)
        self.exaggerate.setProperty("exaggerate", True)
        self.exaggerate.setFont(theme.font(12))
        self.exaggerate.setToolTip("Boosts the colours and waves so small shifts can be seen.\n"
                                   "The numbers and the spectrum never change.")
        self.exaggerate.toggled.connect(state.set_exaggerate)
        self.reset = QPushButton("Reset")
        self.reset.setFont(theme.font(12))
        self.reset.setToolTip("Back to this mode's starting point, with default settings")
        self.reset.clicked.connect(lambda: state.reset())

        actions = QHBoxLayout()
        actions.setSpacing(6)
        actions.addWidget(self.exaggerate, 1)
        actions.addWidget(self.reset, 1)
        layout.addLayout(actions)
        layout.addSpacing(4)
        for widget in (self.distance, self.radial, self.sideways, self.temperature):
            layout.addWidget(widget)
        layout.addWidget(self.seen_as)
        self.cosmology_rows = (self.h0, self.omega_m, self.omega_l)
        for widget in self.cosmology_rows:
            layout.addWidget(widget)
        layout.addStretch(1)

    def refresh(self) -> None:
        state = self.state
        self.mode_buttons[state.mode].setChecked(True)
        galaxy = state.mode is Mode.GALAXY
        self.distance.box.set_unit({"Mpc": 1.0, "Gpc": 1000.0} if galaxy
                                   else {"ly": 1.0, "kly": 1000.0})
        self.distance.set_range(*state.distance_range)
        self.distance.show_value(state.distance)
        self.radial.show_value(state.beta_r * C_KM_S)
        self.sideways.show_value(state.beta_t * C_KM_S)
        self.temperature.show_value(state.temperature)
        self.h0.show_value(state.cosmology.h0)
        self.omega_m.show_value(state.cosmology.omega_m)
        self.omega_l.setText(f"Dark energy \u03a9<sub>\u039b</sub> = 1 \u2212 \u03a9<sub>m</sub>"
                             f" = {state.cosmology.omega_l:.3f}")
        for widget in self.cosmology_rows:
            widget.setVisible(galaxy)
        seen = state.observed_temperature
        if seen > 0:
            peak = WIEN_NM_K / seen
            where = f"{peak:,.0f} nm" if peak < 9_999.5 else wording.wavelength(peak)
            self.seen_as.setText(f"Seen as {seen:,.0f} K, brightest at {where} ({light_band(peak)})")
        else:
            self.seen_as.setText("No light received")
        with QSignalBlocker(self.exaggerate):
            self.exaggerate.setChecked(state.exaggerate)
        self.exaggerate.setText(f"Exaggerate visuals: {'on' if state.exaggerate else 'off'}")
