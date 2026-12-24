"""Redshift physics. NumPy/SciPy only: nothing here knows about the interface.

Speeds are fractions of the speed of light (beta = v/c). Positive radial speed
means moving away. Galaxy distances are comoving distances in Mpc.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from enum import Enum

import numpy as np
from scipy.integrate import quad
from scipy.interpolate import CubicHermiteSpline

C_KM_S = 299_792.458
MAX_BETA = 0.9
DEFAULT_H0 = 67.4
DEFAULT_OMEGA_M = 0.315
MLY_PER_MPC = 3.261563777

# Balmer absorption lines, rest wavelength in nm.
LINES = (("Hα", 656.28), ("Hβ", 486.13), ("Hγ", 434.05), ("Hδ", 410.17))

# Below this the readout shows 0.000000, so it counts as "no shift".
NO_SHIFT_LIMIT = 5e-7


class Mode(Enum):
    STAR = "star"
    GALAXY = "galaxy"


def doppler_factor(beta_r: float, beta_t: float) -> float:
    """1 + z_dop for radial and transverse speeds given as fractions of c."""
    beta_sq = beta_r * beta_r + beta_t * beta_t
    if beta_sq >= 1.0:
        raise ValueError("speed must be below the speed of light")
    return (1.0 + beta_r) / math.sqrt(1.0 - beta_sq)


class Cosmology:
    """Flat LambdaCDM without radiation, with a fast distance -> redshift table.

    D_C(z) = (c/H0) * integral_0^z dz' / sqrt(Om (1+z')^3 + OL),  OL = 1 - Om

    The table uses x = 1/sqrt(1+z), which turns the same integral into

        D_C = (c/H0) * integral_x^1 2 dx' / sqrt(Om + OL x'^6)

    That integrand is smooth all the way to x = 0 (z = infinity), so a small
    table is accurate everywhere, and its value at x = 0 is the particle
    horizon: the comoving distance light can have covered since the Big Bang.
    """

    _CELLS = 1024
    _NODES, _WEIGHTS = np.polynomial.legendre.leggauss(5)

    def __init__(self, h0: float = DEFAULT_H0, omega_m: float = DEFAULT_OMEGA_M):
        if h0 <= 0:
            raise ValueError("H0 must be positive")
        if not 0 < omega_m <= 1:
            raise ValueError("omega_m must be in (0, 1]")
        self.h0 = float(h0)
        self.omega_m = float(omega_m)
        self.omega_l = 1.0 - self.omega_m
        self.hubble_distance = C_KM_S / self.h0
        self._build_table()

    def _integrand(self, x: np.ndarray) -> np.ndarray:
        return 2.0 / np.sqrt(self.omega_m + self.omega_l * x**6)

    def _build_table(self) -> None:
        x = np.linspace(1.0, 0.0, self._CELLS + 1)
        half = 0.5 / self._CELLS
        mid = 0.5 * (x[:-1] + x[1:])
        samples = self._integrand(mid[:, None] + half * self._NODES[None, :])
        chi = np.concatenate(([0.0], np.cumsum(half * samples @ self._WEIGHTS)))
        self._chi_horizon = float(chi[-1])
        self._x_of_chi = CubicHermiteSpline(chi, x, -1.0 / self._integrand(x))

    @property
    def horizon(self) -> float:
        """Comoving distance to the particle horizon, in Mpc."""
        return self.hubble_distance * self._chi_horizon

    def redshift(self, distance_mpc: float) -> float:
        """z_cos for a comoving distance; infinity at or beyond the horizon."""
        if distance_mpc < 0:
            raise ValueError("distance must not be negative")
        chi = distance_mpc / self.hubble_distance
        if chi >= self._chi_horizon:
            return math.inf
        x = float(self._x_of_chi(chi))
        return math.inf if x <= 0.0 else max(0.0, 1.0 / (x * x) - 1.0)

    def comoving_distance(self, z: float) -> float:
        """D_C(z) in Mpc by direct integration. Slow; used to check the table."""
        value, _ = quad(
            lambda s: 1.0 / math.sqrt(self.omega_m * (1.0 + s) ** 3 + self.omega_l),
            0.0, z, epsabs=1e-13, epsrel=1e-12, limit=400,
        )
        return self.hubble_distance * value


@dataclass(frozen=True)
class Shift:
    """The two contributions to a redshift, and their combination."""

    z_dop: float
    z_cos: float

    @property
    def factor(self) -> float:
        """Observed wavelength divided by rest wavelength."""
        return (1.0 + self.z_cos) * (1.0 + self.z_dop)

    @property
    def z_total(self) -> float:
        # Same as factor - 1, written to keep precision for tiny shifts.
        if math.isinf(self.z_cos):
            return math.inf
        return self.z_cos + self.z_dop + self.z_cos * self.z_dop

    @property
    def beyond_horizon(self) -> bool:
        return math.isinf(self.z_cos)

    @property
    def percent(self) -> float:
        """Change in wavelength, in percent."""
        return 100.0 * self.z_total

    # Factors multiply, so their logarithms add. These are what the bars show.
    @property
    def log_dop(self) -> float:
        return math.log1p(self.z_dop)

    @property
    def log_cos(self) -> float:
        return math.log1p(self.z_cos)

    @property
    def log_total(self) -> float:
        return self.log_dop + self.log_cos

    @property
    def kind(self) -> str:
        """'red', 'blue', 'none', or 'horizon' when no light can have arrived."""
        if self.beyond_horizon:
            return "horizon"
        if abs(self.z_total) < NO_SHIFT_LIMIT:
            return "none"
        return "red" if self.z_total > 0 else "blue"

    def observed(self, rest_wavelength: float) -> float:
        return rest_wavelength * self.factor


def compute_shift(
    mode: Mode,
    distance: float,
    beta_r: float,
    beta_t: float,
    cosmology: Cosmology | None = None,
) -> Shift:
    """Shift for an object. Distance is in ly (star mode) or Mpc (galaxy mode).

    Star mode has no cosmic expansion, so distance does not change the result.
    """
    z_dop = doppler_factor(beta_r, beta_t) - 1.0
    if mode is Mode.STAR:
        return Shift(z_dop, 0.0)
    return Shift(z_dop, (cosmology or Cosmology()).redshift(distance))
