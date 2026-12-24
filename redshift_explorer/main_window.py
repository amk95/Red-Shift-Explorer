"""Puts the panels together and drives them from one frame timer."""

from __future__ import annotations

from PySide6.QtCore import QElapsedTimer, QLocale, Qt, QTimer
from PySide6.QtGui import QColor, QIcon, QKeySequence, QPainter, QPixmap, QRadialGradient, QShortcut
from PySide6.QtWidgets import QApplication, QFrame, QGridLayout, QMainWindow, QScrollArea, QWidget

from . import theme
from .controls import Controls
from .readout import Readout
from .space_view import SpaceView
from .spectrum_panel import SpectrumPanel
from .state import State

FRAME_MS = 16


def _icon() -> QIcon:
    """A star whose light runs from blue to red."""
    pixmap = QPixmap(128, 128)
    pixmap.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    painter.setPen(Qt.PenStyle.NoPen)
    for radius, name in ((60, theme.RED), (44, theme.NEUTRAL), (28, theme.BLUE)):
        painter.setBrush(QColor(name))
        painter.drawEllipse(64 - radius, 64 - radius, 2 * radius, 2 * radius)
    core = QRadialGradient(64, 64, 14)
    core.setColorAt(0, QColor("#ffffff"))
    core.setColorAt(1, QColor("#dfeaff"))
    painter.setBrush(core)
    painter.drawEllipse(52, 52, 24, 24)
    painter.end()
    return QIcon(pixmap)


def _column(content: QWidget, width: int) -> QScrollArea:
    """A fixed-width side panel that scrolls when the window is short."""
    area = QScrollArea()
    area.setWidget(content)
    area.setWidgetResizable(True)
    area.setFrameShape(QFrame.Shape.NoFrame)
    area.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
    area.setFixedWidth(width)
    area.setFocusPolicy(Qt.FocusPolicy.NoFocus)
    return area


class MainWindow(QMainWindow):
    def __init__(self) -> None:
        super().__init__()
        self.setWindowTitle("Redshift Explorer")
        self.state = State()
        self.space = SpaceView(self.state)
        self.spectrum = SpectrumPanel(self.state)
        self.readout = Readout(self.state)
        self.controls = Controls(self.state)

        root = QWidget()
        root.setObjectName("root")
        grid = QGridLayout(root)
        grid.setContentsMargins(0, 0, 0, 0)
        grid.setSpacing(2)
        grid.addWidget(self.space, 0, 0)
        grid.addWidget(_column(self.readout, 312), 0, 1)
        grid.addWidget(self.spectrum, 1, 0, 1, 2)
        grid.addWidget(_column(self.controls, 316), 0, 2, 2, 1)
        grid.setColumnStretch(0, 1)
        grid.setRowStretch(0, 3)
        grid.setRowStretch(1, 1)
        self.setCentralWidget(root)
        self.setMinimumSize(1010, 600)

        QShortcut(QKeySequence("F3"), self, self._toggle_fps)
        QShortcut(QKeySequence("F11"), self, self._toggle_full_screen)

        self._seen_revision = -1
        self._frames, self._frame_time = 0, 0.0
        self._clock = QElapsedTimer()
        self._clock.start()
        self._timer = QTimer(self)
        self._timer.setTimerType(Qt.TimerType.PreciseTimer)
        self._timer.setInterval(FRAME_MS)
        self._timer.timeout.connect(self._on_frame)
        self._timer.start()
        self.refresh()
        self.settle()

    def refresh(self) -> None:
        """Bring every panel in line with the state."""
        self._seen_revision = self.state.revision
        self.readout.refresh()
        self.controls.refresh()
        self.spectrum.update()

    def settle(self) -> None:
        """Skip the easing of the axes."""
        self.spectrum.settle()
        self.readout.bars.settle()

    def _on_frame(self) -> None:
        seconds = self._clock.nsecsElapsed() / 1e9
        self._clock.restart()
        if self.isMinimized() or not self.isVisible():
            return
        # A mouse can report far more often than the screen refreshes. The
        # state takes every event; the panels follow once per frame.
        if self.state.revision != self._seen_revision:
            self.refresh()
        step = min(seconds, 0.1)
        self.spectrum.advance(step)
        self.readout.bars.advance(step)
        self.space.advance(step)
        self._frames += 1
        self._frame_time += seconds
        if self._frame_time >= 0.5:
            self.space.fps = self._frames / self._frame_time
            self._frames, self._frame_time = 0, 0.0

    def _toggle_fps(self) -> None:
        self.space.show_fps = not self.space.show_fps

    def _toggle_full_screen(self) -> None:
        self.showNormal() if self.isFullScreen() else self.showFullScreen()


def create_app(argv: list[str]) -> QApplication:
    """The application object, styled. Reuses a running one (for tests)."""
    app = QApplication.instance() or QApplication(argv)
    QLocale.setDefault(QLocale(QLocale.Language.English, QLocale.Country.UnitedStates))
    app.setApplicationName("Redshift Explorer")
    app.setStyle("Fusion")
    if hasattr(app.styleHints(), "setColorScheme"):  # Qt 6.8+: dark title bar too
        app.styleHints().setColorScheme(Qt.ColorScheme.Dark)
    app.setPalette(theme.palette())
    app.setFont(theme.font(13))
    app.setStyleSheet(theme.STYLE)
    app.setWindowIcon(_icon())
    return app


def run(argv: list[str]) -> int:
    app = create_app(argv)
    window = MainWindow()
    room = app.primaryScreen().availableGeometry()
    window.resize(min(1400, int(room.width() * 0.94)), min(880, int(room.height() * 0.9)))
    window.show()
    return app.exec()
