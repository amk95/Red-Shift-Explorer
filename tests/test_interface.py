"""Drives the real window with a simulated mouse and keyboard."""

import math
import os
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QEvent, QPointF, Qt
from PySide6.QtGui import QMouseEvent
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from redshift_explorer.main_window import MainWindow, create_app
from redshift_explorer.physics import C_KM_S, Mode


class Interface(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = create_app([])

    def setUp(self):
        self.window = MainWindow()
        self.window._timer.stop()  # frames are stepped by hand
        self.window.resize(1300, 820)
        self.window.show()
        self.app.processEvents()
        self.state, self.space = self.window.state, self.window.space

    def tearDown(self):
        self.window.close()

    def mouse(self, kind, at: QPointF, button, buttons):
        event = QMouseEvent(kind, at, self.space.mapToGlobal(at), button, buttons,
                            Qt.KeyboardModifier.NoModifier)
        QApplication.sendEvent(self.space, event)

    def drag(self, start: QPointF, *stops: QPointF, each=None):
        left, none = Qt.MouseButton.LeftButton, Qt.MouseButton.NoButton
        self.mouse(QEvent.Type.MouseButtonPress, start, left, left)
        for stop in stops:
            self.mouse(QEvent.Type.MouseMove, stop, none, left)
            self.window._on_frame()
            if each:
                each()
        self.mouse(QEvent.Type.MouseButtonRelease, stops[-1], left, none)
        self.window._on_frame()

    def type_into(self, box, text):
        box.setFocus()
        box.selectAll()
        QTest.keyClicks(box, text)
        QTest.keyClick(box, Qt.Key.Key_Return)
        self.window._on_frame()

    def test_dragging_the_object_moves_it_and_keeps_its_velocity(self):
        self.state.set_velocity(0.3, 0.8)
        velocity = (self.state.vx, self.state.vy)
        c = self.space.centre
        path = [QPointF(c.x() + 150 * math.cos(a / 5), c.y() - 150 * math.sin(a / 5))
                for a in range(3, 30)] + [c]  # all the way round, then through Earth

        def check():
            self.assertEqual((self.state.vx, self.state.vy), velocity)

        self.drag(self.space.object_pos(), *path, each=check)
        self.assertEqual(self.state.distance, 1.0)

        goal = QPointF(c.x() - 200, c.y() + 90)
        self.drag(self.space.object_pos(), goal)
        self.assertLess(math.dist(self.space.object_pos().toTuple(), goal.toTuple()), 0.01)

    def test_dragging_past_the_edge_stops_at_the_outer_ring(self):
        self.drag(self.space.object_pos(), QPointF(-900, -500))
        self.assertAlmostEqual(self.state.distance, 100_000)

    def test_dragging_the_tip_changes_only_the_velocity(self):
        place = (self.state.angle, self.state.distance)
        obj = self.space.object_pos()
        self.drag(self.space.tip_pos(), QPointF(obj.x(), obj.y() - 100))
        self.assertAlmostEqual(self.state.vx, 0.0, places=9)
        self.assertGreater(self.state.vy, 0.0)
        self.assertEqual((self.state.angle, self.state.distance), place)

    def test_the_tip_follows_the_mouse_and_stops_at_the_cap(self):
        obj = self.space.object_pos()
        goal = obj + QPointF(-60, 45)
        self.drag(self.space.tip_pos(), goal)
        self.assertLess(math.dist(self.space.tip_pos().toTuple(), goal.toTuple()), 0.01)
        self.drag(self.space.tip_pos(), obj + QPointF(-900, 700))
        self.assertAlmostEqual(self.state.speed, 0.9)

    def test_arrow_can_be_pulled_out_again_from_zero(self):
        obj = self.space.object_pos()
        self.drag(self.space.tip_pos(), obj)
        self.assertEqual(self.state.speed, 0.0)
        self.drag(self.space.tip_pos(), obj + QPointF(80, 0))
        self.assertGreater(self.state.vx, 0.0)

    def test_controls_follow_dragging(self):
        controls = self.window.controls
        self.drag(self.space.object_pos(), self.space.centre + QPointF(-120, -90))
        self.drag(self.space.tip_pos(), self.space.object_pos() + QPointF(20, 90))
        self.assertAlmostEqual(controls.distance.box.value(), self.state.distance, places=6)
        self.assertAlmostEqual(controls.radial.box.value(), self.state.beta_r * C_KM_S, places=6)
        self.assertAlmostEqual(controls.sideways.box.value(), self.state.beta_t * C_KM_S, places=6)

    def test_the_map_follows_number_boxes(self):
        controls = self.window.controls
        self.type_into(controls.radial.box, "-0.1c")
        self.type_into(controls.sideways.box, "0")
        self.assertAlmostEqual(self.state.beta_r, -0.1, places=9)
        self.assertEqual(self.window.readout.headline.text(), "BLUESHIFT")
        self.type_into(controls.radial.box, "-300")
        self.assertAlmostEqual(self.state.beta_r * C_KM_S, -300, places=6)
        self.type_into(controls.distance.box, "25")
        self.assertAlmostEqual(self.state.distance, 25)

    def test_leaving_a_box_untouched_keeps_the_exact_value(self):
        self.state.set_beta_r(0.123456789)
        self.window._on_frame()
        box = self.window.controls.radial.box
        exact = self.state.beta_r
        box.setFocus()
        QTest.keyClick(box, Qt.Key.Key_Return)
        self.window.controls.distance.box.setFocus()
        self.assertAlmostEqual(self.state.beta_r, exact, places=12)

    def test_typed_values_are_limited(self):
        self.type_into(self.window.controls.radial.box, "2c")
        self.assertAlmostEqual(self.state.beta_r, 0.9, places=9)
        self.type_into(self.window.controls.distance.box, "5,000,000")
        self.assertAlmostEqual(self.state.distance, 100_000)

    def test_nonsense_in_a_box_is_ignored(self):
        before = self.state.beta_r
        self.type_into(self.window.controls.radial.box, "fast")
        self.assertAlmostEqual(self.state.beta_r, before, places=12)

    def test_the_map_follows_sliders(self):
        controls = self.window.controls
        controls.distance.slider.setValue(controls.distance.slider.maximum())
        controls.radial.slider.setValue(controls.radial.slider.minimum())
        self.window._on_frame()
        self.assertAlmostEqual(self.state.distance, 100_000)
        self.assertAlmostEqual(self.state.beta_r, -0.9)
        controls.radial.slider.setValue(12)  # close enough to zero to catch
        self.assertEqual(self.state.beta_r, 0.0)

    def test_buttons(self):
        controls = self.window.controls
        QTest.mouseClick(controls.mode_buttons[Mode.GALAXY], Qt.MouseButton.LeftButton)
        self.window._on_frame()
        self.assertIs(self.state.mode, Mode.GALAXY)
        self.assertTrue(controls.h0.isVisible())
        self.type_into(controls.omega_m.box, "0.4")
        self.assertAlmostEqual(self.state.cosmology.omega_l, 0.6)
        QTest.mouseClick(controls.preset_buttons["balanced"], Qt.MouseButton.LeftButton)
        self.window._on_frame()
        self.assertEqual(self.window.readout.headline.text(), "NO SHIFT")
        QTest.mouseClick(controls.exaggerate, Qt.MouseButton.LeftButton)
        self.window._on_frame()
        self.assertTrue(self.state.exaggerate)
        self.assertEqual(self.window.readout.headline.text(), "NO SHIFT")
        QTest.mouseClick(controls.reset, Qt.MouseButton.LeftButton)
        self.window._on_frame()
        self.assertFalse(self.state.exaggerate)
        self.assertFalse(controls.exaggerate.isChecked())
        QTest.mouseClick(controls.preset_buttons["sideways"], Qt.MouseButton.LeftButton)
        self.window._on_frame()
        self.assertIs(self.state.mode, Mode.STAR)
        self.assertFalse(controls.h0.isVisible())

    def test_extremes_paint_without_errors(self):
        for mode in Mode:
            self.state.set_mode(mode)
            for distance in self.state.distance_range:
                for beta in (-0.9, 0.0, 0.9):
                    for cosmology in ((67.4, 0.315), (100, 1.0), (50, 0.05)):
                        for exaggerated in (False, True):
                            self.state.set_distance(distance)
                            self.state.set_beta_r(beta)
                            self.state.set_cosmology(*cosmology)
                            self.state.set_exaggerate(exaggerated)
                            self.window._on_frame()
                            self.assertFalse(self.window.grab().isNull())


if __name__ == "__main__":
    unittest.main()
