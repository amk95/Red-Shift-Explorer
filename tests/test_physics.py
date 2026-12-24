import math
import time
import unittest

from redshift_explorer.physics import (
    C_KM_S, Cosmology, Mode, Shift, compute_shift, doppler_factor,
)

H_ALPHA = 656.28


class ReferenceValues(unittest.TestCase):
    """The seven values from the specification, with the default cosmology."""

    def star(self, beta_r, beta_t):
        return compute_shift(Mode.STAR, 100.0, beta_r, beta_t)

    def galaxy(self, mpc, km_s=0.0):
        return compute_shift(Mode.GALAXY, mpc, km_s / C_KM_S, 0.0)

    def test_star_approaching(self):
        shift = self.star(-0.1, 0.0)
        self.assertAlmostEqual(shift.z_total, -0.0955, places=4)
        self.assertAlmostEqual(shift.observed(H_ALPHA), 593.6, places=1)

    def test_star_receding(self):
        self.assertAlmostEqual(self.star(0.1, 0.0).z_total, 0.1055, places=4)

    def test_star_sideways(self):
        self.assertAlmostEqual(self.star(0.0, 0.5).z_total, 0.1547, places=4)

    def test_galaxy_1000_mpc(self):
        self.assertAlmostEqual(self.galaxy(1000).z_total, 0.2387, places=4)

    def test_galaxy_3000_mpc(self):
        self.assertAlmostEqual(self.galaxy(3000).z_total, 0.8458, places=4)

    def test_galaxy_100_mpc_approaching(self):
        self.assertAlmostEqual(self.galaxy(100, -3000).z_total, 0.0124, places=4)

    def test_galaxy_balanced(self):
        shift = self.galaxy(10, -673.6)
        self.assertLess(abs(shift.z_total), 1e-7)
        self.assertEqual(shift.kind, "none")


class Doppler(unittest.TestCase):
    def test_at_rest(self):
        self.assertEqual(doppler_factor(0.0, 0.0), 1.0)

    def test_sideways_direction_does_not_matter(self):
        self.assertEqual(doppler_factor(0.2, 0.3), doppler_factor(0.2, -0.3))

    def test_light_speed_is_rejected(self):
        with self.assertRaises(ValueError):
            doppler_factor(0.8, 0.6)

    def test_star_mode_ignores_distance(self):
        near = compute_shift(Mode.STAR, 1, 0.3, 0.1)
        far = compute_shift(Mode.STAR, 100_000, 0.3, 0.1)
        self.assertEqual(near, far)
        self.assertEqual(near.z_cos, 0.0)


class Combination(unittest.TestCase):
    def test_factors_multiply_rather_than_add(self):
        shift = Shift(z_dop=0.5, z_cos=1.0)
        self.assertAlmostEqual(shift.z_total, 2.0)
        self.assertAlmostEqual(shift.factor, 3.0)

    def test_bar_lengths_add_up_to_the_total(self):
        shift = Shift(z_dop=-0.5, z_cos=1.0)
        self.assertAlmostEqual(shift.log_dop + shift.log_cos, 0.0)
        self.assertEqual(shift.kind, "none")

    def test_kinds(self):
        self.assertEqual(Shift(0.01, 0.0).kind, "red")
        self.assertEqual(Shift(-0.01, 0.0).kind, "blue")
        self.assertEqual(Shift(-0.01, math.inf).kind, "horizon")


class CosmologyTable(unittest.TestCase):
    CASES = [(67.4, 0.315), (50, 0.05), (100, 0.05), (73, 0.3), (50, 1.0)]

    def test_table_matches_direct_integration(self):
        for h0, omega_m in self.CASES:
            cosmology = Cosmology(h0, omega_m)
            for distance in (0.5, 0.78, 1, 10, 100, 1000, 3000, 8000, 10_000):
                if distance > 0.95 * cosmology.horizon:
                    continue
                with self.subTest(h0=h0, omega_m=omega_m, distance=distance):
                    z = cosmology.redshift(distance)
                    back = cosmology.comoving_distance(z)
                    self.assertAlmostEqual(back / distance, 1.0, delta=1e-8)

    def test_einstein_de_sitter_closed_form(self):
        cosmology = Cosmology(70, 1.0)
        for z in (0.001, 0.5, 5.0):
            exact = 2 * cosmology.hubble_distance * (1 - 1 / math.sqrt(1 + z))
            self.assertAlmostEqual(cosmology.redshift(exact), z, delta=1e-9 * (1 + z))

    def test_redshift_grows_with_distance(self):
        cosmology = Cosmology()
        zs = [cosmology.redshift(d) for d in range(0, 10_001, 50)]
        self.assertEqual(zs[0], 0.0)
        self.assertTrue(all(a < b for a, b in zip(zs, zs[1:])))

    def test_beyond_horizon(self):
        cosmology = Cosmology(100, 1.0)
        self.assertAlmostEqual(cosmology.horizon, 2 * C_KM_S / 100, places=6)
        self.assertEqual(cosmology.redshift(cosmology.horizon * 1.01), math.inf)

    def test_whole_default_range_is_inside_the_horizon(self):
        self.assertGreater(Cosmology().horizon, 10_000)

    def test_fast_enough_for_dragging(self):
        start = time.perf_counter()
        for i in range(20):
            Cosmology(67.4, 0.3 + i * 0.001).redshift(1000)
        self.assertLess((time.perf_counter() - start) / 20, 0.008)


if __name__ == "__main__":
    unittest.main()
