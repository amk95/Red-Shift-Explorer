"""The map: Earth in the middle, one draggable object, its velocity and its light."""

from __future__ import annotations

import math
import random

import numpy as np
from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import (
    QBrush, QColor, QFont, QFontMetricsF, QLinearGradient, QPainter, QPainterPath, QPen,
    QPixmap, QPolygonF, QRadialGradient,
)
from PySide6.QtWidgets import QSizePolicy, QWidget

from . import theme, wording
from .color import blackbody_rgb, glow_strength
from .physics import Mode
from .scales import (
    exaggerate, fraction_to_speed, log_fraction, log_value, speed_to_fraction, wave_length_px,
)
from .state import State

EARTH_RADIUS = 13.0
OBJECT_RADIUS = 15.0
ARROW_START = 32.0  # the tip sits here when the speed is zero
TIP_RADIUS = 8.0
WAVE_SPEED = 80.0  # px per second at Earth


def _unit(dx: float, dy: float) -> QPointF:
    size = math.hypot(dx, dy) or 1.0
    return QPointF(dx / size, dy / size)


class SpaceView(QWidget):
    def __init__(self, state: State, parent: QWidget | None = None):
        super().__init__(parent)
        self.state = state
        self.show_fps = False
        self.fps = 0.0
        self._cycles = 0.0  # how many wave crests have left the object
        self._drag: str | None = None
        self._grab = QPointF()
        self._hover: str | None = None
        self._background: QPixmap | None = None
        self._background_key = None
        self._sprite: QPixmap | None = None
        self._sprite_key = None
        self.setMouseTracking(True)
        self.setMinimumSize(380, 320)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        self.setAttribute(Qt.WidgetAttribute.WA_OpaquePaintEvent)
        self.setAccessibleName("Space map")

    # --- geometry -------------------------------------------------------------

    @property
    def centre(self) -> QPointF:
        return QPointF(self.width() / 2, self.height() / 2)

    @property
    def outer_radius(self) -> float:
        return min(self.width(), self.height()) / 2 - 34

    @property
    def inner_radius(self) -> float:
        # Room for some light to show between Earth and the nearest objects.
        return min(max(80.0, 0.3 * self.outer_radius), 0.5 * self.outer_radius)

    @property
    def arrow_length(self) -> float:
        """Arrow length at the 0.9c cap, beyond ARROW_START."""
        return min(max(0.19 * min(self.width(), self.height()), 70.0), 130.0)

    def radius_of(self, distance: float) -> float:
        fraction = log_fraction(distance, *self.state.distance_range)
        return self.inner_radius + fraction * (self.outer_radius - self.inner_radius)

    def object_pos(self) -> QPointF:
        radius = self.radius_of(self.state.distance)
        c = self.centre
        return QPointF(c.x() + radius * math.cos(self.state.angle),
                       c.y() - radius * math.sin(self.state.angle))

    def tip_pos(self) -> QPointF:
        length = ARROW_START + speed_to_fraction(self.state.speed) * self.arrow_length
        p = self.object_pos()
        return QPointF(p.x() + length * math.cos(self.state.heading),
                       p.y() - length * math.sin(self.state.heading))

    # --- mouse ----------------------------------------------------------------

    def _hit(self, at: QPointF) -> str | None:
        obj, tip = self.object_pos(), self.tip_pos()
        if math.hypot(at.x() - tip.x(), at.y() - tip.y()) <= TIP_RADIUS + 7:
            return "arrow"
        if math.hypot(at.x() - obj.x(), at.y() - obj.y()) <= OBJECT_RADIUS + 9:
            return "object"
        # The shaft works too, so an arrow whose tip is off screen stays usable.
        along = _unit(tip.x() - obj.x(), tip.y() - obj.y())
        rel = at - obj
        distance_along = rel.x() * along.x() + rel.y() * along.y()
        distance_off = abs(rel.x() * along.y() - rel.y() * along.x())
        length = math.hypot(tip.x() - obj.x(), tip.y() - obj.y())
        if ARROW_START - 8 < distance_along < length and distance_off <= 7:
            return "arrow"
        return None

    def mousePressEvent(self, event) -> None:
        if event.button() != Qt.MouseButton.LeftButton:
            return
        at = event.position()
        self._drag = self._hit(at)
        if self._drag:
            anchor = self.tip_pos() if self._drag == "arrow" else self.object_pos()
            self._grab = anchor - at
            self.setCursor(Qt.CursorShape.ClosedHandCursor)

    def mouseMoveEvent(self, event) -> None:
        at = event.position()
        if self._drag == "object":
            self._move_object(at + self._grab)
        elif self._drag == "arrow":
            self._move_tip(at + self._grab)
        else:
            self._set_hover(self._hit(at))

    def mouseReleaseEvent(self, event) -> None:
        if event.button() == Qt.MouseButton.LeftButton and self._drag:
            self._drag = None
            self._set_hover(self._hit(event.position()), force=True)

    def leaveEvent(self, event) -> None:
        if not self._drag:
            self._set_hover(None)

    def _set_hover(self, hover: str | None, force: bool = False) -> None:
        if hover != self._hover or force:
            self._hover = hover
            self.setCursor(Qt.CursorShape.OpenHandCursor if hover
                           else Qt.CursorShape.ArrowCursor)

    def _move_object(self, to: QPointF) -> None:
        dx, dy = to.x() - self.centre.x(), self.centre.y() - to.y()
        radius = math.hypot(dx, dy)
        angle = math.atan2(dy, dx) if radius > 1.0 else self.state.angle
        fraction = (radius - self.inner_radius) / (self.outer_radius - self.inner_radius)
        self.state.set_position(angle, log_value(fraction, *self.state.distance_range))

    def _move_tip(self, to: QPointF) -> None:
        obj = self.object_pos()
        dx, dy = to.x() - obj.x(), obj.y() - to.y()
        length = math.hypot(dx, dy)
        heading = math.atan2(dy, dx) if length > 4.0 else self.state.heading
        fraction = (length - ARROW_START) / self.arrow_length
        speed = fraction_to_speed(fraction) if fraction > 0.015 else 0.0
        self.state.set_velocity(speed, heading)

    # --- animation ------------------------------------------------------------

    def _visual_shifts(self) -> tuple[float, float]:
        """ln(1+z) to draw, just after emission and on arrival at Earth."""
        shift = self.state.shift
        start, end = shift.log_dop, shift.log_total
        if self.state.exaggerate:
            start, end = exaggerate(start), exaggerate(end)
        return start, end

    def advance(self, seconds: float) -> None:
        """Move the light along. Called once per frame."""
        end_px = wave_length_px(self._visual_shifts()[1])
        self._cycles = (self._cycles + seconds * WAVE_SPEED / end_px) % 1.0
        self.update()

    # --- painting -------------------------------------------------------------

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.drawPixmap(0, 0, self._get_background())
        obj, tip = self.object_pos(), self.tip_pos()
        self._paint_wave(painter, obj)
        self._paint_components(painter, obj, tip)
        self._paint_arrow(painter, obj, tip)
        self._paint_object(painter, obj)
        self._paint_labels(painter, obj, tip)
        if self.state.exaggerate:
            self._paint_exaggerated_label(painter)
        if self.show_fps:
            painter.setPen(theme.color(theme.MUTED))
            painter.setFont(theme.font(12))
            painter.drawText(QRectF(0, 12, self.width() - 14, 18),
                             Qt.AlignmentFlag.AlignRight, f"{self.fps:.0f} fps")
        painter.end()

    def _get_background(self) -> QPixmap:
        ratio = self.devicePixelRatioF()
        horizon = self.state.cosmology.horizon if self.state.mode is Mode.GALAXY else None
        if horizon is not None and horizon >= self.state.distance_range[1]:
            horizon = None
        key = (self.width(), self.height(), ratio, self.state.mode, horizon)
        if key != self._background_key:
            self._background_key = key
            self._background = self._draw_background(ratio, horizon)
        return self._background

    def _draw_background(self, ratio: float, horizon: float | None) -> QPixmap:
        w, h = self.width(), self.height()
        pixmap = QPixmap(max(1, round(w * ratio)), max(1, round(h * ratio)))
        pixmap.setDevicePixelRatio(ratio)
        pixmap.fill(QColor(theme.SPACE))
        painter = QPainter(pixmap)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        c = self.centre

        rng = random.Random(7)
        painter.setPen(Qt.PenStyle.NoPen)
        stars = self.state.mode is Mode.STAR
        for _ in range(int(w * h / (2200 if stars else 7000))):
            x, y = rng.uniform(0, w), rng.uniform(0, h)
            alpha = int(25 + 110 * rng.random() ** 3)
            if stars:
                size = rng.uniform(0.4, 1.1)
                painter.setBrush(theme.color("#dce5ff", alpha))
                painter.drawEllipse(QPointF(x, y), size, size)
            else:  # distant galaxies: small tilted smudges
                painter.save()
                painter.translate(x, y)
                painter.rotate(rng.uniform(0, 180))
                painter.setBrush(theme.color(rng.choice(["#dce5ff", "#ffe2c4"]), alpha // 2))
                painter.drawEllipse(QPointF(0, 0), rng.uniform(1.4, 3.6), rng.uniform(0.7, 1.4))
                painter.restore()

        low, high = self.state.distance_range
        rings = [10.0**k for k in range(0, 6) if low <= 10.0**k <= high]
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.setFont(theme.font(11))
        metrics = QFontMetricsF(painter.font())
        for i, value in enumerate(rings):
            radius = self.radius_of(value)
            painter.setPen(QPen(theme.color(theme.LINE, 200 if i < len(rings) - 1 else 255), 1))
            painter.drawEllipse(c, radius, radius)
            text = f"{value:,.0f} {self.state.unit}"
            # Labels run down a diagonal where the default object is not.
            spot = QPointF(c.x() - radius * math.cos(math.radians(62)),
                           c.y() + radius * math.sin(math.radians(62)))
            box = QRectF(0, 0, metrics.horizontalAdvance(text) + 8, metrics.height())
            box.moveCenter(spot)
            painter.fillRect(box, QColor(theme.SPACE))
            painter.setPen(theme.color(theme.MUTED))
            painter.drawText(box, Qt.AlignmentFlag.AlignCenter, text)
        if horizon is not None:
            radius = self.radius_of(horizon)
            painter.setPen(QPen(theme.color(theme.AMBER, 170), 1.2, Qt.PenStyle.DashLine))
            painter.drawEllipse(c, radius, radius)
            painter.setPen(theme.color(theme.AMBER))
            text = "Edge of the observable universe"
            box = QRectF(0, 0, metrics.horizontalAdvance(text) + 8, metrics.height())
            box.moveCenter(QPointF(c.x(), c.y() - radius))
            painter.fillRect(box, QColor(theme.SPACE))
            painter.drawText(box, Qt.AlignmentFlag.AlignCenter, text)

        # Earth
        glow = QRadialGradient(c, EARTH_RADIUS * 2.4)
        glow.setColorAt(0.0, theme.color("#6db4ff", 110))
        glow.setColorAt(1.0, theme.color("#6db4ff", 0))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(glow)
        painter.drawEllipse(c, EARTH_RADIUS * 2.4, EARTH_RADIUS * 2.4)
        globe = QRadialGradient(c - QPointF(4, 5), EARTH_RADIUS * 1.7)
        globe.setColorAt(0.0, QColor("#9ed3ff"))
        globe.setColorAt(0.45, QColor("#2f7fd6"))
        globe.setColorAt(1.0, QColor("#0c2b5c"))
        painter.setBrush(globe)
        painter.drawEllipse(c, EARTH_RADIUS, EARTH_RADIUS)
        clip = QPainterPath()
        clip.addEllipse(c, EARTH_RADIUS, EARTH_RADIUS)
        painter.setClipPath(clip)
        painter.setBrush(theme.color("#6fc38a", 190))
        painter.drawEllipse(c + QPointF(-5, -2), 5.5, 4.0)
        painter.drawEllipse(c + QPointF(5, 5), 5.0, 3.5)
        painter.drawEllipse(c + QPointF(6, -7), 4.0, 2.5)
        painter.setClipping(False)

        painter.setPen(theme.color(theme.MUTED))
        painter.setFont(theme.font(12))
        painter.drawText(QRectF(14, h - 44, w - 28, 34),
                         Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignBottom,
                         "Drag the object to move it.\nDrag the arrow tip to change its velocity.")
        painter.drawText(QRectF(14, h - 44, w - 28, 34),
                         Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignBottom,
                         "Each ring is 10 times\nfarther than the last.")
        painter.end()
        return pixmap

    def _paint_wave(self, painter: QPainter, obj: QPointF) -> None:
        c = self.centre
        to_earth = _unit(c.x() - obj.x(), c.y() - obj.y())
        gap_start, gap_end = OBJECT_RADIUS + 4, EARTH_RADIUS + 4
        length = math.hypot(c.x() - obj.x(), c.y() - obj.y()) - gap_start - gap_end
        if length < 6:
            return
        start, end = self._visual_shifts()
        lost = math.isinf(end)
        if lost:
            end = start + 2.5

        # Motion sets the wavelength when the light leaves; expansion then
        # stretches it a little more at every step of the way.
        s = np.linspace(0.0, length, max(int(length / 0.75), 16))
        shifts = np.linspace(start, end, 33)
        lengths = np.interp(s, np.linspace(0.0, length, 33),
                            [wave_length_px(value) for value in shifts])
        step = s[1] - s[0]
        phase = np.concatenate(([0.0], np.cumsum(step / (0.5 * (lengths[1:] + lengths[:-1])))))
        fade = np.minimum(1.0, np.minimum(s, length - s) / 14.0)
        y = 10.0 * fade * np.sin(2 * np.pi * (phase - self._cycles))
        ox = obj.x() + to_earth.x() * gap_start
        oy = obj.y() + to_earth.y() * gap_start
        xs = (ox + to_earth.x() * s - to_earth.y() * y).tolist()
        ys = (oy + to_earth.y() * s + to_earth.x() * y).tolist()
        line = QPolygonF([QPointF(px, py) for px, py in zip(xs, ys)])

        def brush(alpha: int) -> QBrush:
            gradient = QLinearGradient(QPointF(ox, oy), QPointF(
                ox + to_earth.x() * length, oy + to_earth.y() * length))
            for i in range(5):
                tint = theme.shift_tint(start + (end - start) * i / 4)
                visible = max(0.0, 1.0 - i / 3) if lost else 1.0
                tint.setAlpha(int(alpha * visible))
                gradient.setColorAt(i / 4, tint)
            return QBrush(gradient)

        painter.setBrush(Qt.BrushStyle.NoBrush)
        for width, alpha in ((7.0, 38), (2.2, 245)):
            painter.setPen(QPen(brush(alpha), width, Qt.PenStyle.SolidLine,
                                Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
            painter.drawPolyline(line)

    def _paint_components(self, painter: QPainter, obj: QPointF, tip: QPointF) -> None:
        """Dashed legs of the triangle: along the line of sight, and across it."""
        if self.state.speed == 0:
            return
        c = self.centre
        away = _unit(obj.x() - c.x(), obj.y() - c.y())
        rel = tip - obj
        along = rel.x() * away.x() + rel.y() * away.y()
        corner = QPointF(obj.x() + away.x() * along, obj.y() + away.y() * along)
        across = math.hypot(tip.x() - corner.x(), tip.y() - corner.y())
        if across < 12:  # practically radial: the arrow already says it
            return
        painter.setFont(theme.font(11))
        metrics = QFontMetricsF(painter.font())

        def label(at: QPointF, text: str, tint: QColor) -> None:
            box = QRectF(0, 0, metrics.horizontalAdvance(text) + 6, metrics.height())
            box.moveCenter(at)
            painter.fillRect(box, theme.color(theme.SPACE, 190))
            painter.setPen(tint)
            painter.drawText(box, Qt.AlignmentFlag.AlignCenter, text)

        if abs(along) > OBJECT_RADIUS + 6:
            tint = QColor(theme.RED if along > 0 else theme.BLUE)
            painter.setPen(QPen(tint, 2, Qt.PenStyle.DashLine))
            painter.drawLine(obj, corner)
            if abs(along) > 44 and across > 26:
                beyond = _unit(corner.x() - tip.x(), corner.y() - tip.y())
                label(corner + beyond * 14, "away" if along > 0 else "toward",
                      QColor(theme.TEXT))
        painter.setPen(QPen(theme.color(theme.MUTED), 1.6, Qt.PenStyle.DashLine))
        painter.drawLine(corner, tip)
        if across > 44 and abs(along) > OBJECT_RADIUS + 6:
            out = away * (22.0 if along > 0 else -22.0)
            label((corner + tip) / 2 + out, "sideways", QColor(theme.TEXT))

    def _paint_arrow(self, painter: QPainter, obj: QPointF, tip: QPointF) -> None:
        along = _unit(tip.x() - obj.x(), tip.y() - obj.y())
        active = self._drag == "arrow" or (self._hover == "arrow" and not self._drag)
        white = QColor("#ffffff")
        if self.state.speed == 0:
            # No arrow to draw, only a hollow handle to pull one out of.
            painter.setPen(QPen(white if active else theme.color(theme.MUTED), 2))
            painter.setBrush(QColor(theme.SPACE))
            painter.drawEllipse(tip, TIP_RADIUS - 1.5, TIP_RADIUS - 1.5)
            return
        painter.setPen(QPen(white, 2.6, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
        painter.drawLine(obj + along * OBJECT_RADIUS, tip - along * 8)
        if active:
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(theme.color("#ffffff", 46))
            painter.drawEllipse(tip - along * 4, 17, 17)
        side = QPointF(-along.y(), along.x())
        painter.setPen(QPen(white, 1.5, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap,
                            Qt.PenJoinStyle.RoundJoin))
        painter.setBrush(white)
        painter.drawPolygon(QPolygonF(
            [tip, tip - along * 14 + side * 6.5, tip - along * 14 - side * 6.5]))

    def _paint_object(self, painter: QPainter, obj: QPointF) -> None:
        shift = self.state.shift
        log_shift = shift.log_total
        if self.state.exaggerate:
            log_shift = exaggerate(log_shift)
        seen_at = 0.0 if math.isinf(log_shift) else self.state.temperature * math.exp(-log_shift)
        strength = glow_strength(seen_at)
        if self._drag == "object" or (self._hover == "object" and not self._drag):
            painter.setPen(QPen(theme.color("#ffffff", 150), 1.5))
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawEllipse(obj, OBJECT_RADIUS + 8, OBJECT_RADIUS + 8)
        if strength < 0.35:  # too cool to glow, or no light at all: keep an outline
            painter.setPen(QPen(theme.color(theme.MUTED, 210), 1.2, Qt.PenStyle.DotLine))
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawEllipse(obj, OBJECT_RADIUS, OBJECT_RADIUS)
        if shift.beyond_horizon:
            return
        ratio = self.devicePixelRatioF()
        # Steps too fine to see, but coarse enough to reuse the picture often.
        rgb = tuple(round(channel / 5) * 5 for channel in blackbody_rgb(seen_at))
        key = (rgb, round(strength * 25) / 25, self.state.mode, ratio)
        if key != self._sprite_key:
            self._sprite_key = key
            self._sprite = self._draw_sprite(*key)
        half = self._sprite.width() / ratio / 2
        painter.drawPixmap(obj - QPointF(half, half), self._sprite)

    @staticmethod
    def _draw_sprite(rgb, strength: float, mode: Mode, ratio: float) -> QPixmap:
        size = 150
        pixmap = QPixmap(round(size * ratio), round(size * ratio))
        pixmap.setDevicePixelRatio(ratio)
        pixmap.fill(Qt.GlobalColor.transparent)
        level = 0.18 + 0.82 * strength
        base = QColor(*rgb)
        hot = theme.blend(base, QColor("#ffffff"), 0.72 * strength)

        def tone(source: QColor, alpha: float) -> QColor:
            result = QColor(source)
            result.setAlpha(int(255 * min(alpha * level, 1.0)))
            return result

        painter = QPainter(pixmap)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.translate(size / 2, size / 2)
        origin = QPointF(0, 0)

        halo = QRadialGradient(origin, size / 2)
        halo.setColorAt(0.0, tone(base, 0.75))
        halo.setColorAt(0.22, tone(base, 0.34))
        halo.setColorAt(0.5, tone(base, 0.10))
        halo.setColorAt(1.0, tone(base, 0.0))
        painter.setBrush(halo)
        if mode is Mode.STAR:
            painter.drawEllipse(origin, size / 2, size / 2)
            for angle in (0, 90):
                painter.save()
                painter.rotate(angle)
                spike = QLinearGradient(-44, 0, 44, 0)
                spike.setColorAt(0.0, tone(base, 0.0))
                spike.setColorAt(0.5, tone(hot, 0.9))
                spike.setColorAt(1.0, tone(base, 0.0))
                painter.setBrush(spike)
                painter.drawPolygon(QPolygonF([QPointF(-44, 0), QPointF(0, -1.8),
                                               QPointF(44, 0), QPointF(0, 1.8)]))
                painter.restore()
            core = QRadialGradient(origin, OBJECT_RADIUS)
            core.setColorAt(0.0, tone(hot, 1.0))
            core.setColorAt(0.45, tone(hot, 1.0))
            core.setColorAt(0.75, tone(base, 0.95))
            core.setColorAt(1.0, tone(base, 0.0))
            painter.setBrush(core)
            painter.drawEllipse(origin, OBJECT_RADIUS, OBJECT_RADIUS)
        else:
            painter.rotate(-24)
            painter.scale(1.0, 0.56)
            painter.drawEllipse(origin, size / 2, size / 2)
            for arm in range(2):
                for i in range(64):
                    t = i / 63
                    angle = arm * math.pi + 3.7 * t
                    radius = 5 + 31 * t
                    painter.setBrush(tone(base, 0.62 * (1 - t) ** 0.8 + 0.03))
                    dot = 3.4 - 1.7 * t
                    painter.drawEllipse(QPointF(radius * math.cos(angle),
                                                radius * math.sin(angle)), dot, dot)
            core = QRadialGradient(origin, 14)
            core.setColorAt(0.0, tone(hot, 1.0))
            core.setColorAt(0.5, tone(base, 0.9))
            core.setColorAt(1.0, tone(base, 0.0))
            painter.setBrush(core)
            painter.drawEllipse(origin, 14, 14)
        painter.end()
        return pixmap

    def _paint_labels(self, painter: QPainter, obj: QPointF, tip: QPointF) -> None:
        state = self.state
        painter.setFont(theme.font(12, QFont.Weight.DemiBold))
        metrics = QFontMetricsF(painter.font())

        def place(centre: QPointF, text: str) -> QRectF:
            box = QRectF(0, 0, metrics.horizontalAdvance(text) + 8, metrics.height() + 2)
            box.moveCenter(centre)
            box.moveLeft(min(max(box.left(), 4.0), self.width() - box.width() - 4))
            box.moveTop(min(max(box.top(), 4.0), self.height() - box.height() - 4))
            return box

        def draw(box: QRectF, text: str) -> None:
            painter.fillRect(box, theme.color(theme.SPACE, 150))
            painter.setPen(theme.color(theme.TEXT))
            painter.drawText(box, Qt.AlignmentFlag.AlignCenter, text)

        # The distance goes above or below, whichever is clear of arrow and light.
        arrow = _unit(tip.x() - obj.x(), tip.y() - obj.y())
        light = _unit(self.centre.x() - obj.x(), self.centre.y() - obj.y())
        side = min((1.0, -1.0), key=lambda s: (max(s * arrow.y(), s * light.y()), -s))
        text = wording.distance(state.distance, state.unit)
        clear = -30.0 * light.x() if side * light.y() > 0 else 0.0  # step off the light
        distance_box = place(obj + QPointF(clear, side * 38), text)
        draw(distance_box, text)

        # The speed goes past the tip, or beside it if the light, Earth or the
        # distance label is in the way.
        text = wording.speed_short(state.speed) if state.speed > 0 else "not moving"
        half = metrics.horizontalAdvance(text) / 2
        earth = QRectF(self.centre.x() - 20, self.centre.y() - 20, 40, 40)
        across = QPointF(-arrow.y(), arrow.x())
        ways = [arrow, across, across * -1.0]
        if arrow.x() * light.x() + arrow.y() * light.y() > 0.93:
            ways.append(ways.pop(0))
        for way in ways:
            box = place(tip + way * (17 + abs(way.x()) * half), text)
            if not box.intersects(earth) and not box.intersects(distance_box):
                break
        draw(box, text)

    def _paint_exaggerated_label(self, painter: QPainter) -> None:
        painter.setFont(theme.font(14, QFont.Weight.Bold))
        metrics = QFontMetricsF(painter.font())
        text = "Visuals exaggerated"
        box = QRectF(14, 14, metrics.horizontalAdvance(text) + 22, 28)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(theme.AMBER))
        painter.drawRoundedRect(box, 3, 3)
        painter.setPen(QColor(theme.SPACE))
        painter.drawText(box, Qt.AlignmentFlag.AlignCenter, text)
        painter.setPen(QColor(theme.AMBER))
        painter.setFont(theme.font(12))
        painter.drawText(QPointF(14, 60), "Colours and waves only. All numbers are real.")
