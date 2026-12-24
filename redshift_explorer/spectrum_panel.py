"""Rest spectrum above observed spectrum, with the hydrogen lines connected."""

from __future__ import annotations

import math

import numpy as np
from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QFont, QFontMetricsF, QImage, QPainter, QPen
from PySide6.QtWidgets import QSizePolicy, QToolTip, QWidget

from . import theme, wording
from .color import VISIBLE_NM, light_band, spectrum_rgb
from .physics import LINES
from .state import State

_BASE_RANGE = (200.0, 2000.0)  # nm; widens when a line would leave it
_TICKS = (50, 100, 200, 300, 400, 500, 700, 1000, 1500, 2000, 3000, 5000, 10_000, 20_000,
          50_000, 100_000)
_INVISIBLE = (34, 41, 64)
_GUTTER = 84.0
_RIGHT = 16.0


def _spread(centres: list[float], widths: list[float], low: float, high: float) -> list[float]:
    """Nudge labels apart so they do not overlap, keeping their order."""
    result = list(centres)
    for i in range(len(result)):
        floor = low if i == 0 else result[i - 1] + widths[i - 1] / 2
        result[i] = max(result[i], floor + widths[i] / 2)
    for i in reversed(range(len(result))):
        ceiling = high if i == len(result) - 1 else result[i + 1] - widths[i + 1] / 2
        result[i] = min(result[i], ceiling - widths[i] / 2)
    # Share the leftover shift so a cluster sits centred over its lines.
    drift = sum(c - r for c, r in zip(centres, result)) / len(result)
    drift = max(drift, low + widths[0] / 2 - result[0])
    drift = min(drift, high - widths[-1] / 2 - result[-1])
    return [r + drift for r in result]


class SpectrumPanel(QWidget):
    def __init__(self, state: State, parent: QWidget | None = None):
        super().__init__(parent)
        self.state = state
        self._range = [math.log(v) for v in _BASE_RANGE]
        self._strip: QImage | None = None
        self._strip_key = None
        self.setMouseTracking(True)
        self.setMinimumHeight(196)
        self.setMaximumHeight(270)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        self.setAttribute(Qt.WidgetAttribute.WA_OpaquePaintEvent)
        self.setAccessibleName("Spectrum")

    # --- axis -----------------------------------------------------------------

    def _wavelengths(self) -> list[float]:
        values = [rest for _, rest in LINES]
        if not self.state.shift.beyond_horizon:
            values += [self.state.shift.observed(rest) for _, rest in LINES]
        return values

    def _target(self) -> tuple[float, float]:
        values = self._wavelengths()
        return (math.log(min(_BASE_RANGE[0], min(values) * 0.75)),
                math.log(max(_BASE_RANGE[1], max(values) * 1.35)))

    def advance(self, seconds: float) -> None:
        """Ease the axis toward the range it needs."""
        target = self._target()
        if self._range == list(target):
            return
        ease = 1.0 - math.exp(-9.0 * seconds)
        self._range = [
            goal if abs(goal - now) < 0.002 else now + (goal - now) * ease
            for now, goal in zip(self._range, target)
        ]
        values = self._wavelengths()  # never let a line slip off meanwhile
        self._range[0] = min(self._range[0], math.log(min(values) * 0.93))
        self._range[1] = max(self._range[1], math.log(max(values) * 1.07))
        self.update()

    def settle(self) -> None:
        self._range = list(self._target())
        self.update()

    def x_of(self, nm: float) -> float:
        low, high = self._range
        width = self.width() - _GUTTER - _RIGHT
        return _GUTTER + width * (math.log(nm) - low) / (high - low)

    # --- layout ---------------------------------------------------------------

    def _rows(self) -> tuple[QRectF, QRectF]:
        width = self.width() - _GUTTER - _RIGHT
        strip = 26.0
        rest = QRectF(_GUTTER, 62, width, strip)
        observed = QRectF(_GUTTER, self.height() - 62 - strip, width, strip)
        return rest, observed

    # --- painting -------------------------------------------------------------

    def _strip_image(self, width: int) -> QImage:
        key = (width, *self._range)
        if key != self._strip_key:
            nm = np.exp(np.linspace(self._range[0], self._range[1], width))
            data = spectrum_rgb(nm, _INVISIBLE).tobytes()
            self._strip = QImage(data, width, 1, 3 * width, QImage.Format.Format_RGB888).copy()
            self._strip_key = key
        return self._strip

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.fillRect(self.rect(), QColor(theme.PANEL))
        rest, observed = self._rows()
        shift = self.state.shift
        self._paint_axis(painter, rest, observed)

        painter.setFont(theme.font(13, QFont.Weight.DemiBold))
        painter.setPen(theme.color(theme.TEXT))
        left = Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft
        for row, text in ((rest, "At rest"), (observed, "Observed")):
            painter.drawText(QRectF(16, row.top(), _GUTTER - 16, row.height()), left, text)

        ratio = self.devicePixelRatioF()
        strip = self._strip_image(max(2, round(rest.width() * ratio)))
        painter.drawImage(rest, strip)
        if shift.beyond_horizon:
            painter.fillRect(observed, QColor(theme.RAISED))
            painter.setPen(theme.color(theme.MUTED))
            painter.setFont(theme.font(12))
            painter.drawText(observed, Qt.AlignmentFlag.AlignCenter,
                             "No light has arrived from here")
        else:
            painter.drawImage(observed, strip)

        painter.setPen(QPen(theme.color(theme.TEXT, 120), 1, Qt.PenStyle.DashLine))
        lowest = rest.bottom() if shift.beyond_horizon else observed.bottom()
        for edge in VISIBLE_NM:
            x = self.x_of(edge)
            painter.drawLine(QPointF(x, 22), QPointF(x, lowest))

        rest_x = [self.x_of(nm) for _, nm in LINES]
        self._paint_labels(painter, rest_x, [nm for _, nm in LINES], rest.top(), above=True)
        self._paint_dark_lines(painter, rest_x, rest)
        if not shift.beyond_horizon:
            values = [shift.observed(nm) for _, nm in LINES]
            observed_x = [self.x_of(nm) for nm in values]
            painter.setPen(QPen(QColor(theme.KIND_COLOR[shift.kind]), 1.8))
            for x0, x1 in zip(rest_x, observed_x):
                painter.drawLine(QPointF(x0, rest.bottom() + 2), QPointF(x1, observed.top() - 2))
            self._paint_dark_lines(painter, observed_x, observed)
            self._paint_labels(painter, observed_x, values, observed.bottom(), above=False)
        painter.end()

    def _paint_axis(self, painter: QPainter, rest: QRectF, observed: QRectF) -> None:
        painter.setFont(theme.font(11))
        metrics = QFontMetricsF(painter.font())
        bottom = self.height() - 6.0
        right_edge = _GUTTER
        for nm in _TICKS:
            if not self._range[0] <= math.log(nm) <= self._range[1]:
                continue
            x = self.x_of(nm)
            painter.setPen(QPen(theme.color(theme.LINE), 1))
            painter.drawLine(QPointF(x, rest.top()), QPointF(x, bottom - metrics.height()))
            text = f"{nm:,} nm" if nm < 10_000 else f"{nm // 1000} µm"
            width = metrics.horizontalAdvance(text)
            start = min(x - width / 2, self.width() - width - 6)
            if start < right_edge + 8:
                continue
            painter.setPen(theme.color(theme.MUTED))
            painter.drawText(QPointF(start, bottom - metrics.descent()), text)
            right_edge = start + width

        low, high = (self.x_of(edge) for edge in VISIBLE_NM)
        top = QRectF(low, 4, high - low, 16)
        painter.setPen(theme.color(theme.TEXT))
        text = "visible 380\u2013750 nm"
        if metrics.horizontalAdvance(text) > top.width() - 8:
            text = "visible"
        painter.drawText(top.adjusted(-20, 0, 20, 0), Qt.AlignmentFlag.AlignCenter, text)
        painter.setPen(theme.color(theme.MUTED))
        painter.drawText(QRectF(low - 130, 4, 118, 16), Qt.AlignmentFlag.AlignRight, "ultraviolet")
        painter.drawText(QRectF(high + 12, 4, 118, 16), Qt.AlignmentFlag.AlignLeft, "infrared")

    @staticmethod
    def _paint_dark_lines(painter: QPainter, xs: list[float], row: QRectF) -> None:
        for x in xs:
            painter.fillRect(QRectF(x - 2.2, row.top(), 4.4, row.height()),
                             theme.color("#ffffff", 70))
            painter.fillRect(QRectF(x - 1.3, row.top(), 2.6, row.height()), QColor("#020308"))

    def _paint_labels(self, painter: QPainter, xs: list[float], values: list[float],
                      edge: float, above: bool) -> None:
        bold, plain = theme.font(12, QFont.Weight.DemiBold), theme.font(11)
        bold_metrics, plain_metrics = QFontMetricsF(bold), QFontMetricsF(plain)
        order = sorted(range(len(xs)), key=lambda i: xs[i])
        amounts = wording.wavelengths(values)
        texts = [(LINES[i][0], amounts[i]) for i in order]
        widths = [max(bold_metrics.horizontalAdvance(a), plain_metrics.horizontalAdvance(b)) + 10
                  for a, b in texts]
        centres = _spread([xs[i] for i in order], widths, _GUTTER - 4, self.width() - 4.0)
        for i, centre, width, (name, value) in zip(order, centres, widths, texts):
            box = QRectF(centre - width / 2, edge - 38 if above else edge + 8, width, 30)
            painter.fillRect(box.adjusted(2, 0, -2, 0), QColor(theme.PANEL))
            painter.setPen(QPen(theme.color(theme.MUTED), 1))
            near = box.bottom() if above else box.top()
            painter.drawLine(QPointF(centre, near), QPointF(xs[i], edge))
            painter.setPen(theme.color(theme.TEXT))
            painter.setFont(bold)
            painter.drawText(QRectF(box.left(), box.top(), width, 15),
                             Qt.AlignmentFlag.AlignCenter, name)
            painter.setFont(plain)
            painter.drawText(QRectF(box.left(), box.top() + 15, width, 14),
                             Qt.AlignmentFlag.AlignCenter, value)

    # --- hover ----------------------------------------------------------------

    def mouseMoveEvent(self, event) -> None:
        x = event.position().x()
        shift = self.state.shift
        best = None
        for name, rest in LINES:
            spots = [rest] if shift.beyond_horizon else [rest, shift.observed(rest)]
            for nm in spots:
                gap = abs(self.x_of(nm) - x)
                if gap < 9 and (best is None or gap < best[0]):
                    best = (gap, name, rest)
        if best is None or shift.beyond_horizon:
            QToolTip.hideText()
            return
        _, name, rest = best
        seen = shift.observed(rest)
        QToolTip.showText(
            event.globalPosition().toPoint(),
            f"{name}: emitted at {wording.wavelength(rest)}, observed at "
            f"{wording.wavelength(seen)} ({light_band(seen)})", self)
