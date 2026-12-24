import math
import unittest

from redshift_explorer import wording
from redshift_explorer.color import blackbody_rgb
from redshift_explorer.physics import C_KM_S, MAX_BETA, Mode
from redshift_explorer.scales import (
    exaggerate, fraction_to_speed, log_fraction, log_value, speed_to_fraction, wave_length_px,
)
from redshift_explorer.state import PRESETS, State


def preset(key):
    return next(p for p in PRESETS if p.key == key)


class Velocity(unittest.TestCase):
    def test_moving_the_object_keeps_the_velocity(self):
        state = State()
        state.set_velocity(0.4, 1.1)
        before = (state.vx, state.vy)
        for step in range(50):
            state.set_position(step * 0.3, 1 + 1500 * step)
            self.assertEqual((state.vx, state.vy), before)

    def test_moving_the_object_changes_the_split(self):
        state = State()
        state.set_position(0.0, 100)
        state.set_velocity(0.5, 0.0)  # to the right, object on the right
        self.assertAlmostEqual(state.beta_r, 0.5)
        state.set_position(math.pi / 2, 100)  # object now above Earth
        self.assertAlmostEqual(state.beta_r, 0.0)
        self.assertAlmostEqual(abs(state.beta_t), 0.5)
        state.set_position(math.pi, 100)
        self.assertAlmostEqual(state.beta_r, -0.5)

    def test_components_round_trip(self):
        state = State()
        state.set_beta_t(-0.3)
        state.set_beta_r(0.25)
        self.assertAlmostEqual(state.beta_r, 0.25, places=14)
        self.assertAlmostEqual(state.beta_t, -0.3, places=14)

    def test_speed_is_capped(self):
        state = State()
        state.set_velocity(5.0, 0.3)
        self.assertAlmostEqual(state.speed, MAX_BETA)
        state.set_beta_t(0.8)
        state.set_beta_r(0.85)
        self.assertLessEqual(state.speed, MAX_BETA + 1e-12)
        self.assertAlmostEqual(state.beta_r, 0.85)  # the edited part wins
        self.assertGreater(state.shift.factor, 0)


class PresetsAndModes(unittest.TestCase):
    EXPECTED = {
        "approaching": ("blue", -0.0955), "receding": ("red", 0.1055),
        "sideways": ("red", 0.1547), "andromeda": ("blue", -0.000825),
        "distant": ("red", 0.8458), "balanced": ("none", 0.0),
    }

    def test_each_preset(self):
        for key, (kind, z) in self.EXPECTED.items():
            with self.subTest(key):
                state = State()
                state.set_cosmology(90, 0.6)  # presets must not depend on this
                state.apply_preset(preset(key))
                self.assertEqual(state.shift.kind, kind)
                self.assertAlmostEqual(state.shift.z_total, z, places=4)

    def test_andromeda_distance_is_kept(self):
        state = State()
        state.apply_preset(preset("andromeda"))
        self.assertEqual(state.distance, 0.78)

    def test_star_mode_has_no_expansion(self):
        state = State()
        state.set_mode(Mode.GALAXY)
        self.assertGreater(state.shift.z_cos, 0)
        state.set_mode(Mode.STAR)
        self.assertEqual(state.shift.z_cos, 0)

    def test_dark_energy_follows_matter(self):
        state = State()
        state.set_cosmology(omega_m=0.4)
        self.assertAlmostEqual(state.cosmology.omega_l, 0.6)

    def test_exaggeration_never_changes_numbers(self):
        for item in PRESETS:
            state = State()
            state.apply_preset(item)
            before = (state.shift, state.observed_temperature, wording.explain(state))
            state.set_exaggerate(True)
            after = (state.shift, state.observed_temperature, wording.explain(state))
            self.assertEqual(before, after)

    def test_reset_restores_defaults(self):
        state = State()
        state.set_mode(Mode.GALAXY)
        state.set_cosmology(90, 0.6)
        state.set_temperature(12_000)
        state.set_exaggerate(True)
        state.reset()
        self.assertIs(state.mode, Mode.GALAXY)
        self.assertEqual((state.cosmology.h0, state.cosmology.omega_m), (67.4, 0.315))
        self.assertEqual((state.temperature, state.exaggerate), (5800, False))


class Scales(unittest.TestCase):
    def test_round_trips(self):
        for beta in (-0.9, -0.1, -0.001, 0.0, 1e-5, 0.02, 0.9):
            self.assertAlmostEqual(fraction_to_speed(speed_to_fraction(beta)), beta, places=12)
        for value in (0.5, 0.78, 10, 3000, 10_000):
            self.assertAlmostEqual(
                log_value(log_fraction(value, 0.5, 10_000), 0.5, 10_000) / value, 1.0)

    def test_exaggeration_keeps_sign_and_order(self):
        values = [exaggerate(u) for u in (-1, -0.1, -0.001, 0, 0.001, 0.1, 1, 3)]
        self.assertEqual(values, sorted(values))
        self.assertEqual(exaggerate(0.0), 0.0)
        self.assertGreater(exaggerate(0.001), 0.15)

    def test_drawn_wavelength_grows_with_shift(self):
        lengths = [wave_length_px(u / 10) for u in range(-14, 60)]
        self.assertTrue(all(a <= b for a, b in zip(lengths, lengths[1:])))
        self.assertAlmostEqual(wave_length_px(math.log(2)) / wave_length_px(0), 2.0)

    def test_blackbody_goes_from_red_to_blue(self):
        cool, hot = blackbody_rgb(2000), blackbody_rgb(30_000)
        self.assertGreater(cool[0], cool[2])
        self.assertGreater(hot[2], hot[0])


class Explanations(unittest.TestCase):
    def sentence(self, mode, distance, km_s_r, km_s_t, **cosmology):
        state = State()
        state.set_mode(mode)
        state.set_distance(distance)
        state.set_beta_t(km_s_t / C_KM_S)
        state.set_beta_r(km_s_r / C_KM_S)
        if cosmology:
            state.set_cosmology(**cosmology)
        return wording.explain(state)

    def test_every_situation(self):
        fast = 0.5 * C_KM_S
        cases = [
            ("not moving relative", Mode.STAR, 100, 0, 0),
            ("coming toward you", Mode.STAR, 100, -300, 0),
            ("moving away", Mode.STAR, 100, 300, 0),
            ("straight sideways", Mode.STAR, 100, 0, fast),
            ("mostly sideways", Mode.STAR, 100, 100, fast),
            ("coming closer", Mode.STAR, 100, -3000, fast),
            ("too slowly", Mode.STAR, 100, 0.1, 0),
            ("space itself expanded", Mode.GALAXY, 1000, 0, 0),
            ("the two cancel", Mode.GALAXY, 10, -673.6, 0),
            ("so expansion wins", Mode.GALAXY, 100, -3000, 0),
            ("so motion wins", Mode.GALAXY, 1, -300, 0),
            ("times its length", Mode.GALAXY, 3000, -fast, 0),
            ("Both effects stretch", Mode.GALAXY, 100, 3000, 0),
        ]
        for expected, *args in cases:
            with self.subTest(expected):
                text = self.sentence(*args)
                self.assertIn(expected, text)
                self.assertTrue(text.endswith("."))
                self.assertNotIn(". ", text)  # exactly one sentence

    def test_beyond_the_horizon(self):
        text = self.sentence(Mode.GALAXY, 10_000, 0, 0, h0=100, omega_m=1.0)
        self.assertIn("has not had time to reach you", text)


if __name__ == "__main__":
    unittest.main()
