"""The live numbers: headline, explanation, contribution bars and values."""

from __future__ import annotations

import math

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QFont, QPainter, QPen
from PySide6.QtWidgets import QGridLayout, QLabel, QSizePolicy, QVBoxLayout, QWidget

from . import theme, wording
from .physics import Mode
from .state import State


def _nice_ceiling(value: float) -> float:
    """Smallest 1, 2 or 5 times a power of ten that is at least `value`."""
    power = 10.0 ** math.floor(math.log10(value))
    return next(step * power for step in (1, 2, 5, 10) if step * power >= value * 0.999999)


class ContributionBars(QWidget):
    """Doppler, expansion and total, drawn on one shared scale.

    Lengths are ln(1+z), not z. The two factors multiply, so their logarithms
    add: equal and opposite bars cancel exactly, and the longer bar wins.
    """

    ROW = 35.0

    def __init__(self, state: State, parent: QWidget | None = None):
        super().__init__(parent)
        self.state = state
        self._scale = self._target()
        self.setFixedHeight(int(3 * self.ROW + 20))
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.setAccessibleName("Contributions to the shift")
        self.setToolTip("Bar length is ln(1 + z). The two effects multiply, so on this scale\n"
                        "the Doppler and expansion bars add up exactly to the total.")

    def _logs(self) -> tuple[float, float, float]:
        shift = self.state.shift
        return shift.log_dop, shift.log_cos, shift.log_total

    def _target(self) -> float:
        if self.state.shift.beyond_horizon:
            return 1.0
        sizes = [abs(v) for v in self._logs()]
        return _nice_ceiling(max(max(sizes, default=0.0), 1e-5))

    def advance(self, seconds: float) -> None:
        target = self._target()
        if self._scale == target:
            return
        gap = math.log(target / self._scale)
        self._scale = (target if abs(gap) < 0.01
                       else self._scale * math.exp(gap * (1 - math.exp(-12 * seconds))))
        self.update()

    def settle(self) -> None:
        self._scale = self._target()
        self.update()

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        shift = self.state.shift
        width = float(self.width())
        middle = width / 2
        in_star_mode = self.state.mode is Mode.STAR
        rows = (
            ("Doppler (motion)", shift.log_dop, wording.redshift(shift.z_dop)),
            ("Expansion (space)", shift.log_cos,
             "none in star mode" if in_star_mode else wording.redshift(shift.z_cos)),
            ("Combined", shift.log_total, wording.redshift(shift.z_total)),
        )
        for i, (name, value, text) in enumerate(rows):
            top = i * self.ROW
            painter.setFont(theme.font(12, QFont.Weight.DemiBold if i == 2
                                       else QFont.Weight.Normal))
            painter.setPen(theme.color(theme.TEXT))
            line = QRectF(0, top, width, 17)
            painter.drawText(line, Qt.AlignmentFlag.AlignLeft, name)
            if i == 1 and in_star_mode:
                painter.setPen(theme.color(theme.MUTED))
            painter.drawText(line, Qt.AlignmentFlag.AlignRight, text)
            track = QRectF(0, top + 19, width, 9)
            painter.fillRect(track, QColor(theme.RAISED))
            length = min(abs(value) / self._scale, 1.0) * middle
            if length > 0.3:
                left = middle if value > 0 else middle - length
                painter.fillRect(QRectF(left, track.top(), length, track.height()),
                                 QColor(theme.RED if value > 0 else theme.BLUE))

        painter.setPen(QPen(theme.color(theme.MUTED), 1))
        bottom = 3 * self.ROW - 4
        painter.drawLine(QPointF(middle, 18), QPointF(middle, bottom))
        painter.setFont(theme.font(11))
        painter.setPen(theme.color(theme.MUTED))
        if self._scale >= 1:
            style = ".3g"
        else:
            style = f".{max(2, 1 - math.floor(math.log10(self._scale)))}f"
        axis = QRectF(0, bottom + 1, width, 16)
        for flag, factor in ((Qt.AlignmentFlag.AlignLeft, math.exp(-self._scale)),
                             (Qt.AlignmentFlag.AlignRight, math.exp(self._scale))):
            painter.drawText(axis, flag, f"\u00d7{factor:{style}}")
        painter.drawText(axis, Qt.AlignmentFlag.AlignHCenter, "\u00d71 wavelength")
        painter.end()


class Readout(QWidget):
    def __init__(self, state: State, parent: QWidget | None = None):
        super().__init__(parent)
        self.state = state
        self.setObjectName("scrolled")
        self._shown_kind = ""

        self.headline = QLabel()
        self.headline.setFont(theme.font(34, QFont.Weight.Bold))
        self.z_label = QLabel()
        self.z_label.setFont(theme.font(23, QFont.Weight.DemiBold))
        self.z_label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        self.explanation = QLabel()
        self.explanation.setFont(theme.font(13))
        self.explanation.setWordWrap(True)
        self.explanation.setMinimumHeight(84)  # room for the longest one: no jumping
        self.explanation.setAlignment(Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignLeft)
        self.bars = ContributionBars(state)
        self.verdict = QLabel()
        self.verdict.setFont(theme.font(13, QFont.Weight.DemiBold))

        self.values: dict[str, QLabel] = {}
        grid = QGridLayout()
        grid.setHorizontalSpacing(10)
        grid.setVerticalSpacing(0)
        grid.setColumnStretch(1, 1)
        for row, (key, title) in enumerate((
            ("percent", "Wavelength"),
            ("distance", "Distance"),
            ("radial", "Radial v<sub>r</sub>"),
            ("sideways", "Transverse v<sub>t</sub>"),
        )):
            name = QLabel(title)
            name.setProperty("muted", True)
            name.setFont(theme.font(12))
            value, detail = QLabel(), QLabel()
            value.setFont(theme.font(13, QFont.Weight.DemiBold))
            detail.setFont(theme.font(11))
            detail.setProperty("muted", True)
            for label in (value, detail):
                label.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
            grid.addWidget(name, row, 0, Qt.AlignmentFlag.AlignLeft)
            grid.addWidget(detail, row, 1)
            grid.addWidget(value, row, 2)
            grid.setRowMinimumHeight(row, 22)
            self.values[key], self.values[key + "_detail"] = value, detail

        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 10, 16, 10)
        layout.setSpacing(0)
        layout.addWidget(self.headline)
        layout.addWidget(self.z_label)
        layout.addSpacing(8)
        layout.addWidget(self.explanation)
        layout.addSpacing(8)
        layout.addWidget(self.bars)
        layout.addWidget(self.verdict)
        layout.addSpacing(9)
        layout.addLayout(grid)
        layout.addStretch(1)

    def refresh(self) -> None:
        state, shift = self.state, self.state.shift
        if shift.kind != self._shown_kind:  # restyling is slow, so only when needed
            self._shown_kind = shift.kind
            self.headline.setText(wording.HEADLINE[shift.kind])
            self.headline.setStyleSheet(f"color: {theme.KIND_COLOR[shift.kind]};")
        self.z_label.setText(f"z = {wording.redshift(shift.z_total)}")
        self.explanation.setText(wording.explain(state))
        self.verdict.setText(self._verdict())

        self.values["distance"].setText(wording.distance(state.distance, state.unit))
        self.values["distance_detail"].setText(
            wording.light_years(state.distance) if state.mode is Mode.GALAXY else "")
        beta_r, beta_t = state.beta_r, state.beta_t
        self.values["radial"].setText(wording.speed_km_s(beta_r, sign=True))
        self.values["radial_detail"].setText(wording.speed_c(beta_r, sign=True))
        self.values["sideways"].setText(wording.speed_km_s(beta_t, sign=True))
        self.values["sideways_detail"].setText(wording.speed_c(beta_t, sign=True))
        self.values["percent"].setText(wording.percent(shift.percent))
        self.values["percent_detail"].setText(
            "" if shift.beyond_horizon else f"\u00d7{shift.factor:,.6f}")
        self.bars.update()

    def _verdict(self) -> str:
        shift = self.state.shift
        if shift.beyond_horizon:
            return "Beyond the horizon"
        if self.state.mode is Mode.STAR:
            return "Doppler is the only effect here" if shift.kind != "none" else "Nothing to compare"
        if shift.kind == "none":
            return "Doppler and expansion cancel"
        if abs(shift.log_dop) == abs(shift.log_cos):
            return "Both are equally strong"
        return "Expansion wins" if abs(shift.log_cos) > abs(shift.log_dop) else "Doppler wins"
