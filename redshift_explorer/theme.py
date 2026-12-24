"""Colours, fonts and the application style sheet."""

from __future__ import annotations

from PySide6.QtGui import QColor, QFont, QPalette

SPACE = "#05070f"
PANEL = "#0c111f"
RAISED = "#18203a"
LINE = "#2a3554"
TEXT = "#e8edf9"
MUTED = "#97a3c2"
RED = "#ff6257"
BLUE = "#4a90f5"
NEUTRAL = "#cbd3e6"
AMBER = "#ffb547"

FAMILIES = ["Segoe UI", "Inter", "Noto Sans", "DejaVu Sans"]
KIND_COLOR = {"red": RED, "blue": BLUE, "none": NEUTRAL, "horizon": MUTED}


def font(pixels: float, weight: QFont.Weight = QFont.Weight.Normal) -> QFont:
    result = QFont()
    result.setFamilies(FAMILIES)
    result.setPixelSize(round(pixels))
    result.setWeight(weight)
    return result


def color(name: str, alpha: int = 255) -> QColor:
    result = QColor(name)
    result.setAlpha(alpha)
    return result


def blend(a: QColor, b: QColor, amount: float) -> QColor:
    amount = min(max(amount, 0.0), 1.0)
    return QColor(
        round(a.red() + (b.red() - a.red()) * amount),
        round(a.green() + (b.green() - a.green()) * amount),
        round(a.blue() + (b.blue() - a.blue()) * amount),
    )


def shift_tint(log_shift: float) -> QColor:
    """Neutral at zero, toward red for stretched light, blue for squeezed."""
    amount = min(abs(log_shift) / 0.6, 1.0) ** 0.8
    return blend(QColor(NEUTRAL), QColor(RED if log_shift > 0 else BLUE), amount)


def palette() -> QPalette:
    result = QPalette()
    role = QPalette.ColorRole
    for target, name in (
        (role.Window, PANEL), (role.Base, RAISED), (role.AlternateBase, PANEL),
        (role.Button, RAISED), (role.WindowText, TEXT), (role.Text, TEXT),
        (role.ButtonText, TEXT), (role.ToolTipBase, RAISED), (role.ToolTipText, TEXT),
        (role.Highlight, BLUE), (role.HighlightedText, SPACE),
        (role.PlaceholderText, MUTED),
    ):
        result.setColor(target, QColor(name))
    return result



STYLE = f"""
QWidget {{ color: {TEXT}; }}
QMainWindow, QWidget#root {{ background: {SPACE}; }}
QWidget#panel, QScrollArea, QWidget#scrolled {{ background: {PANEL}; border: none; }}
QLabel {{ background: transparent; }}
QLabel[muted="true"] {{ color: {MUTED}; }}
QToolTip {{ background: {RAISED}; color: {TEXT}; border: 1px solid {LINE}; padding: 4px 6px; }}

QPushButton {{
    background: {RAISED}; border: 1px solid {LINE}; border-radius: 4px; padding: 6px 8px;
}}
QPushButton:hover {{ border-color: {MUTED}; }}
QPushButton:pressed {{ background: {LINE}; }}
QPushButton:focus {{ border-color: {TEXT}; }}
QPushButton[segment="true"] {{ border-radius: 0; padding: 8px; color: {MUTED}; }}
QPushButton[segment="true"]:checked {{
    background: {NEUTRAL}; color: {SPACE}; border-color: {NEUTRAL};
}}
QPushButton[exaggerate="true"]:checked {{
    background: {AMBER}; color: {SPACE}; border-color: {AMBER};
}}

QAbstractSpinBox {{
    background: {RAISED}; border: 1px solid {LINE}; border-radius: 3px; padding: 3px 6px;
    selection-background-color: {BLUE};
}}
QAbstractSpinBox:hover {{ border-color: {MUTED}; }}
QAbstractSpinBox:focus {{ border-color: {TEXT}; }}

QSlider {{ min-height: 20px; }}
QSlider::groove:horizontal {{ height: 4px; background: {LINE}; border-radius: 2px; }}
QSlider::handle:horizontal {{
    width: 14px; height: 14px; margin: -5px 0; border-radius: 7px; background: {NEUTRAL};
}}
QSlider::handle:horizontal:hover {{ background: #ffffff; }}
QSlider::handle:horizontal:focus {{ background: #ffffff; border: 2px solid {BLUE}; margin: -7px 0; border-radius: 9px; }}

QScrollBar:vertical {{ background: {PANEL}; width: 10px; margin: 0; }}
QScrollBar::handle:vertical {{ background: {LINE}; border-radius: 4px; min-height: 30px; margin: 1px; }}
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{ height: 0; }}
QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical {{ background: transparent; }}
"""
